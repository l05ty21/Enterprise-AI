"""【AI 网关 · 业务层】模型配置 CRUD + 对话（可挂知识库 RAG）。

RAG 挂接重点看：
  _with_rag → KnowledgeService.build_context → 把资料塞进 system
  chat / stream_chat → 再调 gateway.chat / stream_chat

配置管理：API Key 加密入库，列表只回显脱敏后的 key。
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai import gateway
from app.ai.crypto import encrypt_api_key, mask_api_key
from app.ai.openai_compat import DEFAULT_BASE_URLS
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.chat import AIModelConfig, ChatMessage, Conversation
from app.repositories.ai import AIModelConfigRepository, AIUsageLogRepository
from app.repositories.conversation import ChatMessageRepository, ConversationRepository
from app.schemas.ai import (
    AIModelConfigCreate,
    AIModelConfigRead,
    AIModelConfigUpdate,
    AIUsageSummary,
    ChatRequest,
    ChatResponse,
    ProviderOption,
)
from app.schemas.knowledge import Citation
from app.services.knowledge import KnowledgeService

PROVIDER_LABELS: list[tuple[str, str, str, bool]] = [
    ("bailian", "阿里云百炼", "qwen-plus", True),
    ("deepseek", "DeepSeek", "deepseek-chat", True),
    ("siliconflow", "硅基流动", "deepseek-ai/DeepSeek-V3", True),
    ("zhipu", "智谱 GLM", "glm-4-plus", True),
    ("openai", "OpenAI", "gpt-4o-mini", True),
    ("ollama", "本地 Ollama", "qwen2.5:7b", False),
]


class AIService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.configs = AIModelConfigRepository(session)
        self.usage_logs = AIUsageLogRepository(session)
        self.conversations = ConversationRepository(session)
        self.chat_messages = ChatMessageRepository(session)

    # ---------------------------------------------------------------- 工具
    @staticmethod
    def _to_read(config: AIModelConfig) -> AIModelConfigRead:
        masked = None
        if config.api_key_encrypted:
            # 解密只为回显首尾 4 位，绝不返回完整 Key
            from app.ai.crypto import decrypt_api_key

            masked = mask_api_key(decrypt_api_key(config.api_key_encrypted))
        return AIModelConfigRead(
            id=config.id,
            organization_id=config.organization_id,
            model_name=config.model_name,
            provider=config.provider,
            model_type=config.model_type,
            base_url=config.base_url,
            api_key_masked=masked,
            has_api_key=bool(config.api_key_encrypted),
            is_default=config.is_default,
            is_enabled=config.is_enabled,
            parameters=config.parameters,
            created_at=config.created_at,
        )

    @staticmethod
    def providers() -> list[ProviderOption]:
        return [
            ProviderOption(
                provider=code,
                label=label,
                base_url=DEFAULT_BASE_URLS.get(code, ""),
                default_model=model,
                requires_api_key=needs_key,
            )
            for code, label, model, needs_key in PROVIDER_LABELS
        ]

    # ---------------------------------------------------------------- 配置
    async def list_configs(self, organization_id: int) -> list[AIModelConfigRead]:
        return [self._to_read(c) for c in await self.configs.list_in_org(organization_id)]

    async def get_config(self, organization_id: int, config_id: int) -> AIModelConfigRead:
        config = await self.configs.get_in_org(organization_id, config_id)
        if config is None:
            raise NotFoundError("模型配置不存在")
        return self._to_read(config)

    async def create_config(
        self, organization_id: int, payload: AIModelConfigCreate
    ) -> AIModelConfigRead:
        if await self.configs.model_name_exists(
            organization_id, payload.model_name, payload.model_type
        ):
            raise ConflictError("同类型下已存在同名模型配置")

        config = AIModelConfig(
            organization_id=organization_id,
            model_name=payload.model_name,
            provider=payload.provider,
            model_type=payload.model_type,
            base_url=payload.base_url,
            api_key_encrypted=encrypt_api_key(payload.api_key) if payload.api_key else None,
            is_default=payload.is_default,
            is_enabled=payload.is_enabled,
            parameters=payload.parameters,
        )
        if payload.is_default:
            await self.configs.clear_default(organization_id, payload.model_type)
        await self.configs.add(config)
        await self.session.commit()
        # created_at 是 server_default，commit 后属性已过期，
        # 不 refresh 就读取会触发同步 IO（async 下报 MissingGreenlet）
        await self.session.refresh(config)
        return self._to_read(config)

    async def update_config(
        self, organization_id: int, config_id: int, payload: AIModelConfigUpdate
    ) -> AIModelConfigRead:
        config = await self.configs.get_in_org(organization_id, config_id)
        if config is None:
            raise NotFoundError("模型配置不存在")

        data = payload.model_dump(exclude_unset=True)

        new_name = data.get("model_name")
        if new_name and new_name != config.model_name:
            if await self.configs.model_name_exists(
                organization_id, new_name, config.model_type, exclude_id=config.id
            ):
                raise ConflictError("同类型下已存在同名模型配置")

        if "api_key" in data:
            api_key = data.pop("api_key")
            config.api_key_encrypted = encrypt_api_key(api_key) if api_key else None

        if data.get("is_default"):
            await self.configs.clear_default(
                organization_id, config.model_type, exclude_id=config.id
            )

        for field, value in data.items():
            setattr(config, field, value)

        await self.session.commit()
        await self.session.refresh(config)
        return self._to_read(config)

    async def delete_config(self, organization_id: int, config_id: int) -> None:
        config = await self.configs.get_in_org(organization_id, config_id)
        if config is None:
            raise NotFoundError("模型配置不存在")
        await self.configs.delete(config)
        await self.session.commit()

    # ---------------------------------------------------------------- 对话
    TITLE_MAX_LEN = 40

    @staticmethod
    def _title_from_text(text: str) -> str:
        cleaned = " ".join(text.strip().split())
        if not cleaned:
            return "新对话"
        if len(cleaned) <= AIService.TITLE_MAX_LEN:
            return cleaned
        return cleaned[: AIService.TITLE_MAX_LEN].rstrip() + "…"

    @staticmethod
    def _last_user_content(payload: ChatRequest) -> str:
        for item in reversed(payload.messages):
            if item.role == "user" and item.content.strip():
                return item.content.strip()
        raise BadRequestError("至少需要一条用户消息")

    async def _ensure_conversation(
        self,
        organization_id: int,
        user_id: int,
        payload: ChatRequest,
        *,
        user_content: str,
    ) -> Conversation:
        if payload.conversation_id is not None:
            conversation = await self.conversations.get_for_user(
                organization_id, user_id, payload.conversation_id
            )
            if conversation is None:
                raise NotFoundError("会话不存在")
            return conversation

        conversation = Conversation(
            organization_id=organization_id,
            user_id=user_id,
            title=self._title_from_text(user_content),
            conversation_type="chat",
        )
        await self.conversations.add(conversation)
        await self.session.flush()
        return conversation

    async def _history_messages(self, conversation_id: int) -> list[dict[str, Any]]:
        """从数据库加载历史，作为上下文记忆。"""
        rows = await self.chat_messages.list_by_conversation(conversation_id)
        items: list[dict[str, Any]] = []
        for row in rows:
            if row.role not in {"user", "assistant", "system"}:
                continue
            if not row.content:
                continue
            items.append({"role": row.role, "content": row.content})
        return items

    def _build_messages(
        self,
        payload: ChatRequest,
        history: list[dict[str, Any]],
        user_content: str,
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        if payload.system_prompt:
            messages.append({"role": "system", "content": payload.system_prompt})
        if history:
            messages.extend(history)
            messages.append({"role": "user", "content": user_content})
        else:
            # 新会话：用前端传来的完整多轮（含 assistant），保证首轮也能带上下文
            for item in payload.messages:
                if item.role in {"user", "assistant", "system"} and item.content.strip():
                    messages.append({"role": item.role, "content": item.content})
        if not any(item["role"] == "user" for item in messages):
            raise BadRequestError("消息不能为空")
        return messages

    async def _persist_user_message(
        self, conversation: Conversation, content: str
    ) -> None:
        if conversation.id is None:
            await self.session.flush()
        await self.chat_messages.add(
            ChatMessage(
                conversation_id=conversation.id,
                role="user",
                content=content,
            )
        )
        if not conversation.title or conversation.title == "新对话":
            conversation.title = self._title_from_text(content)
        await self.conversations.touch(conversation.id)

    async def _persist_assistant_message(
        self,
        conversation_id: int,
        content: str,
        *,
        model_name: str | None = None,
        citations: list[Citation] | None = None,
        session: AsyncSession | None = None,
    ) -> None:
        db = session or self.session
        messages = ChatMessageRepository(db)
        conversations = ConversationRepository(db)
        references = None
        if citations:
            references = [item.model_dump() for item in citations]
        await messages.add(
            ChatMessage(
                conversation_id=conversation_id,
                role="assistant",
                content=content,
                model_name=model_name,
                references_json=references,
            )
        )
        await conversations.touch(conversation_id)

    async def _commit_turn_start(
        self, conversation: Conversation, user_content: str
    ) -> int:
        """先落库会话 + 用户消息并 commit。

        流式 SSE 跨时长请求时，必须在开流前把父行提交掉，
        否则后续写 chat_messages 会触发外键 1452。
        """
        await self.session.flush()
        if conversation.id is None:
            raise BadRequestError("会话创建失败")
        await self._persist_user_message(conversation, user_content)
        await self.session.commit()
        return conversation.id

    async def _ensure_conversation_row(
        self,
        session: AsyncSession,
        *,
        conversation_id: int,
        organization_id: int,
        user_id: int,
        title: str,
    ) -> None:
        """保存助手消息前确认父会话存在；若事务曾丢失则按原 id 补回。"""
        existing = await session.get(Conversation, conversation_id)
        if existing is not None:
            return
        session.add(
            Conversation(
                id=conversation_id,
                organization_id=organization_id,
                user_id=user_id,
                title=title or "新对话",
                conversation_type="chat",
            )
        )
        await session.flush()

    async def _bound_session_factory(self) -> async_sessionmaker[AsyncSession]:
        """基于当前请求连接的 AsyncEngine 建短会话（测试 SQLite / 生产 MySQL 都正确）。"""
        # AsyncSession.get_bind() 返回的是同步 Engine，不能直接给 async_sessionmaker
        connection = await self.session.connection()
        return async_sessionmaker(
            bind=connection.engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    async def _save_assistant_turn(
        self,
        *,
        factory: async_sessionmaker[AsyncSession],
        conversation_id: int,
        organization_id: int,
        user_id: int,
        user_content: str,
        content: str,
        model_name: str | None = None,
        citations: list[Citation] | None = None,
    ) -> None:
        """用独立 Session 落库助手回复，避免 SSE 期间请求级 Session 失效。"""
        async with factory() as save_session:
            try:
                await self._ensure_conversation_row(
                    save_session,
                    conversation_id=conversation_id,
                    organization_id=organization_id,
                    user_id=user_id,
                    title=self._title_from_text(user_content),
                )
                await self._persist_assistant_message(
                    conversation_id,
                    content,
                    model_name=model_name,
                    citations=citations,
                    session=save_session,
                )
                await save_session.commit()
            except Exception:
                await save_session.rollback()
                raise

    # 检索到资料后塞进 system：要求按资料答，可用 [1][2] 标注，禁止瞎编
    RAG_PROMPT = (
        "以下是企业知识库中检索到的参考资料，请优先依据这些内容回答；"
        "如果资料不足以回答，请明确说明「知识库中没有找到相关内容」，不要编造。\n"
        "回答中可以用 [1] [2] 这样的编号标注引用来源。\n\n"
    )

    async def _with_rag(
        self,
        organization_id: int,
        payload: ChatRequest,
        messages: list[dict[str, Any]],
        question: str,
    ) -> tuple[list[dict[str, Any]], list[Citation]]:
        # =====【RAG 挂接点】带 knowledge_base_ids 才检索，否则纯聊天=====
        if payload.knowledge_base_ids is None:  # 前端没勾选知识库
            return messages, []  # 不检索，无引用
        if not question:
            return messages, []

        context, citations = await KnowledgeService(self.session).build_context(
            organization_id,
            question,
            kb_ids=payload.knowledge_base_ids or None,
        )
        if context:
            messages = list(messages)
            messages.insert(
                0, {"role": "system", "content": self.RAG_PROMPT + context}
            )
        return messages, citations

    async def chat(
        self, organization_id: int, user_id: int, payload: ChatRequest
    ) -> ChatResponse:
        user_content = self._last_user_content(payload)
        conversation = await self._ensure_conversation(
            organization_id, user_id, payload, user_content=user_content
        )
        # 历史必须在写入本轮用户消息之前读取，避免把当前问句重复拼进上下文
        history = await self._history_messages(conversation.id)
        base_messages = self._build_messages(payload, history, user_content)
        messages, citations = await self._with_rag(
            organization_id, payload, base_messages, user_content
        )

        conversation_id = await self._commit_turn_start(conversation, user_content)
        started_at = time.perf_counter()
        try:
            result = await gateway.chat(
                self.session,
                organization_id=organization_id,
                user_id=user_id,
                messages=messages,
                config_id=payload.model_config_id,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
            )
        except Exception:
            # gateway 失败路径可能已 commit 用量；保证会话可继续
            await self.session.rollback()
            raise

        await self._persist_assistant_message(
            conversation_id,
            result.content,
            model_name=result.model,
            citations=citations,
        )
        await self.session.commit()
        return ChatResponse(
            content=result.content,
            model=result.model,
            conversation_id=conversation_id,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=int((time.perf_counter() - started_at) * 1000),
            citations=citations,
        )

    async def stream_chat(
        self, organization_id: int, user_id: int, payload: ChatRequest
    ) -> tuple[AsyncIterator[str], list[Citation], int]:
        """返回 (token 流, 引用, conversation_id)。流结束后会落库 assistant 回复。"""
        user_content = self._last_user_content(payload)
        conversation = await self._ensure_conversation(
            organization_id, user_id, payload, user_content=user_content
        )
        history = await self._history_messages(conversation.id)
        base_messages = self._build_messages(payload, history, user_content)
        messages, citations = await self._with_rag(
            organization_id, payload, base_messages, user_content
        )

        # 开流前先提交父会话 + 用户消息，避免 SSE 期间事务回滚导致外键失败
        conversation_id = await self._commit_turn_start(conversation, user_content)
        config_id = payload.model_config_id
        temperature = payload.temperature
        max_tokens = payload.max_tokens
        # 提前固定 AsyncEngine：StreamingResponse 返回后请求级 Session 可能被关闭
        session_factory = await self._bound_session_factory()

        async def token_stream() -> AsyncIterator[str]:
            chunks: list[str] = []
            # 流式阶段使用独立 Session：请求级 db 依赖可能在 StreamingResponse
            # 返回后被回收，继续用 self.session 写库会丢父行或 PendingRollback。
            async with session_factory() as stream_session:
                try:
                    async for text in gateway.stream_chat(
                        stream_session,
                        organization_id=organization_id,
                        user_id=user_id,
                        messages=messages,
                        config_id=config_id,
                        temperature=temperature,
                        max_tokens=max_tokens,
                    ):
                        chunks.append(text)
                        yield text
                except Exception:
                    try:
                        await stream_session.rollback()
                    except Exception:  # noqa: BLE001
                        pass
                    raise

            content = "".join(chunks).strip()
            if content:
                await self._save_assistant_turn(
                    factory=session_factory,
                    conversation_id=conversation_id,
                    organization_id=organization_id,
                    user_id=user_id,
                    user_content=user_content,
                    content=content,
                    citations=citations,
                )

        return token_stream(), citations, conversation_id

    # ---------------------------------------------------------------- 用量
    async def usage_summary(self, organization_id: int, days: int = 7) -> AIUsageSummary:
        since = datetime.now() - timedelta(days=days)
        rows = await self.usage_logs.summary_by_model(organization_id, since)
        total = await self.usage_logs.total(organization_id, since)
        return AIUsageSummary(
            days=days,
            calls=total["calls"],
            input_tokens=total["input_tokens"],
            output_tokens=total["output_tokens"],
            items=rows,  # type: ignore[arg-type]
        )
