<div align="center">

# YouTube 视频深度转写与 Notion 协同发布工作流

**面向内容编辑、研究者与创作者打造的通用 YouTube 视频深度转写模板**  
涵盖双源字幕质量闸门、多形态编排、对照字幕核校、三角色 Agent Council 终审与 Notion 原子同步

**简体中文** | [English](README.en.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB.svg)](https://www.python.org/)
[![Tests: 10 Suites](https://img.shields.io/badge/Tests-10%20Suites-2e7d32.svg)](tests/run_all.py)

</div>

---

## 工作流架构

![YouTube 视频深度转写工作流架构](docs/workflow-zh.svg)

---

## 核心能力

| 模块 | 说明 | 核心文件 |
| :--- | :--- | :--- |
| **双源字幕抓取与双重质量闸门** | 支持 `youtube-transcript.io`（付费 API）与 `youtube-transcript-api`（免费直连）自动切换；内置视频时长覆盖率校验（`< 90%` 自动换源，双源残缺直接失败退出，无时长显式标记 `coverage_verified=false`）与拉丁字母占比闸门（拦截误标为英文的非拉丁自动翻译轨，原生非英文轨道正常放行）；支持 `--prefer-free` 选题预判零配额消耗 | `fetch_transcript.py`、`http_utils.py` |
| **通用多形态内容编排** | 零个人品牌绑定，开箱即用：支持 **模式 A（图文精读稿）**、**模式 B（对话体逐字稿 / 单人演讲实录）** 与 **模式 C（多信源行业观察稿）**；超过 45 分钟的长视频按章节切分、三段并行编译并支持断点续传 | `split_and_stitch.py`、`skills/*.md` |
| **对照核校 + 零 Token 静态机检** | 强制对照原始 `transcript.json` 逐项核查事实、数字、专名与让步限定语；配合静态机检器验证时间戳单调性、全区间 ≥2 分钟删除扫描与让步语高风险标记、共有壳顺序、空行状态机、千分位与 en-dash `–` 区间、禁用 AI 腔词及术语统一 | `check_transcript_edit.py`、`check_mode_b.py`、`glossary.md` |
| **三角色 Agent Council 终审** | 起草与审稿严格隔离：互不知情的「激进审稿人 + 保守审稿人 → Judge 裁决」前置清除事实硬伤、立场拔高与翻译腔 | `skills/council/*.md`、`skills/reader_facing_review.md` |
| **编辑风配图与图解规范（可选）** | 提供克制的编辑风图解与忠实度规范（可选对接 `diagram-design` 技能或同类 SVG/PNG 工具），支持本地配图自动上传至 Notion | `skills/diagram_style.md` |
| **Notion 原子同步与读回校验** | 自动转换标题、表格、代码块、Callout 与本地图片（Notion File Upload API 托管 + 路径越界与扩展名拦截）；按归一化视频 ID 与产物类型查重，采用「先建新页并完整传块 → 全部成功后再归档旧页」原子更新，支持读回校验（含表格与数据库侧栏链接）与评论协同精修 | `notion_upload.py`、`notion_read.py` |

---

## 快速开始

### 1. 克隆并安装依赖

```bash
git clone https://github.com/shirleyisdoingrightthings/youtube-transcript-scraper-and-summary.git
cd youtube-transcript-scraper-and-summary
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`（已在 `.gitignore` 中忽略，不会被提交）：

| 变量名 | 说明 | 是否必填 |
| :--- | :--- | :--- |
| `NOTION_API_KEY` | Notion Internal Integration Secret | 同步 Notion 时必填 |
| `NOTION_DATABASE_ID` | 目标 Notion 数据库的 32 位 ID | 同步 Notion 时必填 |
| `YOUTUBE_TRANSCRIPT_API_KEY` | `youtube-transcript.io` Token（不含 `Basic ` 前缀） | 可选（加 `--prefer-free` 可纯免费抓取） |
| `EXA_API_KEY` | Exa 搜索与原文抓取 API Key，用于外文专名与一手信源核实 | 可选 |

### 3. 创建目标 Notion 数据库（同步 Notion 时必配）

在 Notion 中新建一个 Database，通过右上角 `••• → Connections` 将其授权给上述 Integration，并确保包含以下属性列（名称与类型须完全一致，否则 Notion API 会返回 `400 validation_error`）：

| 属性名 | Notion 属性类型 | 允许选项 / 说明 |
| :--- | :--- | :--- |
| `Name` | Title（默认主列） | 页面标题（脚本自动附加产物后缀，如 `—图文精读`） |
| `URL` | URL | 原始 YouTube 视频链接（用于幂等查重） |
| `Type` | Select | 包含选项 `🎬 YouTube` |
| `Category` | Multi-select | 包含选项 `AI`、`Finance`、`Personal`、`Entertainment` |
| `Status` | Status | 包含选项 `To Do`、`In Progress`、`Complete` |
| `Description` | Text（Rich text） | 30 秒速览（留空时脚本自动提取文首题记） |

### 4. 运行回归测试

无需安装 `pytest` 等额外测试框架（安装 `requirements.txt` 后即可运行全部 10 组测试）：

```bash
python3 -B tests/run_all.py
```

---

## 常用命令速查

```bash
# 1. 抓取字幕（选题预判或无付费 Key 时加 --prefer-free 走免费源）
python3 -B fetch_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --prefer-free --output transcript_temp.json

# 2. 长视频（>45 分钟）分段切分、断点续传与拼接归档
python3 -B split_and_stitch.py split transcript_temp.json --parts 3
python3 -B split_and_stitch.py stitch \
  --work-dir output/_work_VIDEO_ID \
  --front-matter front.md \
  --title "中文标题"
# 若存在 ≥2 分钟删除区间，逐条确认理由符合删减红线后再追加 --allow-gaps 完成去时间戳归档

# 3. 带时间戳工作稿的时间轴机检 + 去时间戳成品的模式 B 全量静态体检
python3 -B check_transcript_edit.py "output/_work_VIDEO_ID/working_draft_with_timestamps.md" --transcript "output/<标题>/transcript.json"
python3 -B check_mode_b.py "output/<标题>/<标题> - 逐字稿.md" \
  --working-draft "output/_work_VIDEO_ID/working_draft_with_timestamps.md" \
  --transcript "output/<标题>/transcript.json" --pure-text

# 4. 原子上传至 Notion 并读回校验
python3 -B notion_upload.py "output/<标题>/<标题> - 图文精读.md" "https://www.youtube.com/watch?v=VIDEO_ID" --category AI --status "To Do"
python3 -B notion_read.py "<Notion 页面 URL 或 ID>"
```

---

## 仓库目录结构

```text
.
├── README.md / README.en.md    # 中 / 英双语项目主页
├── LICENSE                     # MIT 开源协议
├── SKILL.md                    # 唯一主规范入口（全工作流编排、质量闸门、Notion 协同改稿与棘轮自进化）
├── CLAUDE.md / AGENTS.md       # 轻量入口指针（指向 SKILL.md，兼容 Claude Code / Codex / 通用 Agent）
├── glossary.md                 # 通用术语与译法统一表模板（可按行业自由定制）
├── fetch_transcript.py         # 双源字幕抓取 + 时长完整度/语种双重闸门
├── http_utils.py               # 统一 HTTP 指数退避重试（含 Retry-After 上限与 HTTP-date 解析）
├── split_and_stitch.py         # 长视频章节切分、断点续传、缺口门禁与安全归档
├── check_transcript_edit.py    # 时间戳逆序检测、全区间删段与让步语扫描、句长节奏统计
├── check_mode_b.py             # 模式 B 全量静态体检器
├── notion_upload.py            # Markdown → Notion Blocks 原子查重上传与本地图直传
├── notion_read.py              # Notion 页面读回（支持表格、代码块、Callout 原图标与侧栏链接）
├── docs/                       # 中 / 英双语工作流架构图 SVG
├── skills/                     # 通用输出模式、排版规范、图解规范、专名核查与三角色 Council 模板
├── logs/system_changelog.md    # 系统演进变更记录
└── tests/                      # 10 组无需 pytest 的回归测试套件
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
