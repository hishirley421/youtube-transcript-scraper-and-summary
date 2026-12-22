#!/usr/bin/env python3
"""运行全部回归测试：`python3 -B tests/run_all.py`

无需 pytest 等额外测试框架（仅需安装 requirements.txt 中的项目运行依赖）。
每个 test_*.py 也可单独执行。
"""
import os
import sys
import traceback

try:
    import dotenv  # noqa: F401
    import requests  # noqa: F401
except ModuleNotFoundError as exc:
    print(
        f"[ERROR] 缺少运行依赖：{exc.name}。请先激活虚拟环境并执行 `pip install -r requirements.txt`。",
        file=sys.stderr,
    )
    raise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MODULES = [
    "test_http_retry",
    "test_fetch_coverage",
    "test_fetch_language_guard",
    "test_notion_dedup",
    "test_notion_properties",
    "test_markdown_blocks",
    "test_notion_images",
    "test_notion_read",
    "test_edit_check",
    "test_mode_b_check",
]


def main() -> int:
    failed = []
    for name in MODULES:
        mod = __import__(name)
        try:
            mod.main()
        except Exception:  # noqa: BLE001
            failed.append(name)
            print(f"  ❌ {name} 失败：")
            traceback.print_exc()
        print()

    if failed:
        print(f"❌ {len(failed)}/{len(MODULES)} 组失败：{', '.join(failed)}")
        return 1
    print(f"✅ 全部通过（{len(MODULES)} 组）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
