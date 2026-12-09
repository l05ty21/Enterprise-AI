import { apiClient } from './client'

import type {
  KBDocument,
  KnowledgeBase,
  KnowledgeBasePayload,
  ResumableChunkResult,
  ResumableInitPayload,
  ResumableInitResult,
  ResumableStatus,
  SearchHit,
  SearchPayload,
} from '@/types/knowledge'
import type { MessageResponse } from '@/types/api'

export const knowledgeApi = {
  listBases() {
    return apiClient.get<KnowledgeBase[]>('/knowledge-bases')
  },

  createBase(payload: KnowledgeBasePayload) {
    return apiClient.post<KnowledgeBase>('/knowledge-bases', payload)
  },

  updateBase(id: number, payload: Partial<KnowledgeBasePayload>) {
    return apiClient.put<KnowledgeBase>(`/knowledge-bases/${id}`, payload)
  },

  deleteBase(id: number) {
    return apiClient.delete<MessageResponse>(`/knowledge-bases/${id}`)
  },

  listDocuments(kbId: number) {
    return apiClient.get<KBDocument[]>(`/knowledge-bases/${kbId}/documents`)
  },

  /** 整文件直传（兼容旧逻辑）；大文件请走断点续传 */
  uploadDocument(kbId: number, file: File) {
    const form = new FormData()
    form.append('file', file)
    return apiClient.post<KBDocument>(`/knowledge-bases/${kbId}/documents`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 300000,
    })
  },

  initUpload(kbId: number, payload: ResumableInitPayload) {
    return apiClient.post<ResumableInitResult>(`/knowledge-bases/${kbId}/uploads`, payload)
  },

  getUploadStatus(kbId: number, uploadId: string) {
    // 旧 upload_id 失效属于续传探测的正常情况，勿弹全局「会话不存在」
    return apiClient.get<ResumableStatus>(
      `/knowledge-bases/${kbId}/uploads/${uploadId}`,
      { silent: true },
    )
  },

  uploadChunk(kbId: number, uploadId: string, chunkIndex: number, blob: Blob) {
    const form = new FormData()
    form.append('chunk', blob, `chunk-${chunkIndex}.part`)
    return apiClient.put<ResumableChunkResult>(
      `/knowledge-bases/${kbId}/uploads/${uploadId}/chunks/${chunkIndex}`,
      form,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 120000,
      },
    )
  },

  completeUpload(kbId: number, uploadId: string) {
    return apiClient.post<KBDocument>(
      `/knowledge-bases/${kbId}/uploads/${uploadId}/complete`,
      null,
      { timeout: 300000 },
    )
  },

  abortUpload(kbId: number, uploadId: string) {
    return apiClient.delete<MessageResponse>(`/knowledge-bases/${kbId}/uploads/${uploadId}`)
  },

  deleteDocument(kbId: number, documentId: number) {
    return apiClient.delete<MessageResponse>(
      `/knowledge-bases/${kbId}/documents/${documentId}`,
    )
  },

  search(payload: SearchPayload) {
    return apiClient.post<SearchHit[]>('/knowledge-bases/search/query', payload)
  },
}
