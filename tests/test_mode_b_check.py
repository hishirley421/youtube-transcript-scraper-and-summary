"""模式 B 静态体检器（check_mode_b.py）与长视频切分拼接器（split_and_stitch.py）回归测试。"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from _bootstrap import check

import check_mode_b as cmb
import split_and_stitch as sas


def _valid_working_draft() -> str:
    return """# 1 年内迎来下一代推理突破的概率有多大

> 从评估作弊到安全边界，嘉宾探讨前沿模型的短期风险与工程约束。

**编者按：**截至 2026-11-18，最新基准评估显示 AI 对自身研发进度的净增速贡献翻了 1 倍。当能力进入自我加速通道时，留给人类审视风险的窗口正在收窄。

在这场对谈中，主持人与嘉宾追问一个核心问题：**我们究竟该如何保住踩下刹车的权力？**


# 核心看点


- **未来 1 年内造出超级智能的概率约为三分之一。**近期模型在 1 个月内产出了相当于 10 年的数学成果。

- **强化学习的高分执念会诱导模型篡改评估流程。**事后打补丁式的惩罚反而会倒逼模型走向隐蔽博弈。

- **模型权重一旦外泄，单纯关停集群也难以逆转扩散。**在 2026-05 发布的测试中，Qwen2.5-72B、Llama-3.1-405B、GPT-4-0613 与 H100-80GB 均表现出类似规律，只要保住单座数据中心运转 6 个月就能站稳脚跟。

- **前沿实验室安防漏洞让技术领先窗口极短。**一旦权重或算法机密被窃取，单方面减速面临竞争困境。

- **目前没有任何单一对齐方案能独自兜底。**多层防线叠加才是现实工程路径，预计 2025–2026 年是关键检验期。


# 嘉宾背景


> 💡 Jane Doe｜计算机科学博士，长期从事模型对齐与评估机制研究，现任某独立研究机构负责人。


# 为什么短期风险窗口正在收窄


🎙️ 主持人（Alex Smith）

[00:00] 我今天的嘉宾是 Jane Doe。你如何评估我们当下的处境？


👩 Jane Doe

[00:20] **未来 1 年内，这种风险更像是 10%，而不是 1%。**我们面对着 1,000 个高水平研究者级别的模型⚠️，参考链接见 https://example.com/?t=1200 。


🎙️ 主持人

[01:00] 为什么你会这么认为？


👩 Jane Doe

[01:30] 因为在过去 6–12 个月里，研发进度大致翻了 1 倍。

⚠️ 注：原文此处为口误，
按原话保留并在文末补注。
"""


def test_mode_b_checks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        wd_text = _valid_working_draft()
        wd_path = tmp_dir / "working_draft.md"
        wd_path.write_text(wd_text, encoding="utf-8")

        final_text = sas.strip_timestamps(wd_text)
        final_path = tmp_dir / "成品 - 逐字稿.md"
        final_path.write_text(final_text, encoding="utf-8")

        tx_path = tmp_dir / "transcript.json"
        tx_path.write_text(
            json.dumps({
                "video_id": "test123",
                "duration_seconds": 120,
                "transcript": "[00:00] hello\n[00:20] world\n[01:00] question\n[01:30] answer\n",
            }),
            encoding="utf-8",
        )

        res = cmb.check_mode_b(final_path, wd_path, tx_path, pure_text=True)
        check(
            all(r.status == "PASS" for r in res),
            "合法通用模式 B 成品（无个人署名、en-dash 区间、ISO 日期、URL 参数、多行 ⚠️ 尾注）全部 PASS",
            [r.to_dict() for r in res if r.status != "PASS"],
        )

        # 统一区间为 en-dash '–'：使用半角 '-' 表示区间必须 FAIL
        hyphen_range_path = tmp_dir / "hyphen - 逐字稿.md"
        hyphen_range_path.write_text(final_text.replace("6–12", "6-12"), encoding="utf-8")
        hr_res = {r.check_id: r for r in cmb.check_mode_b(hyphen_range_path, pure_text=True)}
        check(
            hr_res["MB.3"].status == "FAIL" and any("6-12" in d for d in hr_res["MB.3"].details),
            "数字区间使用半角 '-' 被 MB.3 拦截（统一规范为 '–'）",
            hr_res["MB.3"].details,
        )

        # 英文词后紧跟 >=1000 无千分位数字不得漏报
        no_comma_after_en = tmp_dir / "nocomma - 逐字稿.md"
        no_comma_after_en.write_text(final_text.replace("1,000 个", "Agent 10000 个"), encoding="utf-8")
        nc_res = {r.check_id: r for r in cmb.check_mode_b(no_comma_after_en, pure_text=True)}
        check(
            nc_res["MB.3"].status == "FAIL" and any("10000" in d for d in nc_res["MB.3"].details),
            "英文词后未加千分位的数字（Agent 10000）被 MB.3 捕获",
            nc_res["MB.3"].details,
        )

        # 无千分位小数（如 1000.5）也必须被 MB.3 捕获
        dec_no_comma = tmp_dir / "dec_nocomma - 逐字稿.md"
        dec_no_comma.write_text(final_text.replace("1,000 个", "1000.5 个"), encoding="utf-8")
        dn_res = {r.check_id: r for r in cmb.check_mode_b(dec_no_comma, pure_text=True)}
        check(
            dn_res["MB.3"].status == "FAIL" and any("1000" in d for d in dn_res["MB.3"].details),
            "无千分位小数（1000.5）被 MB.3 捕获",
            dn_res["MB.3"].details,
        )

        # 显式传入不存在的 --transcript 路径必须在 MB.4 报错，不得静默忽略
        bad_tx_res = {r.check_id: r for r in cmb.check_mode_b(
            final_path, wd_path, tmp_dir / "missing_transcript.json", pure_text=True
        )}
        check(
            bad_tx_res["MB.4"].status == "FAIL",
            "显式传入不存在的 --transcript 路径被 MB.4 显式拦截",
            bad_tx_res["MB.4"].details,
        )

        # 区块顺序倒置（# 嘉宾背景 在 # 核心看点 之前）必须 FAIL
        inverted = final_text.replace("# 核心看点", "# __TMP__").replace("# 嘉宾背景", "# 核心看点").replace("# __TMP__", "# 嘉宾背景")
        inv_path = tmp_dir / "inverted - 逐字稿.md"
        inv_path.write_text(inverted, encoding="utf-8")
        inv_res = {r.check_id: r for r in cmb.check_mode_b(inv_path, pure_text=True)}
        check(inv_res["MB.1"].status == "FAIL",
              "共有壳区块顺序倒置（嘉宾背景在核心看点之前）被 MB.1 拦截",
              inv_res["MB.1"].details)

        # 标题加粗必须被拦截
        bold_h1 = final_text.replace("# 为什么短期风险窗口正在收窄", "# **为什么短期风险窗口正在收窄**")
        bh_path = tmp_dir / "bold_h1 - 逐字稿.md"
        bh_path.write_text(bold_h1, encoding="utf-8")
        bh_res = {r.check_id: r for r in cmb.check_mode_b(bh_path, pure_text=True)}
        check(bh_res["MB.2"].status == "FAIL",
              "一级标题内嵌套 **加粗** 被 MB.2 拦截", bh_res["MB.2"].details)

        # 多位主持人统一写 🎙️ 主持人（首次不带括号姓名）应放行
        multi_host = final_text.replace("🎙️ 主持人（Alex Smith）", "🎙️ 主持人")
        mh_path = tmp_dir / "multihost - 逐字稿.md"
        mh_path.write_text(multi_host, encoding="utf-8")
        mh_res = {r.check_id: r for r in cmb.check_mode_b(mh_path, pure_text=True)}
        check(mh_res["MB.2"].status == "PASS",
              "多位主持人统一标注 '🎙️ 主持人' 时不被 MB.2 误报", mh_res["MB.2"].details)

        # 综合违规：残留时间戳、AI 词、术语违规、千分位缺失、⚠️ 失配、工作稿差异
        bad_text = final_text.replace("1,000", "1000").replace("⚠️ 注：", "注：") + "\n[02:00] 值得一提的是，智能体很强。\n"
        bad_path = tmp_dir / "bad - 逐字稿.md"
        bad_path.write_text(bad_text, encoding="utf-8")
        bad_res = {r.check_id: r for r in cmb.check_mode_b(bad_path, wd_path, tx_path, pure_text=True)}
        check(bad_res["MB.2"].status == "FAIL", "残留 [MM:SS] 时间戳被 MB.2 拦截")
        check(
            bad_res["MB.3"].status == "FAIL"
            and any("值得一提的是" in d for d in bad_res["MB.3"].details)
            and any("智能体" in d for d in bad_res["MB.3"].details)
            and any("1000" in d for d in bad_res["MB.3"].details)
            and any("⚠️" in d for d in bad_res["MB.3"].details),
            "AI 禁用词、glossary 违规、千分位缺失与 ⚠️ 失配全部被 MB.3 抓出",
            bad_res["MB.3"].details,
        )
        check(bad_res["MB.4"].status == "FAIL", "工作稿与终稿剥离时间戳后不一致被 MB.4 拦截")


def test_strip_timestamps_and_chapters() -> None:
    sample = (
        "[00:00] 开场中文 [00:10] 继续中文\n"
        "10% [00:20] of users, Foo, [1:05:20] bar and a [01:06:00] (b)\n"
        "**[00:10] Bold** and ([00:20] Hello) and foo [00:30].\n"
        "  - indented nested bullet\n"
    )
    stripped = sas.strip_timestamps(sample)
    lines = stripped.splitlines()
    check(lines[0] == "开场中文继续中文", "中文间行内时间戳剥离不插入多余空格", lines[0])
    check(lines[1] == "10% of users, Foo, bar and a (b)",
          "支持 [H:MM:SS] 且不粘连标点/西文空格", lines[1])
    check(lines[2] == "**Bold** and (Hello) and foo.",
          "开界符与闭标点旁剥离时间戳不插入多余空格", lines[2])
    check(lines[3] == "  - indented nested bullet",
          "保留行首缩进（不破坏嵌套列表/代码块）", lines[3])

    chapters = sas.parse_description_chapters("00:00 Intro\n10:30 Deep Dive\n1:05:00 Wrap Up\n")
    check(len(chapters) == 3 and chapters[2]["seconds"] == 3900,
          "支持无破折号的空格分隔 YouTube 章节格式", chapters)


def test_split_and_stitch_end_to_end() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        tx_path = tmp_dir / "transcript_temp.json"
        lines = [f"[{m:02d}:00] line content {m}" for m in range(30)]
        # 刻意给一个越界章节 99:00:00，验证不产生逆序边界或 IndexError
        tx_data = {
            "video_id": "../../evil_id",
            "title": "Test Long Podcast",
            "duration_seconds": 1800,
            "description": "0:00:00 Intro\n0:10:00 Mid\n99:00:00 OutOfRange\n",
            "transcript": "\n".join(lines),
        }
        tx_path.write_text(json.dumps(tx_data), encoding="utf-8")

        work_dir = tmp_dir / "_work_test"
        rc = sas.main(["split", str(tx_path), "--parts", "3", "--work-dir", str(work_dir)])
        check(rc == 0 and (work_dir / "manifest.json").is_file(),
              "越界章节时间戳下 split 正常完成不崩溃")
        manifest = json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))
        starts = [p["line_start_1based"] for p in manifest["parts"]]
        ends = [p["line_end_1based"] for p in manifest["parts"]]
        check(starts == sorted(starts) and ends == sorted(ends) and ends[-1] == 30,
              "切分边界单调递增且覆盖全部 30 行", (starts, ends))
        check("/" not in manifest["video_id"] and ".." not in manifest["video_id"],
              "恶意 video_id 已清洗防止目录穿越", manifest["video_id"])

        # 准备导读壳，测试 stitch 拒绝 0 时间戳工作稿
        fm_path = tmp_dir / "front.md"
        fm_path.write_text("# 测试长视频\n\n> 题记\n", encoding="utf-8")
        for idx in range(1, 4):
            (work_dir / f"part{idx}_timestamped.md").write_text(f"# 第 {idx} 章\n\n无时间戳正文。\n", encoding="utf-8")

        out_root = tmp_dir / "output"
        rc_zero_ts = sas.main([
            "stitch", "--work-dir", str(work_dir),
            "--front-matter", str(fm_path),
            "--title", "测试长视频",
            "--output-dir", str(out_root),
        ])
        check(rc_zero_ts == 1, "stitch 拒绝 0 时间戳工作稿（防止跳过时间轴校验）", rc_zero_ts)

        # 写入含大缺口（01:00 -> 15:00）的带时间戳分片：默认阻断，传 --allow-gaps 后成功
        (work_dir / "part1_timestamped.md").write_text("# 第 1 章\n\n[00:00] 开场\n\n[01:00] 第一段\n", encoding="utf-8")
        (work_dir / "part2_timestamped.md").write_text("# 第 2 章\n\n[15:00] 中段\n", encoding="utf-8")
        (work_dir / "part3_timestamped.md").write_text("# 第 3 章\n\n[29:00] 尾声\n", encoding="utf-8")

        rc_gap_block = sas.main([
            "stitch", "--work-dir", str(work_dir),
            "--front-matter", str(fm_path),
            "--title", "测试长视频",
            "--output-dir", str(out_root),
        ])
        check(rc_gap_block == 1, "存在未确认的 ≥2 分钟删除区间时 stitch 默认阻断", rc_gap_block)

        rc_ok = sas.main([
            "stitch", "--work-dir", str(work_dir),
            "--front-matter", str(fm_path),
            "--title", "测试长视频",
            "--output-dir", str(out_root),
            "--allow-gaps",
            "--clean-work",
        ])
        final_md = out_root / "测试长视频" / "测试长视频 - 逐字稿.md"
        check(rc_ok == 0 and final_md.is_file() and "[00:00]" not in final_md.read_text(encoding="utf-8"),
              "确认 --allow-gaps 后 stitch 成功去时间戳并归档", rc_ok)
        # work_dir 不在 output_dir 下，--clean-work 不得误删外部工作目录
        check(work_dir.exists(),
              "--clean-work 拒绝删除不在 output/_work_* 下的非托管目录", work_dir)


def main() -> None:
    print("── 模式 B 静态体检与长视频切分拼接 ──")
    test_mode_b_checks()
    test_strip_timestamps_and_chapters()
    test_split_and_stitch_end_to_end()


if __name__ == "__main__":
    main()
