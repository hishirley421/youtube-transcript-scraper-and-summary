# Environment & Notion Database Setup

[简体中文](notion-setup.md) · [Back to README](../README.en.md)

---

## 1. Environment Variables (`.env`)

Copy the example file and fill in what you need (`.env` is gitignored):

```bash
cp .env.example .env
```

| Variable | Description | Required |
| :--- | :--- | :--- |
| `NOTION_API_KEY` | Notion Internal Integration Secret (`ntn_...`) | Required for Notion sync |
| `NOTION_DATABASE_ID` | 32-character ID of the target Notion Database | Required for Notion sync |
| `YOUTUBE_TRANSCRIPT_API_KEY` | `youtube-transcript.io` token (without `Basic ` prefix) | Optional (`--prefer-free` works without a key) |
| `EXA_API_KEY` | Exa Search & Fetch API key (used only by external Exa MCP/agent tools, not read by local Python scripts) | Optional |

---

## 2. Create a Notion Integration & Share the Database

1. Open [Notion Integrations](https://www.notion.so/profile/integrations), create an **Internal Integration**, and paste the secret into `NOTION_API_KEY`.
2. Create a target Database in Notion, open it, and grant access via `••• → Connections` → select your integration.
3. Copy the 32-character database ID from the URL into `NOTION_DATABASE_ID`.

---

## 3. Required Notion Database Schema

`notion_upload.py` writes the following six properties. Property names, types, and option labels must match exactly or the Notion API returns `400 validation_error`:

| Property | Notion Type | Allowed Options / Notes |
| :--- | :--- | :--- |
| `Name` | Title | Page title (artifact suffix such as `—图文精读` is appended automatically) |
| `URL` | URL | Source YouTube URL (normalized by video ID for idempotent deduplication) |
| `Type` | Select | Option `🎬 YouTube` |
| `Category` | Multi-select | Options `AI`, `Finance`, `Personal`, `Entertainment` |
| `Status` | Status | Options `To Do`, `In Progress`, `Complete` |
| `Description` | Text (Rich text) | Short summary (auto-extracted from opening epigraph if `--description` is omitted) |

---

## 4. Sync Guarantees & Troubleshooting

- **Atomic updates**: Deduplicates read-only by normalized YouTube ID + artifact suffix, creates and populates the new page first, and archives old versions only after all block batches succeed.
- **Local image hosting**: Relative image links (e.g., `![Fig 1](figs/f1.png)`) upload via the Notion File Upload API (20 MB max per file) with path-traversal and extension guards.
- **`400 validation_error`**: Verify all six property names, types, and option values above exist in your Notion Database.
- **`404 object_not_found` on read-back**: If a page was moved out of the connected database, re-attach the integration under `••• → Connections` on that page.
- For Notion MCP inline-comment revision pitfalls, see [`skills/notion_publish.md`](../skills/notion_publish.md).
