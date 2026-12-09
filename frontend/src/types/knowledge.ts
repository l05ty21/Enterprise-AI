export interface KnowledgeBase {
  id: number
  name: string
  description: string | null
  owner_id: number
  visibility: string
  status: number
  document_count: number
  chunk_count: number
  created_at: string | null
}

export interface KnowledgeBasePayload {
  name: string
  description?: string | null
  visibility?: string
}

export interface KBDocument {
  id: number
  kb_id: number
  filename: string
  file_type: string | null
  file_size: number | null
  status: string
  chunk_count: number
  error_message: string | null
  created_at: string | null
  /** 相对 UPLOAD_DIR 的路径，如 1/abc.pdf */
  storage_path?: string | null
  /** 本机完整绝对路径 */
  storage_label?: string | null
}

export interface SearchHit {
  chunk_id: number
  document_id: number
  filename: string
  content: string
  score: number
}

export interface SearchPayload {
  query: string
  kb_ids?: number[] | null
  top_k?: number
}

export interface ResumableInitPayload {
  filename: string
  file_size: number
  chunk_size?: number
  file_hash?: string | null
}

export interface ResumableInitResult {
  upload_id: string
  chunk_size: number
  total_chunks: number
  uploaded_chunks: number[]
  temp_storage_path?: string | null
  temp_storage_label?: string | null
}

export interface ResumableStatus {
  upload_id: string
  filename: string
  file_size: number
  chunk_size: number
  total_chunks: number
  uploaded_chunks: number[]
  completed_chunks: number
  done: boolean
  temp_storage_path?: string | null
  temp_storage_label?: string | null
}

export interface ResumableChunkResult {
  upload_id: string
  chunk_index: number
  uploaded_chunks: number[]
  completed_chunks: number
  done: boolean
}

export interface Citation {
  document_id: number
  filename: string
  chunk_id: number
  score: number
  snippet: string
}
