#!/usr/bin/env python3
"""
Fetch YouTube transcript via youtube-transcript.io API (付费源) 或 youtube-transcript-api (免费直连).
Usage: python3 -B fetch_transcript.py <youtube_url> [--output <path>] [--prefer-free]
Output: JSON with video_id, url, original_url, title, description, transcript, duration_seconds,
        last_timestamp_seconds, coverage, coverage_verified, warning, source, language
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import typing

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

_token = os.environ.get("YOUTUBE_TRANSCRIPT_API_KEY", "")
API_AUTH = f"Basic {_token}" if _token else ""

# 覆盖率阈值：字幕末段时间戳须 ≥ 视频时长的 90%，否则判定为残缺
COVERAGE_THRESHOLD = 0.90

# 语种校验阈值：标注为英文或语种元数据缺失时，文本样本拉丁字母占比须 ≥ 此值
LATIN_RATIO_THRESHOLD = 0.60

_TRANSIENT_YTAPI_ERRORS = (
    "TooManyRequests",
    "RequestBlocked",
    "IpBlocked",
    "Timeout",
    "ConnectionError",
)


def _latin_ratio(text: str, sample_chars: int = 2000) -> typing.Optional[float]:
    """估计文本样本中拉丁字母占全部字母字符的比例；字母不足 50 个返回 None。"""
    sample = re.sub(r"\[\d+:\d+(?::\d+)?\]", "", text[:sample_chars])
    letters = [c for c in sample if c.isalpha()]
    if len(letters) < 50:
        return None
    latin = sum(1 for c in letters if "a" <= c.lower() <= "z")
    return latin / len(letters)


def _is_en_lang(lang: typing.Optional[str]) -> bool:
    if not lang:
        return False
    low = lang.strip().lower()
    return low == "en" or low.startswith(("en-", "en_", "english"))


def extract_video_id(url: str) -> typing.Optional[str]:
    url = url.strip()
    patterns = [
        r"youtu\.be/([a-zA-Z0-9_-]{11})(?=[&#/?\s]|$)",
        r"[?&]v=([a-zA-Z0-9_-]{11})(?=[&#/?\s]|$)",
        r"/embed/([a-zA-Z0-9_-]{11})(?=[&#/?\s]|$)",
        r"/v/([a-zA-Z0-9_-]{11})(?=[&#/?\s]|$)",
        r"/shorts/([a-zA-Z0-9_-]{11})(?=[&#/?\s]|$)",
        r"/live/([a-zA-Z0-9_-]{11})(?=[&#/?\s]|$)",
    ]
    for pattern in patterns:
        m = re.search(pattern, url)
        if m:
            return m.group(1)
    return None


def get_video_title(video_id: str) -> str:
    try:
        resp = http_utils.get(
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json",
            timeout=10, label="oembed",
        )
        if resp.ok:
            return resp.json().get("title", "Unknown Title")
    except Exception:
        pass
    return "Unknown Title"


_WATCH_PAGE_CACHE: dict[str, typing.Optional[str]] = {}


def _fetch_watch_page(video_id: str, label: str = "watch-page") -> typing.Optional[str]:
    """抓取 YouTube 观看页 HTML 并在单次进程内按 video_id 缓存，避免时长与简介重复请求。"""
    if video_id in _WATCH_PAGE_CACHE:
        return _WATCH_PAGE_CACHE[video_id]
    try:
        resp = http_utils.get(
            f"https://www.youtube.com/watch?v={video_id}",
            headers={
                "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"),
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=15, label=label,
        )
        if resp.ok:
            _WATCH_PAGE_CACHE[video_id] = resp.text
            return resp.text
    except Exception:
        pass
    _WATCH_PAGE_CACHE[video_id] = None
    return None


def get_video_duration(video_id: str) -> typing.Optional[int]:
    """备用时长来源：从 YouTube 观看页提取 lengthSeconds。"""
    html = _fetch_watch_page(video_id, label="watch-page")
    if html:
        m = re.search(r'"lengthSeconds":"(\d+)"', html)
        if m:
            return int(m.group(1))
    return None


def get_video_description(video_id: str) -> typing.Optional[str]:
    """备用简介来源：从 YouTube 观看页提取 videoDetails.shortDescription。"""
    html = _fetch_watch_page(video_id, label="watch-page-description")
    if html:
        m = re.search(r'"shortDescription":"((?:\\.|[^"\\])*)"', html)
        if m:
            try:
                return json.loads(f'"{m.group(1)}"')
            except Exception:
                return m.group(1).replace("\\n", "\n")
    return None


def _fmt(start: float, text: str) -> str:
    mins = int(start // 60)
    secs = int(start % 60)
    return f"[{mins:02d}:{secs:02d}] {text}"


def _format_segments(segs: list) -> str:
    lines = []
    for seg in segs:
        if not isinstance(seg, dict):
            continue
        text = " ".join((seg.get("text") or "").split())
        if text:
            lines.append(_fmt(float(seg.get("start", 0)), text))
    return "\n".join(lines)


def _last_ts(transcript: str) -> float:
    """返回字幕文本中最后一个行首时间戳对应的秒数（支持 [MM:SS] 与 [H:MM:SS]，无则 0.0）。"""
    matches = re.findall(r"(?m)^\[(\d+):([0-5]\d)(?::([0-5]\d))?\]", transcript)
    if not matches:
        return 0.0
    a, b, c = matches[-1]
    if c:
        return float(int(a) * 3600 + int(b) * 60 + int(c))
    return float(int(a) * 60 + int(b))


def fetch_via_io(
    video_id: str,
) -> typing.Tuple[str, typing.Optional[int], typing.Optional[str], typing.Optional[str]]:
    """主源：youtube-transcript.io。返回 (transcript_text, duration_seconds, description, language)。"""
    resp = http_utils.post(
        "https://www.youtube-transcript.io/api/transcripts",
        headers={"Authorization": API_AUTH, "Content-Type": "application/json"},
        json={"ids": [video_id]},
        timeout=60, label="youtube-transcript.io",
    )
    resp.raise_for_status()
    data = resp.json()

    item = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else {})

    duration = None
    try:
        ls = item["microformat"]["playerMicroformatRenderer"].get("lengthSeconds")
        if ls:
            duration = int(ls)
    except Exception:
        pass

    description = None
    try:
        desc_field = item["microformat"]["playerMicroformatRenderer"].get("description")
        desc_text = desc_field.get("simpleText") if isinstance(desc_field, dict) else desc_field
        if desc_text:
            description = desc_text
    except Exception:
        pass

    transcript = ""
    track_lang: typing.Optional[str] = None
    if isinstance(item, dict):
        tracks = item.get("tracks") or []
        if tracks:
            def _track_lang(t: dict) -> typing.Optional[str]:
                raw = t.get("language") or t.get("languageCode") or t.get("lang") or ""
                s = str(raw).strip()
                return s or None

            track = next((t for t in tracks if _is_en_lang(_track_lang(t))), tracks[0])
            track_lang = _track_lang(track)
            segs = track.get("transcript")
            if isinstance(segs, list):
                transcript = _format_segments(segs)
            elif isinstance(segs, str):
                transcript = segs
        if not transcript:
            for key in ("text", "transcript", "content"):
                val = item.get(key)
                if isinstance(val, list):
                    transcript = _format_segments(val)
                elif isinstance(val, str) and val.strip():
                    transcript = val
                if transcript:
                    break

    # 仅在轨道显式标为英文或语种元数据缺失时执行拉丁字母占比闸门；
    # 显式标为非拉丁语种（如 zh / ja / ko / ar）的原生字幕直接放行。
    if transcript and (track_lang is None or _is_en_lang(track_lang)):
        ratio = _latin_ratio(transcript)
        if ratio is not None and ratio < LATIN_RATIO_THRESHOLD:
            raise RuntimeError(
                f"疑似语种错标：轨道标注为 {track_lang or '未知/默认英文'} 但拉丁字母占比仅 {ratio:.0%}"
                "（可能是非英文自动翻译轨被误标返回），已判定该源本次抓取失败"
            )
    return transcript, duration, description, track_lang


def fetch_via_ytapi(video_id: str, retries: int = 2) -> typing.Tuple[str, typing.Optional[str]]:
    """免费源：youtube-transcript-api 直连 YouTube，返回 (transcript_text, language_code)。

    轨道选取顺序：人工字幕优先于自动字幕，英文优先于其他语言。
    对瞬时网络/限流异常执行有限退避重试；无字幕/禁用字幕等永久错误立即抛出。
    """
    from youtube_transcript_api import YouTubeTranscriptApi
    import requests as _requests

    last_exc: typing.Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            try:
                listing = YouTubeTranscriptApi().list(video_id)
            except AttributeError:
                listing = YouTubeTranscriptApi.list_transcripts(video_id)

            tracks = list(listing)
            if not tracks:
                raise RuntimeError("该视频没有任何可用字幕轨")

            def rank(t):
                return (1 if getattr(t, "is_generated", False) else 0,
                        0 if (t.language_code or "").startswith("en") else 1)

            track = sorted(tracks, key=rank)[0]
            raw = track.fetch()
            if hasattr(raw, "to_raw_data"):
                raw = raw.to_raw_data()

            lines = []
            for seg in raw:
                text = " ".join((seg.get("text") or "").split())
                if text:
                    lines.append(_fmt(float(seg.get("start", 0)), text))
            return "\n".join(lines), track.language_code
        except Exception as exc:
            is_transient = (
                isinstance(exc, (OSError, _requests.RequestException))
                or any(tok in type(exc).__name__ for tok in _TRANSIENT_YTAPI_ERRORS)
            )
            if not is_transient or attempt == retries:
                raise
            last_exc = exc
            wait = 1.5 * (2 ** attempt)
            print(
                f"[youtube-transcript-api] 临时异常（{type(exc).__name__}: {exc}），{wait:.0f}s 后重试"
                f"（第 {attempt + 1}/{retries} 次）",
                file=sys.stderr,
            )
            time.sleep(wait)

    if last_exc:
        raise last_exc
    raise RuntimeError("youtube-transcript-api 抓取失败")


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="fetch_transcript.py",
        description="双源抓取 YouTube 字幕并执行时长覆盖率与语种校验。",
        add_help=True,
    )
    parser.add_argument("youtube_url", help="YouTube 视频链接")
    parser.add_argument("--output", default=None, help="将 JSON 结果同步写入指定文件路径")
    parser.add_argument(
        "--prefer-free",
        action="store_true",
        help="优先使用免费源 youtube-transcript-api（达标即停止，不消耗付费源配额）",
    )
    return parser.parse_args(argv)


def main():
    try:
        args = _parse_args(sys.argv[1:])
    except SystemExit as exc:
        if exc.code != 0:
            print(json.dumps({
                "error": "Usage: fetch_transcript.py <youtube_url> [--output <path>] [--prefer-free]"
            }))
        raise

    url = args.youtube_url
    output_path = args.output
    prefer_free = args.prefer_free

    video_id = extract_video_id(url)
    if not video_id:
        print(json.dumps({"error": f"Cannot extract video ID from: {url}"}))
        sys.exit(1)

    title = get_video_title(video_id)

    duration = None
    description = None
    state = {"transcript": "", "source": "", "language": None, "coverage": None}

    def coverage(tx: str) -> typing.Optional[float]:
        return (_last_ts(tx) / duration) if duration else None

    def take(tx: str, src: str, lang: typing.Optional[str]) -> typing.Optional[float]:
        nonlocal duration
        if not duration:
            duration = get_video_duration(video_id)
        cov = coverage(tx)
        cur = state["transcript"]
        # 已有候选字幕在无时长时入库、后续由次源补回时长时，须按最新 duration 重算其真实覆盖率
        cur_cov = coverage(cur) if cur else None
        if cur:
            state["coverage"] = cur_cov
        better = (not cur
                  or (cov is not None and (cur_cov is None or cov > cur_cov))
                  or (cov is None and cur_cov is None and len(tx) > len(cur)))
        if better:
            state.update(transcript=tx, source=src, language=lang, coverage=cov)
        return state["coverage"]

    def fetch_paid() -> typing.Optional[float]:
        nonlocal duration, description
        if not API_AUTH or API_AUTH == "Basic ":
            raise RuntimeError("YOUTUBE_TRANSCRIPT_API_KEY 未配置，跳过付费源")
        res = fetch_via_io(video_id)
        tx, dur, desc = res[:3]
        lang = res[3] if len(res) > 3 else None
        if dur:
            duration = dur
        if desc:
            description = desc
        return take(tx, "youtube-transcript.io", lang)

    def fetch_free() -> typing.Optional[float]:
        tx, lang = fetch_via_ytapi(video_id)
        return take(tx, "youtube-transcript-api", lang)

    order = ([("免费源 youtube-transcript-api", fetch_free), ("付费源 youtube-transcript.io", fetch_paid)]
             if prefer_free else
             [("付费源 youtube-transcript.io", fetch_paid), ("免费源 youtube-transcript-api", fetch_free)])

    for idx, (name, fetcher) in enumerate(order):
        try:
            cov = fetcher()
        except Exception as e:
            print(f"[warn] {name}抓取失败：{e}", file=sys.stderr)
            continue
        if cov is not None and cov >= COVERAGE_THRESHOLD:
            if idx == 0 and prefer_free:
                print(f"[info] {name}覆盖率 {cov:.0%}，已达标，本次不消耗付费源配额", file=sys.stderr)
            break
        if idx < len(order) - 1:
            reason = (f"覆盖率 {cov:.0%}" if cov is not None else
                      ("无字幕" if not state["transcript"] else "完整度无法校验"))
            print(f"[warn] {name}字幕疑似残缺（{reason}），换用{order[idx + 1][0]}重抓", file=sys.stderr)

    transcript, source = state["transcript"], state["source"]
    last_ts = _last_ts(transcript)

    if not transcript:
        print(json.dumps({
            "error": "两源均未能抓取到任何字幕（若付费源被跳过，请检查 .env 的 YOUTUBE_TRANSCRIPT_API_KEY）",
            "video_id": video_id,
            "title": title,
        }, ensure_ascii=False))
        sys.exit(1)

    final_cov = (last_ts / duration) if duration else None

    if final_cov is not None and final_cov < COVERAGE_THRESHOLD:
        print(json.dumps({
            "error": "字幕不完整，两源均未达完整度阈值，请人工处理",
            "video_id": video_id,
            "title": title,
            "duration_seconds": duration,
            "last_timestamp_seconds": int(last_ts),
            "coverage": round(final_cov, 3),
            "coverage_verified": True,
            "source": source,
        }, ensure_ascii=False))
        sys.exit(1)

    if final_cov is None:
        print("[warn] 拿不到视频时长，本次无法校验字幕完整度（coverage_verified=false），"
              "请人工比对视频时长与字幕末段时间戳后再决定是否使用", file=sys.stderr)

    if not description:
        description = get_video_description(video_id)

    result = json.dumps({
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "original_url": url,
        "title": title,
        "description": description,
        "transcript": transcript,
        "duration_seconds": duration,
        "last_timestamp_seconds": int(last_ts),
        "coverage": round(final_cov, 3) if final_cov is not None else None,
        "coverage_verified": final_cov is not None,
        "warning": None if final_cov is not None else "无法获取视频时长，完整度未经校验，请人工确认",
        "source": source,
        "language": state["language"],
    }, ensure_ascii=False)

    print(result)

    if output_path:
        parent = os.path.dirname(os.path.abspath(output_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(result)


if __name__ == "__main__":
    main()
