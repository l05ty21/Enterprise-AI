import { knowledgeApi } from '@/api/knowledge'
import type { KBDocument } from '@/types/knowledge'

const DEFAULT_CHUNK_SIZE = 1024 * 1024
const MAX_RETRIES = 3
const CONCURRENCY = 2
const STORAGE_PREFIX = 'kb-resumable:'

export interface ResumableProgress {
  phase: 'init' | 'uploading' | 'merging' | 'done'
  percent: number
  uploadedChunks: number
  totalChunks: number
  message: string
}

function fileKey(kbId: number, file: File): string {
  return `${STORAGE_PREFIX}${kbId}:${file.name}:${file.size}:${file.lastModified}`
}

function loadUploadId(kbId: number, file: File): string | null {
  try {
    return localStorage.getItem(fileKey(kbId, file))
  } catch {
    return null
  }
}

function saveUploadId(kbId: number, file: File, uploadId: string): void {
  try {
    localStorage.setItem(fileKey(kbId, file), uploadId)
  } catch {
    /* ignore quota */
  }
}

function clearUploadId(kbId: number, file: File): void {
  try {
    localStorage.removeItem(fileKey(kbId, file))
  } catch {
    /* ignore */
  }
}

async function sleep(ms: number): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, ms))
}

async function uploadChunkWithRetry(
  kbId: number,
  uploadId: string,
  index: number,
  blob: Blob,
): Promise<void> {
  let lastError: unknown
  for (let attempt = 1; attempt <= MAX_RETRIES; attempt += 1) {
    try {
      await knowledgeApi.uploadChunk(kbId, uploadId, index, blob)
      return
    } catch (error) {
      lastError = error
      if (attempt < MAX_RETRIES) {
        await sleep(300 * attempt)
      }
    }
  }
  throw lastError
}

async function runPool<T>(
  items: T[],
  limit: number,
  worker: (item: T) => Promise<void>,
): Promise<void> {
  const queue = [...items]
  const runners = Array.from({ length: Math.min(limit, queue.length || 1) }, async () => {
    while (queue.length) {
      const item = queue.shift()
      if (item === undefined) return
      await worker(item)
    }
  })
  await Promise.all(runners)
}

/**
 * 知识库文档断点续传：
 * 1) 复用 localStorage 里的 upload_id（同文件名/大小/mtime）
 * 2) 查询已上传分片，只传缺失分片
 * 3) 全部完成后合并入库
 */
export async function uploadKnowledgeDocumentResumable(
  kbId: number,
  file: File,
  onProgress?: (progress: ResumableProgress) => void,
): Promise<KBDocument> {
  const report = (partial: Partial<ResumableProgress> & Pick<ResumableProgress, 'phase' | 'message'>) => {
    const total = partial.totalChunks ?? 1
    const uploaded = partial.uploadedChunks ?? 0
    const percent =
      partial.percent ??
      (partial.phase === 'done'
        ? 100
        : partial.phase === 'merging'
          ? 95
          : Math.min(90, Math.round((uploaded / total) * 90)))
    onProgress?.({
      phase: partial.phase,
      percent,
      uploadedChunks: uploaded,
      totalChunks: total,
      message: partial.message,
    })
  }

  report({ phase: 'init', message: '初始化上传会话…', uploadedChunks: 0, totalChunks: 1 })

  let uploadId = loadUploadId(kbId, file)
  let chunkSize = DEFAULT_CHUNK_SIZE
  let totalChunks = Math.ceil(file.size / chunkSize) || 1
  let uploadedSet = new Set<number>()

  if (uploadId) {
    try {
      const { data: status } = await knowledgeApi.getUploadStatus(kbId, uploadId)
      chunkSize = status.chunk_size
      totalChunks = status.total_chunks
      uploadedSet = new Set(status.uploaded_chunks)
    } catch {
      uploadId = null
      clearUploadId(kbId, file)
    }
  }

  if (!uploadId) {
    const { data: init } = await knowledgeApi.initUpload(kbId, {
      filename: file.name,
      file_size: file.size,
      chunk_size: DEFAULT_CHUNK_SIZE,
    })
    uploadId = init.upload_id
    chunkSize = init.chunk_size
    totalChunks = init.total_chunks
    uploadedSet = new Set(init.uploaded_chunks)
    saveUploadId(kbId, file, uploadId)
  }

  const pending = Array.from({ length: totalChunks }, (_, index) => index).filter(
    (index) => !uploadedSet.has(index),
  )

  report({
    phase: 'uploading',
    message: pending.length
      ? `继续上传，剩余 ${pending.length}/${totalChunks} 个分片`
      : '分片已齐全，准备合并…',
    uploadedChunks: uploadedSet.size,
    totalChunks,
  })

  await runPool(pending, CONCURRENCY, async (index) => {
    const start = index * chunkSize
    const end = Math.min(file.size, start + chunkSize)
    const blob = file.slice(start, end)
    await uploadChunkWithRetry(kbId, uploadId!, index, blob)
    uploadedSet.add(index)
    report({
      phase: 'uploading',
      message: `已上传 ${uploadedSet.size}/${totalChunks} 个分片`,
      uploadedChunks: uploadedSet.size,
      totalChunks,
    })
  })

  report({
    phase: 'merging',
    message: '合并分片并向量化入库…',
    uploadedChunks: totalChunks,
    totalChunks,
    percent: 95,
  })

  try {
    const { data } = await knowledgeApi.completeUpload(kbId, uploadId)
    clearUploadId(kbId, file)
    report({
      phase: 'done',
      message: '上传完成',
      uploadedChunks: totalChunks,
      totalChunks,
      percent: 100,
    })
    return data
  } catch (error) {
    // 合并失败保留 upload_id，方便下次续传/重试 complete
    throw error
  }
}
