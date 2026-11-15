"""砖 7 集成测试：FastAPI API 层（需 Postgres 运行）。

验证"装配是否正确"——lifespan 能否连上库、端点是否注册、checkpointer 是否可读。
- GET /health
- GET /threads（读 checkpointer 里的会话列表）

跑前需 `docker compose up -d`（至少 postgres）。Postgres 不可用时自动跳过，
避免本地无库时阻塞其他单测。

注：本文件用 FastAPI TestClient 触发完整 lifespan（建连接池/建表/组装全部 graph），
所以它比各砖的 graph 单测更"重"，放在砖 7 统一补齐"集成测试"这条线。
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    # 触发完整应用生命周期（含连库/建表）。Postgres 不可达则跳过本模块测试。
    try:
        with TestClient(app) as c:
            yield c
    except Exception as e:  # noqa: BLE001 - 集成测试对环境有依赖，缺失时跳过而非失败
        pytest.skip(f"集成测试需要 Postgres 运行：{e}")


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_threads_endpoint(client):
    r = client.get("/threads")
    assert r.status_code == 200
    # /threads 返回 {"threads": [...]} 结构（砖 3：读 checkpointer 里的会话摘要）
    body = r.json()
    assert "threads" in body and isinstance(body["threads"], list)
