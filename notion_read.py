#!/usr/bin/env python3
"""
从 Notion 读回页面完整文本（用于上传后读回核对 / 终校 / Agent Council 输入）。

Usage:
    python3 -B notion_read.py <page_id_or_url>

支持标准页面 URL、带横杠 UUID 及数据库侧栏弹窗 URL（?v=...&p=<page_id>）。
页面读取发生 HTTP 错误时向 stderr 报错并以非零退出码终止。
"""
from __future__ import annotations

import os
import re
import sys
from urllib.parse import parse_qs, urlparse

try:
    from dotenv import load_dotenv
except ModuleNotFoundError as exc:
    print(
        f"[ERROR] 缺少运行依赖：{exc.name}。请先激活虚拟环境并执行 `pip install -r requirements.txt`。",
        file=sys.stderr,
    )
    raise

import http_utils

load_dotenv()

KEY = os.environ.get("NOTION_API_KEY", "")
NOTION_VERSION = "2022-06-28"


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {KEY}",
        "Notion-Version": NOTION_VERSION,
    }


def _get(url: str):
    return http_utils.get(url, headers=_headers(), timeout=30, label="notion")


def _rich_text(arr: list) -> str:
    return "".join(x.get("plain_text", "") for x in arr)


def _block_text(b: dict) -> str:
    t = b["type"]
    d = b.get(t, {})
    if t == "code":
        lang = d.get("language") or ""
        return f"```{lang}\n{_rich_text(d.get('rich_text', []))}\n```"
    if t == "callout":
        icon = (d.get("icon") or {}).get("emoji") or "💡"
        return f"{icon} " + _rich_text(d.get("rich_text", []))
    if t == "table_row":
        cells = [_rich_text(cell) for cell in d.get("cells", [])]
        return "| " + " | ".join(cells) + " |"
    if "rich_text" in d:
        prefix = {
            "heading_1": "# ", "heading_2": "## ", "heading_3": "### ",
            "bulleted_list_item": "- ", "numbered_list_item": "1. ",
            "quote": "> ", "to_do": "[] ", "toggle": "▸ ", "paragraph": "",
        }.get(t, "")
        return prefix + _rich_text(d["rich_text"])
    if t == "divider":
        return "---"
    if t == "image":
        cap = _rich_text(d.get("caption", []))
        return "[IMAGE]" + (f" cap:{cap}" if cap else "")
    if t in ("video", "embed", "bookmark"):
        return f"[{t.upper()}]"
    if t == "child_page":
        return "[child_page: %s]" % b.get("child_page", {}).get("title", "")
    return "[%s]" % t


def fetch_children(block_id: str, depth: int = 0, out: list | None = None) -> list:
    if out is None:
        out = []
    url = f"https://api.notion.com/v1/blocks/{block_id}/children?page_size=100"
    while url:
        r = _get(url)
        if not r.ok:
            raise RuntimeError(f"读取页面块失败（HTTP {r.status_code}）：{r.text[:200]}")
        j = r.json()
        for b in j.get("results", []):
            out.append("  " * depth + _block_text(b))
            if b.get("has_children") and b["type"] not in ("child_page", "child_database"):
                fetch_children(b["id"], depth + 1, out)
        if j.get("has_more"):
            url = (f"https://api.notion.com/v1/blocks/{block_id}/children"
                   f"?page_size=100&start_cursor={j['next_cursor']}")
        else:
            url = None
    return out


def page_title(page_id: str) -> str:
    r = _get(f"https://api.notion.com/v1/pages/{page_id}")
    if not r.ok:
        raise RuntimeError(f"读取页面元数据失败（HTTP {r.status_code}）：{r.text[:200]}")
    for _, v in r.json().get("properties", {}).items():
        if v.get("type") == "title":
            return _rich_text(v["title"])
    return "(untitled)"


def _extract_id_token(raw: str) -> str:
    m = re.search(
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
        r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", raw)
    if m:
        return m.group(0).replace("-", "")
    tail = raw.rstrip("/").split("/")[-1]
    hexonly = re.sub(r"[^0-9a-fA-F]", "", tail)
    if len(hexonly) >= 32:
        return hexonly[-32:]
    m = re.search(r"([0-9a-fA-F]{32})", raw.replace("-", ""))
    return m.group(1) if m else raw


def _normalize_id(s: str) -> str:
    """从 URL、数据库侧栏链接（?p=<page_id>）或带横杠 ID 中提取 32 位 page id。"""
    parsed = urlparse(s.strip())
    if parsed.query:
        qs = parse_qs(parsed.query)
        p_vals = qs.get("p")
        if p_vals and p_vals[0]:
            return _extract_id_token(p_vals[0])
    base = s.split("?")[0].split("#")[0]
    return _extract_id_token(base)


def main():
    if not KEY:
        print("[ERROR] NOTION_API_KEY not set in .env", file=sys.stderr)
        sys.exit(1)
    if len(sys.argv) < 2:
        print("Usage: python3 -B notion_read.py <page_id_or_url>", file=sys.stderr)
        sys.exit(1)
    pid = _normalize_id(sys.argv[1])
    try:
        title = page_title(pid)
        lines = fetch_children(pid)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
    print("TITLE:", title)
    print("=" * 70)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
