# 【知识库 RAG · 向量检索】MySQL 存向量 + numpy 混合检索
# 为何不用 Milvus：1G 机器跑不动；几万条内暴力检索够用；接口可替换

from __future__ import annotations  # 延迟解析类型注解

import re  # 正则：拆中文/英文 token
from dataclasses import dataclass  # 检索命中结果结构

import numpy as np  # 向量运算（余弦相似度）
from sqlalchemy import select  # 构造 SELECT
from sqlalchemy.ext.asyncio import AsyncSession  # 异步会话

from app.models.knowledge import Document, DocumentChunk  # 文档表、切片表

MAX_SCAN_ROWS = 5000  # 单次最多扫多少切片，防止知识库变大后一次查爆内存

# 匹配连续中文，或连续英文/数字；中文后续按 2-gram 切
_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9]+")


@dataclass(slots=True)
class ScoredChunk:
    chunk: DocumentChunk  # 命中的切片 ORM 对象
    score: float  # 综合得分（向量+关键词）
    filename: str  # 来源文件名（展示引用用）


def encode_vector(vector: list[float]) -> bytes:
    # list[float] → float32 字节串，写入 MySQL BLOB/VARBINARY
    return np.asarray(vector, dtype=np.float32).tobytes()


def decode_vector(blob: bytes) -> np.ndarray:
    # 库里的字节串 → numpy 一维向量
    return np.frombuffer(blob, dtype=np.float32)


def tokenize(text: str) -> set[str]:
    # 极简分词：中文 2-gram，英文/数字整词；不引 jieba 省内存
    tokens: set[str] = set()  # 用集合去重
    for match in _TOKEN_RE.finditer((text or "").lower()):  # 统一小写后找片段
        segment = match.group()  # 当前匹配到的一段
        if segment.isascii():  # 英文或数字
            tokens.add(segment)  # 整词加入
        elif len(segment) == 1:  # 单个汉字
            tokens.add(segment)
        else:  # 多字中文：切成相邻两字一组
            tokens.update(segment[i : i + 2] for i in range(len(segment) - 1))
    return tokens


def keyword_score(query_tokens: set[str], content: str) -> float:
    # 关键词覆盖率 = 查询词落在片段里的比例
    if not query_tokens:  # 查询没词可评
        return 0.0
    return len(query_tokens & tokenize(content)) / len(query_tokens)  # 交集 / 查询词数


def _normalize(matrix: np.ndarray) -> np.ndarray:
    # 按行 L2 归一化，便于用点积当余弦相似度
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)  # 每行模长
    norms[norms == 0] = 1.0  # 避免除零
    return matrix / norms  # 单位向量矩阵


class MySQLVectorStore:
    # 基于 MySQL + numpy 的向量存储实现（可日后换成 MilvusVectorStore）

    def __init__(self, session: AsyncSession) -> None:
        self.session = session  # 当前请求的 DB 会话

    async def search(
        self,
        organization_id: int,  # 租户隔离：只搜本企业
        query_vector: list[float],  # 问题的 embedding 向量
        *,
        query_text: str | None = None,  # 原文问题（做关键词分）
        kb_ids: list[int] | None = None,  # 限定知识库；None=本企业全部
        top_k: int = 5,  # 返回前几条
        min_score: float = 0.0,  # 低于此分丢弃
        vector_weight: float = 0.7,  # 向量分权重；1=纯向量
    ) -> list[ScoredChunk]:
        # ---------- ① 查本企业已就绪切片 ----------
        stmt = (
            select(DocumentChunk, Document.filename)  # 切片 + 文件名
            .join(Document, Document.id == DocumentChunk.document_id)  # 关联文档表
            .where(
                DocumentChunk.organization_id == organization_id,  # 租户条件
                DocumentChunk.embedding.is_not(None),  # 必须有向量
                Document.status == "ready",  # 文档入库成功才可检索
            )
        )
        if kb_ids:  # 若指定了知识库 ID 列表
            stmt = stmt.where(Document.kb_id.in_(kb_ids))  # 再过滤 kb
        stmt = stmt.order_by(DocumentChunk.id).limit(MAX_SCAN_ROWS)  # 限制扫描量

        rows = (await self.session.execute(stmt)).all()  # 执行查询
        if not rows:  # 没有任何切片
            return []

        # ---------- ② 解码向量，算余弦 ----------
        matrix = np.vstack([decode_vector(row[0].embedding) for row in rows])  # N×D 矩阵
        query = np.asarray(query_vector, dtype=np.float32)  # 问题向量

        if matrix.shape[1] != query.shape[0]:  # 维度不一致（换过 embedding 模型）
            return []  # 不可比，直接空结果

        # 归一化后点积 = 余弦相似度
        cosine = _normalize(matrix) @ (query / (np.linalg.norm(query) or 1.0))
        vector_scores = np.clip(cosine, 0.0, 1.0)  # 负相似截到 0，与关键词分同量纲

        # ---------- ③ 混合：向量分 + 关键词覆盖率 ----------
        weight = min(max(vector_weight, 0.0), 1.0)  # 权重夹到 [0,1]
        if query_text and weight < 1.0:  # 需要关键词支路时
            query_tokens = tokenize(query_text)  # 问题分词
            lexical = np.array(  # 每条切片的关键词分
                [keyword_score(query_tokens, row[0].content) for row in rows],
                dtype=np.float32,
            )
            scores = weight * vector_scores + (1.0 - weight) * lexical  # 加权求和
        else:
            scores = vector_scores  # 纯向量

        # ---------- ④ 取 top_k ----------
        order = np.argsort(scores)[::-1][:top_k]  # 分数从高到低的下标

        results: list[ScoredChunk] = []
        for index in order:  # 按排名组装结果
            score = float(scores[index])
            if score < min_score:  # 低于阈值跳过
                continue
            chunk, filename = rows[int(index)]  # 还原切片与文件名
            results.append(ScoredChunk(chunk=chunk, score=score, filename=filename))
        return results
