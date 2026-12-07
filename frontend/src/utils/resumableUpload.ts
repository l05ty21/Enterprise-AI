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
  /** 当前正在处理 / 刚完成的分片序号（0-based），无则为 -1 */
  currentChunk: number
  chunkSize: number
  fileSize: number
  /** 已确认落盘的字节数 */
  uploadedBytes: number
  /** 续传起点分片（首次上传为 0） */
  resumeFromChunk: number
  /** 是否从断点继续 */
  resumed: boolean
  message: string
  /** 给人看的位置说明，例如「已传到 2.1 / 5.0 MB（第 3/5 片）」 */
  positionLabel: string
  /** 分片暂存目录说明（上传中） */
  tempStorageLabel: string | null
  /** 合并入库后的最终存放说明 */
  finalStorageLabel: string | null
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

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

function uploadedBytesOf(
  uploadedCount: number,
  totalChunks: number,
  chunkSize: number,
  fileSize: number,
): number {
  if (uploadedCount <= 0) return 0
  if (uploadedCount >= totalChunks) return fileSize
  if (uploadedCount === totalChunks - 1) {
    // 未传完最后一片时，前面整片按 chunkSize 计
    return Math.min(fileSize, uploadedCount * chunkSize)
  }
  return Math.min(fileSize, uploadedCount * chunkSize)
}

function buildPositionLabel(progress: {
  phase: ResumableProgress['phase']
  uploadedChunks: number
  totalChunks: number
  currentChunk: number
  chunkSize: number
  fileSize: number
  resumed: boolean
  resumeFromChunk: number
}): string {
  const bytes = uploadedBytesOf(
    progress.uploadedChunks,
    progress.totalChunks,
    progress.chunkSize,
    progress.fileSize,
  )
  const sizePart = `${formatBytes(bytes)} / ${formatBytes(progress.fileSize)}`
  const chunkPart = `第 ${Math.min(progress.uploadedChunks, progress.totalChunks)}/${progress.totalChunks} 片`

  if (progress.phase === 'init') {
    return progress.resumed
      ? `准备从断点续传：第 ${progress.resumeFromChunk + 1} 片起（已有 ${sizePart}）`
      : `准备上传：0 / ${formatBytes(progress.fileSize)}`
  }
  if (progress.phase === 'merging') {
    return `分片已齐：${sizePart}，正在合并入库`
  }
  if (progress.phase === 'done') {
    return `上传完成：${formatBytes(progress.fileSize)}`
  }
  if (progress.currentChunk >= 0) {
    const start = progress.currentChunk * progress.chunkSize
    const end = Math.min(progress.fileSize, start + progress.chunkSize)
    return `当前位置：${chunkPart} · ${sizePart}（本片字节 ${start}–${end}）`
  }
  return `当前位置：${chunkPart} · ${sizePart}`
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
  const report = (
    partial: Partial<ResumableProgress> &
      Pick<ResumableProgress, 'phase' | 'message'> & {
        totalChunks: number
        uploadedChunks: number
        chunkSize: number
        fileSize: number
        resumed: boolean
        resumeFromChunk: number
      },
  ) => {
    const currentChunk = partial.currentChunk ?? -1
    const uploadedBytes =
      partial.uploadedBytes ??
      uploadedBytesOf(
        partial.uploadedChunks,
        partial.totalChunks,
        partial.chunkSize,
        partial.fileSize,
      )
    const percent =
      partial.percent ??
      (partial.phase === 'done'
        ? 100
        : partial.phase === 'merging'
          ? 95
          : Math.min(90, Math.round((partial.uploadedChunks / Math.max(partial.totalChunks, 1)) * 90)))
    const base = {
      phase: partial.phase,
      percent,
      uploadedChunks: partial.uploadedChunks,
      totalChunks: partial.totalChunks,
      currentChunk,
      chunkSize: partial.chunkSize,
      fileSize: partial.fileSize,
      uploadedBytes,
      resumeFromChunk: partial.resumeFromChunk,
      resumed: partial.resumed,
      message: partial.message,
      positionLabel: '',
      tempStorageLabel: partial.tempStorageLabel ?? null,
      finalStorageLabel: partial.finalStorageLabel ?? null,
    }
    base.positionLabel = partial.positionLabel ?? buildPositionLabel(base)
    onProgress?.(base)
  }

  let tempStorageLabel: string | null = null

  report({
    phase: 'init',
    message: '初始化上传会话…',
    uploadedChunks: 0,
    totalChunks: 1,
    chunkSize: DEFAULT_CHUNK_SIZE,
    fileSize: file.size,
    resumed: false,
    resumeFromChunk: 0,
    tempStorageLabel: null,
  })

  let uploadId = loadUploadId(kbId, file)
  let chunkSize = DEFAULT_CHUNK_SIZE
  let totalChunks = Math.ceil(file.size / chunkSize) || 1
  let uploadedSet = new Set<number>()
  let resumed = false
  let resumeFromChunk = 0

  if (uploadId) {
    try {
      const { data: status } = await knowledgeApi.getUploadStatus(kbId, uploadId)
      chunkSize = status.chunk_size
      totalChunks = status.total_chunks
      uploadedSet = new Set(status.uploaded_chunks)
      tempStorageLabel = status.temp_storage_label ?? null
      resumed = uploadedSet.size > 0
      resumeFromChunk = totalChunks
      for (let i = 0; i < totalChunks; i += 1) {
        if (!uploadedSet.has(i)) {
          resumeFromChunk = i
          break
        }
      }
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
    tempStorageLabel = init.temp_storage_label ?? null
    resumed = false
    resumeFromChunk = 0
    saveUploadId(kbId, file, uploadId)
  }

  const pending = Array.from({ length: totalChunks }, (_, index) => index).filter(
    (index) => !uploadedSet.has(index),
  )

  report({
    phase: 'uploading',
    message: pending.length
      ? resumed
        ? `从第 ${resumeFromChunk + 1} 片继续，剩余 ${pending.length}/${totalChunks} 个分片`
        : `开始上传，共 ${totalChunks} 个分片`
      : '分片已齐全，准备合并…',
    uploadedChunks: uploadedSet.size,
    totalChunks,
    chunkSize,
    fileSize: file.size,
    resumed,
    resumeFromChunk,
    currentChunk: pending[0] ?? -1,
    tempStorageLabel,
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
      chunkSize,
      fileSize: file.size,
      resumed,
      resumeFromChunk,
      currentChunk: index,
      tempStorageLabel,
    })
  })

  report({
    phase: 'merging',
    message: '合并分片并向量化入库…',
    uploadedChunks: totalChunks,
    totalChunks,
    chunkSize,
    fileSize: file.size,
    resumed,
    resumeFromChunk,
    percent: 95,
    currentChunk: -1,
    tempStorageLabel,
  })

  try {
    const { data } = await knowledgeApi.completeUpload(kbId, uploadId)
    clearUploadId(kbId, file)
    report({
      phase: 'done',
      message: '上传完成',
      uploadedChunks: totalChunks,
      totalChunks,
      chunkSize,
      fileSize: file.size,
      resumed,
      resumeFromChunk,
      percent: 100,
      currentChunk: -1,
      tempStorageLabel: null,
      finalStorageLabel: data.storage_label ?? data.storage_path ?? null,
    })
    return data
  } catch (error) {
    // 合并失败保留 upload_id，方便下次续传/重试 complete
    throw error
  }
}
