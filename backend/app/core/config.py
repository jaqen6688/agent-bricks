"""配置中心：所有环境变量统一在这里读取。

原理：pydantic-settings 会自动把 .env 文件里的变量按名字装进 Settings 对象
（环境变量名不区分大小写，LLM_API_KEY 对应 llm_api_key 字段）。

用法：在任意文件里 `from app.core.config import get_settings` 然后取字段。
@lru_cache 保证全项目只创建一份配置对象。
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM（OpenAI 兼容接口）—— 砖 1 接真实大模型时才会用到
    llm_api_key: str = ""  # 密钥，绝不写进代码，只放 .env
    llm_base_url: str = "https://api.openai.com/v1"  # 换厂商 = 换这个地址
    llm_model: str = "gpt-4o-mini"  # 模型名

    # 数据库（砖 3 记忆、砖 4 RAG 会用到）
    database_url: str = "postgresql://agent:agent@localhost:5432/agent_bricks"

    # CORS：允许哪个前端来源访问（对应 Next.js 默认的 3000 端口）
    frontend_origin: str = "http://localhost:3000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
