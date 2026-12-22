"""Notion 读回脚本（notion_read.py）的回归测试。"""
import contextlib
import io
import sys

from _bootstrap import check

import notion_read as nr


class _FakeResp:
    def __init__(self, ok: bool, status_code: int = 200, payload=None, text: str = ""):
        self.ok = ok
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = text

    def json(self):
        return self._payload


def test_normalize_id():
    page_hex = "11112222333344445555666677778888"
    db_hex = "aaaa1111bbbb2222cccc3333dddd4444"

    check(nr._normalize_id(f"https://www.notion.so/Anthropic-Title-{page_hex}") == page_hex,
          "标准 Notion 页面 URL 避开 slug 尾部 hex 字符粘连")
    check(
        nr._normalize_id(f"https://www.notion.so/ws/{db_hex}?v=9999&p={page_hex}&pm=s") == page_hex,
        "数据库侧栏/弹窗 URL 优先提取 query 参数 ?p=<page_id> 而非 database_id",
        nr._normalize_id(f"https://www.notion.so/ws/{db_hex}?v=9999&p={page_hex}&pm=s"),
    )
    check(
        nr._normalize_id("11112222-3333-4444-5555-666677778888") == page_hex,
        "带连字符的标准 UUID 规范化为 32 位 hex",
    )


def test_block_text_preserves_icons_code_and_tables():
    callout_pin = {
        "type": "callout",
        "callout": {
            "icon": {"type": "emoji", "emoji": "📍"},
            "rich_text": [{"plain_text": "本文路线：A → B"}],
        },
    }
    callout_search = {
        "type": "callout",
        "callout": {
            "icon": {"type": "emoji", "emoji": "🔍"},
            "rich_text": [{"plain_text": "名词解释"}],
        },
    }
    check(nr._block_text(callout_pin) == "📍 本文路线：A → B",
          "Callout 保留真实图标 📍 而非一律改写成 💡", nr._block_text(callout_pin))
    check(nr._block_text(callout_search) == "🔍 名词解释",
          "Callout 保留真实图标 🔍", nr._block_text(callout_search))

    code_blk = {
        "type": "code",
        "code": {
            "language": "python",
            "rich_text": [{"plain_text": "print(1)"}],
        },
    }
    rendered_code = nr._block_text(code_blk)
    check(rendered_code.startswith("```python\n") and rendered_code.endswith("\n```"),
          "代码块读回保留围栏与语言标识", rendered_code)

    row_blk = {
        "type": "table_row",
        "table_row": {
            "cells": [[{"plain_text": "指标"}], [{"plain_text": "95%"}]],
        },
    }
    check(nr._block_text(row_blk) == "| 指标 | 95% |",
          "table_row 读回渲染为 Markdown 表格行而非 [table_row]", nr._block_text(row_blk))


def test_http_error_exits_nonzero():
    orig_get, orig_key, orig_argv = nr._get, nr.KEY, sys.argv
    try:
        nr.KEY = "test-key"
        nr._get = lambda url: _FakeResp(False, 404, text="object_not_found")
        sys.argv = ["notion_read.py", "11112222333344445555666677778888"]
        out, err, code = io.StringIO(), io.StringIO(), 0
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                nr.main()
        except SystemExit as e:
            code = e.code
        check(code == 1 and "404" in err.getvalue(),
              "页面 404 时向 stderr 报错并以非零退出码终止（不静默返回 0）",
              (code, err.getvalue()))
    finally:
        nr._get, nr.KEY, sys.argv = orig_get, orig_key, orig_argv


def main():
    print("── Notion 页面读回 ──")
    test_normalize_id()
    test_block_text_preserves_icons_code_and_tables()
    test_http_error_exits_nonzero()


if __name__ == "__main__":
    main()
