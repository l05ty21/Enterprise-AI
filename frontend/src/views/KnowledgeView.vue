<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import {
  ElMessage,
  ElMessageBox,
  type UploadRequestOptions,
  type FormInstance,
  type FormRules,
} from 'element-plus'
import {
  Delete,
  Document as DocumentIcon,
  Files,
  Plus,
  Search,
  UploadFilled,
} from '@element-plus/icons-vue'

import { knowledgeApi } from '@/api/knowledge'
import { resolveErrorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import type { KBDocument, KnowledgeBase, SearchHit } from '@/types/knowledge'
import {
  uploadKnowledgeDocumentResumable,
  type ResumableProgress,
} from '@/utils/resumableUpload'

const auth = useAuthStore()

const bases = ref<KnowledgeBase[]>([])
const documents = ref<KBDocument[]>([])
const selectedId = ref<number | null>(null)
const loadingBases = ref(false)
const loadingDocs = ref(false)
const uploading = ref(false)
const uploadProgress = ref<ResumableProgress | null>(null)
/** 失败后仍保留，方便上传者看到断在哪 */
const lastCheckpoint = ref<ResumableProgress | null>(null)
const lastCheckpointTip = ref('')
const lastUploadFileName = ref('')
/** 上传成功后告诉上传者文件最终存哪儿 */
const lastStored = ref<{
  filename: string
  kbName: string
  storageLabel: string
  documentId: number
} | null>(null)

const dialogVisible = ref(false)
const saving = ref(false)
const formRef = ref<FormInstance>()
const form = reactive({ name: '', description: '', visibility: 'org' })

const rules: FormRules = {
  name: [{ required: true, message: '请输入知识库名称', trigger: 'blur' }],
}

const query = ref('')
const searching = ref(false)
const hits = ref<SearchHit[]>([])

const canCreate = computed(() => auth.has('knowledge:create'))
const canDelete = computed(() => auth.has('knowledge:delete'))
const selected = computed(
  () => bases.value.find((item) => item.id === selectedId.value) ?? null,
)

function formatSize(bytes: number | null): string {
  if (!bytes) return '-'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function statusTag(status: string): 'success' | 'danger' | 'warning' {
  if (status === 'ready') return 'success'
  if (status === 'failed') return 'danger'
  return 'warning'
}

function statusText(status: string): string {
  return { ready: '已就绪', failed: '失败', processing: '处理中', pending: '等待中' }[status] ?? status
}

function documentRowClassName({ row }: { row: KBDocument }): string {
  if (lastStored.value && row.id === lastStored.value.documentId) {
    return 'doc-row-just-uploaded'
  }
  return ''
}

async function loadBases(): Promise<void> {
  loadingBases.value = true
  try {
    const { data } = await knowledgeApi.listBases()
    bases.value = data
    if (data.length && !data.some((item) => item.id === selectedId.value)) {
      selectedId.value = data[0].id
      await loadDocuments()
    }
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '加载知识库失败'))
  } finally {
    loadingBases.value = false
  }
}

async function loadDocuments(): Promise<void> {
  if (!selectedId.value) {
    documents.value = []
    return
  }
  loadingDocs.value = true
  try {
    const { data } = await knowledgeApi.listDocuments(selectedId.value)
    documents.value = data
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '加载文档失败'))
  } finally {
    loadingDocs.value = false
  }
}

async function selectBase(id: number): Promise<void> {
  if (selectedId.value === id) return
  selectedId.value = id
  hits.value = []
  query.value = ''
  await loadDocuments()
}

function openCreate(): void {
  form.name = ''
  form.description = ''
  form.visibility = 'org'
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

async function submitCreate(): Promise<void> {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  saving.value = true
  try {
    const { data } = await knowledgeApi.createBase({
      name: form.name.trim(),
      description: form.description.trim() || null,
      visibility: form.visibility,
    })
    ElMessage.success('知识库已创建')
    dialogVisible.value = false
    await loadBases()
    selectedId.value = data.id
    await loadDocuments()
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '创建失败'))
  } finally {
    saving.value = false
  }
}

async function removeBase(): Promise<void> {
  if (!selected.value) return
  try {
    await ElMessageBox.confirm(
      `删除「${selected.value.name}」会同时删除其下 ${selected.value.document_count} 个文档和全部向量，确定吗？`,
      '删除知识库',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await knowledgeApi.deleteBase(selected.value.id)
    ElMessage.success('已删除')
    selectedId.value = null
    documents.value = []
    hits.value = []
    await loadBases()
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '删除失败'))
  }
}

async function removeDocument(row: KBDocument): Promise<void> {
  if (!selectedId.value) return
  try {
    await ElMessageBox.confirm(`确定删除文档「${row.filename}」？`, '删除文档', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await knowledgeApi.deleteDocument(selectedId.value, row.id)
    ElMessage.success('已删除')
    await loadDocuments()
    await loadBases()
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '删除失败'))
  }
}

async function handleUpload(options: UploadRequestOptions): Promise<void> {
  if (!selectedId.value) return
  const file = options.file as File
  if (file.size > 20 * 1024 * 1024) {
    ElMessage.warning('单文件不能超过 20 MB')
    ;(options.onError as (err: unknown) => void)(new Error('file too large'))
    return
  }
  uploading.value = true
  lastUploadFileName.value = file.name
  lastCheckpoint.value = null
  lastCheckpointTip.value = ''
  lastStored.value = null
  uploadProgress.value = {
    phase: 'init',
    percent: 0,
    uploadedChunks: 0,
    totalChunks: 1,
    currentChunk: -1,
    chunkSize: 1024 * 1024,
    fileSize: file.size,
    uploadedBytes: 0,
    resumeFromChunk: 0,
    resumed: false,
    message: '准备断点续传…',
    positionLabel: `准备上传：0 / ${formatSize(file.size)}`,
    tempStorageLabel: null,
    finalStorageLabel: null,
  }
  try {
    const data = await uploadKnowledgeDocumentResumable(
      selectedId.value,
      file,
      (progress) => {
        uploadProgress.value = progress
        lastCheckpoint.value = progress
        lastCheckpointTip.value = progress.positionLabel
      },
    )
    options.onSuccess(data)
    lastCheckpoint.value = null
    lastCheckpointTip.value = ''
    const where = data.storage_label || data.storage_path || ''
    const kbName = selected.value?.name || '当前知识库'
    if (where) {
      lastStored.value = {
        filename: data.filename,
        kbName,
        storageLabel: where,
        documentId: data.id,
      }
      ElMessage.success(`「${data.filename}」已入库。存放位置：${where}`)
      void ElMessageBox.alert(
        `文件：${data.filename}\n知识库：${kbName}\n存放位置：${where}\n\n也可在下方文档列表「存放位置」列查看。`,
        '文件已保存',
        { confirmButtonText: '知道了', type: 'success' },
      )
    } else {
      ElMessage.success(`「${data.filename}」已入库，共 ${data.chunk_count} 个切片`)
    }
    await loadDocuments()
    await loadBases()
  } catch (error) {
    // element-plus 的 onError 期望 UploadAjaxError，这里只关心「让上传组件进入失败态」
    ;(options.onError as (err: unknown) => void)(error)
    // 用断言打断 vue-tsc 对 ref 的控制流收窄（否则会变成 never）
    const checkpoint = lastCheckpoint.value as ResumableProgress | null
    const reason = resolveErrorMessage(error, '上传失败')
    // 分片已齐时失败多半是合并/向量化，不是网络中断；文案要和真实阶段一致
    if (checkpoint?.phase === 'merging') {
      ElMessage.error(
        `${reason}。分片已全部上传，再次选择同一文件将重试合并入库（无需重传分片）。`,
      )
    } else if (checkpoint?.positionLabel) {
      ElMessage.error(
        `${reason}。断点：${checkpoint.positionLabel}。请再次选择同一文件从断点续传。`,
      )
    } else {
      ElMessage.error(`${reason}（可再次选择同一文件续传）`)
    }
  } finally {
    uploading.value = false
    uploadProgress.value = null
  }
}

async function runSearch(): Promise<void> {
  const text = query.value.trim()
  if (!text || !selectedId.value) return
  searching.value = true
  try {
    const { data } = await knowledgeApi.search({
      query: text,
      kb_ids: [selectedId.value],
      top_k: 5,
    })
    hits.value = data
    if (!data.length) ElMessage.info('没有命中任何片段，试试换个问法')
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '检索失败'))
  } finally {
    searching.value = false
  }
}

onMounted(loadBases)
</script>

<template>
  <el-row :gutter="16" class="kb-page">
    <el-col :span="7">
      <el-card shadow="never" class="kb-list-card">
        <template #header>
          <div class="card-header">
            <span class="card-title">知识库</span>
            <el-button
              v-if="canCreate"
              type="primary"
              size="small"
              :icon="Plus"
              @click="openCreate"
            >
              新建
            </el-button>
          </div>
        </template>

        <div v-loading="loadingBases" class="kb-list">
          <el-empty v-if="!bases.length" description="还没有知识库" :image-size="70" />
          <div
            v-for="item in bases"
            :key="item.id"
            class="kb-item"
            :class="{ active: item.id === selectedId }"
            @click="selectBase(item.id)"
          >
            <div class="kb-item-title">{{ item.name }}</div>
            <div class="kb-item-desc">{{ item.description || '暂无描述' }}</div>
            <div class="kb-item-meta">
              <el-tag size="small" effect="plain">{{ item.document_count }} 文档</el-tag>
              <el-tag size="small" effect="plain" type="info">
                {{ item.chunk_count }} 切片
              </el-tag>
            </div>
          </div>
        </div>
      </el-card>
    </el-col>

    <el-col :span="17">
      <el-card v-if="selected" shadow="never">
        <template #header>
          <div class="card-header">
            <div>
              <span class="card-title">{{ selected.name }}</span>
              <el-tag size="small" effect="plain" class="ml-8">
                {{ selected.visibility === 'private' ? '私有' : selected.visibility === 'department' ? '部门可见' : '全企业可见' }}
              </el-tag>
            </div>
            <el-button
              v-if="canDelete"
              type="danger"
              size="small"
              text
              :icon="Delete"
              @click="removeBase"
            >
              删除知识库
            </el-button>
          </div>
        </template>

        <!-- 上传区（断点续传） -->
        <el-upload
          v-if="canCreate"
          drag
          :accept="'.txt,.md,.csv,.pdf,.docx'"
          :show-file-list="false"
          :http-request="handleUpload"
          :disabled="uploading"
          class="uploader"
        >
          <el-icon class="upload-icon"><UploadFilled /></el-icon>
          <div class="upload-text">
            {{
              uploading
                ? uploadProgress?.message || '正在分片上传…'
                : '把文件拖到这里，或点击选择'
            }}
          </div>
          <div class="upload-hint">
            支持 txt / md / csv / pdf / docx，单文件不超过 20 MB；中断后选同一文件可续传，页面会显示断点位置
          </div>
        </el-upload>
        <div v-if="uploading && uploadProgress" class="upload-progress">
          <el-progress
            :percentage="uploadProgress.percent"
            :stroke-width="10"
            :status="uploadProgress.phase === 'done' ? 'success' : undefined"
          />
          <div class="upload-position">
            <div class="upload-position-title">上传进度位置</div>
            <div class="upload-position-main">{{ uploadProgress.positionLabel }}</div>
            <div v-if="uploadProgress.tempStorageLabel" class="upload-storage">
              <span class="upload-storage-label">暂存目录</span>
              <code>{{ uploadProgress.tempStorageLabel }}</code>
            </div>
            <div v-if="uploadProgress.finalStorageLabel" class="upload-storage">
              <span class="upload-storage-label">最终存放</span>
              <code>{{ uploadProgress.finalStorageLabel }}</code>
            </div>
            <div class="upload-progress-meta">
              文件「{{ lastUploadFileName }}」·
              {{ uploadProgress.uploadedChunks }}/{{ uploadProgress.totalChunks }} 分片 ·
              {{ uploadProgress.message }}
            </div>
          </div>
        </div>
        <div
          v-else-if="lastCheckpoint && lastCheckpoint.phase !== 'done'"
          class="upload-progress upload-checkpoint"
        >
          <div class="upload-position">
            <div class="upload-position-title">上次断点位置</div>
            <div class="upload-position-main">{{ lastCheckpoint.positionLabel }}</div>
            <div v-if="lastCheckpoint.tempStorageLabel" class="upload-storage">
              <span class="upload-storage-label">暂存目录</span>
              <code>{{ lastCheckpoint.tempStorageLabel }}</code>
            </div>
            <div class="upload-progress-meta">
              文件「{{ lastUploadFileName }}」· 已确认
              {{ lastCheckpoint.uploadedChunks }}/{{ lastCheckpoint.totalChunks }} 分片 ·
              <template v-if="lastCheckpoint.phase === 'merging'">
                分片已齐，再次选择同一文件将重试合并/向量化入库
              </template>
              <template v-else>
                再次选择同一文件即可从该位置续传
              </template>
            </div>
          </div>
        </div>
        <div v-else-if="lastStored" class="upload-stored">
          <div class="upload-stored-title">文件已保存</div>
          <div class="upload-stored-row">
            <span class="upload-storage-label">文件</span>
            <span>{{ lastStored.filename }}</span>
          </div>
          <div class="upload-stored-row">
            <span class="upload-storage-label">知识库</span>
            <span>{{ lastStored.kbName }}</span>
          </div>
          <div class="upload-stored-row">
            <span class="upload-storage-label">存放位置</span>
            <code>{{ lastStored.storageLabel }}</code>
          </div>
          <div class="upload-progress-meta">下方文档列表「存放位置」列也可长期查看</div>
        </div>

        <!-- 文档列表 -->
        <el-table
          v-loading="loadingDocs"
          :data="documents"
          border
          stripe
          class="doc-table"
          :row-class-name="documentRowClassName"
        >
          <el-table-column label="文件名" min-width="220">
            <template #default="{ row }">
              <el-icon class="doc-icon"><DocumentIcon /></el-icon>
              <span>{{ row.filename }}</span>
              <el-tag
                v-if="lastStored && row.id === lastStored.documentId"
                size="small"
                type="success"
                effect="plain"
                class="just-uploaded-tag"
              >
                刚上传
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="大小" width="100">
            <template #default="{ row }">{{ formatSize(row.file_size) }}</template>
          </el-table-column>
          <el-table-column label="存放位置" min-width="360" show-overflow-tooltip>
            <template #default="{ row }">
              <code v-if="row.storage_label || row.storage_path" class="storage-path">
                {{ row.storage_label || row.storage_path }}
              </code>
              <span v-else class="storage-empty">-</span>
            </template>
          </el-table-column>
          <el-table-column label="切片" width="80">
            <template #default="{ row }">{{ row.chunk_count }}</template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="statusTag(row.status)" size="small" effect="plain">
                {{ statusText(row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="90" fixed="right">
            <template #default="{ row }">
              <el-button
                v-if="canDelete"
                text
                type="danger"
                size="small"
                :icon="Delete"
                @click="removeDocument(row)"
              >
                删除
              </el-button>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="还没有文档，上传一个试试" :image-size="70" />
          </template>
        </el-table>

        <!-- 检索测试 -->
        <div class="search-panel">
          <div class="section-title">
            <el-icon><Search /></el-icon>
            <span>语义检索测试</span>
          </div>
          <div class="search-bar">
            <el-input
              v-model="query"
              placeholder="例如：出差住宿报销上限是多少？"
              clearable
              @keyup.enter="runSearch"
            />
            <el-button type="primary" :loading="searching" @click="runSearch">检索</el-button>
          </div>

          <div v-if="hits.length" class="hits">
            <div v-for="(hit, index) in hits" :key="hit.chunk_id" class="hit">
              <div class="hit-head">
                <span class="hit-index">[{{ index + 1 }}]</span>
                <el-icon><Files /></el-icon>
                <span class="hit-file">{{ hit.filename }}</span>
                <el-tag size="small" type="success" effect="plain">
                  相似度 {{ (hit.score * 100).toFixed(1) }}%
                </el-tag>
              </div>
              <div class="hit-content">{{ hit.content }}</div>
            </div>
          </div>
        </div>
      </el-card>

      <el-card v-else shadow="never" class="empty-card">
        <el-empty description="从左侧选择一个知识库，或新建一个" />
      </el-card>
    </el-col>

    <el-dialog v-model="dialogVisible" title="新建知识库" width="480px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="名称" prop="name">
          <el-input v-model="form.name" placeholder="例如 人事制度库" maxlength="128" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="3"
            placeholder="这个知识库放什么内容"
            maxlength="2000"
          />
        </el-form-item>
        <el-form-item label="可见范围">
          <el-select v-model="form.visibility" class="full">
            <el-option label="全企业可见" value="org" />
            <el-option label="部门可见" value="department" />
            <el-option label="仅自己" value="private" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>
  </el-row>
</template>

<style scoped>
.kb-page {
  height: calc(100vh - 100px);
}

.kb-list-card {
  height: 100%;
}

.kb-list {
  max-height: calc(100vh - 220px);
  overflow-y: auto;
}

.kb-item {
  padding: 10px 12px;
  margin-bottom: 8px;
  cursor: pointer;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  transition: all 0.15s;
}

.kb-item:hover {
  border-color: #c6e2ff;
  background: #f5f9ff;
}

.kb-item.active {
  border-color: #409eff;
  background: #ecf5ff;
}

.kb-item-title {
  font-weight: 600;
  color: #303133;
}

.kb-item-desc {
  margin: 4px 0 8px;
  font-size: 12px;
  color: #909399;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kb-item-meta {
  display: flex;
  gap: 6px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.card-title {
  font-size: 16px;
  font-weight: 600;
}

.ml-8 {
  margin-left: 8px;
}

.uploader {
  margin-bottom: 16px;
}

.upload-icon {
  font-size: 42px;
  color: #c0c4cc;
}

.upload-text {
  margin-top: 8px;
  color: #606266;
}

.upload-hint {
  margin-top: 4px;
  font-size: 12px;
  color: #a8abb2;
}

.upload-progress {
  margin: -8px 0 16px;
}

.upload-checkpoint {
  padding: 10px 12px;
  background: #fdf6ec;
  border: 1px solid #f5dab1;
  border-radius: 6px;
}

.upload-position {
  margin-top: 8px;
}

.upload-position-title {
  font-size: 12px;
  color: #909399;
}

.upload-position-main {
  margin-top: 4px;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
  line-height: 1.5;
  word-break: break-all;
}

.upload-progress-meta {
  margin-top: 6px;
  font-size: 12px;
  color: #909399;
}

.upload-storage {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 8px;
  font-size: 12px;
  color: #606266;
}

.upload-storage-label {
  flex-shrink: 0;
  color: #909399;
}

.upload-storage code,
.storage-path {
  padding: 1px 6px;
  font-family: Consolas, 'Courier New', monospace;
  font-size: 12px;
  color: #303133;
  word-break: break-all;
  background: #f4f4f5;
  border-radius: 4px;
}

.storage-empty {
  color: #c0c4cc;
}

.upload-stored {
  margin: -8px 0 16px;
  padding: 12px 14px;
  background: #f0f9eb;
  border: 1px solid #c2e7b0;
  border-radius: 6px;
}

.upload-stored-title {
  margin-bottom: 8px;
  font-size: 14px;
  font-weight: 600;
  color: #67c23a;
}

.upload-stored-row {
  display: flex;
  gap: 8px;
  margin-top: 6px;
  font-size: 13px;
  color: #303133;
  line-height: 1.5;
}

.upload-stored-row .upload-storage-label {
  width: 64px;
}

.upload-stored-row code {
  padding: 1px 6px;
  font-family: Consolas, 'Courier New', monospace;
  font-size: 12px;
  word-break: break-all;
  background: #fff;
  border-radius: 4px;
}

.doc-table {
  margin-bottom: 16px;
}

.just-uploaded-tag {
  margin-left: 8px;
}

:deep(.doc-row-just-uploaded) {
  background: #f0f9eb !important;
}

.doc-icon {
  margin-right: 6px;
  color: #909399;
  vertical-align: middle;
}

.search-panel {
  padding-top: 8px;
  border-top: 1px dashed #ebeef5;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
  font-weight: 600;
  color: #303133;
}

.search-bar {
  display: flex;
  gap: 8px;
}

.hits {
  margin-top: 12px;
}

.hit {
  padding: 10px 12px;
  margin-bottom: 8px;
  background: #fafafa;
  border-left: 3px solid #409eff;
  border-radius: 4px;
}

.hit-head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
  font-size: 13px;
  color: #606266;
}

.hit-index {
  font-weight: 600;
  color: #409eff;
}

.hit-file {
  margin-right: auto;
}

.hit-content {
  font-size: 13px;
  line-height: 1.7;
  color: #303133;
  white-space: pre-wrap;
}

.empty-card {
  height: 100%;
}

.full {
  width: 100%;
}
</style>
