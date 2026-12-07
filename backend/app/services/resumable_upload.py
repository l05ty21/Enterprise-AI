"""知识库文档断点续传：分片落盘 → 查询已上传分片 → 合并后走原有入库逻辑。

会话与分片全部落在 ``UPLOAD_DIR/resumable/{org_id}/{upload_id}/``，
不额外建表，适配当前单机 Docker 部署；会话过期靠目录 mtime 清理。
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError

logger = logging.getLogger(__name__)

DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1 MiB
MAX_FILE_SIZE = 20 * 1024 * 1024  # 与前端提示一致
SESSION_TTL_SECONDS = 24 * 3600
_SAFE_NAME = re.compile(r"^[^\\/:*?\"<>|\r\n]{1,255}$")


@dataclass(slots=True)
class UploadSession:
    upload_id: str
    organization_id: int
    kb_id: int
    user_id: int
    filename: str
    file_size: int
    chunk_size: int
    total_chunks: int
    file_hash: str | None
    created_at: float

    def to_dict(self) -> dict:
        return {
            "upload_id": self.upload_id,
            "organization_id": self.organization_id,
            "kb_id": self.kb_id,
            "user_id": self.user_id,
            "filename": self.filename,
            "file_size": self.file_size,
            "chunk_size": self.chunk_size,
            "total_chunks": self.total_chunks,
            "file_hash": self.file_hash,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> UploadSession:
        return cls(
            upload_id=str(data["upload_id"]),
            organization_id=int(data["organization_id"]),
            kb_id=int(data["kb_id"]),
            user_id=int(data["user_id"]),
            filename=str(data["filename"]),
            file_size=int(data["file_size"]),
            chunk_size=int(data["chunk_size"]),
            total_chunks=int(data["total_chunks"]),
            file_hash=data.get("file_hash"),
            created_at=float(data["created_at"]),
        )


class ResumableUploadStore:
    def root(self, organization_id: int, upload_id: str) -> Path:
        return Path(settings.UPLOAD_DIR) / "resumable" / str(organization_id) / upload_id

    def meta_path(self, organization_id: int, upload_id: str) -> Path:
        return self.root(organization_id, upload_id) / "meta.json"

    def chunk_path(self, organization_id: int, upload_id: str, index: int) -> Path:
        return self.root(organization_id, upload_id) / "chunks" / f"{index:06d}.part"

    def create(
        self,
        *,
        organization_id: int,
        kb_id: int,
        user_id: int,
        filename: str,
        file_size: int,
        chunk_size: int | None = None,
        file_hash: str | None = None,
    ) -> UploadSession:
        self._validate_filename(filename)
        if file_size <= 0:
            raise BadRequestError("文件大小无效")
        if file_size > MAX_FILE_SIZE:
            raise BadRequestError(f"单文件不能超过 {MAX_FILE_SIZE // (1024 * 1024)} MB")

        size = chunk_size or DEFAULT_CHUNK_SIZE
        if size < 64 * 1024 or size > 5 * 1024 * 1024:
            raise BadRequestError("分片大小需在 64KB～5MB 之间")

        total_chunks = (file_size + size - 1) // size
        upload_id = uuid.uuid4().hex
        session = UploadSession(
            upload_id=upload_id,
            organization_id=organization_id,
            kb_id=kb_id,
            user_id=user_id,
            filename=filename,
            file_size=file_size,
            chunk_size=size,
            total_chunks=total_chunks,
            file_hash=file_hash,
            created_at=time.time(),
        )
        root = self.root(organization_id, upload_id)
        (root / "chunks").mkdir(parents=True, exist_ok=True)
        self._write_meta(session)
        return session

    def get(self, organization_id: int, upload_id: str) -> UploadSession:
        path = self.meta_path(organization_id, upload_id)
        if not path.is_file():
            raise NotFoundError("上传会话不存在或已过期")
        session = UploadSession.from_dict(json.loads(path.read_text(encoding="utf-8")))
        if session.organization_id != organization_id:
            raise NotFoundError("上传会话不存在或已过期")
        if time.time() - session.created_at > SESSION_TTL_SECONDS:
            self.abort(organization_id, upload_id)
            raise NotFoundError("上传会话已过期，请重新发起")
        return session

    def list_uploaded_chunks(self, organization_id: int, upload_id: str) -> list[int]:
        session = self.get(organization_id, upload_id)
        chunks_dir = self.root(organization_id, upload_id) / "chunks"
        uploaded: list[int] = []
        for index in range(session.total_chunks):
            part = self.chunk_path(organization_id, upload_id, index)
            if not part.is_file():
                continue
            expected = self._expected_chunk_size(session, index)
            if part.stat().st_size == expected:
                uploaded.append(index)
            else:
                # 残缺分片直接删掉，便于续传重传
                part.unlink(missing_ok=True)
        chunks_dir.mkdir(parents=True, exist_ok=True)
        return uploaded

    def save_chunk(
        self,
        organization_id: int,
        upload_id: str,
        index: int,
        data: bytes,
    ) -> list[int]:
        session = self.get(organization_id, upload_id)
        if index < 0 or index >= session.total_chunks:
            raise BadRequestError("分片序号越界")
        expected = self._expected_chunk_size(session, index)
        if len(data) != expected:
            raise BadRequestError(
                f"分片 {index} 大小应为 {expected} 字节，实际 {len(data)}"
            )
        path = self.chunk_path(organization_id, upload_id, index)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
        return self.list_uploaded_chunks(organization_id, upload_id)

    def merge(self, organization_id: int, upload_id: str) -> tuple[UploadSession, bytes]:
        session = self.get(organization_id, upload_id)
        uploaded = set(self.list_uploaded_chunks(organization_id, upload_id))
        missing = [i for i in range(session.total_chunks) if i not in uploaded]
        if missing:
            preview = ", ".join(str(i) for i in missing[:10])
            more = "" if len(missing) <= 10 else f" 等 {len(missing)} 个"
            raise BadRequestError(f"还有未上传分片：{preview}{more}")

        parts: list[bytes] = []
        for index in range(session.total_chunks):
            parts.append(self.chunk_path(organization_id, upload_id, index).read_bytes())
        data = b"".join(parts)
        if len(data) != session.file_size:
            raise BadRequestError(
                f"合并后大小不一致：期望 {session.file_size}，实际 {len(data)}"
            )
        return session, data

    def abort(self, organization_id: int, upload_id: str) -> None:
        root = self.root(organization_id, upload_id)
        if root.exists():
            shutil.rmtree(root, ignore_errors=True)

    def _write_meta(self, session: UploadSession) -> None:
        path = self.meta_path(session.organization_id, session.upload_id)
        path.write_text(
            json.dumps(session.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _expected_chunk_size(session: UploadSession, index: int) -> int:
        if index < session.total_chunks - 1:
            return session.chunk_size
        remain = session.file_size - session.chunk_size * (session.total_chunks - 1)
        return remain

    @staticmethod
    def _validate_filename(filename: str) -> None:
        name = filename.strip()
        if not name or ".." in name or "/" in name or "\\" in name:
            raise BadRequestError("文件名不合法")
        if not _SAFE_NAME.match(name):
            raise BadRequestError("文件名包含不支持的字符")
