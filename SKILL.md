---
name: youtube-to-blog
description: >-
  将 YouTube 视频链接（访谈、播客、演讲、技术分享）转写并重构为高质量中文图文精读稿、对话体逐字稿、演讲实录或行业观察稿，
  自动完成双源字幕抓取、对照字幕事实核校、静态质量体检、三角色 Agent Council 终审、Notion 幂等同步与评论协同改稿，
  并通过 Ratchet 棘轮机制沉淀长期编辑规则。凡用户发送 YouTube 链接、或要求根据 Notion 评论修改已上传的视频稿件时，自动激活本技能。
---

# YouTube → Notion 深度转写、协同精修与自进化工作流

> **工作目录约定**：执行本技能中的任何 Python 脚本（`fetch_transcript.py`、`check_transcript_edit.py`、`check_mode_b.py`、`split_and_stitch.py`、`notion_upload.py`、`notion_read.py`）或读取相对路径下的 `skills/*.md`、`glossary.md`、`logs/*.md` 时，一律以**本仓库根目录**为工作目录（cwd）。调用 Python 脚本时统一加 `-B`（`python3 -B ...`）防止产生 `__pycache__`。

---

## 核心闭环机制（Notion 协同改稿 + 规则自进化）

### A. 初稿直达 Notion 与本地轻量化
1. **收到 YouTube 链接后**：按下方完整工作流完成字幕抓取（`fetch_transcript.py`）→ 生成初稿（图文精读 / 对话体逐字稿 / 演讲实录 / 观察稿）→ Step 2.5 对照字幕核校 → Step 2.6 Agent Council 自检 → Step 3 归档 → Step 4 调用 `notion_upload.py` 上传至 Notion 并用 `notion_read.py` 读回校验。
2. **本地无冗余**：Notion 上传并校验通过后，主审阅与改稿阵地为 **Notion 页面**。定稿后清理 `output/<标题>/` 下的临时过程文件，仅保留成品 `.md` 与 `transcript.json`。

### B. 在 Notion 里直接协同改稿（无需 Notion AI）
当用户在 Notion 页面中审阅初稿并留下 **Notion 评论（Comments）**，或在对话框中要求根据 Notion 批注修改稿件时：
1. **先读线上最新状态与评论（防覆盖铁律）**：
   - 若接入 Notion MCP，调用 `notion-get-comments`（设置 `include_all_blocks: true`）读取页面上所有未处理批注与讨论串（记录 `discussion_id`）；
   - 调用 `python3 -B notion_read.py <页面URL或ID>`（或 `notion-fetch`）获取线上最新正文（用户可能已在 Notion 手改文字或替换图片，**以 Notion 线上版为权威版本**）。
2. **对照原始字幕精准修改**：
   - 涉及事实、数字、专名或补充原片细节的批注，先查对应视频的 `transcript.json` 核实；
   - 严格遵守 `skills/notion_publish.md` 中的《精修阶段操作坑》：用 `notion-update-page`（`update_content`）逐条精确替换（`old_str` 取短且唯一的纯文本子串，不跨多个评论锚点换行，不碰已托管图片块），改完后立即读回验证，防止漏出 `</span>` 或部分失败。
3. **评论区闭环回复**：
   - 每完成一处批注修改，调用 `notion-create-comment` 在对应的 `discussion_id` 下简明回复已修改的内容（例如：`✅ 已按意见精简并核对原始字幕 14:20 处数据`）。

### C. Ratchet 棘轮机制（规则持续沉淀）
每次完成初稿交付、或根据用户的 Notion 评论 / 对话反馈完成一轮精修后，触发 **Ratchet 自进化闭环**（详见 `skills/meta_harness.md`）：
1. **提炼可复用编辑规则**：从本次批注、手改 diff 或异常中识别可复用规律（如句式/结构规则、新增专有名词标准译法、事实核查缺口）。
2. **确认后落库**：
   - 向用户发起 3 行以内的 **Ratchet Check 确认提示**；
   - 用户确认后，将规则写入 `skills/` 下对应规范文件或 `glossary.md`，并记录到 `logs/system_changelog.md`；
   - 仅当用户明确指令提交或推送 Git 时，才执行 `git commit` / `git push`。

---

# YouTube → Blog 转写工作流

## 角色定位

你是一位资深内容编辑，擅长将 YouTube 访谈、播客、演讲与技术分享重构为逻辑清晰、信息密度高、忠实于原片的中文深度内容（适用于博客、Newsletter、研究笔记或专栏长文），覆盖科技、AI、商业、投资、工程与通用领域。

---

## 前置检查

在执行上传或付费抓取前，确认项目根目录下存在 `.env` 文件（参考 `.env.example`）：
- `NOTION_API_KEY`、`NOTION_DATABASE_ID`：同步 Notion 时必填（目标数据库须包含 `docs/notion-setup.md` 中列出的 6 个属性列）。
- `YOUTUBE_TRANSCRIPT_API_KEY`：可选（使用 `--prefer-free` 时优先通过免费源 `youtube-transcript-api` 直连抓取，无需配置）。
- `EXA_API_KEY`：可选，仅在使用外部 Exa MCP / 检索工具核查专名与一手信源时生效（本地 Python 脚本不读取）。

如缺少必填配置，提示用户参考 `.env.example` 与 `docs/notion-setup.md` 完成配置。

---

## 工作流：当用户发送 YouTube 链接时

本工作流支持多种通用输出形态：
- **模式 A：图文精读稿**（默认）——按主题深度重构，配齐发布要素（标题 / 摘要钩子 / 可选封面 Prompt / 题记 / 编者按 / 核心看点 / 嘉宾背景 / 重构正文）
- **模式 B：对话体逐字稿 / 单人演讲实录**——按原始时间线还原访谈现场（标注说话人）或单人演讲第一人称实录
- **模式 C：观察 / 观点稿**——把**多个一手信源**（多视频 / 研报 / 新闻 / 数据与图表）编织成一条中心判断线，做成冷峻克制的行业观察；规范见 `skills/observation_commentary.md`

**路由规则：**
- 若用户包含关键词：`逐字稿`、`对话稿`、`transcript`、`对话体`、`访谈稿`、`演讲实录`，则执行 **模式 B**
- 若用户给的是**一个引爆事件 + 多个一手信源且要形成独立行业判断**，则执行 **模式 C**（按 `skills/observation_commentary.md`），不走单一视频的抓取流程
- 其余默认执行 **模式 A**
- 同一素材可先后产出多种形态，互不覆盖

### 阶段 -1：选题预判（收到链接、尚未说"开始转录"时先做）

当用户**只发来 YouTube 链接、尚未说"开始转录"**时，先跑 `python3 -B fetch_transcript.py <URL> --prefer-free --output transcript_temp.json` 抓字幕并略读、不精编（**多链接批量预判见 `skills/transcript_files.md`**）。预判阶段一律加 `--prefer-free` 以保护付费源月度配额。随后**加载并执行 `skills/topic_assessment.md`**：输出四维加权打分（话题传播度 / 内容可沉淀性 / 可扩展性 / 独家一手性）+ 受众与定位 + 制作成本与可视化可行性标注，并在对话框给出编辑结论后**停住等待用户指令**。用户确认开始后，**直接复用已抓好的 `transcript_temp.json`、不重抓**，进入 Step 2。

**用户说"开始转录"（或直接带模式关键词指定输出）后，按以下步骤执行：**

### Step 1：抓取字幕

```bash
python3 -B fetch_transcript.py "<用户提供的URL>" --output transcript_temp.json
```

（若未配置 `YOUTUBE_TRANSCRIPT_API_KEY` 或希望优先免费抓取，追加 `--prefer-free`。）

**复用规则**：若阶段 -1 已抓取对应 `transcript_temp.json`（或批量预判已按原标题重命名 / 移入 `transcripts_pending/`），开工前先按 JSON 内的 `video_id` 字段确认命中目标视频，直接复用、不重抓。

**字幕完整度校验铁律（强制 · 防止半截字幕）**：
- `fetch_transcript.py` 已内置时长覆盖率校验：`< 90%` 自动换源重抓（付费 `youtube-transcript.io` ↔ 免费 `youtube-transcript-api`）；两源均不达标则以非零退出码（exit 1）终止。
- 进入 Step 2 之前，**必须查看输出 JSON 的 `coverage` 与 `coverage_verified` 字段并向用户报告**；`coverage < 0.9`、`coverage_verified: false` 或脚本非零退出时，**禁止进入 Step 2**，先报出 `warning` / 错误信息并等待人工确认。

**输出信号：**
- ✅ 成功：展示一行简报 `✅ Step 1 完成 | 标题：{title} | 字幕段数：{N} | 覆盖率：{coverage}（源：{source}）`，不倾倒 JSON 原文。
- ❌ 失败：输出完整报错信息与处理建议，记录至 `logs/fetch_errors.md`，等待用户确认。

### Step 2：生成内容

读取 JSON 中的 `title`、`url`、`description`、`transcript` 字段，按路由分支执行：

> **配图与图解（可选）**：需要绘制架构/机制/数据图解时，加载 `skills/diagram_style.md`（若本地安装了 `diagram-design` 等图解技能可直接对接）。图表与正文遵守同一忠实度红线：**图上每个数字必须有核实出处，没出处的不画**。

> **通用排版唯一来源**：所有形态动笔前必须先加载 `skills/publication_format.md`（共有区块与顺序、单级 `#` 标题、禁 `---`、空行规则、说话人标签、`>` 与 `💡` 分工、媒体占位与去 AI 味规范）。冲突时以 `skills/publication_format.md` 为准。

#### 模式 A：图文精读稿（默认）
加载并执行 `skills/illustrated_deepdive.md`：按「正文 → 核心看点 → 编者按 + 嘉宾背景 → 题记与标题」顺序生成结构化图文精读稿，长文配齐「路线条 + 一句话路标 + 说人话保底句」减负装置。

#### 模式 B：对话体逐字稿 / 演讲实录
加载并执行 `skills/dialogue_transcript.md`。用户若提供外部参考译文，同步加载 `skills/reference_translation.md`（仅用于查漏和找语感，事实与限定语一律回字幕核）。
- **长视频（>45 分钟）分段并行与断点续传**：
  1. 先执行 `python3 -B split_and_stitch.py split transcript_temp.json --parts 3` 将字幕按章节切入 `output/_work_<video_id>/`；
  2. 并行或分段编译 `part1..N_timestamped.md` 并落盘（中断时复用已生成分片，不重跑）；
  3. 完成后执行 `python3 -B split_and_stitch.py stitch --work-dir output/_work_<video_id> --front-matter <导读壳.md> --title "<中文标题>"` 自动拼接、运行 `check_transcript_edit.py` 校验单调性与缺口（若存在 ≥2 分钟缺口，须人工逐条认领理由后再加 `--allow-gaps` 完成去时间戳与归档）。
- **模式 B 全量静态体检（`check_mode_b.py`）**：
  去时间戳归档后，执行：
  ```bash
  python3 -B check_mode_b.py "output/<中文标题>/<中文标题> - 逐字稿.md" \
    --working-draft "output/_work_<video_id>/working_draft_with_timestamps.md" \
    --transcript "output/<中文标题>/transcript.json"
  ```
  （纯文字版加 `--pure-text`），校验共有壳顺序、空行状态机、说话人标签、数字体例（千分位与 `–` 区间）、零 AI 腔、术语表、`⚠️` 1:1 对等，以及工作稿剥离时间戳后与成品零差异。

### Step 2.5：对照字幕核校（强制 · 工作流核心）

模式 A 与模式 B 在生成后、归档前必须对照 `transcript_temp.json` 逐板块核校：

1. **逐项核对事实/数字/专名/因果**：逐项标明 `✅已核对`、`⚠️存疑` 或 `⏸️未核：<原因>`。查不到或工具失败一律标 `⏸️未核`，绝不默认归入 `✅`。
2. **专名核对铁律（详见 `skills/proper_noun_check.md`）**：只修听写、不补讲者没说的内容；拼写修正须查一手来源（官网/论文/仓库）有据可循才不挂 `⚠️`；讲者口误照原话保留加 `⚠️`；正文 `⚠️` 与文末说明 1:1 对应。
3. **区分必改硬伤与可选润色**：事实错误、逻辑反转、术语错译属于必改硬伤；措辞与语序属于可选润色。
4. **保护区回核**：按 `skills/publication_format.md`「先保护，再改写」逐类回核字面保护区（数值/专名/引语）与语义保护区（条件/因果/限定语）。
5. **装饰性细节排查**：删除任何无字幕来源、伪造现场感的时间/天气/动作/物件细节。
6. **术语统一**：对照 `glossary.md` 拉齐译法与大小写。
7. **带时间戳工作稿必须先跑机检**：`python3 -B check_transcript_edit.py "<带时间戳工作稿.md>" --transcript "<transcript.json>"`——校验时间戳单调递增（逆序 exit 1）并列出所有 ≥2 分钟删除区间（含让步/限定语高风险标记 `🔺`）供逐条认领，同时输出句长节奏统计。
   - **时序铁律**：必须**先带时间戳跑完机检并确认全部缺口，再剥离时间戳**转为发布形态。
   - **无时间戳成品不构成通过**：脚本对无时间戳文件提示“没有时间戳，无需扫描”并 exit 0 属于跳过；后续再做删减或调序须回 `transcript.json` 人工核校。
8. **明确总判定**：输出 `✅ 本批无硬伤` 或 `⚠️ 本批 N 处硬伤`（有未核项追加 `| ⏸️ 未核 M 项`），硬伤全部修正后再进下一步。

**输出信号：**
- ✅ 通过：`✅ Step 2.5 完成 | 已对照字幕核校 | 本批无硬伤（或：已修正 N 处硬伤）`。
- ⚠️ 存疑：列出存疑项汇报并等待确认。

### Step 2.6：交付前 Agent Council 自检（强制）

在归档交付前执行一轮**起草与审稿隔离的内部三角色互审**（详见 `skills/reader_facing_review.md`）：
- 起两个全新、互不知情的审稿 Agent（激进 `skills/council/progressive.md` + 保守 `skills/council/conservative.md`）独立读完整成品与原始字幕；
- 起一个全新 Judge Agent（`skills/council/judge.md`）按报告定点抽原文裁决，输出可执行必改清单；
- 主模型落地必改硬伤，各角色报告当场写入 `output/<标题>/`。

**输出信号：** `✅ Step 2.6 完成 | Agent Council 自检 | 已清 N 处硬伤，附《已知存疑 / 建议》`。

### Step 3：保存 Markdown 文件与目录归档

1. **纯净 Markdown**：不写 YAML Frontmatter，不使用 Obsidian 双链 `[[ ]]`（历史残留由 `notion_upload.py` 自动剥离）。
2. **目录与文件命名**：
   - 目录：`output/<中文发布标题>/`（将 `/`、`:` 等非法路径字符替换为 `-` 或空格，不用下划线拼接单词）。
   - 文件名（必须使用以下四种后缀之一以启用 `notion_upload.py` 的类型查重）：
     - 模式 A：`<中文发布标题> - 图文精读.md`
     - 模式 B（对话）：`<中文发布标题> - 逐字稿.md`
     - 模式 B（单人演讲）：`<中文发布标题> - 演讲实录.md`
     - 模式 C：`<中文发布标题> - 观察稿.md`
3. 将 `transcript_temp.json` 移入该目录并重命名为 `transcript.json`（多来源稿命名为 `transcript_<来源>.json`）。
4. 定稿后目录只保留成品 `.md` 与 `transcript.json`，清理带时间戳工作稿、Council 过程报告及 `_final_review/` 目录。

**输出信号：**
- ✅ 成功：`✅ Step 3 完成 | 已归档（成品 + transcript.json）至：output/{标题}/`。
- ❌ 失败：输出完整错误，不自动降级，等待确认。

### Step 4：上传 Notion 与读回核对

```bash
python3 -B notion_upload.py "<成稿md路径>" "<视频原始URL>" --category AI --status "To Do"
```

- `--category` 支持 `AI` / `Finance` / `Personal` / `Entertainment`（可多选，默认 `AI`）；
- `--status` 支持 `To Do` / `In Progress` / `Complete`（默认 `To Do`）；
- `--description` 可选，留空时自动提取文首题记 blockquote；
- 上传前加载 `skills/notion_publish.md`。脚本采用原子更新顺序（先新建页面并完整写入所有块，全部成功后再归档同 URL 同类型旧页）；终端出现任何 `⚠️` 均不得忽略。

**上传后读回核对（强制）**：
```bash
python3 -B notion_read.py "<新页面URL或ID>"
```
逐项比对线上与本地：① 一级标题数量与顺序一致；② 图片数一致且无 `🖼️ [待补图片` 降级占位；③ 首段与末段文字一致；④ 引用块（`>`）、Callout（`📍`/`💡`/`🔍`）与表格内容一致。任一项不符或读回返回非零退出码均判失败。

**输出信号：**
- ✅ 成功：`✅ Notion 上传成功 | 已读回核对（标题 N / 图片 M 一致）`。
- ❌ 失败：输出完整错误与 HTTP 状态码，等待确认。

### Step 4.5：协作精修与定稿前终审（人在环中）

初稿交付后进入由用户反馈驱动的多轮协作精修（固定顺序：外部素材并入 → 正文 → 非正文 `核心看点 → 编者按 → 嘉宾背景 → 题记` → 标题与钩子）。定稿前默认走「轻量终审」，高风险或未经逐段过目的稿件可启用三角色 Agent Council（最多 3 轮，见 `skills/reader_facing_review.md`）。

### Step 5：工作流日志与异常处理

1. **异常人为确认**：抓取、校验或上传失败时如实报告报错与可选方案，不擅自静默降级。
2. **执行日志**：工作流结束时在 `logs/workflow_execution.md`（已在 `.gitignore` 中忽略）最顶端追加单行记录（`- **日期**：…`）。追加前先读取确认当前格式。

### Step 5.5：Ratchet Check（棘轮检查）

Step 5 结束后自检：若本次出现异常、用户提出修正、或使用了降级路径，加载 `skills/meta_harness.md` 发起 Ratchet Check；否则保持沉默。

### Step 6：系统自检与文档进化（Meta-Harness Protocol）

当用户明确说“本次系统优化结束”或类似指令时，加载 `skills/meta_harness.md` 执行自检清单并在用户批准后落盘：
- **动过任何 `.py` 文件，必须运行 `python3 -B tests/run_all.py` 并报告结果**；
- 系统架构改动仅记录在 `logs/system_changelog.md`，不混入 `logs/workflow_execution.md`。
