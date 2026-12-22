"""字幕完整度闸门与 --prefer-free 的回归测试。"""
import contextlib
import io
import json
import os
import sys
import tempfile

from _bootstrap import check

import fetch_transcript as ft

FULL = "\n".join(f"[{m:02d}:00] line {m}" for m in range(0, 48))   # 到 47:00
HALF = "\n".join(f"[{m:02d}:00] line {m}" for m in range(0, 24))   # 到 23:00
DURATION = 2860                                                    # 47:40
URL = "https://youtu.be/abcdefghijk"

paid_calls: list = []


def _run(argv):
    """跑一次 main()，返回 (exit_code, stdout_json, stderr)。"""
    out, err, code = io.StringIO(), io.StringIO(), 0
    paid_calls.clear()
    orig_argv = sys.argv
    sys.argv = ["fetch_transcript.py"] + argv
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            ft.main()
    except SystemExit as e:
        code = e.code
    finally:
        sys.argv = orig_argv
    return code, json.loads(out.getvalue()), err.getvalue()


def _paid(text, duration, description=None, lang="en"):
    def _f(video_id):
        paid_calls.append(video_id)
        return text, duration, description, lang
    return _f


def _free(text, lang="en"):
    return lambda video_id: (text, lang)


def test_coverage_gate():
    ft.fetch_via_io = lambda vid: (_ for _ in ()).throw(RuntimeError("500"))
    ft.fetch_via_ytapi = _free(HALF)
    ft.get_video_duration = lambda vid: None
    code, data, err = _run([URL])
    check(code == 0 and data["coverage"] is None and data["coverage_verified"] is False
          and bool(data["warning"]) and "无法校验字幕完整度" in err,
          "时长不可得 → coverage_verified=false + 告警", data)

    ft.fetch_via_io = _paid(HALF, None)
    ft.fetch_via_ytapi = _free(FULL)
    ft.get_video_duration = lambda vid: DURATION
    code, data, err = _run([URL])
    check(code == 0 and data["source"] == "youtube-transcript-api"
          and data["coverage_verified"] and data["coverage"] > 0.9,
          "付费源半截且无时长 → 补抓时长后换源，拿到完整字幕", data)

    ft.fetch_via_io = _paid(HALF, DURATION)
    ft.fetch_via_ytapi = _free(HALF)
    code, data, err = _run([URL])
    check(code == 1 and data["coverage"] < 0.9 and data["error"],
          "两源皆残缺 → exit 1，绝不把半截字幕交给下游", data)

    # --prefer-free 首源拿到完整字幕但观看页拿不到时长，回落付费源补回时长但字幕残缺：
    # 必须按新时长重算首源覆盖率并保留更完整的免费源字幕，绝不能被半截付费源覆盖并误判失败
    ft.get_video_duration = lambda vid: None
    ft.fetch_via_ytapi = _free(FULL, "en")
    ft.fetch_via_io = _paid(HALF, DURATION)
    code, data, err = _run([URL, "--prefer-free"])
    check(
        code == 0 and data["source"] == "youtube-transcript-api"
        and data["coverage_verified"] and data["coverage"] > 0.9,
        "首源完整但无时长、次源补回时长却残缺 → 重算覆盖率保留完整首源",
        (code, data.get("source"), data.get("coverage")),
    )


def test_source_priority():
    ft.get_video_duration = lambda vid: DURATION

    ft.fetch_via_io = _paid(FULL, DURATION, lang="zh-Hans")
    ft.fetch_via_ytapi = _free(FULL)
    code, data, _ = _run([URL])
    check(code == 0 and data["source"] == "youtube-transcript.io" and paid_calls
          and data["language"] == "zh-Hans",
          "默认付费源优先，并把付费源返回的 language 透传到 JSON", (data["source"], data["language"]))

    code, data, err = _run([URL, "--prefer-free"])
    check(code == 0 and data["source"] == "youtube-transcript-api" and paid_calls == []
          and "不消耗付费源配额" in err,
          "--prefer-free 免费源达标 → 付费源调用 0 次", paid_calls)

    ft.fetch_via_ytapi = _free(HALF)
    code, data, _ = _run([URL, "--prefer-free"])
    check(code == 0 and data["source"] == "youtube-transcript.io" and paid_calls,
          "--prefer-free 免费源残缺 → 回落付费源兜底", data["source"])

    orig_auth = ft.API_AUTH
    try:
        ft.API_AUTH = ""
        ft.fetch_via_ytapi = _free(FULL, "zh-Hans")
        code, data, _ = _run([URL, "--prefer-free"])
        check(code == 0 and data["language"] == "zh-Hans",
              "无 API key + --prefer-free 仍可跑通并记录语言", data["language"])
    finally:
        ft.API_AUTH = orig_auth

    ft.fetch_via_ytapi = _free(FULL)
    with tempfile.TemporaryDirectory() as td:
        tmp = os.path.join(td, "out.json")
        code, _, _ = _run([URL, "--prefer-free", "--output", tmp])
        with open(tmp, encoding="utf-8") as f:
            saved = json.load(f)
        check(code == 0 and saved["source"] == "youtube-transcript-api",
              "--prefer-free 与 --output 混用正常", saved["source"])


def main():
    print("── 字幕完整度闸门 / 源优先级 ──")
    orig = (ft.API_AUTH, ft.get_video_title, ft.get_video_description,
            ft.get_video_duration, ft.fetch_via_io, ft.fetch_via_ytapi)
    try:
        ft.API_AUTH = "Basic test-token"
        ft.get_video_title = lambda vid: "测试视频"
        ft.get_video_description = lambda vid: None
        test_coverage_gate()
        test_source_priority()
    finally:
        paid_calls.clear()
        (ft.API_AUTH, ft.get_video_title, ft.get_video_description,
         ft.get_video_duration, ft.fetch_via_io, ft.fetch_via_ytapi) = orig


if __name__ == "__main__":
    main()
