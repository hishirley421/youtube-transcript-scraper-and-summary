# CLI Reference, Testing & Repository Layout

[简体中文](cli-reference.md) · [Back to README](../README.en.md)

---

## 1. CLI Commands

Run scripts with `-B` (`python3 -B ...`) to avoid writing `__pycache__`.

### Transcript Fetch & Quality Gate (`fetch_transcript.py`)

```bash
# Prefer free source first (recommended for topic screening or without a paid key)
python3 -B fetch_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --prefer-free --output transcript_temp.json

# Default: paid API first, automatic fallback to free source if truncated (<90%) or errored
python3 -B fetch_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --output transcript_temp.json
```

- **Quality gates**: Automatically switches sources when duration coverage is `< 90%`; exits non-zero if both sources are truncated; emits `coverage_verified: false` + `warning` when duration cannot be fetched; guards against mislabeled English tracks while allowing explicit native non-Latin tracks (`zh-Hans`, `ja`, `ko`, etc.).

### Long-Video Split & Stitch (`split_and_stitch.py`)

For videos longer than 45 minutes with resumable checkpoints:

```bash
# 1. Split transcript into 3 chapter-aligned parts under output/_work_<video_id>/
python3 -B split_and_stitch.py split transcript_temp.json --parts 3

# 2. Stitch drafted parts, run timeline check, strip timestamps, and archive into output/<Title>/
python3 -B split_and_stitch.py stitch \
  --work-dir output/_work_VIDEO_ID \
  --front-matter front.md \
  --title "Article Title"
```

- Blocks zero-timestamp drafts and unreviewed `>=2 min` omissions by default; pass `--allow-gaps` after verifying every omitted range.
- Optional flags: `--transcript <path>`, `--output-dir <dir>`, `--endnote "<text>"`, `--clean-work` (restricted to managed `output/_work_*` directories).

### Timeline & Mode B Static Linters

```bash
# Scan timestamped working draft for reversals, >=2 min omissions (with hedging flag 🔺), and sentence rhythm
python3 -B check_transcript_edit.py "output/_work_VIDEO_ID/working_draft_with_timestamps.md" \
  --transcript "output/<Title>/transcript.json"

# Lint final stripped Mode B draft (section order, blank lines, headings, commas, en-dash '–', clichés, glossary, diff parity)
python3 -B check_mode_b.py "output/<Title>/<Title> - 逐字稿.md" \
  --working-draft "output/_work_VIDEO_ID/working_draft_with_timestamps.md" \
  --transcript "output/<Title>/transcript.json" \
  --pure-text
```

- Both linters support `--json` for machine-readable output.

### Atomic Notion Upload & Read-Back

```bash
# Atomic sync: creates & populates the new page first, then archives the previous version
python3 -B notion_upload.py "output/<Title>/<Title> - 图文精读.md" \
  "https://www.youtube.com/watch?v=VIDEO_ID" \
  --category AI --status "To Do"

# Read back live Notion content (headings, images, code blocks, tables, callout icons, side-peek ?p= URLs)
python3 -B notion_read.py "<Notion Page URL or ID>"
```

- `--category`: `AI`, `Finance`, `Personal`, `Entertainment` (comma-separated or repeated; default `AI`).
- `--status`: `To Do`, `In Progress`, `Complete` (default `To Do`).
- `--description`: optional; defaults to the opening epigraph blockquote.

---

## 2. Running Tests

No external test runner (`pytest`, etc.) required — run all 10 suites after installing `requirements.txt`:

```bash
python3 -B tests/run_all.py
```

Individual suites can also be run directly, e.g., `python3 -B tests/test_notion_dedup.py`.

---

## 3. Repository Structure

```text
.
├── README.md / README.en.md     # Bilingual homepages (ZH / EN)
├── LICENSE                      # MIT License
├── SKILL.md                     # Single source of truth for AI agent orchestration
├── CLAUDE.md / AGENTS.md        # Lightweight entry pointers to SKILL.md
├── glossary.md                  # Customizable domain terminology template
├── fetch_transcript.py          # Dual-source transcript fetcher + coverage & language gates
├── http_utils.py                # Exponential-backoff HTTP retry helper
├── split_and_stitch.py          # Chapter splitter, checkpoints, gap gate & safe archival
├── check_transcript_edit.py     # Timestamp monotonicity, omission/hedging scan & rhythm metrics
├── check_mode_b.py              # Mode B static compliance linter
├── notion_upload.py             # Atomic Markdown-to-Notion uploader + File Upload API
├── notion_read.py               # Notion page read-back verifier
├── docs/                        # Bilingual diagrams, Notion setup & CLI reference docs
├── skills/                      # Output mode specs, formatting, diagrams, proper nouns & Council prompts
├── logs/system_changelog.md     # System evolution changelog
└── tests/                       # 10 regression test suites (no pytest required)
```

---

## 4. Customization

- **Terminology**: Edit [`glossary.md`](../glossary.md) for your target domain.
- **Editorial templates**: Customize [`skills/publication_format.md`](../skills/publication_format.md) and mode templates under [`skills/`](../skills/).
- **Diagrams (optional)**: Follow [`skills/diagram_style.md`](../skills/diagram_style.md) with `diagram-design` or any SVG/PNG tool; local relative images are uploaded automatically by `notion_upload.py`.
