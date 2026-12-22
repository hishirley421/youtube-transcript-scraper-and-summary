<div align="center">

# YouTube Transcript & Editorial Workflow

**A general-purpose YouTube-to-Notion transcription, QA, and collaborative publishing workflow**

[简体中文](README.md) | **English**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB.svg)](https://www.python.org/)
[![Tests: 10 Suites](https://img.shields.io/badge/Tests-10%20Suites-2e7d32.svg)](tests/run_all.py)

</div>

![YouTube Editorial Transcription Workflow Architecture](docs/workflow-en.svg)

---

## Quick Start

### 1. Install

```bash
git clone https://github.com/shirleyisdoingrightthings/youtube-transcript-scraper-and-summary.git
cd youtube-transcript-scraper-and-summary
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

> Transcript fetching works with zero keys via `--prefer-free`. To enable Notion sync, configure `.env` and create the required database properties following [Environment & Notion Database Setup](docs/notion-setup.en.md).

### 2. Run

- **AI Agent Mode (recommended)**: Open this repo in any agent that reads `SKILL.md` / `CLAUDE.md` / `AGENTS.md` and paste a YouTube URL to run the full end-to-end editorial pipeline.
- **Standalone CLI Mode**:

```bash
# Fetch transcript (--prefer-free avoids paid API quota)
python3 -B fetch_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --prefer-free --output transcript_temp.json

# Run all 10 regression test suites (no pytest required)
python3 -B tests/run_all.py
```

See [CLI Reference & Repository Layout](docs/cli-reference.en.md) for long-video split/stitch, static linters, and Notion upload flags.

---

## Key Highlights

- **Dual-Source Transcript Gate**: Automatic fallback between `youtube-transcript.io` and `youtube-transcript-api` with `>= 90%` duration coverage enforcement, hard failure on dual truncation, and mislabeled-track guards (explicit native non-Latin tracks pass through).
- **Zero-Token Static Linters**: Detects timestamp reversals, full-interval `>= 2 min` omissions with speaker-hedging flags (`🔺`), section order, blank-line layout, comma-grouped numbers, en-dash (`–`) ranges, banned clichés, and glossary drift.
- **Three-Role Agent Council**: Separates drafting from review (independent Progressive + Conservative reviewers → Judge verifying against raw transcript) to eliminate factual errors and over-claiming before publishing.
- **Atomic Notion Sync & Comment Loop**: Creates and populates the new page before archiving the previous version; supports local image hosting via Notion File Upload API, full read-back verification, and comment-driven revisions with Ratchet rule updates.

---

## Output Modes

All modes are brand-neutral templates sharing one formatting spec ([`skills/publication_format.md`](skills/publication_format.md)):

| Mode | Best For | Filename Suffix | Spec |
| :--- | :--- | :--- | :--- |
| **Mode A · Illustrated Deep-Dive** *(default)* | Thematic synthesis for blogs, newsletters, and deep reads | `- 图文精读.md` | [`illustrated_deepdive.md`](skills/illustrated_deepdive.md) |
| **Mode B · Dialogue / Keynote Record** | Speaker-attributed interviews or single-speaker talks (`>45 min` parallel split) | `- 逐字稿.md` / `- 演讲实录.md` | [`dialogue_transcript.md`](skills/dialogue_transcript.md) |
| **Mode C · Multi-Source Commentary** | Thesis-driven analysis weaving multiple videos, reports, and datasets | `- 观察稿.md` | [`observation_commentary.md`](skills/observation_commentary.md) |

---

## Documentation

| Guide | What's Inside |
| :--- | :--- |
| [Environment & Notion Setup](docs/notion-setup.en.md) | `.env` variables, Notion Integration sharing, 6-property Database Schema & troubleshooting |
| [CLI Reference & Repository Layout](docs/cli-reference.en.md) | All script flags, long-video split/stitch, linters, test runner, directory tree & customization |
| [Agent Workflow Spec](SKILL.md) | Complete end-to-end orchestration, QA gates, Agent Council protocol & Ratchet loop *(ZH)* |
| [Glossary Template](glossary.md) · [Changelog](logs/system_changelog.md) | Customizable domain terminology table and system evolution log *(ZH)* |

---

## License

Released under the [MIT License](LICENSE).
