"""RAG 基础设施：文档切分 → embedding → pgvector 入库/检索。

角色定位：砖 4 的核心基础设施，放在 core/（可复用、跟具体 graph 无关）。
"把文档变成可检索的向量"这件事，跟"agent 怎么用检索结果"是两件独立的事——
本文件只管前者；后者在 brick_04_rag.py（检索注册成 @tool）。

RAG 数据流（一段文档的一生）：
  上传 Markdown/TXT
    → chunk_text()      切分成 500 字左右的块（块间有重叠，防句子被拦腰截断）
    → embed_texts()     每块调 embedding 模型变成 1024 维向量
    → insert_chunks()   存进 documents 表（pgvector 的 vector 列 + HNSW 索引）
  用户提问时：
    → embed_texts([问题])   问题也变成向量
    → search_similar()      pgvector 算余弦距离，取最相近的 top_k 块
    → 检索结果喂给 LLM      由 brick_04_rag.py 的 @tool 完成

为什么 embedding 模型和 LLM 模型分开配置？
  DeepSeek 只管对话，没有 embedding 接口——本砖用阿里 DashScope 的
  text-embedding-v3（OpenAI 兼容模式）。三家厂商三组环境变量，换供应商只改 .env。
"""

import uuid
from datetime import datetime

from langchain_openai import OpenAIEmbeddings
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.core.config import get_settings

# bge-m3 的输出维度是 1024。换 embedding 模型必须同步改这里 + 重建表
# （维度写死在列定义里，改模型 = DROP TABLE 重新上传）。
EMBEDDING_DIM = 1024


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    """把长文本切分成相近长度的块（chunking）。

    策略（最简单的固定窗口切分，够教学用）：
      1. 先按空行分段落——Markdown 的段落边界就是语义边界
      2. 短段落直接保留；长段落按 chunk_size 硬切，相邻块重叠 overlap 字
         （重叠的作用：关键句子恰好压在切分线上时，两块里至少有一块是完整的）

    为什么不用 LangChain 的 RecursiveCharacterTextSplitter？
    教学砖自己手写 30 行，把"切分在做什么"摊开看清楚；讲义 FAQ 里给了对比。
    """
    chunks: list[str] = []
    # split("\n\n") 按空行分段；strip() 去掉段落首尾空白，过滤纯空段落
    for para in (p.strip() for p in text.split("\n\n")):
        if not para:
            continue
        if len(para) <= chunk_size:
            chunks.append(para)  # 短段落：一段就是一块
            continue
        # 长段落：滑动窗口硬切。step = chunk_size - overlap
        step = chunk_size - overlap
        for start in range(0, len(para), step):
            chunks.append(para[start : start + chunk_size])
    return chunks


def get_embeddings() -> OpenAIEmbeddings:
    """embedding 客户端（和 LLM 的 init_chat_model 同款思路：OpenAI 兼容接口换供应商）。

    check_embedding_ctx_length=False 是对接非 OpenAI 供应商的关键开关：
    默认行为是先把文本 tokenize 成 token id 数组再发送（OpenAI 专用优化，
    省 token 计量），DashScope 等兼容服务不认数组格式，会报
    "contents is neither str nor list of str"——关掉它就发送原始字符串。
    """
    settings = get_settings()
    return OpenAIEmbeddings(
        model=settings.embedding_model,
        base_url=settings.embedding_base_url,
        api_key=settings.embedding_api_key,
        check_embedding_ctx_length=False,
    )


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量把文本变成向量。OpenAIEmbeddings.aembed_documents 内部会分批请求。"""
    if not texts:
        return []
    return await get_embeddings().aembed_documents(texts)


async def ensure_documents_table(pool: AsyncConnectionPool) -> None:
    """建 documents 表 + HNSW 索引（幂等，应用启动时执行）。

    和 checkpoints 那 4 张官方表并存、互不干扰——"一库三用"里的第二用：
    checkpointer 管会话记忆，这张表管知识库向量。

    HNSW 是 pgvector 支持的近似最近邻（ANN）索引，比全表扫描快几个数量级；
    vector_cosine_ops 指定用余弦距离排序（文本相似度的惯用度量）。
    """
    async with pool.connection() as conn:
        await conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS documents (
                id          uuid PRIMARY KEY,
                filename    text NOT NULL,
                chunk_index int  NOT NULL,
                content     text NOT NULL,
                embedding   vector({EMBEDDING_DIM}) NOT NULL,
                created_at  timestamptz NOT NULL DEFAULT now()
            )
            """
        )
        await conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_documents_embedding
            ON documents USING hnsw (embedding vector_cosine_ops)
            """
        )


async def insert_chunks(
    pool: AsyncConnectionPool, filename: str, chunks: list[str], embeddings: list[list[float]]
) -> int:
    """把一个文档的所有块（含向量）写入 documents 表，返回写入条数。

    用 executemany 批量插入——N 块一次往返比 N 次单独 execute 快得多。
    """
    rows = [
        (str(uuid.uuid4()), filename, i, chunk, embedding)
        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings, strict=True))
    ]
    async with (
        pool.connection() as conn,  # asynccontextmanager 组合写法（SIM117 合并）
        conn.cursor() as cur,
    ):
        # 注意：AsyncConnection 没有 executemany（那是同步版的 API），
        # 异步版要经由 cursor 调用——psycopg3 的常见小坑
        await cur.executemany(
            """
            INSERT INTO documents (id, filename, chunk_index, content, embedding)
            VALUES (%s, %s, %s, %s, %s)
            """,
            rows,
        )
    return len(rows)


async def search_similar(
    pool: AsyncConnectionPool, query_embedding: list[float], top_k: int = 4
) -> list[dict]:
    """向量检索：返回与问题最相近的 top_k 个文档块。

    <=> 是 pgvector 的余弦距离操作符（0 = 完全相同，越大越不像），
    排序后 LIMIT top_k 就是最简单的"相似度检索"。
    返回 [{filename, content, chunk_index, score}]，score 是归一化相似度
    （1 - 距离，越大越相似），方便 LLM 和人眼判断"这个结果靠不靠谱"。
    """
    async with (
        pool.connection() as conn,  # asynccontextmanager 组合写法（SIM117 合并）
        conn.cursor(row_factory=dict_row) as cur,  # dict_row：fetchall 返回 dict 而非 tuple
    ):
        # psycopg3 异步 API：execute 返回 coroutine，要先 await 拿到 cursor，
        # 再 await fetchall——写成 await conn.execute(...).fetchall() 会报
        # "'coroutine' object has no attribute 'fetchall'"（优先级陷阱）
        await cur.execute(
            """
            SELECT filename, chunk_index, content,
                   1 - (embedding <=> %s::vector) AS score
            FROM documents
            ORDER BY embedding <=> %s::vector
            LIMIT %s
            """,
            (str(query_embedding), str(query_embedding), top_k),
        )
        rows = await cur.fetchall()
    return [
        {
            "filename": r["filename"],
            "chunk_index": r["chunk_index"],
            "content": r["content"],
            "score": round(float(r["score"]), 4),
        }
        for r in rows
    ]


async def ingest_document(pool: AsyncConnectionPool, filename: str, text: str) -> dict:
    """完整文档管道：切分 → 向量化 → 入库（上传接口一行调用搞定）。

    返回 {filename, chunks}，chunks 是切分出的块数（给上传接口回显用）。
    """
    chunks = chunk_text(text)
    if not chunks:
        return {"filename": filename, "chunks": 0}
    embeddings = await embed_texts(chunks)
    await insert_chunks(pool, filename, chunks, embeddings)
    return {"filename": filename, "chunks": len(chunks), "ingested_at": datetime.now().isoformat(timespec="seconds")}
