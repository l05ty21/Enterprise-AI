from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


# ---------------------------------------------------------------- 知识库
class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)
    visibility: str = Field(default="org", pattern="^(private|department|org)$")


class KnowledgeBaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)
    visibility: str | None = Field(default=None, pattern="^(private|department|org)$")
    status: int | None = Field(default=None, ge=0, le=1)


class KnowledgeBaseRead(BaseModel):
    id: int
    name: str
    description: str | None = None
    owner_id: int
    visibility: str
    status: int
    document_count: int = 0
    chunk_count: int = 0
    created_at: datetime | None = None


# ---------------------------------------------------------------- 文档
class DocumentRead(BaseModel):
    id: int
    kb_id: int
    filename: str
    file_type: str | None = None
    file_size: int | None = None
    status: str
    chunk_count: int = 0
    error_message: str | None = None
    created_at: datetime | None = None
    # 相对 UPLOAD_DIR 的存放路径，例如 "1/a1b2c3.pdf"
    storage_path: str | None = None
    # 本机完整绝对路径，例如「D:\\...\\backend\\data\\uploads\\1\\a1b2c3.pdf」
    storage_label: str | None = None


# ---------------------------------------------------------------- 断点续传
class ResumableInitRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    file_size: int = Field(gt=0, le=20 * 1024 * 1024)
    chunk_size: int | None = Field(
        default=None, ge=64 * 1024, le=5 * 1024 * 1024, description="分片字节数，默认 1MB"
    )
    file_hash: str | None = Field(
        default=None, max_length=128, description="可选，用于前端识别同一文件会话"
    )


class ResumableInitResponse(BaseModel):
    upload_id: str
    chunk_size: int
    total_chunks: int
    uploaded_chunks: list[int] = Field(default_factory=list)
    # 分片暂存目录（相对 UPLOAD_DIR）
    temp_storage_path: str | None = None
    temp_storage_label: str | None = None


class ResumableStatusResponse(BaseModel):
    upload_id: str
    filename: str
    file_size: int
    chunk_size: int
    total_chunks: int
    uploaded_chunks: list[int]
    completed_chunks: int
    done: bool
    temp_storage_path: str | None = None
    temp_storage_label: str | None = None


class ResumableChunkResponse(BaseModel):
    upload_id: str
    chunk_index: int
    uploaded_chunks: list[int]
    completed_chunks: int
    done: bool


# ---------------------------------------------------------------- 检索
class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    kb_ids: list[int] | None = Field(
        default=None, description="限定在哪些知识库内检索；不传则全企业范围"
    )
    top_k: int = Field(default=5, ge=1, le=20)


class SearchHit(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    content: str
    score: float


class Citation(BaseModel):
    """回答里引用的来源片段，前端展示用。"""

    document_id: int
    filename: str
    chunk_id: int
    score: float
    snippet: str
