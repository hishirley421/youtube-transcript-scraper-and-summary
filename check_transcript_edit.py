#!/usr/bin/env python3
"""精编稿体检：时间戳单调递增校验 + 时间轴缺口扫描 + 全区间让步语检测 + 句长节奏统计。

Usage:
    python3 -B check_transcript_edit.py <成品.md> [--transcript <transcript.json>]
                                        [--min-gap 120] [--json]

退出码：
    0 = 没有时间戳逆序（可能仍有待认领的删除区间）
    1 = 存在时间戳逆序，或参数 / 文件有误
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

# 匹配带时间戳的段落标记：[MM:SS]、[70:06] 或 [H:MM:SS]
TIMESTAMP_RE = re.compile(r"\[(\d{1,3}):([0-5]\d)(?::([0-5]\d))?\]")
DEFAULT_MIN_GAP = 120  # 2 分钟

# 嘉宾让步 / 限定 / 自我收口的常见信号词：被删区间命中任意一条即标 🔺 高风险
HEDGE_EN_MARKERS = (
    "of course", "that said", "having said that", "to be fair", "to be clear",
    "not necessarily", "don't get me wrong", "i could be wrong",
    "i'm not saying", "it depends", "at the same time", "on the other hand",
    "caveat", "nuance", "exception", "however", "though",
)
HEDGE_EN_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(m) for m in HEDGE_EN_MARKERS) + r")\b",
    re.IGNORECASE,
)
HEDGE_ZH_MARKERS = (
    "当然", "不过", "但是", "前提是", "取决于", "不一定", "例外", "另一方面",
)


def _match_to_seconds(m: re.Match) -> int:
    if m.group(3) is not None:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    return int(m.group(1)) * 60 + int(m.group(2))


def fmt(sec: int) -> str:
    return f"{sec // 60:02d}:{sec % 60:02d}"


def parse_timestamps(md_text: str) -> list:
    """从成品 md 按出现顺序提取全部 (秒数, 所在行片段)。"""
    out = []
    for line in md_text.splitlines():
        for m in TIMESTAMP_RE.finditer(line):
            out.append((_match_to_seconds(m), line.strip()[:80]))
    return out


def parse_transcript(raw: str) -> list:
    """把 transcript.json 的 transcript 字段解析成 [(秒数, 文本), ...]。"""
    segments = []
    for line in raw.splitlines():
        s = line.strip()
        m = TIMESTAMP_RE.match(s)
        if m:
            segments.append((_match_to_seconds(m), s[m.end():].strip()))
    return segments


def extract_gap_text(segments: list, start: int, end: int, include_start: bool = False) -> str:
    """取被删区间内的完整原字幕文本（仅开场区间包含起点 [00:00] 段）。"""
    if include_start:
        picked = [t for s, t in segments if start <= s < end]
    else:
        picked = [t for s, t in segments if start < s < end]
    return " ".join(picked)


def _first_hedge_pos(text: str) -> int | None:
    m = HEDGE_EN_RE.search(text)
    pos = m.start() if m else None
    for zh in HEDGE_ZH_MARKERS:
        idx = text.find(zh)
        if idx != -1 and (pos is None or idx < pos):
            pos = idx
    return pos


def has_hedge(text: str) -> bool:
    return _first_hedge_pos(text) is not None


def slice_text(segments: list, start: int, end: int, limit: int = 220, include_start: bool = False) -> str:
    """取区间原字幕摘录（最多 limit 字符；若让步语位于截断点之后，优先展示命中上下文）。"""
    joined = extract_gap_text(segments, start, end, include_start=include_start)
    if len(joined) <= limit:
        return joined
    pos = _first_hedge_pos(joined)
    if pos is not None and pos >= limit - 40:
        win_start = max(0, pos - 60)
        win_end = min(len(joined), win_start + limit)
        prefix = "…" if win_start > 0 else ""
        suffix = "…" if win_end < len(joined) else ""
        return f"{prefix}{joined[win_start:win_end]}{suffix}"
    return joined[:limit] + "…"


def find_reversals(stamps: list) -> list:
    """时间戳逆序：成品里时间倒流，属于硬伤。"""
    reversals = []
    for i in range(1, len(stamps)):
        prev, cur = stamps[i - 1][0], stamps[i][0]
        if cur < prev:
            reversals.append({"index": i, "prev": prev, "cur": cur})
    return reversals


def find_gaps(stamps: list, segments: list, duration: int | None,
              min_gap: int) -> list:
    """扫出所有 ≥ min_gap 的删除区间（含开场与片尾），对完整未截断区间检测让步语。"""
    kept = sorted({s for s, _ in stamps})
    gaps = []

    if kept and kept[0] >= min_gap:
        gaps.append({"kind": "开场", "start": 0, "end": kept[0]})

    for a, b in zip(kept, kept[1:]):
        if b - a >= min_gap:
            gaps.append({"kind": "中段", "start": a, "end": b})

    if duration and kept and duration - kept[-1] >= min_gap:
        gaps.append({"kind": "片尾", "start": kept[-1], "end": duration})

    for g in gaps:
        inc_start = g["kind"] == "开场"
        full_text = extract_gap_text(segments, g["start"], g["end"], include_start=inc_start)
        g["seconds"] = g["end"] - g["start"]
        g["hedge"] = has_hedge(full_text)
        g["excerpt"] = slice_text(segments, g["start"], g["end"], include_start=inc_start)
    return gaps


def sentence_rhythm(text: str) -> dict:
    """句长节奏统计（变异系数 + 连续三句同长处数）。"""
    body = []
    for line in text.split("\n"):
        s = line.strip()
        if not s or s[0] in "#>-|`" or s.startswith(("🖼", "🎞", "📊", "👩", "🧑", "👱", "📍", "💡", "🎙", "👤")):
            continue
        cleaned = re.sub(r"\[\d{1,3}:[0-5]\d(?::[0-5]\d)?\]", "", s)
        cleaned = cleaned.replace("**", "")
        body.append(cleaned)
    lens = [len(re.findall(r"[\u4e00-\u9fff]", s))
            for s in re.split(r"[。！？]", "\n".join(body)) if len(s.strip()) > 4]
    lens = [n for n in lens if n >= 5]
    if len(lens) < 10:
        return {}
    mean = sum(lens) / len(lens)
    var = sum((n - mean) ** 2 for n in lens) / len(lens)
    sd = var ** 0.5
    runs = sum(1 for i in range(len(lens) - 2)
               if max(lens[i:i + 3]) - min(lens[i:i + 3]) <= 0.15 * (sum(lens[i:i + 3]) / 3))
    return {"sentences": len(lens), "mean": round(mean, 1),
            "sd": round(sd, 1), "cv": round(sd / mean, 2), "flat_runs": runs}


def locate_transcript(md_path: str) -> str | None:
    """默认在成品同目录查找 transcript*.json。"""
    folder = os.path.dirname(os.path.abspath(md_path))
    candidates = [f for f in sorted(os.listdir(folder))
                  if f.startswith("transcript") and f.endswith(".json")]
    return os.path.join(folder, candidates[0]) if candidates else None


def _fmt_gap_threshold(min_gap: int) -> str:
    if min_gap % 60 == 0:
        return f"{min_gap // 60} 分钟"
    return f"{min_gap} 秒"


def report(md_path: str, gaps: list, reversals: list, stamps: list,
           min_gap: int, source: str | None) -> None:
    print(f"📄 成品：{os.path.basename(md_path)}")
    print(f"   时间戳 {len(stamps)} 个"
          + (f"｜对照字幕：{os.path.basename(source)}" if source else "｜⚠️ 未找到 transcript.json，无法摘录被删内容"))
    print()

    if reversals:
        print(f"❌ 时间戳逆序 {len(reversals)} 处（硬伤，必须修）：")
        for r in reversals:
            print(f"   第 {r['index'] + 1} 个时间戳 [{fmt(r['cur'])}] 早于前一个 [{fmt(r['prev'])}]")
        print()
    else:
        print("✅ 时间戳全篇单调递增")
        print()

    thr_label = _fmt_gap_threshold(min_gap)
    if not gaps:
        print(f"✅ 没有 ≥{thr_label}的删除区间")
        return

    hedged = sum(1 for g in gaps if g["hedge"])
    total = sum(g["seconds"] for g in gaps)
    print(f"⚠️  ≥{thr_label}的删除区间 {len(gaps)} 处，合计 {total // 60} 分 {total % 60} 秒"
          + (f"，其中 {hedged} 处含让步/限定语" if hedged else ""))
    print("   逐条认领删除理由（仅限：广告口播 / 铺垫性长问 / 重复论证 / 纯附和回合）；")
    print("   不属于四类或含让步语导致立场变硬的一律补回。")
    print()
    for i, g in enumerate(gaps, 1):
        flag = " 🔺高风险（含让步/限定语）" if g["hedge"] else ""
        print(f"  {i}. [{fmt(g['start'])}–{fmt(g['end'])}] {g['seconds'] // 60}分{g['seconds'] % 60}秒"
              f"（{g['kind']}）{flag}")
        if g["excerpt"]:
            print(f"     原字幕：{g['excerpt']}")
        print("     删除理由：______（四类之一，否则补回）")
        print()


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="check_transcript_edit.py",
        description="精编稿时间轴单调递增校验、缺口扫描与句长节奏统计。",
    )
    parser.add_argument("md_path", help="带时间戳工作稿或成品 .md 路径")
    parser.add_argument("--transcript", default=None, help="原始字幕 transcript.json 路径")
    parser.add_argument("--min-gap", type=int, default=DEFAULT_MIN_GAP, help="最小扫描删除区间（秒，默认 120）")
    parser.add_argument("--json", action="store_true", dest="as_json", help="输出 JSON 格式结果")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 1

    if args.min_gap < 1:
        print("[ERROR] --min-gap 必须为正整数秒", file=sys.stderr)
        return 1

    md_path = args.md_path
    if not os.path.exists(md_path):
        print(f"[ERROR] 找不到成品文件：{md_path}", file=sys.stderr)
        return 1

    explicit_transcript = args.transcript
    if explicit_transcript is not None and not os.path.isfile(explicit_transcript):
        print(f"[ERROR] 指定的 --transcript 文件不存在：{explicit_transcript}", file=sys.stderr)
        return 1

    with open(md_path, encoding="utf-8") as f:
        md_text = f.read()
    stamps = parse_timestamps(md_text)

    rhythm = sentence_rhythm(md_text)
    if rhythm and not args.as_json:
        flag = "  ⚠️ 偏平，考虑长短句交替" if rhythm["cv"] < 0.40 else ""
        print(f"📐 句长节奏：{rhythm['sentences']} 句｜均值 {rhythm['mean']} 字｜"
              f"变异系数 {rhythm['cv']}{flag}")
        if rhythm["flat_runs"]:
            print(f"   连续三句长度相近 {rhythm['flat_runs']} 处（打断其中一句即可）")
        print()

    if not stamps:
        if args.as_json:
            print(json.dumps({
                "file": md_path,
                "transcript": explicit_transcript,
                "timestamps": 0,
                "reversals": [],
                "gaps": [],
                "min_gap_seconds": args.min_gap,
                "rhythm": rhythm,
            }, ensure_ascii=False, indent=2))
        else:
            print("ℹ️  成品里没有时间戳（图文精读稿等形态不带时间戳），无需扫描。")
        return 0

    transcript_path = explicit_transcript if explicit_transcript is not None else locate_transcript(md_path)
    segments, duration = [], None
    if transcript_path and os.path.exists(transcript_path):
        with open(transcript_path, encoding="utf-8") as f:
            data = json.load(f)
        segments = parse_transcript(data.get("transcript", ""))
        duration = data.get("duration_seconds")
    else:
        transcript_path = None

    reversals = find_reversals(stamps)
    gaps = find_gaps(stamps, segments, duration, args.min_gap)

    if args.as_json:
        print(json.dumps({
            "file": md_path,
            "transcript": transcript_path,
            "timestamps": len(stamps),
            "reversals": reversals,
            "gaps": gaps,
            "min_gap_seconds": args.min_gap,
            "rhythm": rhythm,
        }, ensure_ascii=False, indent=2))
    else:
        report(md_path, gaps, reversals, stamps, args.min_gap, transcript_path)

    return 1 if reversals else 0


if __name__ == "__main__":
    sys.exit(main())
