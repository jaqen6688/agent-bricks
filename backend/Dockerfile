# 砖 7：backend 容器化
# 构建上下文是 ./backend（docker-compose 里 build: ./backend）
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# 安装 uv（Astral 官方单行安装器）——比裸 pip 快且能复现 pyproject 依赖
RUN pip install --no-cache-dir uv

WORKDIR /app

# 先拷依赖清单并安装（pyproject 不变时这一层命中缓存，省去重复装包）
COPY pyproject.toml ./
RUN uv sync --no-dev --no-cache

# 再拷源码（app/ 是纯业务代码，不含测试与虚拟环境）
COPY app ./app

EXPOSE 8000
# 用 uv run 在隔离环境里起 uvicorn；0.0.0.0 让容器外能访问
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
