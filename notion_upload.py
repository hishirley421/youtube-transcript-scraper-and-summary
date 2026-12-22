#!/usr/bin/env python3
"""
将 Markdown 成稿幂等上传至目标 Notion 数据库（自动查重、原子替换旧页、托管本地图片）。

Usage:
    python3 -B notion_upload.py <markdown_file_path> <youtube_url>
        [--category AI] [--status "To Do"] [--description "30秒速览"]
"""
from __future__ import annotations

import argparse
import os
import re
import sys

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

NOTION_API_KEY = os.environ.get("NOTION_API_KEY", "")
NOTION_VERSION = "2022-06-28"
# File Upload API 与 file_upload image block 需要 2026-03-11；数据库查重/建页保持 2022-06-28
NOTION_UPLOAD_VERSION = "2026-03-11"
FILE_UPLOAD_MAX_BYTES = 20 * 1024 * 1024      # 单文件上限 20 MB
DATABASE_ID = os.environ.get("NOTION_DATABASE_ID", "")

NOTION_TYPE_NAME = "🎬 YouTube"
VALID_CATEGORIES = ("AI", "Finance", "Personal", "Entertainment")
DEFAULT_CATEGORY = "AI"
VALID_STATUSES = ("To Do", "In Progress", "Complete")
DEFAULT_STATUS = "To Do"

_CATEGORY_MAP = {c.lower(): c for c in VALID_CATEGORIES}
_STATUS_MAP = {s.lower(): s for s in VALID_STATUSES}

HEADERS = {
    "Authorization": f"Bearer {NOTION_API_KEY}",
    "Content-Type": "application/json",
    "Notion-Version": NOTION_VERSION,
}

UPLOAD_HEADERS = {
    "Authorization": f"Bearer {NOTION_API_KEY}",
    "Content-Type": "application/json",
    "Notion-Version": NOTION_UPLOAD_VERSION,
}


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {NOTION_API_KEY}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_VERSION,
    }


def _upload_headers() -> dict:
    return {
        "Authorization": f"Bearer {NOTION_API_KEY}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_UPLOAD_VERSION,
    }


def extract_youtube_id(url: str) -> str | None:
    m = re.search(
        r"(?:youtu\.be/|[?&]v=|/embed/|/shorts/|/v/|/live/)([a-zA-Z0-9_-]{11})(?=[&#/?\s]|$)",
        (url or "").strip(),
    )
    return m.group(1) if m else None


# ───────────────────────────────────────────
# Markdown → Notion Blocks 转换
# ───────────────────────────────────────────

TEXT_LIMIT = 2000

# 行内语法：反引号最先；双链先于普通链接；链接 URL 支持单层平衡括号（如 Wikipedia）
INLINE_RE = re.compile(
    r"(?P<code>`[^`\n]+`)"
    r"|(?P<bold>\*\*.+?\*\*)"
    r"|(?P<wiki>\[\[[^\[\]\n]+\]\])"
    r"|(?P<link>\[[^\[\]\n]+\]\((?:[^()\s]+|\([^()\s]*\))+\))"
)


def _text_items(content: str, *, bold: bool = False, code: bool = False,
                link: str | None = None) -> list:
    """生成一个或多个 rich_text 项，超过 2000 字符按上限切分。"""
    items = []
    chunks = [content[i: i + TEXT_LIMIT]
              for i in range(0, len(content), TEXT_LIMIT)] or [content]
    for chunk in chunks:
        item: dict = {"type": "text", "text": {"content": chunk}}
        if link:
            item["text"]["link"] = {"url": link}
        annotations = {}
        if bold:
            annotations["bold"] = True
        if code:
            annotations["code"] = True
        if annotations:
            item["annotations"] = annotations
        items.append(item)
    return items


def rich_text(text: str) -> list:
    """把行内 Markdown 转成 Notion rich_text（非法/相对链接安全降级为纯文本）。"""
    parts: list = []
    pos = 0
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            parts += _text_items(text[pos: m.start()])
        kind = m.lastgroup
        raw = m.group()
        if kind == "code":
            parts += _text_items(raw[1:-1], code=True)
        elif kind == "bold":
            parts += _text_items(raw[2:-2], bold=True)
        elif kind == "wiki":
            inner = raw[2:-2]
            parts += _text_items(inner.split("|")[-1].strip())
        elif kind == "link":
            lm = re.match(r"\[([^\]]+)\]\((.+)\)", raw)
            if lm:
                label, url = lm.groups()
                if url.startswith(("http://", "https://", "mailto:")):
                    parts += _text_items(label, link=url)
                else:
                    parts += _text_items(label)
        pos = m.end()
    if pos < len(text):
        parts += _text_items(text[pos:])
    return parts or _text_items(text)


def heading_block(level: int, text: str) -> dict:
    clamped = min(max(level, 1), 3)
    key = f"heading_{clamped}"
    return {"object": "block", "type": key, key: {"rich_text": rich_text(text)}}


def image_block(url: str) -> dict:
    return {"object": "block", "type": "image",
            "image": {"type": "external", "external": {"url": url}}}


def uploaded_image_block(file_upload_id: str) -> dict:
    return {"object": "block", "type": "image",
            "image": {"type": "file_upload", "file_upload": {"id": file_upload_id}}}


LOCAL_IMAGE_TYPE = "_local_image"


def local_image_placeholder(path: str, alt: str) -> dict:
    return {"object": "block", "type": "image",
            "image": {"type": LOCAL_IMAGE_TYPE,
                      LOCAL_IMAGE_TYPE: {"path": path, "alt": alt}}}


def is_local_image(block: dict) -> bool:
    return (block.get("type") == "image"
            and block.get("image", {}).get("type") == LOCAL_IMAGE_TYPE)


CODE_LANGUAGES = {
    "python", "javascript", "typescript", "bash", "shell", "json", "yaml",
    "markdown", "html", "css", "sql", "java", "go", "rust", "c", "c++", "diff",
}
CODE_LANG_ALIASES = {"js": "javascript", "ts": "typescript", "sh": "bash",
                     "zsh": "bash", "yml": "yaml", "md": "markdown", "text": "plain text"}


def code_block(body: str, lang: str = "") -> dict:
    language = CODE_LANG_ALIASES.get(lang.lower(), lang.lower())
    if language not in CODE_LANGUAGES:
        language = "plain text"
    return {"object": "block", "type": "code",
            "code": {"rich_text": _text_items(body), "language": language}}


def paragraph_block(text: str) -> dict:
    return {"object": "block", "type": "paragraph",
            "paragraph": {"rich_text": rich_text(text)}}


def bullet_block(text: str) -> dict:
    return {"object": "block", "type": "bulleted_list_item",
            "bulleted_list_item": {"rich_text": rich_text(text)}}


def numbered_block(text: str) -> dict:
    return {"object": "block", "type": "numbered_list_item",
            "numbered_list_item": {"rich_text": rich_text(text)}}


def divider_block() -> dict:
    return {"object": "block", "type": "divider", "divider": {}}


def quote_block(text: str) -> dict:
    return {"object": "block", "type": "quote",
            "quote": {"rich_text": rich_text(text)}}


CALLOUT_ICONS = ("📍", "💡", "🔍")


def _split_table_cells(cur: str) -> list[str]:
    """按表格列分隔符 '|' 切分单元格，但跳过 [[词条|显示]] 双链内部的竖线。"""
    cells: list[str] = []
    buf: list[str] = []
    wiki_depth = 0
    idx = 0
    n = len(cur)
    while idx < n:
        if cur[idx:idx + 2] == "[[":
            wiki_depth += 1
            buf.append("[[")
            idx += 2
            continue
        if cur[idx:idx + 2] == "]]" and wiki_depth > 0:
            wiki_depth -= 1
            buf.append("]]")
            idx += 2
            continue
        if cur[idx] == "|" and wiki_depth == 0:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(cur[idx])
        idx += 1
    cells.append("".join(buf).strip())
    return cells


def table_block(rows: list, has_column_header: bool = True) -> dict:
    width = max(len(r) for r in rows)
    children = []
    for r in rows:
        cells = [rich_text(c) for c in r[:width]]
        cells += [[] for _ in range(width - len(cells))]
        children.append({
            "object": "block", "type": "table_row",
            "table_row": {"cells": cells},
        })
    return {
        "object": "block", "type": "table",
        "table": {
            "table_width": width,
            "has_column_header": has_column_header,
            "has_row_header": False,
            "children": children,
        },
    }


def _split_callout(line: str) -> tuple:
    """行首是 callout emoji（允许 `> 📍 …` 写法）则返回 (icon, 正文)。"""
    body = re.sub(r"^>\s*", "", line)
    for icon in CALLOUT_ICONS:
        if body.startswith(icon):
            return icon, body[len(icon):].lstrip("\ufe0f").lstrip()
    return None, line


def callout_block(text: str, icon: str) -> dict:
    return {"object": "block", "type": "callout",
            "callout": {"rich_text": rich_text(text),
                        "icon": {"type": "emoji", "emoji": icon},
                        "color": "gray_background"}}


def parse_markdown(content: str) -> tuple[str, list]:
    """返回 (页面标题, notion_blocks列表)。"""
    blocks: list[dict] = []
    title = "YouTube 视频解读"
    lines = content.split("\n")
    i = 0

    if len(lines) > 0 and lines[0].strip() == "---":
        i = 1
        while i < len(lines) and lines[i].strip() != "---":
            i += 1
        i += 1

    while i < len(lines):
        raw = lines[i]
        line = raw.strip()

        if not line:
            blank_run = 0
            while i < len(lines) and not lines[i].strip():
                blank_run += 1
                i += 1
            if blank_run >= 2 and blocks and i < len(lines):
                blocks.append(paragraph_block(""))
            continue

        if line.startswith("|") and line.endswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cur = lines[i].strip().strip("|")
                if not re.fullmatch(r"[\s:\-|]+", cur):
                    rows.append(_split_table_cells(cur))
                i += 1
            if rows:
                blocks.append(table_block(rows))
            continue

        if line.startswith("```"):
            lang = line[3:].strip()
            body_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body_lines.append(lines[i])
                i += 1
            blocks.append(code_block("\n".join(body_lines), lang))
            i += 1
            continue

        icon, callout_text = _split_callout(line)
        if icon:
            started_with_quote = line.startswith(">")
            callout_lines = [callout_text]
            while i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if not nxt or _split_callout(nxt)[0]:
                    break
                if started_with_quote and nxt.startswith(">"):
                    q_body = re.sub(r"^>\s*", "", nxt)
                    callout_lines.append(q_body)
                    i += 1
                    continue
                if re.match(r"^([#>\-*•|`!]|\d+\.)", nxt):
                    break
                callout_lines.append(nxt)
                i += 1
            blocks.append(callout_block("\n".join(callout_lines), icon))
            i += 1
            continue

        if re.match(r"^-{3,}$", line):
            blocks.append(divider_block())

        elif re.fullmatch(r"!\[[^\]]*\]\([^)]+\)", line):
            alt, src = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", line).groups()
            if src.startswith(("http://", "https://")):
                blocks.append(image_block(src))
            else:
                blocks.append(local_image_placeholder(src, alt))

        elif re.match(r"^#\s+", line):
            text = re.sub(r"^#\s+", "", line)
            if title == "YouTube 视频解读":
                title = text
            blocks.append(heading_block(1, text))

        elif re.match(r"^##\s+", line):
            blocks.append(heading_block(2, re.sub(r"^##\s+", "", line)))

        elif re.match(r"^###\s+", line):
            blocks.append(heading_block(3, re.sub(r"^###\s+", "", line)))

        elif re.match(r"^#{4,6}\s+", line):
            blocks.append(heading_block(3, re.sub(r"^#{4,6}\s+", "", line)))

        elif line == ">" or re.match(r"^>\s+", line):
            q_lines = [re.sub(r"^>\s?", "", line)]
            while i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if not nxt or _split_callout(nxt)[0]:
                    break
                if nxt == ">" or re.match(r"^>\s+", nxt):
                    q_lines.append(re.sub(r"^>\s?", "", nxt))
                    i += 1
                else:
                    break
            blocks.append(quote_block("\n".join(q_lines)))

        elif re.match(r"^[-*•]\s+", line):
            blocks.append(bullet_block(re.sub(r"^[-*•]\s+", "", line)))

        elif re.match(r"^\d+\.\s+", line):
            blocks.append(numbered_block(re.sub(r"^\d+\.\s+", "", line)))

        else:
            para_lines = [line]
            while (i + 1 < len(lines)
                   and lines[i + 1].strip()
                   and not re.match(r"^([#>\-*•|`!]|\d+\.)", lines[i + 1].strip())
                   and not _split_callout(lines[i + 1].strip())[0]):
                i += 1
                para_lines.append(lines[i].strip())
            blocks.append(paragraph_block(" ".join(para_lines)))

        if title == "YouTube 视频解读":
            m = re.search(r"\*\*视频标题\*\*\s*[:：]\s*(.+)", line)
            if not m:
                m = re.search(r"\*\*视频标题[：:]\*\*\s*(.+)", line)
            if m:
                title = m.group(1).strip()

        i += 1

    return title, blocks


def ensure_cover_image(blocks: list, youtube_url: str) -> None:
    """若正文尚未包含该视频的 YouTube 缩略图，在顶部插入封面图（避免双封面冲突）。"""
    vid = extract_youtube_id(youtube_url)
    if not vid:
        return
    already = any(
        b.get("type") == "image"
        and b.get("image", {}).get("type") == "external"
        and f"img.youtube.com/vi/{vid}/" in (b.get("image", {}).get("external", {}).get("url") or "")
        for b in blocks
    )
    if not already:
        blocks.insert(0, image_block(f"https://img.youtube.com/vi/{vid}/maxresdefault.jpg"))


# ───────────────────────────────────────────
# Notion API 操作
# ───────────────────────────────────────────

def find_pages_by_url(youtube_url: str) -> list:
    """分页查询目标数据库中关联同一视频（归一化 video_id 或精确 URL）的活跃页面。"""
    target_vid = extract_youtube_id(youtube_url)
    url_filter = (
        {"property": "URL", "url": {"contains": target_vid}}
        if target_vid
        else {"property": "URL", "url": {"equals": youtube_url}}
    )
    pages = []
    cursor = None
    while True:
        body: dict = {"filter": url_filter, "page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        resp = http_utils.post(
            f"https://api.notion.com/v1/databases/{DATABASE_ID}/query",
            headers=_headers(),
            json=body,
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"查询已有页面失败: {resp.status_code} {resp.text}")
        data = resp.json()
        for page in data.get("results", []):
            pid = page["id"]
            props = page.get("properties", {})
            page_url = (props.get("URL") or {}).get("url") or ""
            if target_vid and page_url and extract_youtube_id(page_url) != target_vid:
                continue
            title_parts = props.get("Name", {}).get("title") or []
            t = "".join(p.get("plain_text", "") for p in title_parts)
            pages.append((pid, t))
        if data.get("has_more") and data.get("next_cursor"):
            cursor = data["next_cursor"]
        else:
            break
    return pages


def archive_page(page_id: str) -> None:
    """将已有页面归档（软删除）；失败时抛出 RuntimeError 不静默吞错。"""
    resp = http_utils.patch(
        f"https://api.notion.com/v1/pages/{page_id}",
        headers=_headers(),
        json={"archived": True},
        timeout=30,
    )
    if not resp.ok:
        raise RuntimeError(f"归档页面失败 ({page_id}): {resp.status_code} {resp.text}")


def normalize_categories(raw: list[str] | str | None) -> list[str]:
    if raw is None:
        return [DEFAULT_CATEGORY]
    items = [raw] if isinstance(raw, str) else list(raw)
    out: list[str] = []
    seen: set[str] = set()
    for entry in items:
        for token in str(entry).split(","):
            t = token.strip()
            if not t:
                continue
            key = t.lower()
            if key not in _CATEGORY_MAP:
                allowed = ", ".join(VALID_CATEGORIES)
                raise ValueError(f"不支持的 Category：{t!r}（仅允许：{allowed}）")
            canon = _CATEGORY_MAP[key]
            if canon not in seen:
                seen.add(canon)
                out.append(canon)
    return out or [DEFAULT_CATEGORY]


def normalize_status(raw: str | None) -> str:
    if raw is None or not str(raw).strip():
        return DEFAULT_STATUS
    key = str(raw).strip().lower()
    if key not in _STATUS_MAP:
        allowed = ", ".join(VALID_STATUSES)
        raise ValueError(f"不支持的 Status：{raw!r}（仅允许：{allowed}）")
    return _STATUS_MAP[key]


def extract_description(content: str, limit: int = 300) -> str:
    """从 Markdown 开头提取第一条非 Callout 的题记 blockquote 作为 Description。"""
    lines = content.splitlines()
    i = 0
    if lines and lines[0].strip() == "---":
        i = 1
        while i < len(lines) and lines[i].strip() != "---":
            i += 1
        i += 1

    seen_first_h1 = False
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if re.match(r"^#\s+", line):
            if seen_first_h1:
                break
            seen_first_h1 = True
            i += 1
            continue
        if re.match(r"^#{2,6}\s+", line):
            break
        if re.match(r"^>\s+", line):
            icon, _ = _split_callout(line)
            if icon:
                i += 1
                continue
            raw_quote = re.sub(r"^>\s+", "", line).strip()
            clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", raw_quote)
            clean = re.sub(r"\[\[([^\]|]+\|)?([^\]]+)\]\]", r"\2", clean)
            clean = clean.replace("**", "").replace("`", "").strip()
            return clean[:limit]
        i += 1
    return ""


def build_page_properties(
    title: str,
    youtube_url: str,
    *,
    categories: list[str] | str | None = None,
    status: str | None = None,
    description: str | None = None,
) -> dict:
    """构造写入目标 Notion 数据库的页面 properties。"""
    cats = normalize_categories(categories)
    st = normalize_status(status)
    props: dict = {
        "Name": {"title": [{"type": "text", "text": {"content": title}}]},
        "URL": {"url": youtube_url},
        "Type": {"select": {"name": NOTION_TYPE_NAME}},
        "Category": {"multi_select": [{"name": c} for c in cats]},
        "Status": {"status": {"name": st}},
    }
    desc = (description or "").strip()
    if desc:
        props["Description"] = {
            "rich_text": [{"type": "text", "text": {"content": desc[:TEXT_LIMIT]}}]
        }
    return props


def create_page(
    title: str,
    youtube_url: str,
    *,
    categories: list[str] | str | None = None,
    status: str | None = None,
    description: str | None = None,
) -> str:
    payload = {
        "parent": {"database_id": DATABASE_ID},
        "properties": build_page_properties(
            title,
            youtube_url,
            categories=categories,
            status=status,
            description=description,
        ),
    }
    resp = http_utils.post(
        "https://api.notion.com/v1/pages",
        headers=_headers(), json=payload, timeout=30,
    )
    if not resp.ok:
        hint = ""
        if resp.status_code == 400:
            hint = (
                "\n提示：请检查目标 Notion 数据库是否包含所需属性列："
                "Name (Title), URL (URL), Type (Select: 🎬 YouTube), "
                "Category (Multi-select), Status (Status), Description (Text)。"
            )
        raise RuntimeError(f"创建页面失败: {resp.status_code} {resp.text}{hint}")
    return resp.json()["id"]


# ───────────────────────────────────────────
# 本地图片 → Notion File Upload
# ───────────────────────────────────────────

MIME_BY_EXT = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml",
}

_upload_cache: dict[str, str] = {}


def upload_local_file(path: str) -> str:
    real = os.path.abspath(path)
    if real in _upload_cache:
        return _upload_cache[real]

    size = os.path.getsize(real)
    if size > FILE_UPLOAD_MAX_BYTES:
        raise RuntimeError(f"文件 {size / (1024 * 1024):.1f} MB，超过单文件 20.0 MB 上限")

    name = os.path.basename(real)
    ext = os.path.splitext(name)[1].lower()
    if ext not in MIME_BY_EXT:
        raise RuntimeError(f"不支持的非图片文件类型：{ext or '(无扩展名)'}")
    mime = MIME_BY_EXT[ext]

    up_headers = _upload_headers()
    resp = http_utils.post(
        "https://api.notion.com/v1/file_uploads",
        headers=up_headers, json={}, timeout=30, label="file_upload.create",
    )
    if not resp.ok:
        raise RuntimeError(f"创建 file_upload 失败: {resp.status_code} {resp.text}")
    obj = resp.json()
    upload_id = obj["id"]

    send_headers = {k: v for k, v in up_headers.items() if k != "Content-Type"}
    with open(real, "rb") as fh:
        payload = fh.read()
    resp = http_utils.post(
        obj.get("upload_url") or f"https://api.notion.com/v1/file_uploads/{upload_id}/send",
        headers=send_headers, files={"file": (name, payload, mime)},
        timeout=60, label="file_upload.send",
    )
    if not resp.ok:
        raise RuntimeError(f"上传文件内容失败: {resp.status_code} {resp.text}")

    _upload_cache[real] = upload_id
    return upload_id


def resolve_local_images(blocks: list, base_dir: str, uploader=None) -> list:
    up = uploader or upload_local_file
    base_real = os.path.realpath(base_dir)
    out = []
    for b in blocks:
        if not is_local_image(b):
            out.append(b)
            continue
        info = b["image"][LOCAL_IMAGE_TYPE]
        src, alt = info["path"], info.get("alt", "")
        raw_full = src if os.path.isabs(src) else os.path.join(base_dir, src)
        full = os.path.realpath(raw_full)
        ext = os.path.splitext(full)[1].lower()
        try:
            in_base = os.path.commonpath([base_real, full]) == base_real
        except ValueError:
            in_base = False
        if not in_base or ext not in MIME_BY_EXT:
            print(f"⚠️  图片路径越界或扩展名不受支持，已拒绝上传并降级：{src}", file=sys.stderr)
            out.append(paragraph_block(f"🖼️ [待补图片：{alt or src}]"))
            continue
        if not os.path.isfile(full):
            print(f"⚠️  图片不存在，降级成占位文字：{src}", file=sys.stderr)
            out.append(paragraph_block(f"🖼️ [待补图片：{alt or src}]"))
            continue
        try:
            out.append(uploaded_image_block(up(full)))
            print(f"  ↑ 已上传 {os.path.basename(full)}")
        except Exception as e:
            print(f"⚠️  上传失败，降级成占位文字：{src}（{e}）", file=sys.stderr)
            out.append(paragraph_block(f"🖼️ [待补图片：{alt or src}]"))
    return out


def has_uploaded_image(blocks: list) -> bool:
    return any(b.get("type") == "image"
               and b.get("image", {}).get("type") == "file_upload" for b in blocks)


def append_blocks(page_id: str, blocks: list) -> None:
    for i in range(0, len(blocks), 95):
        chunk = blocks[i: i + 95]
        headers = _upload_headers() if has_uploaded_image(chunk) else _headers()
        resp = http_utils.patch(
            f"https://api.notion.com/v1/blocks/{page_id}/children",
            headers=headers, json={"children": chunk}, timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"上传 blocks 失败: {resp.status_code} {resp.text}")


# ───────────────────────────────────────────
# 原子查重与更新逻辑
# ───────────────────────────────────────────

TYPE_NAMES = ("图文精读", "逐字稿", "演讲实录", "观察稿", "深度文章")
SEPARATORS = (" — ", " - ", "—", "-")


def canonical_suffix(type_name: str) -> str:
    return f"—{type_name}"


def detect_type_suffix(title: str) -> tuple:
    for type_name in TYPE_NAMES:
        for sep in SEPARATORS:
            suffix = f"{sep}{type_name}"
            if title.endswith(suffix):
                return title[: -len(suffix)].rstrip(), canonical_suffix(type_name)
    return title, None


def plan_dedup(youtube_url: str, base_title: str, current_suffix: str) -> tuple[str, list[str]]:
    """只读查重：返回 (最终标题, 待归档的同类型旧页 page_id 列表)，绝不在建新页前销毁旧页。"""
    final_title = f"{base_title}{current_suffix}"
    existing_pages = find_pages_by_url(youtube_url)

    if not existing_pages:
        print(f"📌 首次上传，标题：{final_title}")
        return final_title, []

    to_archive: list[str] = []
    for pid, ptitle in existing_pages:
        p_base, p_suffix = detect_type_suffix(ptitle)

        if p_suffix == current_suffix:
            if p_base != base_title:
                print(f"♻️  发现同视频同类型旧页（旧标题：「{ptitle}」），新页上传成功后将归档旧版...")
            else:
                print("♻️  同类型页面已存在，新页上传成功后将归档旧版本...")
            to_archive.append(pid)

        elif p_suffix is None:
            print(
                f"⚠️  线上存在无类型后缀的历史页「{ptitle}」，无法判定其产物类型，已保留不动。"
                "如与本次同类，请在 Notion 手动归档避免重复。",
                file=sys.stderr,
            )

    return final_title, to_archive


def resolve_dedup(youtube_url: str, base_title: str, current_suffix: str) -> str:
    """兼容旧调用签名；主流程应优先使用原子性的 upload_to_notion / plan_dedup。"""
    title, old_ids = plan_dedup(youtube_url, base_title, current_suffix)
    for pid in old_ids:
        archive_page(pid)
    return title


def upload_to_notion(
    *,
    title_base: str,
    current_suffix: str | None,
    filename_title: str,
    youtube_url: str,
    blocks: list,
    categories: list[str],
    status: str,
    description: str,
) -> str:
    """原子上传流程：先查重收集旧页 → 建新页并上传全部块 → 全部成功后再归档旧页。"""
    if current_suffix is None:
        print(
            f"⚠️  文件名未带已知类型后缀（{'/'.join(TYPE_NAMES[:4])}），本次跳过查重，"
            "重传会留下重复页。建议把文件名改成「<标题> - <类型>.md」。",
            file=sys.stderr,
        )
        title = filename_title
        old_page_ids: list[str] = []
    else:
        title, old_page_ids = plan_dedup(youtube_url, title_base, current_suffix)

    ensure_cover_image(blocks, youtube_url)

    print(f"📄 标题：{title}")
    print(f"🏷️  属性：{NOTION_TYPE_NAME} | Category={','.join(categories)} | Status={status}")
    print(f"📦 共 {len(blocks)} 个块")

    print("🔗 正在创建 Notion 页面...")
    page_id = create_page(
        title,
        youtube_url,
        categories=categories,
        status=status,
        description=description,
    )

    print("⬆️  正在上传内容...")
    try:
        append_blocks(page_id, blocks)
    except Exception:
        print("🧹 内容上传失败，正在归档本次新建空页（原有线上旧页保持不变）...", file=sys.stderr)
        try:
            archive_page(page_id)
        except Exception as cleanup_err:
            print(f"⚠️  清理新建空页失败：{cleanup_err}", file=sys.stderr)
        raise

    for old_id in old_page_ids:
        try:
            archive_page(old_id)
        except Exception as arch_err:
            print(f"⚠️  新页已成功创建，但归档旧页 {old_id} 失败：{arch_err}", file=sys.stderr)

    return page_id


# ───────────────────────────────────────────
# 主流程
# ───────────────────────────────────────────

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="将 Markdown 成稿幂等上传到目标 Notion 数据库。"
    )
    parser.add_argument("markdown_file", help="本地 Markdown 成稿路径")
    parser.add_argument("youtube_url", help="原 YouTube 视频链接")
    parser.add_argument(
        "-c", "--category",
        action="append",
        dest="categories",
        help=f"主题领域，可多次传参或逗号分隔（可选：{'/'.join(VALID_CATEGORIES)}，默认：{DEFAULT_CATEGORY}）",
    )
    parser.add_argument(
        "-s", "--status",
        default=DEFAULT_STATUS,
        help=f"阅读状态（可选：{'/'.join(VALID_STATUSES)}，默认：{DEFAULT_STATUS}）",
    )
    parser.add_argument(
        "-d", "--description",
        default=None,
        help="30 秒速览（留空时自动提取正文开头的题记 blockquote）",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    try:
        categories = normalize_categories(args.categories)
        status = normalize_status(args.status)
    except ValueError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)

    if not NOTION_API_KEY or not DATABASE_ID:
        print("[ERROR] NOTION_API_KEY or NOTION_DATABASE_ID not set in .env", file=sys.stderr)
        sys.exit(1)

    md_path = args.markdown_file
    youtube_url = args.youtube_url

    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    _, blocks = parse_markdown(content)
    blocks = resolve_local_images(blocks, os.path.dirname(os.path.abspath(md_path)))
    description = args.description if args.description is not None else extract_description(content)

    basename = os.path.basename(md_path)
    filename_title = basename[:-3] if basename.endswith(".md") else basename
    base_title, current_suffix = detect_type_suffix(filename_title)

    try:
        page_id = upload_to_notion(
            title_base=base_title,
            current_suffix=current_suffix,
            filename_title=filename_title,
            youtube_url=youtube_url,
            blocks=blocks,
            categories=categories,
            status=status,
            description=description,
        )
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)

    clean_id = page_id.replace("-", "")
    print(f"✅ 完成！页面链接：https://notion.so/{clean_id}")


if __name__ == "__main__":
    main()
