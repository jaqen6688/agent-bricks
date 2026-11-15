"""配置中心：所有环境变量统一在这里读取。

原理：pydantic-settings 会自动把 .env 文件里的变量按名字装进 Settings 对象
（环境变量名不区分大小写，LLM_API_KEY 对应 llm_api_key 字段）。

⚠ 本文件顶部有一行 load_dotenv()，别删！原因见下：
  .env 里的变量其实有"两条路"要走：
    1. pydantic-settings 读进 Settings 对象 —— 项目自己的配置（LLM_API_KEY 等）
    2. 第三方 SDK 直接读进程环境变量 os.environ —— 比如 LangSmith 的
       LANGSMITH_TRACING / LANGSMITH_API_KEY（它不看 pydantic 的 Settings！）
  pydantic-settings 只管路 1，不管路 2；而 `uv run` 也不会自动加载 .env。
  所以必须用 load_dotenv() 把 .env 写进 os.environ，路 2 的 SDK 才能读到。
  （踩坑实录见砖 3 讲义：不修这行，LANGSMITH_TRACING=true 是个摆设。）

用法：在任意文件里 `from app.core.config import get_settings` 然后取字段。
@lru_cache 保证全项目只创建一份配置对象。
"""

from functools import lru_cache

from dotenv import load_dotenv  # pydantic-settings 自带的依赖，直接复用
from pydantic_settings import BaseSettings, SettingsConfigDict

# 把 backend/.env 写进 os.environ（幂等：已存在的环境变量不会被覆盖）
load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM（OpenAI 兼容接口）—— 砖 1 接真实大模型时才会用到
    llm_api_key: str = ""  # 密钥，绝不写进代码，只放 .env
    llm_base_url: str = "https://api.openai.com/v1"  # 换厂商 = 换这个地址
    llm_model: str = "gpt-4o-mini"  # 模型名

    # 数据库（砖 3 记忆、砖 4 RAG 会用到）
    database_url: str = "postgresql://agent:agent@localhost:5432/agent_bricks"

    # Embedding（砖 4 RAG）：DeepSeek 没有 embedding 接口，默认走阿里 DashScope
    # 的 text-embedding-v3（1024 维，OpenAI 兼容模式）。换供应商 = 改三项配置
    embedding_api_key: str = ""
    embedding_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    embedding_model: str = "text-embedding-v3"

    # CORS：允许哪个前端来源访问（对应 Next.js 默认的 3000 端口）
    frontend_origin: str = "http://localhost:3000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
