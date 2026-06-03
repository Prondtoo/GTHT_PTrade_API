#!/usr/bin/env python3
"""Fetch the PTrade API help page and convert it to a local Markdown archive."""

from __future__ import annotations

import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from bs4 import BeautifulSoup
from markdownify import MarkdownConverter


SOURCE_URL = "http://103.118.60.102:7799/hub/help/api"
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "docs"
ASSET_DIR = OUTPUT_DIR / "ptrade_api_assets"
OUTPUT_MD = OUTPUT_DIR / "ptrade_api.md"
SOURCE_HTML = OUTPUT_DIR / "ptrade_api.source.html"


class PTradeMarkdownConverter(MarkdownConverter):
    def convert_pre(self, el, text, parent_tags):
        code = el.find("code")
        raw = code.get_text() if code else el.get_text()
        lang = ""
        if code:
            classes = code.get("class") or []
            for cls in classes:
                if cls.startswith("language-"):
                    lang = cls.removeprefix("language-")
                    break
        raw = raw.rstrip("\n")
        return f"\n\n```{lang}\n{raw}\n```\n\n"


def fetch_bytes(url: str, timeout: int = 30) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X) "
                "AppleWebKit/537.36 PTradeDocArchiver/1.0"
            )
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def safe_asset_name(src: str, index: int) -> str:
    parsed = urllib.parse.urlparse(src)
    name = Path(parsed.path).name or f"asset_{index}"
    name = re.sub(r"[^0-9A-Za-z._-]+", "_", name)
    if not Path(name).suffix:
        name += ".bin"
    return name


def download_images(soup: BeautifulSoup) -> None:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    used_names: set[str] = set()

    for index, img in enumerate(soup.select(".help-content img"), start=1):
        src = img.get("src")
        if not src:
            continue

        absolute_url = urllib.parse.urljoin(SOURCE_URL, src)
        name = safe_asset_name(src, index)
        stem = Path(name).stem
        suffix = Path(name).suffix
        counter = 2
        while name in used_names:
            name = f"{stem}_{counter}{suffix}"
            counter += 1
        used_names.add(name)

        target = ASSET_DIR / name
        try:
            target.write_bytes(fetch_bytes(absolute_url))
            img["src"] = f"ptrade_api_assets/{name}"
        except Exception as exc:
            print(f"warning: failed to download image {absolute_url}: {exc}", file=sys.stderr)
            img["src"] = absolute_url


def build_toc(soup: BeautifulSoup) -> str:
    items: list[str] = []
    for li in soup.select("#help-nav li"):
        anchor = li.find("a")
        if not anchor:
            continue
        classes = li.get("class") or []
        level = 0
        for cls in classes:
            match = re.fullmatch(r"level(\d+)", cls)
            if match:
                level = int(match.group(1))
                break
        title = " ".join(anchor.get_text(" ", strip=True).split())
        href = anchor.get("href") or ""
        indent = "  " * max(level, 0)
        items.append(f"{indent}- [{title}]({href})")

    if not items:
        return ""
    return "## 原页面目录\n\n" + "\n".join(items) + "\n\n"


def clean_content(content: BeautifulSoup) -> None:
    for tag in content.select("script, style"):
        tag.decompose()
    for tag in content.find_all(True):
        # Style/display classes are not useful in Markdown, but keeping ids and hrefs matters.
        for attr in ["class", "style", "width", "height"]:
            tag.attrs.pop(attr, None)


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    html = fetch_bytes(SOURCE_URL)
    SOURCE_HTML.write_bytes(html)
    soup = BeautifulSoup(html, "lxml")
    content = soup.select_one(".help-content.markdown-body")
    if content is None:
        raise RuntimeError("could not find .help-content.markdown-body in fetched page")

    download_images(soup)
    toc = build_toc(soup)
    clean_content(content)

    converter = PTradeMarkdownConverter(
        heading_style="ATX",
        bullets="-",
        escape_asterisks=False,
        escape_underscores=False,
        table_infer_header=True,
        newline_style="BACKSLASH",
    )
    body = converter.convert_soup(content).strip()

    fetched_at = time.strftime("%Y-%m-%d %H:%M:%S %z")
    markdown = (
        "# PTrade API 文档归档\n\n"
        f"- 来源: {SOURCE_URL}\n"
        f"- 抓取时间: {fetched_at}\n"
        "- 说明: 本文件由 `scripts/scrape_ptrade_api.py` 从原始 HTML 转换生成，"
        "包含原页面正文、目录、代码示例、参数说明、返回值、表格和截图资源。\n\n"
        f"{toc}"
        "## 正文\n\n"
        f"{body}\n"
    )
    OUTPUT_MD.write_text(markdown, encoding="utf-8")

    print(f"wrote {OUTPUT_MD}")
    print(f"wrote {SOURCE_HTML}")
    print(f"assets {ASSET_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
