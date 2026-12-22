<div align="center">

# YouTube Transcript & Editorial Workflow

**面向内容编辑、研究者与创作者的通用 YouTube 深度转写与 Notion 协同工作流**

**简体中文** | [English](README.en.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB.svg)](https://www.python.org/)
[![Tests: 10 Suites](https://img.shields.io/badge/Tests-10%20Suites-2e7d32.svg)](tests/run_all.py)

</div>

![YouTube 视频深度转写工作流架构](docs/workflow-zh.svg)

---

## 快速开始

### 1. 安装依赖

```bash
git clone https://github.com/shirleyisdoingrightthings/youtube-transcript-scraper-and-summary.git
cd youtube-transcript-scraper-and-summary
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

> 仅抓取字幕可直接加 `--prefer-free` 零配置运行；如需同步 Notion，请先按 [环境配置与 Notion 数据库建表指南](docs/notion-setup.md) 填写 `.env` 并创建对应属性列。

### 2. 立即运行

- **AI Agent 模式（推荐）**：在支持 `SKILL.md` / `CLAUDE.md` / `AGENTS.md` 的 Agent 中打开本仓库，直接发送 YouTube 链接即可自动走完「选题预判 → 抓取 → 起草 → 核校 → Council 终审 → Notion 同步」。
- **独立 CLI 模式**：

```bash
# 抓取字幕（--prefer-free 优先免费源，不消耗付费配额）
python3 -B fetch_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --prefer-free --output transcript_temp.json

# 运行全部 10 组回归测试（无需 pytest）
python3 -B tests/run_all.py
```

完整 CLI 参数、长视频切分拼接与静态机检命令见 [CLI 命令参考与目录结构](docs/cli-reference.md)。

---

## 核心特性

- **双源字幕与质量闸门**：`youtube-transcript.io` 与 `youtube-transcript-api` 自动互补；时长覆盖率 `< 90%` 自动换源、双源残缺硬失败退出、拦截误标为英文的非拉丁自动翻译轨（原生非拉丁语种正常放行）。
- **零 Token 静态机检**：自动校验时间戳单调性、全区间 ≥2 分钟删段与让步语高风险标记（`🔺`）、导读壳顺序、空行状态机、千分位与 en-dash `–`、AI 禁用词及术语一致性。
- **三角色 Agent Council 终审**：起草与审稿严格隔离（激进 + 保守审稿人并行 → Judge 定点核原文裁决），前置清除事实硬伤、立场拔高与翻译腔。
- **Notion 原子同步与评论闭环**：先建新页并完整写块、全部成功后再归档旧页；支持本地配图直传托管、读回校验（含表格与侧栏链接）及基于 Notion 评论的协同精修与 Ratchet 规则沉淀。

---

## 输出形态

所有形态均为无个人品牌绑定的通用模板，共享同一排版规范（[`skills/publication_format.md`](skills/publication_format.md)）：

| 模式 | 适用场景 | 文件后缀 | 规范文档 |
| :--- | :--- | :--- | :--- |
| **模式 A · 图文精读**（默认） | 深度主题重构、适合博客 / Newsletter / 长文专栏 | `- 图文精读.md` | [`illustrated_deepdive.md`](skills/illustrated_deepdive.md) |
| **模式 B · 对话逐字稿 / 演讲实录** | 还原访谈现场或单人演讲实录；>45 分钟支持分段并行 | `- 逐字稿.md` / `- 演讲实录.md` | [`dialogue_transcript.md`](skills/dialogue_transcript.md) |
| **模式 C · 多源观察稿** | 串联多视频 / 研报 / 数据的独立行业分析 | `- 观察稿.md` | [`observation_commentary.md`](skills/observation_commentary.md) |

---

## 文档导航

| 文档 | 内容说明 |
| :--- | :--- |
| [环境配置与 Notion 建表指南](docs/notion-setup.md) | `.env` 变量说明、Notion Integration 授权、6 列数据库 Schema 与 400/404 排查 |
| [CLI 命令参考与仓库结构](docs/cli-reference.md) | 全量脚本命令与参数、回归测试、完整目录树与领域定制方式 |
| [AI Agent 主工作流规范](SKILL.md) | 端到端编排步骤、质量闸门、Agent Council 协议与 Ratchet 进化闭环 |
| [术语表模板](glossary.md) · [变更日志](logs/system_changelog.md) | 可按垂直领域定制的术语统一表与系统演进记录 |

---

## 开源协议

基于 [MIT License](LICENSE) 开源。
