"""数据库层：Postgres 连接池 + LangGraph 记忆存档器（checkpointer）。

角色定位：基础设施层。砖 3 的"记忆"本质是——把对话状态（State 快照）存进
Postgres，服务重启后还能按 thread_id 读回来。

两个核心概念（本砖最重要的区分）：
  checkpointer —— "会话记忆"：按 thread_id 保存/恢复对话历史（本文件的主角）
  store        —— "长期记忆"：跨 thread 的知识库（砖 4+ 再接触）

用法：不要在模块顶层直接建连接池（异步资源要跟应用生命周期绑定），
在 main.py 的 lifespan 里调用 create_pool_and_checkpointer()，
用完在 lifespan 退出时 close。
"""

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool

from app.core.config import get_settings

# 给 setup() 自动建的 4 张表补数据库注释（COMMENT ON）。
# 为什么在代码里做：这批表是 LangGraph 官方 setup() 自动建的，官方不带注释，
# 数据库探查时（\dt / \d 表名）只能看到光秃秃的列名。表结构是官方 schema，
# 我们不动它，只加"说明书"——COMMENT 幂等，重复执行无副作用。
# 注意执行时机：必须放在 setup() 之后（表还不存在时 COMMENT 会报错）。
_TABLE_COMMENTS = """
COMMENT ON TABLE checkpoints IS 'LangGraph 记忆：State 快照索引。每个超级步一行，thread_id+checkpoint_id 定位，checkpoint/metadata 是 jsonb';
COMMENT ON TABLE checkpoint_blobs IS 'LangGraph 记忆：按 State 通道分块存实际数据。blob 是 msgpack 序列化的 bytea（messages/__start__ 等 channel），恢复成 LangChain 消息对象靠它';
COMMENT ON TABLE checkpoint_writes IS 'LangGraph 记忆：超级步进行中的写入暂存（未提交的中间态）。interrupt 恢复与失败重放依赖此表';
COMMENT ON TABLE checkpoint_migrations IS 'LangGraph 记忆：setup() 建表脚本的版本号（v0~v9），幂等判断依据';
COMMENT ON COLUMN checkpoints.thread_id IS '会话 ID（前端受控 threadId，AG-UI input.thread_id 映射而来）';
COMMENT ON COLUMN checkpoints.checkpoint_ns IS 'checkpoint 命名空间（子图隔离用，主图恒为空串）';
COMMENT ON COLUMN checkpoints.metadata IS 'jsonb：source=input/loop/interrupt、step 步号、writes（本步写入摘要）';
COMMENT ON COLUMN checkpoint_blobs.channel IS 'State 通道名：__start__=入口输入，messages=对话历史（add_messages reducer 的值）';
COMMENT ON COLUMN checkpoint_writes.channel IS '同 blobs 的 channel；另有 branch:to:xxx 路由占位（blob 为空）';
COMMENT ON COLUMN checkpoint_writes.task_id IS '执行写入的节点任务 ID（对应 LangGraph 的 PULLED/ALLOW 等写入类别）';
"""


async def create_pool_and_checkpointer() -> tuple[AsyncConnectionPool, AsyncPostgresSaver]:
    """创建连接池和 Postgres checkpointer（本砖的记忆存档器）。

    AsyncPostgresSaver 第一次启动需要 setup() 建表（checkpoints / checkpoint_blobs /
    checkpoint_writes 三张表）——建表是幂等的，重复跑无副作用，所以每次启动都执行。

    返回 (连接池, checkpointer)：池子要留着（lifespan 退出时 close），
    checkpointer 传给 graph.compile(checkpointer=...)。
    """
    settings = get_settings()

    # 连接池：复用 TCP 连接，避免每次读写记忆都新建数据库连接
    # kwargs={"autocommit": True} 是必须的：setup() 建表语句里有 CREATE INDEX
    # CONCURRENTLY，Postgres 不允许它跑在事务块里（不开 autocommit 启动直接崩，
    # 这个坑官方文档的示例里有，自己写必踩）
    pool = AsyncConnectionPool(
        conninfo=settings.database_url,
        min_size=2,   # 平时保持 2 条连接待命
        max_size=10,  # 并发请求最多借用 10 条
        open=False,   # 不在构造函数里自动连，显式 await open() 便于出错时看清原因
        kwargs={"autocommit": True},
    )
    await pool.open()

    checkpointer = AsyncPostgresSaver(pool)
    await checkpointer.setup()  # 建表（幂等）

    # 给官方表补注释（见上方 _TABLE_COMMENTS 的说明）——autocommit 模式下逐句执行
    async with pool.connection() as conn:
        for statement in _TABLE_COMMENTS.strip().split(";\n"):
            await conn.execute(statement)

    return pool, checkpointer


async def list_threads_summary(checkpointer: AsyncPostgresSaver, limit: int = 100) -> list[dict]:
    """扫描所有 thread，返回 [{thread_id, message_count}]（最新在前）。

    实现说明：checkpointer.alist(None) 会跨 thread 列出所有存档点（按时间倒序），
    每个 thread 只取第一个（最新）存档点，从 State 里数消息条数。
    这就是"前端热身"要的后端字段——不查裸 SQL，直接用 checkpointer 的公开 API。
    """
    seen: dict[str, int] = {}
    async for checkpoint_tuple in checkpointer.alist(None, limit=limit * 10):
        thread_id = checkpoint_tuple.config["configurable"]["thread_id"]
        if thread_id in seen:
            continue  # 每个 thread 只看最新的那个存档点
        messages = checkpoint_tuple.checkpoint["channel_values"].get("messages", [])
        seen[thread_id] = len(messages)
        if len(seen) >= limit:
            break

    return [
        {"thread_id": tid, "message_count": count}
        for tid, count in seen.items()
    ]
