"""【知识库 RAG · 业务核心】

入库链路 upload_document：
  抽文本 extract_text → 切片 chunk_text → gateway.embed 向量化
  → 写入 DocumentChunk.embedding（MySQL）

问答链路（被 AIService 调用）：
  search：问题 embed → MySQLVectorStore 混合检索
  build_context：拼提示词上下文 + Citation 引用列表

讲解打开：本文件 → ai/vector_store.py → services/ai.py(_with_rag) → ai/gateway.py
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import gateway
from app.ai.vector_store import MySQLVectorStore, encode_vector
from app.core.config import settings
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.knowledge import Document, DocumentChunk, KnowledgeBase
from app.repositories.knowledge import (
    DocumentChunkRepository,
    DocumentRepository,
    KnowledgeBaseRepository,
)
from app.schemas.knowledge import (
    Citation,
    DocumentRead,
    KnowledgeBaseCreate,
    KnowledgeBaseRead,
    KnowledgeBaseUpdate,
    ResumableChunkResponse,
    ResumableInitRequest,
    ResumableInitResponse,
    ResumableStatusResponse,
    SearchHit,
)
from app.services.resumable_upload import ResumableUploadStore
from app.utils.documents import chunk_text, extension_of, extract_text

logger = logging.getLogger(__name__)

# 单个文档最多入库的切片数。切片太多会让上传请求长时间阻塞（要反复调用 embedding），
# 1 GiB 的机器上也要控制单次内存占用。
MAX_CHUNKS_PER_DOC = 300
SNIPPET_LENGTH = 160


def _to_base_read(
    base: KnowledgeBase, document_count: int, chunk_count: int
) -> KnowledgeBaseRead:
    return KnowledgeBaseRead(
        id=base.id,
        name=base.name,
        description=base.description,
        owner_id=base.owner_id,
        visibility=base.visibility,
        status=base.status,
        document_count=document_count,
        chunk_count=chunk_count,
        created_at=base.created_at,
    )


def _rel_storage_path(absolute: str | None) -> str | None:
    """把路径收成相对 UPLOAD_DIR 的路径（API 字段 storage_path）。"""
    if not absolute:
        return None
    try:
        rel = Path(absolute).resolve().relative_to(Path(settings.UPLOAD_DIR).resolve())
        return rel.as_posix()
    except Exception:
        name = Path(absolute).name
        return name or None


def _absolute_storage_label(path: str | Path | None) -> str | None:
    """展示用本机完整绝对路径。"""
    if path is None:
        return None
    text = str(path).strip()
    if not text:
        return None
    return str(Path(text).resolve())


def _temp_storage_paths(organization_id: int, upload_id: str) -> tuple[str, str]:
    rel = f"resumable/{organization_id}/{upload_id}"
    absolute = (
        Path(settings.UPLOAD_DIR) / "resumable" / str(organization_id) / upload_id
    ).resolve()
    return rel, str(absolute)


def _to_document_read(document: Document) -> DocumentRead:
    rel = _rel_storage_path(document.file_path)
    return DocumentRead(
        id=document.id,
        kb_id=document.kb_id,
        filename=document.filename,
        file_type=document.file_type,
        file_size=document.file_size,
        status=document.status,
        chunk_count=document.chunk_count,
        error_message=document.error_message,
        created_at=document.created_at,
        storage_path=rel,
        storage_label=_absolute_storage_label(document.file_path),
    )


class KnowledgeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.bases = KnowledgeBaseRepository(session)
        self.docs = DocumentRepository(session)
        self.chunks = DocumentChunkRepository(session)
        self.vectors = MySQLVectorStore(session)

    # ---------------------------------------------------------------- 知识库
    async def list_bases(self, organization_id: int) -> list[KnowledgeBaseRead]:
        bases = await self.bases.list_in_org(organization_id)
        result: list[KnowledgeBaseRead] = []
        for base in bases:
            result.append(
                _to_base_read(
                    base,
                    await self.docs.count_by_kb(organization_id, base.id),
                    await self.docs.chunks_of_kb(organization_id, base.id),
                )
            )
        return result

    async def create_base(
        self, organization_id: int, owner_id: int, payload: KnowledgeBaseCreate
    ) -> KnowledgeBaseRead:
        name = payload.name.strip()
        if await self.bases.name_exists(organization_id, name):
            raise ConflictError("同名知识库已存在")
        base = KnowledgeBase(
            organization_id=organization_id,
            name=name,
            description=payload.description,
            owner_id=owner_id,
            visibility=payload.visibility,
            status=1,
        )
        await self.bases.add(base)
        await self.session.commit()
        await self.session.refresh(base)
        return _to_base_read(base, 0, 0)

    async def get_base(self, organization_id: int, kb_id: int) -> KnowledgeBaseRead:
        base = await self.bases.get_in_org(organization_id, kb_id)
        if base is None:
            raise NotFoundError("知识库不存在")
        return _to_base_read(
            base,
            await self.docs.count_by_kb(organization_id, kb_id),
            await self.docs.chunks_of_kb(organization_id, kb_id),
        )

    async def update_base(
        self, organization_id: int, kb_id: int, payload: KnowledgeBaseUpdate
    ) -> KnowledgeBaseRead:
        base = await self.bases.get_in_org(organization_id, kb_id)
        if base is None:
            raise NotFoundError("知识库不存在")

        data = payload.model_dump(exclude_unset=True)
        if "name" in data and data["name"] and data["name"].strip() != base.name:
            if await self.bases.name_exists(organization_id, data["name"].strip(), base.id):
                raise ConflictError("同名知识库已存在")
            data["name"] = data["name"].strip()

        for field, value in data.items():
            setattr(base, field, value)
        await self.session.commit()
        return _to_base_read(
            base,
            await self.docs.count_by_kb(organization_id, kb_id),
            await self.docs.chunks_of_kb(organization_id, kb_id),
        )

    async def delete_base(self, organization_id: int, kb_id: int) -> None:
        base = await self.bases.get_in_org(organization_id, kb_id)
        if base is None:
            raise NotFoundError("知识库不存在")

        documents = await self.docs.list_by_kb(organization_id, kb_id)
        await self.chunks.delete_by_kb(organization_id, kb_id)
        for document in documents:
            self._remove_file(document.file_path)
            await self.docs.delete(document)
        await self.bases.delete(base)
        await self.session.commit()

    # ---------------------------------------------------------------- 文档
    async def list_documents(
        self, organization_id: int, kb_id: int
    ) -> list[DocumentRead]:
        base = await self.bases.get_in_org(organization_id, kb_id)
        if base is None:
            raise NotFoundError("知识库不存在")
        return [
            _to_document_read(item)
            for item in await self.docs.list_by_kb(organization_id, kb_id)
        ]

    async def upload_document(
        self,
        organization_id: int,  # 当前企业（租户）
        user_id: int,  # 上传人
        kb_id: int,  # 目标知识库
        filename: str,  # 原始文件名
        data: bytes,  # 文件二进制内容
    ) -> DocumentRead:
        # ===== RAG 入库主流程（面试重点，建议逐行讲）=====
        base = await self.bases.get_in_org(organization_id, kb_id)  # 本企业内找知识库
        if base is None:  # 找不到或不属于本企业
            raise NotFoundError("知识库不存在")

        text = extract_text(filename, data)  # ① 按后缀解析出纯文本（pdf/docx/txt…）
        pieces = chunk_text(text)  # ② 切成小段，方便检索与控制 embedding 费用
        if not pieces:  # 没有可索引文本
            raise BadRequestError("文档内容为空，未提取到可用文本")

        truncated = False  # 是否因上限截断
        if len(pieces) > MAX_CHUNKS_PER_DOC:  # 切片过多会拖垮 1G 机器
            pieces = pieces[:MAX_CHUNKS_PER_DOC]  # 只保留前 N 段
            truncated = True  # 标记截断，写入 metadata

        stored_path = self._save_file(organization_id, filename, data)  # 原文件落到 uploads/
        document = Document(  # 先建文档主记录
            organization_id=organization_id,  # 租户
            kb_id=kb_id,  # 所属知识库
            filename=filename,  # 展示名
            file_path=stored_path,  # 磁盘路径
            file_type=extension_of(filename).lstrip(".") or None,  # 扩展名
            file_size=len(data),  # 字节数
            status="processing",  # 处理中（向量化尚未完成）
            chunk_count=0,  # 切片数稍后回填
            created_by=user_id,  # 上传人
        )
        await self.docs.add(document)  # INSERT 文档行
        await self.session.commit()  # 先提交，拿到 document.id
        await self.session.refresh(document)  # 刷新 ORM 状态

        try:
            vectors = await gateway.embed(  # ③ 调 AI 网关批量向量化
                self.session, organization_id=organization_id, texts=pieces
            )
        except Exception as exc:  # noqa: BLE001 —— 失败也要落库便于排查
            document.status = "failed"  # 标记失败
            document.error_message = str(exc)[:2000]  # 截断错误信息
            await self.session.commit()  # 保存失败状态
            raise  # 继续抛给接口层

        collection = f"kb_{kb_id}"  # 逻辑集合名（兼容日后向量库）
        for index, (piece, vector) in enumerate(zip(pieces, vectors, strict=False)):
            self.session.add(  # ④ 每个切片一行 + 向量字节
                DocumentChunk(
                    organization_id=organization_id,  # 租户
                    document_id=document.id,  # 所属文档
                    chunk_index=index,  # 第几段
                    content=piece,  # 原文片段
                    vector_id=f"{document.id}:{index}",  # 外部向量 ID 占位
                    collection_name=collection,  # 集合名
                    embedding_model=settings.AI_EMBEDDING_MODEL,  # 用的哪个 embedding
                    embedding=encode_vector(vector),  # float32 字节写入 MySQL
                    embedding_dim=len(vector),  # 维度，换模型时可校验
                    chunk_metadata={"truncated": truncated} if truncated else None,  # 附加信息
                )
            )

        document.status = "ready"  # 全部切片入库成功
        document.chunk_count = len(pieces)  # 回填切片数
        await self.session.commit()  # 持久化切片 + 文档状态
        return _to_document_read(document)  # 返回给前端的文档 DTO

    async def delete_document(self, organization_id: int, document_id: int) -> None:
        document = await self.docs.get_in_org(organization_id, document_id)
        if document is None:
            raise NotFoundError("文档不存在")
        await self.chunks.delete_by_document(document_id)
        self._remove_file(document.file_path)
        await self.docs.delete(document)
        await self.session.commit()

    # ---------------------------------------------------------------- 断点续传
    async def init_resumable_upload(
        self,
        organization_id: int,
        user_id: int,
        kb_id: int,
        payload: ResumableInitRequest,
    ) -> ResumableInitResponse:
        base = await self.bases.get_in_org(organization_id, kb_id)
        if base is None:
            raise NotFoundError("知识库不存在")
        store = ResumableUploadStore()
        session = store.create(
            organization_id=organization_id,
            kb_id=kb_id,
            user_id=user_id,
            filename=payload.filename.strip(),
            file_size=payload.file_size,
            chunk_size=payload.chunk_size,
            file_hash=payload.file_hash,
        )
        uploaded = store.list_uploaded_chunks(organization_id, session.upload_id)
        temp_path, temp_label = _temp_storage_paths(organization_id, session.upload_id)
        return ResumableInitResponse(
            upload_id=session.upload_id,
            chunk_size=session.chunk_size,
            total_chunks=session.total_chunks,
            uploaded_chunks=uploaded,
            temp_storage_path=temp_path,
            temp_storage_label=temp_label,
        )

    async def resumable_status(
        self, organization_id: int, kb_id: int, upload_id: str
    ) -> ResumableStatusResponse:
        store = ResumableUploadStore()
        session = store.get(organization_id, upload_id)
        if session.kb_id != kb_id:
            raise NotFoundError("上传会话不存在或已过期")
        uploaded = store.list_uploaded_chunks(organization_id, upload_id)
        temp_path, temp_label = _temp_storage_paths(organization_id, upload_id)
        return ResumableStatusResponse(
            upload_id=session.upload_id,
            filename=session.filename,
            file_size=session.file_size,
            chunk_size=session.chunk_size,
            total_chunks=session.total_chunks,
            uploaded_chunks=uploaded,
            completed_chunks=len(uploaded),
            done=len(uploaded) == session.total_chunks,
            temp_storage_path=temp_path,
            temp_storage_label=temp_label,
        )

    async def save_resumable_chunk(
        self,
        organization_id: int,
        kb_id: int,
        upload_id: str,
        chunk_index: int,
        data: bytes,
    ) -> ResumableChunkResponse:
        store = ResumableUploadStore()
        session = store.get(organization_id, upload_id)
        if session.kb_id != kb_id:
            raise NotFoundError("上传会话不存在或已过期")
        uploaded = store.save_chunk(organization_id, upload_id, chunk_index, data)
        return ResumableChunkResponse(
            upload_id=upload_id,
            chunk_index=chunk_index,
            uploaded_chunks=uploaded,
            completed_chunks=len(uploaded),
            done=len(uploaded) == session.total_chunks,
        )

    async def complete_resumable_upload(
        self, organization_id: int, user_id: int, kb_id: int, upload_id: str
    ) -> DocumentRead:
        store = ResumableUploadStore()
        session = store.get(organization_id, upload_id)
        if session.kb_id != kb_id:
            raise NotFoundError("上传会话不存在或已过期")
        if session.user_id != user_id:
            raise BadRequestError("只能完成自己发起的上传会话")
        _, data = store.merge(organization_id, upload_id)
        try:
            document = await self.upload_document(
                organization_id, user_id, kb_id, session.filename, data
            )
        except Exception:
            # 向量化等失败时保留分片会话，便于再次 complete，避免误报「会话不存在」
            raise
        store.abort(organization_id, upload_id)
        return document

    async def abort_resumable_upload(
        self, organization_id: int, kb_id: int, upload_id: str
    ) -> None:
        store = ResumableUploadStore()
        session = store.get(organization_id, upload_id)
        if session.kb_id != kb_id:
            raise NotFoundError("上传会话不存在或已过期")
        store.abort(organization_id, upload_id)

    # ---------------------------------------------------------------- 检索
    async def search(
        self,
        organization_id: int,  # 租户
        query: str,  # 用户问题原文
        *,
        kb_ids: list[int] | None = None,  # 限定知识库；None=全部
        top_k: int | None = None,  # 返回条数；None 用配置默认
    ) -> list[SearchHit]:
        # ===== RAG 检索：问题 embed → 混合检索 → SearchHit 列表 =====
        vector = (await gateway.embed(  # 问题也要变成向量
            self.session, organization_id=organization_id, texts=[query]
        ))[0]  # embed 返回 list[list[float]]，取第一条
        hits = await self.vectors.search(  # 调用 MySQLVectorStore 混合检索
            organization_id,  # 只搜本企业
            vector,  # 问题向量
            query_text=query,  # 原文用于关键词支路
            kb_ids=kb_ids,  # 可选知识库过滤
            top_k=top_k or settings.RAG_TOP_K,  # TopK
            min_score=settings.RAG_MIN_SCORE,  # 最低分阈值
            vector_weight=settings.RAG_VECTOR_WEIGHT,  # 向量分权重
        )
        return [  # 转成 API 输出结构
            SearchHit(
                chunk_id=hit.chunk.id,  # 切片 ID
                document_id=hit.chunk.document_id,  # 文档 ID
                filename=hit.filename,  # 来源文件名
                content=hit.chunk.content,  # 片段正文
                score=round(hit.score, 4),  # 得分四舍五入
            )
            for hit in hits
        ]

    async def build_context(
        self,
        organization_id: int,
        query: str,
        *,
        kb_ids: list[int] | None = None,
        top_k: int | None = None,
    ) -> tuple[str, list[Citation]]:
        # ===== 把检索结果变成「提示词上下文 + 前端引用」=====
        # 返回值给 AIService._with_rag 使用
        hits = await self.search(  # 先检索
            organization_id, query, kb_ids=kb_ids, top_k=top_k
        )
        if not hits:  # 没命中
            return "", []  # 空上下文、空引用

        blocks = []  # 拼进 system 的文本块
        for index, hit in enumerate(hits, start=1):  # [1] [2] 编号
            blocks.append(f"[{index}] 来源：{hit.filename}\n{hit.content}")
        context = "\n\n".join(blocks)  # 多段用空行拼接

        citations = [  # 前端展示「引用来源」卡片
            Citation(
                document_id=hit.document_id,
                filename=hit.filename,
                chunk_id=hit.chunk_id,
                score=hit.score,
                snippet=hit.content[:SNIPPET_LENGTH],  # 摘要截断
            )
            for hit in hits
        ]
        return context, citations  # (提示词文本, 引用列表)

    # ---------------------------------------------------------------- 文件
    @staticmethod
    def _save_file(organization_id: int, filename: str, data: bytes) -> str:
        suffix = extension_of(filename) or ".bin"
        directory = Path(settings.UPLOAD_DIR) / str(organization_id)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{uuid.uuid4().hex}{suffix}"
        path.write_bytes(data)
        return str(path)

    @staticmethod
    def _remove_file(file_path: str | None) -> None:
        if not file_path:
            return
        try:
            Path(file_path).unlink(missing_ok=True)
        except OSError as exc:  # pragma: no cover
            logger.warning("删除文件失败 %s: %s", file_path, exc)
