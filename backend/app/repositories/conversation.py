from __future__ import annotations

from sqlalchemy import delete, func, select, update

from app.models.chat import ChatMessage, Conversation
from app.repositories.base import BaseRepository


class ConversationRepository(BaseRepository[Conversation]):
    model = Conversation

    async def list_for_user(
        self,
        organization_id: int,
        user_id: int,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[Conversation], int]:
        filters = (
            Conversation.organization_id == organization_id,
            Conversation.user_id == user_id,
        )
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(Conversation).where(*filters)
            )
            or 0
        )
        stmt = (
            select(Conversation)
            .where(*filters)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(await self.session.scalars(stmt)), total

    async def get_for_user(
        self, organization_id: int, user_id: int, conversation_id: int
    ) -> Conversation | None:
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.organization_id == organization_id,
            Conversation.user_id == user_id,
        )
        return await self.session.scalar(stmt)

    async def touch(self, conversation_id: int) -> None:
        """刷新 updated_at，便于侧边栏按最近活跃排序。"""
        await self.session.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(updated_at=func.now())
        )


class ChatMessageRepository(BaseRepository[ChatMessage]):
    model = ChatMessage

    async def list_by_conversation(self, conversation_id: int) -> list[ChatMessage]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation_id)
            .order_by(ChatMessage.id.asc())
        )
        return list(await self.session.scalars(stmt))

    async def delete_by_conversation(self, conversation_id: int) -> None:
        await self.session.execute(
            delete(ChatMessage).where(ChatMessage.conversation_id == conversation_id)
        )
