# 字幕文件命名与存放规范（Transcript Files）

> **调用时机**：用户一次发送多条 YouTube 链接进行批量选题预判（`SKILL.md` 阶段 -1），或从 `transcripts_pending/` 取出待用字幕进入正式制作时加载。

---

## 批量命名规则（多条链接时强制）

同时处理多条视频时，**禁止**共用 `transcript_temp.json`（会互相覆盖）。按以下四步流转：

1. **抓取阶段**：每条视频独立输出为 `transcript_temp_<video_id>.json`，可并行抓取，一律加 `--prefer-free`。
2. **预判交付后重命名**：无论用户是否已拍板，将本批文件全部按视频原标题重命名为 `<视频原标题>.json`（非法路径字符 `/ : |` 替换为 `-` 或空格，不用下划线），不让 `transcript_temp_*.json` 滞留在仓库根目录（JSON 开头自带 `url` 与 `video_id` 字段）。
3. **未选用文件归入 `transcripts_pending/`**：
   - 将暂未选用的 JSON 移入 `transcripts_pending/`（已在 `.gitignore` 中忽略），默认不删除；若用户明确指示删除则直接删除并在日志中一句带过。
   - 同步配一份同名导读 `<视频原标题>.summary.md`，包含四块：① 基本信息表（video_id / URL / 时长与覆盖率 / 抓取日期 / 预判分）；② 一句话定性；③ 章节时间轴地图；④ Highlight 金句与开工前须核对项，便于后续接手无需通读全文。
4. **正式开工归档（Step 3）**：将选定文件从 `transcripts_pending/` 或根目录移入 `output/<中文标题>/` 并重命名为 `transcript.json`（多来源稿命名为 `transcript_<来源>.json`）。

> **防呆铁律**：从 `transcripts_pending/` 取用文件时，务必核对 JSON 内部的 `video_id` 字段，切勿仅凭文件名猜测。
