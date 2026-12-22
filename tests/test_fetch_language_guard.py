"""语种校验、非拉丁原生视频兼容、URL/时间戳边界的回归测试。"""
import importlib

from _bootstrap import check

import fetch_transcript as ft


ARABIC_SAMPLE = "مرحبا بكم في هذه الحلقة اليوم سنتحدث عن الذكاء الاصطناعي وتطبيقاته المختلفة في الصناعة"
ENGLISH_SAMPLE = "Welcome to today's episode where we talk about artificial intelligence and its applications"
CHINESE_SAMPLE = "欢迎来到本期节目今天我们来深入讨论大语言模型与分布式训练架构的演进趋势与实践细节"


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _item_with_tracks(tracks):
    return [{
        "microformat": {"playerMicroformatRenderer": {"lengthSeconds": "600"}},
        "tracks": tracks,
    }]


def _track(text, language=None, n_repeat=30):
    segs = [{"start": i * 2, "text": text} for i in range(n_repeat)]
    t = {"transcript": segs}
    if language is not None:
        t["language"] = language
    return t


def test_latin_ratio_unit():
    print("── _latin_ratio 单元测试 ──")
    check(ft._latin_ratio(ENGLISH_SAMPLE * 5) > 0.9,
          "纯英文样本拉丁字母占比接近 1", ft._latin_ratio(ENGLISH_SAMPLE * 5))
    ratio = ft._latin_ratio(ARABIC_SAMPLE * 5)
    check(ratio is not None and ratio < 0.1,
          "纯阿拉伯语样本拉丁字母占比接近 0", ratio)
    check(ft._latin_ratio("hi") is None,
          "样本太短（<50 个字母）时返回 None", ft._latin_ratio("hi"))
    tagged = "[00:02] " + ENGLISH_SAMPLE
    check(ft._latin_ratio(tagged) > 0.9,
          "剥离 [MM:SS] 时间戳后再算占比", ft._latin_ratio(tagged))


def test_url_and_timestamp_parsing():
    print("── URL 与时间戳边界 ──")
    check(ft.extract_video_id("https://www.youtube.com/live/abcdefghijk?si=123") == "abcdefghijk",
          "支持 /live/<video_id> 直播回放链接")
    check(ft.extract_video_id("https://youtu.be/abcdefghijklm") is None,
          "超长非法 13 位 ID 不被截断误匹配")
    tx = "[01:05:30] late segment\nmentions [99:59] in middle of text"
    check(ft._last_ts(tx) == 3930.0,
          "_last_ts 锚定行首并支持 [H:MM:SS]，不受正文内方括号干扰", ft._last_ts(tx))


def test_fetch_via_io_rejects_mislabeled_track():
    print("── fetch_via_io：非英文轨道被标成 en 或缺语种时判定失败 ──")
    orig_post = ft.http_utils.post
    try:
        for lang in (None, "en"):
            def fake_post(url, **kwargs):
                return _FakeResponse(_item_with_tracks([_track(ARABIC_SAMPLE, language=lang)]))

            ft.http_utils.post = fake_post
            try:
                ft.fetch_via_io("dummyid")
                raised, msg = False, None
            except RuntimeError as e:
                raised, msg = True, str(e)
            check(raised and bool(msg) and ("语种" in msg or "latin" in msg.lower()),
                  f"阿拉伯语轨道（language={lang!r}）被语种闸门拦截", msg)
    finally:
        ft.http_utils.post = orig_post


def test_fetch_via_io_allows_explicit_non_latin_native_track():
    print("── fetch_via_io：明确标注非拉丁语种（中文）的原生轨道正常放行 ──")
    orig_post = ft.http_utils.post
    try:
        def fake_post(url, **kwargs):
            return _FakeResponse(_item_with_tracks([_track(CHINESE_SAMPLE, language="zh-Hans")]))

        ft.http_utils.post = fake_post
        res = ft.fetch_via_io("dummyid")
        check(len(res) == 4 and res[3] == "zh-Hans" and "大语言模型" in res[0],
              "显式标注 zh-Hans 的原生中文轨道不被拉丁字母检查误杀，并返回真实语种",
              (len(res), res[3] if len(res) == 4 else None))
    finally:
        ft.http_utils.post = orig_post


def test_fetch_via_io_accepts_clean_english_and_flattens_newlines():
    print("── fetch_via_io：英文轨道正常通过且展平段内换行、兼容 list fallback ──")
    orig_post = ft.http_utils.post
    try:
        def fake_post(url, **kwargs):
            return _FakeResponse(_item_with_tracks([
                _track("Welcome line one\ncontinued line two " + ENGLISH_SAMPLE, language="en", n_repeat=10),
            ]))

        ft.http_utils.post = fake_post
        text, duration, description, lang = ft.fetch_via_io("dummyid")
        check(bool(text) and duration == 600 and lang == "en",
              "正常英文轨道抓取成功并返回 language='en'", (bool(text), duration, lang))
        check(all(ln.startswith("[") for ln in text.splitlines()),
              "字幕段内换行已展平为空格，每行均保留 [MM:SS] 前缀", text.splitlines()[:2])

        # Fallback: no tracks, item["transcript"] is a list of segments
        def fake_list_fallback(url, **kwargs):
            return _FakeResponse([{
                "microformat": {"playerMicroformatRenderer": {"lengthSeconds": "60"}},
                "transcript": [{"start": 0, "text": ENGLISH_SAMPLE}],
            }])

        ft.http_utils.post = fake_list_fallback
        text2, dur2, _, _ = ft.fetch_via_io("dummyid")
        check(text2.startswith("[00:00]") and dur2 == 60,
              "兜底 transcript 为 list 形态时安全格式化而不抛 TypeError", text2[:40])
    finally:
        ft.http_utils.post = orig_post


def test_fetch_via_io_prefers_english_tagged_track():
    print("── fetch_via_io：多轨道时优先选 en 标注的那条 ──")
    orig_post = ft.http_utils.post
    try:
        def fake_post(url, **kwargs):
            return _FakeResponse(_item_with_tracks([
                _track(ARABIC_SAMPLE, language=None),
                _track(ENGLISH_SAMPLE, language="en"),
            ]))

        ft.http_utils.post = fake_post
        text, duration, description, lang = ft.fetch_via_io("dummyid")
        check(bool(text) and "Welcome" in text and lang == "en",
              "多轨道场景下优先选中 en 标注轨道", (lang, text[:50]))
    finally:
        ft.http_utils.post = orig_post


def main():
    importlib.reload(ft)
    test_latin_ratio_unit()
    test_url_and_timestamp_parsing()
    test_fetch_via_io_rejects_mislabeled_track()
    test_fetch_via_io_allows_explicit_non_latin_native_track()
    test_fetch_via_io_accepts_clean_english_and_flattens_newlines()
    test_fetch_via_io_prefers_english_tagged_track()


if __name__ == "__main__":
    main()
