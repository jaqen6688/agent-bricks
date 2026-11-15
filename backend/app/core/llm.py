"""公共 LLM 工厂：全项目唯一创建模型实例的地方。

角色定位：基础设施层。砖 1/砖 2 各自复制了一份 init_chat_model（按"老砖不复用"
原则这没问题），但砖 3 起公共能力进 core/——模型工厂是典型的可复用基础设施
（业务逻辑不复用，基础设施复用，这条边界是砖 3 正式确立的）。

用法：
    from app.core.llm import get_llm
    llm = get_llm()  # 全项目共享同一实例（@lru_cache 单例）

注意：换厂商仍然只改 .env 三行（LLM_API_KEY / LLM_BASE_URL / LLM_MODEL），
本文件几乎不需要动（见下方 DeepSeek 特例）。

DeepSeek 特例（砖 5 踩坑）：模型名以 deepseek 开头时必须走 langchain-deepseek
的 ChatDeepSeek，不能用通用 ChatOpenAI——DeepSeek 思考模式会在回复里附
reasoning_content（非标字段），且要求多轮对话把历史消息的 reasoning_content
原样回传；ChatOpenAI 只认 OpenAI 官方字段，回传时把 reasoning_content 丢掉，
第二次 LLM 调用直接 400（"reasoning_content must be passed back"）。
官方文档原话：指向 DeepSeek 等厂商时请用对应 provider 专用包。
"""

from functools import lru_cache

from langchain.chat_models import init_chat_model

from app.core.config import get_settings


@lru_cache
def get_llm():
    """创建（并缓存）项目唯一的 LLM 实例。

    为什么用 @lru_cache？模型实例本身无状态（历史来自 State，见砖 1），
    全项目共享一份即可；重复创建浪费连接资源，也让"改配置要重启"这件事
    变得不可预期——单例保证配置只在一个地方读一次。
    """
    settings = get_settings()
    provider = "deepseek" if settings.llm_model.startswith("deepseek") else "openai"
    return init_chat_model(
        settings.llm_model,
        model_provider=provider,  # DeepSeek 走专包，其余走 OpenAI 兼容协议
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
    )
