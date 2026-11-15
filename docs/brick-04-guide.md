"""砖 4：RAG（pgvector 检索）—— Agent 能查你上传的文档，还能"知道自己不知道"。

> 自学区在前（自学者按顺序读），授课区垫底（录课用，自学可跳过）。

## 1. 一句话导读

砖 3 的 agent 只有"出厂记忆"（训练数据里见过什么说什么）。你问它"我们课程
的内部代号是什么"，它要么瞎编要么直说不知道——你的课程笔记它一个字都没见过。

砖 4 把知识放进**数据库**而不是模型里：上传文档 → 切块 → 向量化 → pgvector；
agent 遇到"知识库里可能有答案"的问题时，调 `rag_search` 工具查最相似的几块，
带着检索结果回答——回答有事实依据，还能标注来源。查不到就老实说"没有"。

## 2. 心智模型：图书馆 vs 档案柜

- 砖 3 的 checkpointer 是**档案柜**：按 thread_id 存"这组对话聊到哪了"。
- 砖 4 的 documents 表是**图书馆**：存"世界上的资料说了什么"，跟会话无关。

两者并存、互不干扰——这就是"一库三用"的第二用。问"我上次聊了什么"走档案柜
（checkpointer），问"蓝鲸计划是什么"走图书馆（pgvector 向量检索）。

## 3. 一段文档的一生（数据流）

```
上传 course-notes.md
  → chunk_text()        切块：500 字窗口 + 80 字重叠（重叠防句子被拦腰截断）
  → embed_texts()       每块调 DashScope text-embedding-v3 → 1024 维向量
  → insert_chunks()     存 documents 表（vector 列 + HNSW 索引）
用户提问时：
  → 问题也向量化（同一个模型！不同模型的向量空间不通用）
  → search_similar()    余弦距离排序取 top_k
  → rag_search 工具把结果拼成带 [来源: 文件名 | 相似度] 的文本喂回 LLM
```

## 4. 逐文件导读（分级）

| 级别 | 文件 | 干什么 |
|---|---|---|
| ★★★ 必读 | `core/rag.py` | 切分/向量化/入库/检索四个函数，每个都有讲透的注释 |
| ★★★ 必读 | `graphs/brick_04_rag.py` | `make_rag_search` 工厂 + 拒答系统提示词 + `build_graph` 的注入参数 |
| ★★ 建议 | `main.py` | `POST /documents` 上传接口；lifespan 多了 `ensure_documents_table` |
| ★ 了解 | `tests/test_brick_04_rag.py` | 切分纯函数测试 + 假检索命中/未命中两条路径 |

## 5. 本砖最重要的架构取舍：检索挂"工具"还是挂"节点"

| | 工具版（本砖实现） | 节点版（retrieve → generate 固定管线） |
|---|---|---|
| 何时检索 | LLM 自己判断："你好"不查，"课件里怎么说"才查 | 每条消息都查 |
| 可控性 | 依赖 LLM 判断力（提示词约束） | 流程确定，100% 可预期 |
| 成本 | 闲聊零检索开销 | 闲聊也白付一次 embedding + 检索 |
| 前端 | 复用砖 2 工具可视化，引用来源天然可见 | 需要新的 UI 通道展示检索结果 |
| 适合 | 知识库是"可选参考资料" | 知识库是"唯一事实来源"（客服/法务） |

**判断口诀**：检索是"助手查资料"就用工具；检索是"不查不能答"就用节点。
砖 5 之后的多 Agent 场景里，这个选择会变成"给哪个 agent 配这个工具"。

## 6. 动手实验

1. **拒答实验**：问 agent 一个文档外 + 非常识的问题（如"知识库里有没有讲
   量子纠错码的"），观察它调 `rag_search` 后老实说没有——再问"1+1 等于几"
   （常识题），观察它**不检索**直接答。两种行为都是系统提示词约束的。
2. **切分实验**：把 `backend/samples/course-notes.md` 改成一篇 2000 字的长段落重新上传，
   对比 `documents` 表的块数和检索效果（`docker exec agent-bricks-postgres
   psql -U agent -d agent_bricks -c "SELECT chunk_index, length(content) FROM
   documents WHERE filename='xxx'"`）。注意：上传接口不做查重，同一文件重复
   上传会翻倍入库——怎么去重（按内容 hash？按文件名覆盖？）留给你思考。
3. **温度实验**：问一个文档里有但表述模糊的问题，观察检索 score 和回答质量
   ——在 LangSmith trace 里看 rag_search 的入参出参。
4. **节点版改造**（进阶）：把 rag_search 从 tools 列表拿掉，新增 retrieve
   节点插在 agent 前面（`START → retrieve → agent`），体验固定管线的差别。

## 7. 踩坑记录（本砖实测踩到的 5 个）

**① 硅基流动免费模型也要账户有余额**。BAAI/bge-m3 标注免费，但账户余额为 0
时 API 直接 402。换 DashScope 解决（本砖最终方案：text-embedding-v3）。

**② `OpenAIEmbeddings` 对非 OpenAI 供应商必须 `check_embedding_ctx_length=False`**。
默认行为是把文本先 tokenize 成 token id 数组再发送（OpenAI 的省流优化），
DashScope 不认数组格式，报 `contents is neither str nor list of str`。
关掉这个开关就发送原始字符串。

**③ psycopg3 异步 API 三连坑**（都踩了）：
- `AsyncConnection` 没有 `executemany`（同步版才有）→ 要经 `conn.cursor()`
- `await conn.execute(...).fetchall()` 优先级陷阱：await 的是 fetchall()，
  而 execute() 的 coroutine 没被 await → 报 `'coroutine' object has no
  attribute 'fetchall'`。正确写法是先 `cur = await conn.execute(...)` 再
  `rows = await cur.fetchall()`
- `fetchall()` 默认返回 tuple，按列名取值要 `cursor(row_factory=dict_row)`

**④ `UploadFile` 运行时才暴露依赖**：FastAPI 上传接口需要 `python-multipart`，
import 时不报错，第一次请求才炸。装 `uv add python-multipart`。

**⑤ "改了没生效"要怀疑命令链中断**：`ruff check && restart && curl` 里
ruff 失败会让 restart 不执行，curl 打的还是旧进程。链式命令每步都要真跑。

**PS：切分策略没有银弹**。本砖 500 字窗口是最朴素的做法；实测一篇行都很短的
Markdown 切出 10 块平均 21 字——块太碎会稀释语义。业界常用方案（按标题层级、
语义分段、父块检索子块回答）见 FAQ。

## 8. FAQ

**Q：为什么问题和文档要用同一个 embedding 模型？**
向量不是坐标，是"模型的语言"。两个不同模型的向量空间完全不通——用 A 模型
embed 的文档，拿 B 模型 embed 的问题去查，距离毫无意义。

**Q：HNSW 索引是什么？为什么不精确检索？**
精确检索要对全表每行算距离（10 万块 = 10 万次 1024 维点积）。HNSW（分层
可导航小世界图）牺牲一点点召回率换几百倍速度。pgvector 另有 IVFFlat 索引，
HNSW 查询性能更稳、召回更高，建索引慢一点但适合本场景。

**Q：score 多少算"查到了"？**
`1 - 余弦距离`，0~1 之间。bge/v3 系模型同义文本一般在 0.7+，无关内容 0.3
以下。本砖把全部结果都喂给 LLM 并附上分数，让模型自己判断靠不靠谱——
比在代码里写死阈值更稳（阈值应随文档集调）。

**Q：LangChain 的 RecursiveCharacterTextSplitter 和手写的比呢？**
它按分隔符层级（段落 → 句子 → 词）递归切，比我们的纯滑窗更尊重语义边界，
还有按 Markdown 标题切的专用 splitter。生产项目直接用它；教学砖手写 30 行
是为了看清切分在干什么。

## 9. 自查清单（能答上来才算过关）

- [ ] 说得出 RAG 三个字母分别代表什么、解决什么问题
- [ ] chunk 之间为什么要有 overlap？没有会怎样？
- [ ] 问题向量化和文档向量化为什么必须同一个模型？
- [ ] rag_search 查不到时，agent 是怎么"知道"该拒答的？（提示词哪句起作用）
- [ ] 工具版和节点版各自适合什么场景？
- [ ] documents 表和 checkpoints 表为什么能共存于同一个库？

---

## 授课区（录课用）

**课时信息**：第 5 课 · 约 30 分钟 · 前置：砖 3（checkpointer 概念）

**课时大纲**：
1. (3min) 开场：演示"问课程代号，agent 瞎编"——砖 3 的痛点
2. (5min) RAG 概念：图书馆 vs 档案柜；一段文档的一生（数据流图）
3. (8min) 代码走读：chunk_text（重叠的意义）→ embed → HNSW 检索
4. (5min) rag_search 工具工厂 + 拒答提示词；工具 vs 节点取舍
5. (5min) 实测：上传 → 提问带引用 → 文档外拒答 → 记忆协作
6. (4min) 踩坑复盘：供应商兼容性（token id 数组）+ psycopg 异步 API

**演示清单**（录课前跑通一遍）：
- [ ] `curl -X POST :8000/documents -F "file=@backend/samples/course-notes.md"` 返回 chunks 数
- [ ] psql `\d documents` 展示 vector 列和 HNSW 索引注释
- [ ] 提问"内部代号" → 回答带（来源: course-notes.md）
- [ ] 提问"量子纠错码" → 拒答 + 说明检索过程
- [ ] LangSmith trace 展示 rag_search 的入参出参

**录课提示**：切分策略和阈值调优是开放问题，强调"没有银弹，看数据集"。
下一块砖（多 Agent 协作）会把"检索该配给哪个 agent"变成真实的架构决策。
"""
