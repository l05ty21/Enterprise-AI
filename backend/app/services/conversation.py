"""AI 会话历史：列表 / 详情 / 重命名 / 删除。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.chat import Conversation
from app.repositories.conversation import ChatMessageRepository, ConversationRepository
from app.schemas.ai import (
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
    ConversationUpdate,
    StoredChatMessage,
)
from app.schemas.common import Page, PageParams


class ConversationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.conversations = ConversationRepository(session)
        self.messages = ChatMessageRepository(session)

    @staticmethod
    def _to_summary(row: Conversation) -> ConversationSummary:
        return ConversationSummary(
            id=row.id,
            title=row.title,
            conversation_type=row.conversation_type,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def list(
        self,
        organization_id: int,
        user_id: int,
        page: PageParams,
    ) -> Page[ConversationSummary]:
        rows, total = await self.conversations.list_for_user(
            organization_id,
            user_id,
            offset=page.offset,
            limit=page.limit,
        )
        return Page[ConversationSummary](
            items=[self._to_summary(row) for row in rows],
            total=total,
            page=page.page,
            page_size=page.page_size,
        )

    async def create(
        self,
        organization_id: int,
        user_id: int,
        payload: ConversationCreate | None = None,
    ) -> ConversationSummary:
        conversation = Conversation(
            organization_id=organization_id,
            user_id=user_id,
            title=(payload.title if payload else None) or "新对话",
            conversation_type="chat",
        )
        await self.conversations.add(conversation)
        await self.session.commit()
        await self.session.refresh(conversation)
        return self._to_summary(conversation)

    async def get_detail(
        self, organization_id: int, user_id: int, conversation_id: int
    ) -> ConversationDetail:
        conversation = await self.conversations.get_for_user(
            organization_id, user_id, conversation_id
        )
        if conversation is None:
            raise NotFoundError("会话不存在")
        messages = await self.messages.list_by_conversation(conversation_id)
        return ConversationDetail(
            **self._to_summary(conversation).model_dump(),
            messages=[
                StoredChatMessage(
                    id=item.id,
                    role=item.role,
                    content=item.content,
                    model_name=item.model_name,
                    references_json=item.references_json,
                    created_at=item.created_at,
                )
                for item in messages
            ],
        )

    async def update(
        self,
        organization_id: int,
        user_id: int,
        conversation_id: int,
        payload: ConversationUpdate,
    ) -> ConversationSummary:
        conversation = await self.conversations.get_for_user(
            organization_id, user_id, conversation_id
        )
        if conversation is None:
            raise NotFoundError("会话不存在")
        conversation.title = payload.title.strip()
        await self.session.commit()
        await self.session.refresh(conversation)
        return self._to_summary(conversation)

    async def delete(
        self, organization_id: int, user_id: int, conversation_id: int
    ) -> None:
        conversation = await self.conversations.get_for_user(
            organization_id, user_id, conversation_id
        )
        if conversation is None:
            raise NotFoundError("会话不存在")
        await self.messages.delete_by_conversation(conversation_id)
        await self.conversations.delete(conversation)
        await self.session.commit()
