# CLI 命令参考、测试与仓库结构

[English](cli-reference.en.md) · [返回主页](../README.md)

---

## 1. CLI 命令速查

调用所有脚本时建议加 `-B`（`python3 -B ...`）防止产生 `__pycache__`。

### 字幕抓取（`fetch_transcript.py`）

```bash
# 优先免费源抓取（选题预判或无付费 API Key 时推荐）
python3 -B fetch_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --prefer-free --output transcript_temp.json

# 默认付费源优先，残缺（覆盖率 <90%）或失败时自动切换免费源兜底
python3 -B fetch_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --output transcript_temp.json
```

- **质量闸门**：覆盖率 `< 90%` 自动换源，双源均残缺以 `exit 1` 终止；拿不到视频时长时显式输出 `coverage_verified: false` 与 `warning`；自动拦截误标为英文的非拉丁轨，同时正常放行显式非拉丁语种（如 `zh-Hans` / `ja`）。

### 长视频分段与拼接（`split_and_stitch.py`）

适用于超过 45 分钟的长视频，支持按章节切分、并行编译与断点续传：

```bash
# 1. 切分为 3 段并生成 output/_work_<video_id>/manifest.json
python3 -B split_and_stitch.py split transcript_temp.json --parts 3

# 2. 拼接各段带时间戳稿、跑时间轴校验、剥离时间戳并归档至 output/<中文标题>/
python3 -B split_and_stitch.py stitch \
  --work-dir output/_work_VIDEO_ID \
  --front-matter front.md \
  --title "中文发布标题"
```

- 默认阻断 `0` 时间戳工作稿与未确认的 ≥2 分钟删除区间；逐条核对删段理由合规后，追加 `--allow-gaps` 完成去时间戳归档。
- 可选参数：`--transcript <path>`、`--output-dir <dir>`、`--endnote "<⚠️说明>"`、`--clean-work`（仅清理托管的 `output/_work_*` 目录）。

### 时间轴与模式 B 静态机检

```bash
# 对带时间戳工作稿扫描时间戳逆序、≥2 分钟删除区间（含让步语高风险标记 🔺）与句长节奏
python3 -B check_transcript_edit.py "output/_work_VIDEO_ID/working_draft_with_timestamps.md" \
  --transcript "output/<中文标题>/transcript.json"

# 模式 B 去时间戳成品全量静态体检（共有壳顺序、空行、标题禁加粗、千分位、en-dash '–'、去 AI 腔、术语表、工作稿等价性）
python3 -B check_mode_b.py "output/<中文标题>/<中文标题> - 逐字稿.md" \
  --working-draft "output/_work_VIDEO_ID/working_draft_with_timestamps.md" \
  --transcript "output/<中文标题>/transcript.json" \
  --pure-text
```

- 两个脚本均支持 `--json` 输出结构化结果供自动化流水线消费。

### Notion 原子上传与读回校验

```bash
# 原子上传（建新页并完整写块成功后再归档旧页）
python3 -B notion_upload.py "output/<中文标题>/<中文标题> - 图文精读.md" \
  "https://www.youtube.com/watch?v=VIDEO_ID" \
  --category AI --status "To Do"

# 读回线上页面验证标题、图片、代码块、表格与 Callout 图标（支持侧栏 ?p= 链接）
python3 -B notion_read.py "<Notion 页面 URL 或 ID>"
```

- `--category` 支持 `AI` / `Finance` / `Personal` / `Entertainment`（可逗号分隔多选，默认 `AI`）。
- `--status` 支持 `To Do` / `In Progress` / `Complete`（默认 `To Do`）。
- `--description` 可选；留空时自动提取正文开头题记。

---

## 2. 运行回归测试

无需安装 `pytest` 等额外测试框架（安装 `requirements.txt` 后运行全部 10 组回归测试）：

```bash
python3 -B tests/run_all.py
```

也可单独运行任意测试文件，例如 `python3 -B tests/test_notion_dedup.py`。

---

## 3. 仓库目录结构

```text
.
├── README.md / README.en.md     # 中 / 英双语项目主页
├── LICENSE                      # MIT 开源协议
├── SKILL.md                     # AI Agent 唯一主工作流规范入口
├── CLAUDE.md / AGENTS.md        # 指向 SKILL.md 的轻量入口指针
├── glossary.md                  # 可按垂直领域定制的术语统一表模板
├── fetch_transcript.py          # 双源字幕抓取 + 覆盖率与语种闸门
├── http_utils.py                # 统一 HTTP 指数退避重试
├── split_and_stitch.py          # 长视频章节切分、断点续传与缺口门禁
├── check_transcript_edit.py     # 时间戳单调性、全区间删段/让步语扫描与节奏统计
├── check_mode_b.py              # 模式 B 全量静态合规体检器
├── notion_upload.py             # Markdown → Notion Blocks 原子上传与本地图直传
├── notion_read.py               # Notion 页面读回验证器
├── docs/                        # 中英双语架构图、Notion 配置与 CLI 参考文档
├── skills/                      # 输出模式、排版、图解、专名核查与三角色 Council 模板
├── logs/system_changelog.md     # 系统演进变更日志
└── tests/                       # 10 组零外部测试框架依赖的回归测试套件
```

---

## 4. 按需定制

- **术语表**：直接编辑 [`glossary.md`](../glossary.md) 替换为你的垂直领域术语。
- **编辑规范与输出形态**：按需调整 [`skills/publication_format.md`](../skills/publication_format.md) 及各模式模板（[`illustrated_deepdive.md`](../skills/illustrated_deepdive.md)、[`dialogue_transcript.md`](../skills/dialogue_transcript.md)、[`observation_commentary.md`](../skills/observation_commentary.md)）。
- **配图与图解（可选）**：参考 [`skills/diagram_style.md`](../skills/diagram_style.md)，可搭配 `diagram-design` 技能或任意 SVG/PNG 工具产出配图，放入正文同目录由 `notion_upload.py` 自动上传托管。
