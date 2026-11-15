# 砖 4 教案：RAG（pgvector 检索）

> 讲师专用教案（导演分镜），指导你照着把第 5 课讲下来。
> 自学版在 [brick-04-guide.md](brick-04-guide.md)。用词约定：全项目统一"砖/砌砖"。

---

## 1. 教案头

| 项 | 内容 |
|---|---|
| 课程序号 | 第 5 课（砖 4） |
| 主题 | RAG——Agent 能查你上传的文档，还能"知道自己不知道" |
| 时长 | 30 分钟（1 节） |
| 前置 | 砖 3（checkpointer 概念） |
| 核心道具 | 文档上传 `/documents`、`rag_search` 工具、LangSmith trace |

**教学目标**（录完课，学员应能）：

1. 说清 RAG 三个字母代表什么、解决什么问题；区分"图书馆"（documents）与"档案柜"（checkpoints）。
2. 说出 chunk 为什么要有 overlap、问题与文档向量化为什么必须同一个模型。
3. 解释 rag_search 查不到时 agent 怎么"知道"该拒答（提示词哪句起作用）。
4. 说出工具版 vs 节点版各自的适用场景。

---

## 2. 重难点地图

| 类型 | 内容 | 来源 |
|---|---|---|
| **教学重点** | 图书馆 vs 档案柜；一段文档的一生（切块→embed→HNSW→检索）；拒答纪律 | 讲义第 2、3 节 |
| **教学难点** | 检索挂"工具"还是"节点"的架构取舍；拒答提示词如何让 agent"知道自己不知道" | 讲义第 5 节 |
| **易错点** | ① 免费模型账户余额为 0 报 402；② `check_embedding_ctx_length=False`；③ psycopg3 异步 API 三连坑；④ UploadFile 缺 python-multipart | 讲义踩坑①-④ |

**讲法策略**：开场"问课程代号，agent 瞎编"制造痛点（砖 3 的痛）；切分策略和阈值是开放问题，强调"没有银弹，看数据集"。为砖 5 埋伏笔——"检索该配给哪个 agent"会变成架构决策。

---

## 3. 课前准备（讲师自查，录课前跑通）

- [ ] 砖 3 完成、Postgres 已起
- [ ] `curl -X POST :8000/documents -F "file=@backend/samples/course-notes.md"` 返回 chunks 数
- [ ] psql `\d documents` 展示 vector 列和 HNSW 索引注释
- [ ] 提问"内部代号"→ 回答带（来源: course-notes.md）
- [ ] 提问"量子纠错码"→ 拒答 + 说明检索过程
- [ ] LangSmith trace 展示 rag_search 入参出参
- [ ] 白板就绪（数据流图 + 工具版/节点版对比表）

---

## 4. 教学流程（逐段脚本·核心）

> 5 要素：**口播** / **动作** / **提问** / **卡点** / **过渡**。

#### 4.1 痛点开场（0-3min）

- **口播**："砖 3 的 agent 有记忆了，但你问它课程内部代号，它照样瞎编——因为它不知道。今天让它能查你上传的文档，而且查不到时会老实说'不知道'。"
- **动作**：演示"问课程代号，agent 瞎编"（砖 3 的痛点重现）。
- **提问**："agent 为什么瞎编？"预期答：它没这份资料、又不会说自己不知道 →"两个都要治：给它资料（RAG）+ 教它拒答。"
- **卡点**：无。
- **过渡**："先建立心智模型。"

#### 4.2 RAG 概念 + 图书馆模型（3-8min）★

- **口播**："砖 3 的 checkpointer 是档案柜，按 thread_id 存'这组对话聊到哪'；砖 4 的 documents 是图书馆，存'世界上的资料说了什么'，跟会话无关。两者并存——这是一库三用的第二用。"
- **动作**：白板画"一段文档的一生"数据流图（板书设计见第 5 节）。
- **提问**："问'我上次聊了什么'走哪？问'蓝鲸计划是什么'走哪？"预期答：前者档案柜、后者图书馆。
- **卡点**：无。
- **过渡**："这段流里每一步都踩过坑，逐个看。"

#### 4.3 代码走读：文档的一生（8-16min）★

- **口播**："上传→切块→embed→存库→检索→喂回。每一步都有讲究。"
- **动作**（编辑器为主）：
  1. `chunk_text()`：500 字窗口 + **80 字重叠**（防句子被拦腰截断）。
  2. `embed_texts()`：DashScope text-embedding-v3 → 1024 维向量（**踩坑①**：硅基流动免费模型余额为 0 报 402，换 DashScope）。
  3. `insert_chunks()`：vector 列 + HNSW 索引（**踩坑②**：`OpenAIEmbeddings` 非 OpenAI 供应商要 `check_embedding_ctx_length=False`，否则报 `contents is neither str nor list of str`）。
  4. `search_similar()`：问题也向量化（**同一个模型！**）、余弦距离 top_k。
- **提问**："问题和文档为什么必须同一个 embedding 模型？"预期答：不同模型的向量空间不通用。
- **卡点（踩坑③）**：psycopg3 异步 API 三连坑——`AsyncConnection` 无 `executemany`（经 cursor）；`await conn.execute(...).fetchall()` 优先级陷阱（先 `cur = await ...` 再 `rows = await cur.fetchall()`）；`fetchall()` 默认 tuple（用 `dict_row`）。
- **过渡**："存好了，怎么让 agent 用它？工具还是节点？"

#### 4.4 工具工厂 + 拒答 + 取舍（16-21min）★

- **口播**："rag_search 做成工具（复用砖 2 可视化），拒答靠提示词。这里有个架构决策：检索挂工具还是挂节点？"
- **动作**（编辑器）：`rag_search` 工具工厂 + 拒答提示词；展示工具版/节点版对比表（板书设计见第 5 节）。
- **提问**：
  - "rag_search 查不到时，agent 怎么知道该拒答？"预期答：提示词里那句"检索结果为空/相似度低就说不知道"起作用。
  - "什么时候该用节点版？"预期答：知识库是唯一事实来源（客服/法务）用节点，可选参考用工具。
- **卡点（踩坑④）**：`UploadFile` 要 `python-multipart`，import 不报错、第一次请求才炸——"录前务必跑通上传接口"。
- **过渡**："实测一遍，看带引用和拒答。"

#### 4.5 实测 + 踩坑复盘（21-30min）

- **口播**："上传→带引用提问→文档外拒答→和记忆协作。"
- **动作**：
  1. `curl -X POST :8000/documents` → chunks 数；psql `\d documents`。
  2. 提问"内部代号"→ 带（来源: course-notes.md）。
  3. 提问"量子纠错码"→ 拒答 + 检索过程。
  4. LangSmith trace 展示 rag_search 入参出参。
- **提问**："回答里的（来源: ...）是怎么带出来的？"预期答：rag_search 把结果拼成带 `[来源: 文件名|相似度]` 的文本喂回 LLM。
- **卡点（踩坑⑤ + PS）**："改了没生效"要怀疑命令链中断（ruff 失败让 restart 不执行）；切分策略没银弹——"实测一篇行短的 Markdown 切出 10 块平均 21 字，块太碎稀释语义"。
- **过渡**："作业 + 预告。"

---

## 5. 板书设计

```
图书馆 vs 档案柜：
  checkpoints（档案柜）= 这组对话聊到哪（按 thread_id）
  documents（图书馆）  = 资料说了什么（跟会话无关）

一段文档的一生：
  上传 → chunk_text(500字窗口+80字重叠) → embed_texts(同模型!1024维)
       → HNSW 检索(余弦 top_k) → rag_search 拼[来源|相似度] → 喂回 LLM

判断口诀：检索是"助手查资料"→工具；"不查不能答"→节点
```

---

## 6. 演示脚本（录课前跑通，按序执行）

| # | 命令 / 操作 | 预期输出 | 讲评要点 |
|---|---|---|---|
| 1 | `curl -X POST :8000/documents -F "file=@backend/samples/course-notes.md"` | chunks 数 | 上传通 |
| 2 | psql `\d documents` | vector 列 + HNSW 索引 | 底层存储可视化 |
| 3 | 问"内部代号" | 带（来源: course-notes.md） | 带引用 |
| 4 | 问"量子纠错码" | 拒答 + 检索过程 | "知道自己不知道" |
| 5 | LangSmith trace | rag_search 入参出参 | 检索过程可观测 |

**排障清单**：① 402 → 换 DashScope 并确认余额；② `contents is neither str nor list of str` → `check_embedding_ctx_length=False`；③ 上传 500 → 装 python-multipart；④ "改了没生效" → 拆开链式命令逐步验证。

---

## 7. 作业与预告

- **作业**：讲义 4 个实验（拒答 / 切分 / 温度 / 节点版改造进阶），自查清单全勾。
- **思考题**：工具版和节点版各自适合什么场景？documents 和 checkpoints 为什么能共存于同一个库？
- **预告**：砖 5 多 Agent 协作——单 agent 挂满工具的问题，"检索该配给哪个 agent"变成真实架构决策。

---

## 8. 录后回写（录完如实填写）

- **实际耗时**：____ 分钟（计划 30）
- **最容易卡住的一点**：____（候选：同模型 / check_embedding_ctx_length / psycopg3 异步 / 拒答提示词）
- **演示翻车或临时发挥**：____（如上传接口首次炸、切分碎块）
- **下次改进**：____
