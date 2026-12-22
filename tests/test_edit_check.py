"""精编稿体检（时间戳逆序 + 时间轴缺口扫描 + 全区间让步语检测）的回归测试。"""
import json
import os
import subprocess
import sys as _sys
import tempfile

from _bootstrap import check

import check_transcript_edit as ce


def _write_fixture(folder: str):
    """在指定临时目录造一份 47 分钟的原字幕 + 删了三段的精编稿。"""
    lines = []
    for m in range(0, 48):
        text = "we kept building and shipping things for customers"
        if m == 31:
            text = "That said, I could be wrong about this timeline, though."
        lines.append(f"[{m:02d}:00] {text}")
    transcript = {"transcript": "\n".join(lines), "duration_seconds": 2860}

    kept = [0, 1, 2, 3, 4, 20, 21, 22, 29, 33, 34]
    md = "\n\n".join(f"**[{m:02d}:00] 嘉宾：** 内容 {m}" for m in kept)

    md_path = os.path.join(folder, "某主题 - 逐字稿.md")
    tx_path = os.path.join(folder, "transcript.json")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    with open(tx_path, "w", encoding="utf-8") as f:
        json.dump(transcript, f, ensure_ascii=False)
    return md_path, tx_path


def test_gap_scan_and_full_interval_hedge():
    with tempfile.TemporaryDirectory() as folder:
        md_path, _ = _write_fixture(folder)
        with open(md_path, encoding="utf-8") as f:
            stamps = ce.parse_timestamps(f.read())
        with open(ce.locate_transcript(md_path), encoding="utf-8") as f:
            data = json.load(f)
        segments = ce.parse_transcript(data["transcript"])

        check(ce.locate_transcript(md_path).endswith("transcript.json"),
              "同目录自动找到 transcript.json")

        gaps = ce.find_gaps(stamps, segments, data["duration_seconds"], 120)
        ranges = [(ce.fmt(g["start"]), ce.fmt(g["end"]), g["kind"]) for g in gaps]
        check(ranges == [("04:00", "20:00", "中段"), ("22:00", "29:00", "中段"),
                         ("29:00", "33:00", "中段"), ("34:00", "47:40", "片尾")],
              "扫出全部 ≥2 分钟的删除区间，含片尾", ranges)

        check(all(g["excerpt"] for g in gaps),
              "每个区间（含片尾）都摘出原字幕")
        check(gaps[2]["hedge"] is True and not gaps[0]["hedge"],
              "仅含让步语的区间（29:00–33:00）标为高风险，普通区间不误报",
              [(ce.fmt(g["start"]), ce.fmt(g["end"]), g["hedge"]) for g in gaps])

        # 刻意构造前 400 字符全为填充、第 450 字符才出现让步语的长删段
        long_segs = [
            (10, "plain filler content " * 20),
            (60, "more neutral description " * 15),
            (110, "this is exciting, though."),
        ]
        long_gaps = ce.find_gaps([(0, ""), (180, "")], long_segs, 200, 120)
        check(len(long_gaps) == 1 and long_gaps[0]["hedge"] is True,
              "让步语出现在被删区间前 220 字符之后（含标点紧邻 though.）仍被高风险检出",
              long_gaps)

        # 开场删段必须包含 [00:00] 处原字幕
        open_segs = [(0, "Of course we should start carefully"), (90, "intro continues")]
        open_gaps = ce.find_gaps([(180, "")], open_segs, 200, 120)
        check(len(open_gaps) == 1 and "Of course" in open_gaps[0]["excerpt"] and open_gaps[0]["hedge"],
              "开场删除区间（0→N）包含 [00:00] 段，不丢首句", open_gaps)

        # 中段删段起点为 0（即 [00:00] 已被保留在成品里）不得把 [00:00] 计入被删文本
        mid_from_zero = ce.find_gaps([(0, ""), (180, "")], open_segs, 200, 120)
        check(
            len(mid_from_zero) == 1
            and mid_from_zero[0]["kind"] == "中段"
            and mid_from_zero[0]["hedge"] is False
            and "Of course" not in mid_from_zero[0]["excerpt"],
            "已保留 [00:00] 的中段删段（0→180）不误把 [00:00] 原句算作被删让步语",
            mid_from_zero,
        )


def test_no_gap_and_reversal():
    full = "\n\n".join(f"**[{m:02d}:00] 嘉宾：** 内容" for m in range(0, 20))
    stamps = ce.parse_timestamps(full)
    check(ce.find_gaps(stamps, [], 1200, 120) == [], "完整版无缺口")
    check(ce.find_reversals(stamps) == [], "顺序正常时无逆序告警")

    bad = ce.parse_timestamps("**[10:00]** 甲\n\n**[09:30]** 乙\n\n**[11:00]** 丙")
    rev = ce.find_reversals(bad)
    check(len(rev) == 1 and rev[0]["prev"] == 600 and rev[0]["cur"] == 570,
          "时间倒流被抓出", rev)

    check(ce.parse_timestamps("**[70:06]** 甲")[0][0] == 4206,
          "分钟数超过 59 也能解析")


def test_exit_codes_and_missing_transcript():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = os.path.join(root, "check_transcript_edit.py")

    with tempfile.TemporaryDirectory() as folder:
        md_path, _ = _write_fixture(folder)

        r = subprocess.run([_sys.executable, "-B", script, md_path, "--json"],
                           capture_output=True, text=True)
        payload = json.loads(r.stdout)
        check(r.returncode == 0 and len(payload["gaps"]) == 4 and payload["reversals"] == [],
              "只有缺口没有逆序 → exit 0 并输出完整 JSON", r.returncode)

        # 显式传入不存在的 --transcript 必须报错退出（不静默忽略）
        r_bad_tx = subprocess.run([_sys.executable, "-B", script, md_path,
                                   "--transcript", os.path.join(folder, "nope.json")],
                                  capture_output=True, text=True)
        check(r_bad_tx.returncode == 1,
              "显式传入不存在的 --transcript 路径返回 exit 1", r_bad_tx.returncode)

        with open(md_path, "a", encoding="utf-8") as f:
            f.write("\n\n**[05:00] 嘉宾：** 时间倒流了")
        r = subprocess.run([_sys.executable, "-B", script, md_path],
                           capture_output=True, text=True)
        check(r.returncode == 1 and "时间戳逆序" in r.stdout,
              "出现逆序 → exit 1", r.returncode)

        empty = os.path.join(folder, "图文精读.md")
        with open(empty, "w", encoding="utf-8") as f:
            f.write("# 标题\n\n正文没有时间戳。")
        r = subprocess.run([_sys.executable, "-B", script, empty],
                           capture_output=True, text=True)
        check(r.returncode == 0 and "没有时间戳" in r.stdout,
              "无时间戳形态直接返回 0 并提示无需扫描", r.returncode)


def main():
    print("── 精编稿体检（逆序 + 缺口扫描 + 全区间让步语）──")
    test_gap_scan_and_full_interval_hedge()
    test_no_gap_and_reversal()
    test_exit_codes_and_missing_transcript()


if __name__ == "__main__":
    main()
