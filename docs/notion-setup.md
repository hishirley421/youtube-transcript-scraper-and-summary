# 环境配置与 Notion 数据库建表指南

[English](notion-setup.en.md) · [返回主页](../README.md)

---

## 1. 环境变量（`.env`）

复制模板后按需填写（`.env` 已在 `.gitignore` 中忽略）：

```bash
cp .env.example .env
```

| 变量名 | 说明 | 是否必填 |
| :--- | :--- | :--- |
| `NOTION_API_KEY` | Notion Internal Integration Secret（`ntn_...`） | 同步 Notion 时必填 |
| `NOTION_DATABASE_ID` | 目标 Notion 数据库的 32 位 ID（从数据库页面 URL 复制） | 同步 Notion 时必填 |
| `YOUTUBE_TRANSCRIPT_API_KEY` | `youtube-transcript.io` Token（不含 `Basic ` 前缀） | 可选（加 `--prefer-free` 可纯免费抓取） |
| `EXA_API_KEY` | Exa 搜索与原文抓取 API Key（仅外部 Exa MCP / Agent 检索使用，本地 Python 脚本不读取） | 可选 |

---

## 2. 创建 Notion Integration 并授权数据库

1. 打开 [Notion Integrations](https://www.notion.so/profile/integrations)，新建一个 **Internal Integration**，复制 Secret 填入 `NOTION_API_KEY`。
2. 在 Notion 中新建目标数据库（Database），打开该数据库页面，点击右上角 `••• → Connections`，添加刚才创建的 Integration。
3. 从浏览器地址栏复制数据库 URL 中的 32 位 ID，填入 `NOTION_DATABASE_ID`。

---

## 3. 目标数据库属性规范（Schema）

`notion_upload.py` 上传时会严格写入以下 6 个属性；名称与类型须完全一致，否则 Notion API 会返回 `400 validation_error`：

| 属性名 | Notion 属性类型 | 允许选项 / 说明 |
| :--- | :--- | :--- |
| `Name` | Title（默认主列） | 页面标题（脚本自动附加产物后缀，如 `—图文精读` / `—逐字稿`） |
| `URL` | URL | 原始 YouTube 视频链接（用于幂等查重，支持 `youtu.be` / `/live/` 等变体归一化） |
| `Type` | Select | 包含选项 `🎬 YouTube` |
| `Category` | Multi-select | 包含选项 `AI`、`Finance`、`Personal`、`Entertainment` |
| `Status` | Status | 包含选项 `To Do`、`In Progress`、`Complete` |
| `Description` | Text（Rich text） | 30 秒速览（未传 `--description` 时自动提取文首题记） |

---

## 4. 上传机制与常见排查

- **原子更新**：按归一化视频 ID + 产物后缀只读查重，先建新页并写完所有块，**全部成功后再归档旧页**；若中途失败仅清理新建空页，线上原有页面与评论不受影响。
- **本地图片直传**：正文中相对路径图片（如 `![图 1](figs/f1.png)`）自动走 Notion File Upload API 托管，无需外部图床；内置目录越界拦截与图片扩展名白名单，单文件上限 20 MB。
- **遇到 `400 validation_error`**：核对上表 6 个属性名、类型及 Select / Multi-select / Status 选项拼写是否与数据库一致。
- **遇到 `404 object_not_found`**：若页面被移出目标数据库导致集成失去访问权，在 Notion 页面右上角 `••• → Connections` 重新连接 Integration 即可恢复 `notion_read.py` 读回。
- 更多 Notion MCP 评论协同改稿避坑见 [`skills/notion_publish.md`](../skills/notion_publish.md)。
