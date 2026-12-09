# 【AI 网关】配置解析 → 解密 Key → 调用厂商 → 记用量
# 业务只调：gateway.chat / stream_chat / embed
# 解析顺序：指定配置 → 企业默认 → 任一启用 → 平台 .env

from __future__ import annotations  # 延迟解析类型注解

import logging  # 预留日志（当前文件较少使用）
import time  # 统计调用耗时
from collections.abc import AsyncIterator  # 流式返回类型
from typing import Any  # messages / overrides 用任意结构

from sqlalchemy.ext.asyncio import AsyncSession  # 异步会话

from app.ai.base import AINotConfiguredError, ChatResult, ModelType, ProviderSettings  # 抽象类型与错误
from app.ai.crypto import decrypt_api_key  # 库里加密的 API Key 解密
from app.ai.factory import build_provider  # 按厂商名构造具体 Provider
from app.ai.openai_compat import default_base_url  # 各厂商默认 Base URL
from app.core.config import settings  # 平台级 AI_* 环境变量
from app.models.chat import AIModelConfig, AIUsageLog  # 模型配置表、用量日志表
from app.repositories.ai import AIModelConfigRepository, AIUsageLogRepository  # 配置/用量仓储

logger = logging.getLogger(__name__)  # 本模块日志器


def _from_platform(model_type: ModelType) -> ProviderSettings | None:
    # 企业库里没配模型时，回落到服务器 .env 里的 AI_* 配置
    provider = (settings.AI_DEFAULT_PROVIDER or "").strip().lower()  # 默认厂商名
    if not provider:  # 没配厂商
        return None

    if provider == "ollama":  # 本地 Ollama 不需要云端 Key
        return ProviderSettings(
            provider="ollama",
            model=(
                settings.AI_EMBEDDING_MODEL  # 向量模型名
                if model_type == "embedding"
                else settings.AI_DEFAULT_MODEL  # 对话模型名
            ),
            base_url=settings.AI_OLLAMA_BASE_URL,  # 如 http://127.0.0.1:11434
            api_key="",  # Ollama 通常无 Key
        )

    if not settings.AI_CLOUD_API_KEY:  # 云厂商必须有 Key
        return None
    return ProviderSettings(
        provider=provider,
        model=(
            settings.AI_EMBEDDING_MODEL
            if model_type == "embedding"
            else settings.AI_DEFAULT_MODEL
        ),
        base_url=settings.AI_CLOUD_BASE_URL or default_base_url(provider),  # 可覆盖默认端点
        api_key=settings.AI_CLOUD_API_KEY,  # 平台级 Key
    )


def _from_config(config: AIModelConfig) -> ProviderSettings:
    # 把数据库里的企业模型配置转成运行时 ProviderSettings
    provider = config.provider.strip().lower()  # 厂商代码，如 bailian
    return ProviderSettings(
        provider=provider,
        model=config.model_name,  # 具体模型名
        base_url=config.base_url or default_base_url(provider),  # 空则用默认
        api_key=decrypt_api_key(config.api_key_encrypted)  # 解密后才用于请求
        if config.api_key_encrypted
        else "",
        parameters=dict(config.parameters or {}),  # 额外参数（温度等）拷贝一份
    )


async def resolve_settings(
    session: AsyncSession,  # DB 会话
    organization_id: int,  # 当前企业
    *,
    model_type: ModelType = "llm",  # llm / embedding / rerank
    config_id: int | None = None,  # 前端指定某条配置时传入
) -> tuple[ProviderSettings, AIModelConfig | None]:
    # 按优先级解析最终用哪套模型配置
    repo = AIModelConfigRepository(session)  # 配置仓储

    config: AIModelConfig | None = None
    if config_id is not None:  # ① 指定了配置 ID
        config = await repo.get_in_org(organization_id, config_id)  # 必须属于本企业
        if config is None or not config.is_enabled:  # 不存在或已禁用
            raise AINotConfiguredError("指定的模型配置不存在或已禁用")
    else:
        config = await repo.get_default(organization_id, model_type)  # ② 企业默认
        if config is None:
            config = await repo.first_enabled(organization_id, model_type)  # ③ 任一启用

    if config is not None:  # 企业侧找到了
        return _from_config(config), config

    fallback = _from_platform(model_type)  # ④ 平台环境变量
    if fallback is None:  # 全都没有 → 明确报错引导去配置
        label = {
            "llm": "对话",
            "embedding": "向量",
            "rerank": "重排",
        }.get(model_type, model_type)
        raise AINotConfiguredError(
            f"还没有可用的【{label}】模型配置：请在「系统设置 → AI 模型」里新增一条 "
            f"model_type={model_type} 的配置，或在部署环境配置 AI_CLOUD_API_KEY"
        )
    return fallback, None  # 用平台回落；第二项 None 表示不是企业库配置


async def _log_usage(
    session: AsyncSession,
    *,
    organization_id: int,  # 哪个企业的调用
    user_id: int,  # 谁触发的
    config_settings: ProviderSettings,  # 实际用的模型信息
    result: ChatResult | None,  # 非流式成功时有 token 数
    status_value: str,  # success / error
    started_at: float,  # time.perf_counter() 起点
    input_tokens: int | None = None,  # 流式可显式传入
    output_tokens: int | None = None,
) -> None:
    # 写一条 AI 用量审计日志（计费/排查用）
    latency_ms = int((time.perf_counter() - started_at) * 1000)  # 耗时毫秒
    await AIUsageLogRepository(session).add(
        AIUsageLog(
            organization_id=organization_id,
            user_id=user_id,
            model_name=config_settings.model,
            provider=config_settings.provider,
            input_tokens=(
                input_tokens if input_tokens is not None else (result.input_tokens if result else 0)
            ),
            output_tokens=(
                output_tokens
                if output_tokens is not None
                else (result.output_tokens if result else 0)
            ),
            latency_ms=latency_ms,
            status=status_value,
        )
    )


async def chat(
    session: AsyncSession,
    *,
    organization_id: int,
    user_id: int,
    messages: list[dict[str, Any]],  # OpenAI 风格 messages
    config_id: int | None = None,  # 可选：指定模型配置
    **overrides: Any,  # temperature、max_tokens 等
) -> ChatResult:
    # 非流式对话入口
    config_settings, _ = await resolve_settings(  # 解析用哪家模型
        session, organization_id, model_type="llm", config_id=config_id
    )
    provider = build_provider(config_settings)  # 构造具体 Provider 实例
    started_at = time.perf_counter()  # 开始计时
    try:
        result = await provider.chat(messages, **overrides)  # 调厂商 API
    except Exception:
        await _log_usage(  # 失败也记一笔
            session,
            organization_id=organization_id,
            user_id=user_id,
            config_settings=config_settings,
            result=None,
            status_value="error",
            started_at=started_at,
        )
        await session.commit()  # 先提交日志，否则外层异常回滚会丢掉
        raise  # 继续抛给上层
    await _log_usage(  # 成功记用量
        session,
        organization_id=organization_id,
        user_id=user_id,
        config_settings=config_settings,
        result=result,
        status_value="success",
        started_at=started_at,
    )
    return result  # 返回文本与 token 统计


async def stream_chat(
    session: AsyncSession,
    *,
    organization_id: int,
    user_id: int,
    messages: list[dict[str, Any]],
    config_id: int | None = None,
    **overrides: Any,
) -> AsyncIterator[str]:
    # 流式对话：边生成边 yield 字符串片段
    config_settings, _ = await resolve_settings(
        session, organization_id, model_type="llm", config_id=config_id
    )
    provider = build_provider(config_settings)
    started_at = time.perf_counter()
    status_value = "success"  # 默认按成功记；异常时改 error
    try:
        async for text in provider.stream(messages, **overrides):  # 厂商流式接口
            yield text  # 立刻推给上层（再推给前端）
    except Exception:
        status_value = "error"
        raise
    finally:
        input_tokens, output_tokens = provider.last_usage  # 流结束后读用量
        await _log_usage(
            session,
            organization_id=organization_id,
            user_id=user_id,
            config_settings=config_settings,
            result=None,
            status_value=status_value,
            started_at=started_at,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        # 成功/失败都立刻提交用量，避免占用外层长事务；
        # 也避免 SSE 结束后请求 Session 被回收导致日志丢失。
        await session.commit()


async def embed(
    session: AsyncSession, *, organization_id: int, texts: list[str]
) -> list[list[float]]:
    # 批量向量化：知识库入库、问题检索都会调用
    if not texts:  # 空列表直接返回
        return []
    config_settings, _ = await resolve_settings(
        session, organization_id, model_type="embedding"  # 用向量模型，不是对话模型
    )
    provider = build_provider(config_settings)
    batch_size = max(settings.EMBEDDING_BATCH_SIZE, 1)  # 每批最多几条，防超厂商上限
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch_size):  # 按批切片
        vectors.extend(await provider.embed(texts[start : start + batch_size]))  # 追加本批向量
    return vectors  # 与 texts 一一对应的向量列表
