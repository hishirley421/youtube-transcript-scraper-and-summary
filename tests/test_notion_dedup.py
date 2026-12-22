"""Notion 查重、原子更新与分页匹配的回归测试。"""
from _bootstrap import check

import notion_upload as nu


class _FakeResp:
    def __init__(self, ok: bool, status_code: int = 200, payload=None, text: str = ""):
        self.ok = ok
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = text

    def json(self):
        return self._payload


def test_detect_type_suffix():
    cases = [
        ("某主题 - 图文精读", ("某主题", "—图文精读")),
        ("某主题—逐字稿", ("某主题", "—逐字稿")),
        ("某主题 - 演讲实录", ("某主题", "—演讲实录")),
        ("某主题—观察稿", ("某主题", "—观察稿")),
        ("某主题 - 深度文章", ("某主题", "—深度文章")),
        ("某主题", ("某主题", None)),
        ("聊聊逐字稿这件事", ("聊聊逐字稿这件事", None)),
    ]
    for title, want in cases:
        got = nu.detect_type_suffix(title)
        check(got == want, f"detect_type_suffix({title!r}) → {want}", got)


def test_plan_dedup_and_rename_matching():
    orig_find = nu.find_pages_by_url
    orig_archive = nu.archive_page
    archived_during_plan = []
    try:
        nu.archive_page = lambda pid: archived_during_plan.append(pid)

        def _plan(pages, base_title, suffix):
            nu.find_pages_by_url = lambda url: list(pages)
            return nu.plan_dedup("https://youtu.be/abcdefghijk", base_title, suffix)

        t, to_arch = _plan([], "新标题", "—图文精读")
        check((t, to_arch) == ("新标题—图文精读", []) and archived_during_plan == [],
              "首次上传：标题自带后缀且不归档任何页", (t, to_arch))

        t, to_arch = _plan([("p1", "旧标题—图文精读")], "改名后新标题", "—图文精读")
        check(to_arch == ["p1"] and archived_during_plan == [],
              "同 URL 同类型即使精修改了标题也能识别旧页，且 plan 阶段只读不归档",
              (to_arch, archived_during_plan))

        t, to_arch = _plan([("p1", "某主题 - 演讲实录")], "某主题", "—演讲实录")
        check(to_arch == ["p1"], "演讲实录重传纳入待归档列表", to_arch)

        t, to_arch = _plan([("p1", "某主题—逐字稿")], "某主题", "—演讲实录")
        check(to_arch == [], "不同产物类型互不干扰", to_arch)

        t, to_arch = _plan([("p1", "某主题")], "某主题", "—逐字稿")
        check(to_arch == [], "无类型后缀的历史页不归档（绝不猜类型）", to_arch)
    finally:
        nu.find_pages_by_url = orig_find
        nu.archive_page = orig_archive


def test_atomic_upload_preserves_old_page_on_failure():
    orig = (nu.find_pages_by_url, nu.create_page, nu.append_blocks, nu.archive_page)
    try:
        archived = []
        nu.find_pages_by_url = lambda url: [("old-page-1", "旧标题—图文精读")]
        nu.create_page = lambda *a, **kw: "new-page-2"
        nu.archive_page = lambda pid: archived.append(pid)

        # 场景 1：append_blocks 失败 → 仅归档新建空页，绝不销毁旧页
        def fail_append(pid, blocks):
            raise RuntimeError("Notion 500")

        nu.append_blocks = fail_append
        try:
            nu.upload_to_notion(
                title_base="新标题",
                current_suffix="—图文精读",
                filename_title="新标题 - 图文精读",
                youtube_url="https://youtu.be/abcdefghijk",
                blocks=[nu.paragraph_block("body")],
                categories=["AI"],
                status="To Do",
                description="摘要",
            )
            raised = False
        except RuntimeError:
            raised = True
        check(raised and archived == ["new-page-2"],
              "上传块失败时仅清理新建空页，线上已有旧页完好保留", archived)

        # 场景 2：append_blocks 成功 → 事后归档旧页
        archived.clear()
        nu.append_blocks = lambda pid, blocks: None
        pid = nu.upload_to_notion(
            title_base="新标题",
            current_suffix="—图文精读",
            filename_title="新标题 - 图文精读",
            youtube_url="https://youtu.be/abcdefghijk",
            blocks=[nu.paragraph_block("body")],
            categories=["AI"],
            status="To Do",
            description="摘要",
        )
        check(pid == "new-page-2" and archived == ["old-page-1"],
              "新页建页并传完所有块后，再归档旧页", (pid, archived))
    finally:
        nu.find_pages_by_url, nu.create_page, nu.append_blocks, nu.archive_page = orig


def test_find_pages_pagination_error_and_archive_error():
    orig_post, orig_patch = nu.http_utils.post, nu.http_utils.patch
    try:
        # API 失败必须抛错，不得静默返回 []
        nu.http_utils.post = lambda *a, **kw: _FakeResp(False, 500, text="boom")
        try:
            nu.find_pages_by_url("https://youtu.be/abcdefghijk")
            raised = False
        except RuntimeError:
            raised = True
        check(raised, "find_pages_by_url 遇 HTTP 失败抛出 RuntimeError 而非静默返回空列表")

        # 分页查询 + URL 变体归一化匹配
        responses = [
            _FakeResp(True, 200, {
                "results": [{
                    "id": "p1",
                    "properties": {
                        "Name": {"title": [{"plain_text": "旧页—逐字稿"}]},
                        "URL": {"url": "https://www.youtube.com/watch?v=abcdefghijk&t=42"},
                    },
                }],
                "has_more": True,
                "next_cursor": "cur2",
            }),
            _FakeResp(True, 200, {
                "results": [{
                    "id": "p2",
                    "properties": {
                        "Name": {"title": [{"plain_text": "无关视频—逐字稿"}]},
                        "URL": {"url": "https://youtu.be/other123456"},
                    },
                }],
                "has_more": False,
            }),
        ]
        nu.http_utils.post = lambda *a, **kw: responses.pop(0)
        pages = nu.find_pages_by_url("https://youtu.be/abcdefghijk")
        check(pages == [("p1", "旧页—逐字稿")],
              "支持分页并按视频 ID 归一化匹配 youtu.be 与 watch?v=...&t= 链接", pages)

        # archive_page 失败不得静默吞错
        nu.http_utils.patch = lambda *a, **kw: _FakeResp(False, 500, text="patch fail")
        try:
            nu.archive_page("p1")
            arch_raised = False
        except RuntimeError:
            arch_raised = True
        check(arch_raised, "archive_page 遇 HTTP 失败抛出 RuntimeError，不静默吞错")
    finally:
        nu.http_utils.post, nu.http_utils.patch = orig_post, orig_patch


def main():
    print("── Notion 查重与原子更新 ──")
    test_detect_type_suffix()
    test_plan_dedup_and_rename_matching()
    test_atomic_upload_preserves_old_page_on_failure()
    test_find_pages_pagination_error_and_archive_error()


if __name__ == "__main__":
    main()
