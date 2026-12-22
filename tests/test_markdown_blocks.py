"""Markdown → Notion blocks 转换与封面去重的回归测试。"""
from _bootstrap import check

import notion_upload as nu

MD = """---
tags:
  - 对话访谈
---

# 某主题示例

## 封面 Prompt

```text
A minimal editorial cover, muted palette,
no text, 16:9
```

## 正文

这里提到 [[Agent架构]] 和 [[HarnessEngineering|harness]]，还有 **加粗金句** 与 `inline_code`。
详见 [官方文档](https://example.com/docs)、[Wiki](https://en.wikipedia.org/wiki/Python_(programming_language)) 与 [本地文档](./SKILL.md)。
💡 紧邻段落的说人话保底句

📍 本文路线：开场 → 论证 → 落点
继续写在下一行的路线说明

> 💡 多行灰框第一行
> 多行灰框第二行

> 🔍 名词解释 · JEPA：一种预测性架构。

![封面图](https://img.youtube.com/vi/abcdefghijk/maxresdefault.jpg)

![本地占位](./cover.png)

| 维度 | 参考 |
| --- | --- |
| 传播度 | [[HarnessEngineering|harness]] |

> 引用第一行
>
> 引用第二行，含 **加粗**。

- 列表项含 [[双链]]
"""


def _flat(block):
    key = block["type"]
    return "".join(r["text"]["content"] for r in block.get(key, {}).get("rich_text", []))


def test_block_conversion():
    title, blocks = nu.parse_markdown(MD)
    types = [b["type"] for b in blocks]
    check(title == "某主题示例", "第一个 H1 作为页面标题", title)

    code = [b for b in blocks if b["type"] == "code"]
    check(len(code) == 1 and "A minimal editorial cover" in _flat(code[0])
          and "```" not in _flat(code[0]) and code[0]["code"]["language"] == "plain text",
          "围栏代码块 → Notion code block", types)

    ext = [b for b in blocks if b["type"] == "image" and b["image"]["type"] == "external"]
    check(len(ext) == 1 and ext[0]["image"]["external"]["url"].startswith("https://img.youtube.com"),
          "http(s) 图片 → external image block")

    local = [b for b in blocks if nu.is_local_image(b)]
    check(len(local) == 1 and local[0]["image"][nu.LOCAL_IMAGE_TYPE]["path"] == "./cover.png",
          "本地路径图片留为内部占位块", local)

    body = [b for b in blocks if b["type"] == "paragraph" and "Agent" in _flat(b)][0]
    text = _flat(body)
    check("[[" not in text and "Agent架构" in text and "harness" in text
          and "HarnessEngineering" not in text,
          "[[双链]] 剥掉方括号、只留显示文字", text[:60])
    check("说人话保底句" not in text,
          "紧邻普通段落的 💡 callout 不被吞并进段落", text)

    anns = [(r["text"]["content"], r.get("annotations"), r["text"].get("link"))
            for r in body["paragraph"]["rich_text"]]
    check(("加粗金句", {"bold": True}, None) in anns and ("inline_code", {"code": True}, None) in anns,
          "加粗 / 行内代码带上正确注解")

    urls = [r["text"]["link"]["url"] for r in body["paragraph"]["rich_text"] if r["text"].get("link")]
    check(urls == [
        "https://example.com/docs",
        "https://en.wikipedia.org/wiki/Python_(programming_language)",
    ], "支持含括号 Wikipedia URL，且相对链接 ./SKILL.md 降级纯文本不传给 Notion 触发 400", urls)
    check("本地文档" in text, "相对链接保留可读标签文本", text)

    # 表格：含 [[A|B]] 双链不劈列
    tables = [b for b in blocks if b["type"] == "table"]
    check(len(tables) == 1, "Markdown 表格 → 单个 Notion table 块", len(tables))
    tb = tables[0]["table"]
    cells = [["".join(c["text"]["content"] for c in cell) for cell in r["table_row"]["cells"]]
             for r in tb["children"]]
    check(tb["table_width"] == 2 and cells == [["维度", "参考"], ["传播度", "harness"]],
          "表格内 [[A|B]] 不被 '|' 劈成多余列", (tb["table_width"], cells))

    # 多行引用合并为单个 quote 块，裸 '>' 不退化成字面段落
    quotes = [b for b in blocks if b["type"] == "quote"]
    check(len(quotes) == 1 and "引用第一行" in _flat(quotes[0]) and "引用第二行" in _flat(quotes[0]),
          "连续多行 '>'（含裸 '>'）合并为一个 quote 块", [_flat(q) for q in quotes])


def test_callouts():
    _, blocks = nu.parse_markdown(MD)
    callouts = [b for b in blocks if b["type"] == "callout"]
    icons = [b["callout"]["icon"]["emoji"] for b in callouts]
    check(icons == ["💡", "📍", "💡", "🔍"],
          "紧邻段落 💡 + 📍 + 多行 > 💡 + > 🔍 全部转为对应 callout", icons)
    check("多行灰框第一行" in _flat(callouts[2]) and "多行灰框第二行" in _flat(callouts[2]),
          "多行 '> 💡' 合并进同一个 callout 而不被拆成 quote", _flat(callouts[2]))


def test_cover_dedup_and_live_url():
    _, blocks_with_cover = nu.parse_markdown(MD)
    before = len(blocks_with_cover)
    nu.ensure_cover_image(blocks_with_cover, "https://www.youtube.com/live/abcdefghijk")
    check(len(blocks_with_cover) == before,
          "正文已含同视频缩略图时不再重复插入顶部封面", (before, len(blocks_with_cover)))

    blocks_no_cover = [nu.paragraph_block("正文")]
    nu.ensure_cover_image(blocks_no_cover, "https://www.youtube.com/live/xyz98765432")
    check(
        len(blocks_no_cover) == 2
        and blocks_no_cover[0]["type"] == "image"
        and "xyz98765432" in blocks_no_cover[0]["image"]["external"]["url"],
        "支持 /live/ 链接并在缺少封面时插入顶部缩略图",
        blocks_no_cover[0],
    )


def test_length_guard():
    _, blocks = nu.parse_markdown("开头 **" + "甲" * 2500 + "** 结尾")
    items = blocks[0]["paragraph"]["rich_text"]
    bolds = [r for r in items if r.get("annotations", {}).get("bold")]
    check(len(bolds) == 2 and all(len(r["text"]["content"]) <= 2000 for r in items)
          and "".join(r["text"]["content"] for r in bolds) == "甲" * 2500,
          "超 2000 字符按片切分，加粗跨片不丢失")

    _, qb = nu.parse_markdown("> " + "乙" * 4100)
    qitems = qb[0]["quote"]["rich_text"]
    check(len(qitems) == 3 and all(len(r["text"]["content"]) <= 2000 for r in qitems),
          "引用块同受 2000 字符保护")


def test_lists():
    _, blocks = nu.parse_markdown("- 甲\n- 乙\n\n1. **一号判断。** 展开\n\n2. 二号判断")
    types = [b["type"] for b in blocks]
    check(types == ["bulleted_list_item", "bulleted_list_item",
                    "numbered_list_item", "numbered_list_item"],
          "有序列表 → numbered_list_item", types)
    check(_flat(blocks[2]).startswith("一号判断") and "1." not in _flat(blocks[2]),
          "编号数字不重复写进正文", _flat(blocks[2]))


def test_heading_clamp():
    _, blocks = nu.parse_markdown("#### 四级标题\n\n##### 五级标题")
    types = [b["type"] for b in blocks]
    check(types == ["heading_3", "heading_3"],
          "H4/H5 自动降级为 heading_3", types)


def main():
    print("── Markdown → Notion blocks ──")
    test_block_conversion()
    test_callouts()
    test_cover_dedup_and_live_url()
    test_length_guard()
    test_lists()
    test_heading_clamp()


if __name__ == "__main__":
    main()
