<div align="center">

# YouTube Editorial Transcription & Notion Workflow

**A general-purpose YouTube-to-Notion transcription, synthesis, and QA template for writers, researchers, and content teams**  
Dual-source transcript gating, multi-mode editorial drafting, static linters, three-role Agent Council review, and atomic Notion sync.

[简体中文](README.md) | **English**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB.svg)](https://www.python.org/)
[![Tests: 10 Suites](https://img.shields.io/badge/Tests-10%20Suites-2e7d32.svg)](tests/run_all.py)

</div>

---

## Workflow Architecture

![YouTube Editorial Transcription Workflow Architecture](docs/workflow-en.svg)

---

## Key Capabilities

| Module | Description | Core Files |
| :--- | :--- | :--- |
| **Dual-Source Transcript Gate** | Automatically switches between `youtube-transcript.io` (paid API) and `youtube-transcript-api` (free direct fetch). Enforces `>= 90%` duration coverage verification (hard-fails if both sources are truncated; explicitly marks `coverage_verified=false` when duration is unavailable) and Latin-script guardrails for mislabeled English tracks while allowing explicit native non-Latin tracks (`zh`, `ja`, `ko`, etc.). Supports `--prefer-free` for zero-quota topic screening. | `fetch_transcript.py`, `http_utils.py` |
| **Universal Multi-Mode Drafting** | Brand-neutral, out-of-the-box templates for **Mode A (Illustrated Deep-Dive)**, **Mode B (Speaker-Attributed Dialogue Transcript / Keynote Record)**, and **Mode C (Multi-Source Commentary)**. Automatically splits `>45 min` videos by chapters for parallel drafting with resumable checkpoints. | `split_and_stitch.py`, `skills/*.md` |
| **Fact-Check & Static Linters** | Enforces line-by-line verification against raw `transcript.json`. Zero-token linters detect timestamp reversals, full-interval `>=2 min` omissions with speaker-hedging flags, section order, blank-line layout rules, comma-grouped numbers, en-dash (`–`) ranges, banned clichés, and glossary drift. | `check_transcript_edit.py`, `check_mode_b.py`, `glossary.md` |
| **Three-Role Agent Council QA** | Isolates drafting from review using independent **Progressive + Conservative reviewers → Judge** to catch factual errors, over-claimed headlines, and translationese before publishing. | `skills/council/*.md`, `skills/reader_facing_review.md` |
| **Editorial Diagram Guidelines (Optional)** | Provides clean editorial visual and factual-fidelity rules (optionally paired with a `diagram-design` skill or any SVG/PNG tool), with automatic local image upload to Notion. | `skills/diagram_style.md` |
| **Atomic Notion Sync & Read-Back** | Converts Markdown headings, tables, code blocks, callouts, lists, and local images (via Notion File Upload API with path-traversal and extension guards). Deduplicates by normalized YouTube video ID + artifact suffix, creates and populates the new page before archiving the old version, and verifies via read-back (including tables, code blocks, callout icons, and database side-peek URLs). | `notion_upload.py`, `notion_read.py` |

---

## Quick Start

### 1. Clone & Install Dependencies

```bash
git clone https://github.com/shirleyisdoingrightthings/youtube-transcript-scraper-and-summary.git
cd youtube-transcript-scraper-and-summary
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env` (gitignored and never committed):

| Variable | Description | Required |
| :--- | :--- | :--- |
| `NOTION_API_KEY` | Notion Internal Integration Secret | Required for Notion sync |
| `NOTION_DATABASE_ID` | 32-character target Notion Database ID | Required for Notion sync |
| `YOUTUBE_TRANSCRIPT_API_KEY` | `youtube-transcript.io` token (without `Basic ` prefix) | Optional (`--prefer-free` works without a key) |
| `EXA_API_KEY` | Exa Search & Fetch API key for primary-source verification | Optional |

### 3. Prepare Target Notion Database (Required for Notion Sync)

Create a Notion Database, share it with your Integration via `••• → Connections`, and add these exact properties (otherwise Notion API returns `400 validation_error`):

| Property | Notion Type | Allowed Options / Notes |
| :--- | :--- | :--- |
| `Name` | Title | Page title (artifact type suffix is appended automatically) |
| `URL` | URL | Source YouTube URL (used for idempotent deduplication) |
| `Type` | Select | Option `🎬 YouTube` |
| `Category` | Multi-select | Options `AI`, `Finance`, `Personal`, `Entertainment` |
| `Status` | Status | Options `To Do`, `In Progress`, `Complete` |
| `Description` | Text (Rich text) | Short summary (auto-extracted from opening epigraph if omitted) |

### 4. Run Regression Tests

No extra test runner (such as `pytest`) required — just install `requirements.txt` and run:

```bash
python3 -B tests/run_all.py
```

---

## CLI Cheat Sheet

```bash
# 1. Fetch transcript (--prefer-free uses the free source first without spending paid quota)
python3 -B fetch_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --prefer-free --output transcript_temp.json

# 2. Split and stitch long videos (>45 min) with resumable checkpoints
python3 -B split_and_stitch.py split transcript_temp.json --parts 3
python3 -B split_and_stitch.py stitch \
  --work-dir output/_work_VIDEO_ID \
  --front-matter front.md \
  --title "Article Title"
# If >=2 min omissions exist, review and claim each gap first, then re-run with --allow-gaps

# 3. Run timeline gap/reversal check on the timestamped draft, then Mode B linter on the final output
python3 -B check_transcript_edit.py "output/_work_VIDEO_ID/working_draft_with_timestamps.md" --transcript "output/<Title>/transcript.json"
python3 -B check_mode_b.py "output/<Title>/<Title> - 逐字稿.md" \
  --working-draft "output/_work_VIDEO_ID/working_draft_with_timestamps.md" \
  --transcript "output/<Title>/transcript.json" --pure-text

# 4. Publish atomically to Notion and verify via read-back
python3 -B notion_upload.py "output/<Title>/<Title> - 图文精读.md" "https://www.youtube.com/watch?v=VIDEO_ID" --category AI --status "To Do"
python3 -B notion_read.py "<Notion Page URL or ID>"
```

---

## Repository Structure

```text
.
├── README.md / README.en.md    # Bilingual project homepages (ZH / EN)
├── LICENSE                     # MIT License
├── SKILL.md                    # Single source of truth (workflow orchestration, QA gates, Notion sync & Ratchet loop)
├── CLAUDE.md / AGENTS.md       # Lightweight entry pointers to SKILL.md (cross-platform plain files)
├── glossary.md                 # Customizable terminology & translation style guide template
├── fetch_transcript.py         # Dual-source transcript fetcher with coverage & language guards
├── http_utils.py               # Exponential-backoff HTTP retry helper (capped Retry-After & HTTP-date support)
├── split_and_stitch.py         # Long-video chapter splitter, resumable checkpoints, gap gate & safe archival
├── check_transcript_edit.py    # Timestamp monotonicity, full-interval omission/hedging scan & rhythm metrics
├── check_mode_b.py             # Mode B static compliance linter
├── notion_upload.py            # Atomic Markdown-to-Notion uploader with local File Upload API
├── notion_read.py              # Notion page read-back verifier (tables, code, callout icons, side-peek URLs)
├── docs/                       # Bilingual workflow architecture diagrams (SVG)
├── skills/                     # Brand-neutral mode templates, formatting, diagrams, proper nouns & Council prompts
├── logs/system_changelog.md    # System evolution changelog
└── tests/                      # 10 regression test suites (no pytest required)
```

---

## License

Released under the [MIT License](LICENSE).
