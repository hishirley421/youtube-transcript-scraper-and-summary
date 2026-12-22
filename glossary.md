# 术语对照表模板（Glossary Template）

> 本表用于 `SKILL.md` Step 2.5 对照字幕核校与 `check_mode_b.py` 静态体检，保证跨篇、跨系列术语写法一致。用户可按自身垂直领域（AI、金融、工程、生物医药等）自由增删或定制。
> **条目状态标注**：新增条目可在说明栏开头标 `【已确认】`、`【候选】` 或 `【单篇例外】`；经确认后才成为跨篇默认规则。

## 一、通用译法规则

- 高共识技术缩略词保留英文原貌：`Token`、`Agent`、`GPU`、`API`、`Prompt`、`Transformer`、`Scaling Law`、`LLM`。
- 公司 / 产品 / 项目代号保留英文原名：`OpenAI`、`Anthropic`、`Claude`、`Meta`、`DeepMind`、`JEPA`、`AlphaFold`。
- 中文优先用「其他」，不用「其它」。
- 同一段落内，指代同一概念的词语必须前后统一。

## 二、常见易混术语（示例基线）

| 英文 / 概念 | 推荐译法 | 说明 / 避免写法 |
| :--- | :--- | :--- |
| embedding vector | 嵌入向量 | 全篇统一；避免与「嵌入表征」混用 |
| embedding | 嵌入 / 嵌入向量 | 指向量时统一用「嵌入向量」 |
| representation | 表征 | 如「内部表征」「状态表征」；与「嵌入向量」区分 |
| network / encoder | 网络 / 编码器 | encoder 特指输入→嵌入的网络；同段指同一对象保持统一 |
| representation collapse | 表征坍缩 | |
| contrastive learning | 对比学习 | |
| joint embedding | 联合嵌入 | |
| world model | 世界模型 | |
| behavioral cloning | 行为克隆 | |
| intelligence | 讲可交付产品/算力服务时译 **AI**；讲智能能力本身时保留 **智能** | `artificial general intelligence` 固定译「通用人工智能」 |
| superintelligence / superintelligent | 超级智能 | 原片明确说 `superintelligence` 时勿随意替换为 `AGI` |
| FLOPS / FLOPs | **FLOPS** = 每秒浮点运算次数（速率），**FLOPs** = 浮点运算总量 | 芯片算力用 FLOPS，单次任务总量用 FLOPs；若原片讲 Token 吞吐或价格则保留原指标 |
| compute per dollar | 每美元算力（compute per dollar） | 首现括注英文原词，保留原文测量定义与单位 |
| retention（员工 / 用户） | 留存率 | 切勿误译为「流动率」 |
| NVIDIA | 英伟达 | 正文中文名统一，产品型号（NVLink / Blackwell 等）保留英文 |
| steel manning / steel man | 钢人辩护（最强版辩护） | 切勿误译为反义词「稻草人」 |
| Agent Swarms / cluster | **Agent 蜂群**（swarm）、**算力集群 / 集群**（cluster） | 同篇同时出现时避免均译作「集群」造成混淆 |
| stack | 技术栈（technology stack）/ 栈（数据结构 call stack） | 语境区分，技术栈场景避免译作「堆栈」 |
| end effector | 末端执行器 | |
| CEM (cross-entropy method) | 交叉熵方法 | |
| RL / RSI（高频缩写） | 首现写全称+缩写（如 `强化学习（RL）`），后文统一简称 | 避免全篇反复中英切换 |

## 三、模型与架构命名示例（连字符风格统一）

| 统一写法 | 说明 |
| :--- | :--- |
| JEPA | 全称 Joint Embedding Predictive Architecture（联合嵌入预测架构） |
| V-JEPA 2 / VL-JEPA | 保持连字符统一 |
| VLA | 视觉-语言-动作模型（Vision-Language-Action） |
| DINO / DINO V3 | 保持官方大小写 |
| Barlow Twins / VICReg | 保持官方拼写 |
