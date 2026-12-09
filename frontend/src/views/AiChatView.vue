<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ChatDotRound,
  Delete,
  EditPen,
  Files,
  Plus,
  Promotion,
  VideoPause,
} from '@element-plus/icons-vue'

import { aiApi } from '@/api/ai'
import { resolveErrorMessage } from '@/api/client'
import { knowledgeApi } from '@/api/knowledge'
import { useAuthStore } from '@/stores/auth'
import type { ChatPayload, Citation, ConversationSummary } from '@/types/ai'
import type { KnowledgeBase } from '@/types/knowledge'

interface Bubble {
  role: 'user' | 'assistant'
  content: string
  error?: boolean
  citations?: Citation[]
}

const auth = useAuthStore()

const bubbles = ref<Bubble[]>([])
const draft = ref('')
const sending = ref(false)
const elapsedMs = ref(0)
const modelName = ref('')
const listEl = ref<HTMLElement | null>(null)
let controller: AbortController | null = null
let startedAt = 0

const conversations = ref<ConversationSummary[]>([])
const activeConversationId = ref<number | null>(null)
const historyLoading = ref(false)
const switching = ref(false)

const canUseKnowledge = computed(() => auth.has('knowledge:read'))
const kbEnabled = ref(false)
const kbList = ref<KnowledgeBase[]>([])
const selectedKbs = ref<number[]>([])

const suggestions = [
  '用三句话介绍一下这个平台的能力',
  '帮我写一段部门周报的开头',
  '把「本周完成了用户模块开发」润色得更正式一些',
  '解释一下 JWT 和 Session 的区别',
]

const canChat = computed(() => auth.has('ai:chat'))
const isEmpty = computed(() => bubbles.value.length === 0)

function scrollToBottom(): void {
  nextTick(() => {
    if (listEl.value) {
      listEl.value.scrollTop = listEl.value.scrollHeight
    }
  })
}

watch(bubbles, scrollToBottom, { deep: true })

function relativeTime(value: string | null): string {
  if (!value) return ''
  const ts = new Date(value).getTime()
  if (Number.isNaN(ts)) return ''
  const diff = Math.max(0, Date.now() - ts)
  const minute = 60_000
  const hour = 60 * minute
  const day = 24 * hour
  if (diff < minute) return '刚刚'
  if (diff < hour) return `${Math.floor(diff / minute)}m`
  if (diff < day) return `${Math.floor(diff / hour)}h`
  if (diff < 30 * day) return `${Math.floor(diff / day)}d`
  return new Date(ts).toLocaleDateString()
}

async function loadConversations(): Promise<void> {
  if (!canChat.value) return
  historyLoading.value = true
  try {
    const { data } = await aiApi.listConversations({ page: 1, page_size: 50 })
    conversations.value = data.items
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '加载历史会话失败'))
  } finally {
    historyLoading.value = false
  }
}

function buildContextMessages(): ChatPayload['messages'] {
  // 上下文记忆：把本会话已完成的 user/assistant 轮次一并传给模型
  return bubbles.value
    .filter((item) => item.content && !item.error)
    .filter((item) => item.role === 'user' || item.role === 'assistant')
    .map((item) => ({ role: item.role, content: item.content }))
}

async function send(text?: string): Promise<void> {
  const content = (text ?? draft.value).trim()
  if (!content || sending.value) return
  if (!canChat.value) {
    ElMessage.error('当前账号没有 AI 对话权限')
    return
  }

  draft.value = ''
  sending.value = true
  elapsedMs.value = 0
  bubbles.value.push({ role: 'user', content })
  bubbles.value.push({ role: 'assistant', content: '' })
  const target = bubbles.value[bubbles.value.length - 1]

  const payload: ChatPayload = {
    conversation_id: activeConversationId.value,
    messages: buildContextMessages(),
    system_prompt: '你是智企协同平台的企业助手，回答简洁、专业，使用简体中文。',
    knowledge_base_ids: kbEnabled.value ? [...selectedKbs.value] : null,
  }

  startedAt = performance.now()
  controller = new AbortController()

  try {
    await aiApi.streamChat(
      payload,
      {
        onConversationId(id) {
          activeConversationId.value = id
        },
        onDelta(delta) {
          target.content += delta
        },
        onCitations(list) {
          target.citations = list
        },
        onError(message) {
          target.error = true
          target.content = target.content || message
          const lowered = message.toLowerCase()
          // 会话可能未落库或 id 已失效，清掉避免下一轮继续外键失败
          if (
            message.includes('会话') ||
            message.includes('保存失败') ||
            lowered.includes('foreign key') ||
            lowered.includes('1452') ||
            lowered.includes('rolled back')
          ) {
            activeConversationId.value = null
          }
          ElMessage.error(
            message.length > 120 ? '会话保存失败，请刷新后新建对话重试' : message,
          )
        },
      },
      controller.signal,
    )
    await loadConversations()
  } catch (error) {
    if ((error as Error).name === 'AbortError') {
      target.content += target.content ? '\n\n（已停止）' : '（已停止）'
    } else {
      target.error = true
      target.content = target.content || '请求失败，请稍后重试'
    }
  } finally {
    elapsedMs.value = Math.round(performance.now() - startedAt)
    sending.value = false
    controller = null
    if (!modelName.value) modelName.value = 'qwen-plus'
  }
}

function stop(): void {
  controller?.abort()
}

function startNewChat(): void {
  if (sending.value) stop()
  activeConversationId.value = null
  bubbles.value = []
  elapsedMs.value = 0
}

async function openConversation(id: number): Promise<void> {
  if (switching.value || id === activeConversationId.value) return
  if (sending.value) {
    ElMessage.warning('请先等待当前回复结束或点击停止')
    return
  }
  switching.value = true
  try {
    const { data } = await aiApi.getConversation(id)
    activeConversationId.value = data.id
    bubbles.value = data.messages
      .filter((item) => item.role === 'user' || item.role === 'assistant')
      .map((item) => {
        const citations = Array.isArray(item.references_json)
          ? (item.references_json as Citation[])
          : undefined
        return {
          role: item.role as 'user' | 'assistant',
          content: item.content || '',
          citations,
        }
      })
    elapsedMs.value = 0
    const lastAssistant = [...data.messages].reverse().find((item) => item.role === 'assistant')
    if (lastAssistant?.model_name) modelName.value = lastAssistant.model_name
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '打开会话失败'))
  } finally {
    switching.value = false
  }
}

async function renameConversation(item: ConversationSummary, event: Event): Promise<void> {
  event.stopPropagation()
  try {
    const { value } = await ElMessageBox.prompt('修改会话标题', '重命名', {
      inputValue: item.title || '',
      confirmButtonText: '保存',
      cancelButtonText: '取消',
      inputPattern: /\S+/,
      inputErrorMessage: '标题不能为空',
    })
    const title = value.trim()
    await aiApi.renameConversation(item.id, title)
    item.title = title
    ElMessage.success('已重命名')
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error(resolveErrorMessage(error, '重命名失败'))
  }
}

async function removeConversation(item: ConversationSummary, event: Event): Promise<void> {
  event.stopPropagation()
  try {
    await ElMessageBox.confirm(`确定删除「${item.title || '未命名会话'}」吗？`, '删除会话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await aiApi.deleteConversation(item.id)
    conversations.value = conversations.value.filter((row) => row.id !== item.id)
    if (activeConversationId.value === item.id) {
      startNewChat()
    }
    ElMessage.success('已删除')
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error(resolveErrorMessage(error, '删除失败'))
  }
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    void send()
  }
}

onBeforeUnmount(() => controller?.abort())

onMounted(async () => {
  await loadConversations()
  if (!canUseKnowledge.value) return
  try {
    const { data } = await knowledgeApi.listBases()
    kbList.value = data
  } catch {
    /* 知识库加载失败不影响普通对话 */
  }
})
</script>

<template>
  <div class="chat-page">
    <aside class="history-panel">
      <div class="history-header">
        <span class="history-title">历史记录</span>
        <el-button type="primary" :icon="Plus" size="small" @click="startNewChat">新对话</el-button>
      </div>
      <div v-loading="historyLoading || switching" class="history-list">
        <el-empty
          v-if="!conversations.length && !historyLoading"
          description="暂无历史会话"
          :image-size="64"
        />
        <button
          v-for="item in conversations"
          :key="item.id"
          type="button"
          class="history-item"
          :class="{ active: item.id === activeConversationId }"
          @click="openConversation(item.id)"
        >
          <div class="history-item-main">
            <span class="history-item-title">{{ item.title || '未命名会话' }}</span>
            <span class="history-item-time">{{ relativeTime(item.updated_at || item.created_at) }}</span>
          </div>
          <div class="history-item-actions">
            <el-button
              :icon="EditPen"
              text
              size="small"
              title="重命名"
              @click="renameConversation(item, $event)"
            />
            <el-button
              :icon="Delete"
              text
              size="small"
              title="删除"
              @click="removeConversation(item, $event)"
            />
          </div>
        </button>
      </div>
    </aside>

    <el-card shadow="never" class="chat-card">
      <template #header>
        <div class="chat-header">
          <div class="chat-title">
            <el-icon class="chat-icon"><ChatDotRound /></el-icon>
            <span>AI 助手</span>
            <el-tag size="small" type="success" effect="plain">{{ modelName || 'qwen-plus' }}</el-tag>
            <el-tag v-if="activeConversationId" size="small" effect="plain" type="info">
              上下文已记忆
            </el-tag>
          </div>
          <div class="chat-actions">
            <template v-if="canUseKnowledge">
              <el-switch
                v-model="kbEnabled"
                size="small"
                active-text="知识库"
                inline-prompt
                style="--el-switch-on-color: #13ce66"
              />
              <el-select
                v-if="kbEnabled"
                v-model="selectedKbs"
                multiple
                collapse-tags
                collapse-tags-tooltip
                clearable
                size="small"
                placeholder="全部知识库"
                class="kb-select"
              >
                <el-option
                  v-for="kb in kbList"
                  :key="kb.id"
                  :label="kb.name"
                  :value="kb.id"
                />
              </el-select>
            </template>
            <span v-if="elapsedMs" class="elapsed">{{ (elapsedMs / 1000).toFixed(1) }}s</span>
            <el-button :icon="Plus" text @click="startNewChat">新对话</el-button>
          </div>
        </div>
      </template>

      <div ref="listEl" class="chat-list">
        <el-empty v-if="isEmpty" description="还没有对话，试试下面的问题">
          <div class="suggestions">
            <el-tag
              v-for="item in suggestions"
              :key="item"
              class="suggestion"
              effect="plain"
              @click="send(item)"
            >
              {{ item }}
            </el-tag>
          </div>
        </el-empty>

        <div v-for="(item, index) in bubbles" :key="index" class="bubble-row" :class="item.role">
          <el-avatar :size="32" class="bubble-avatar">
            {{ item.role === 'user' ? auth.displayName.slice(0, 1) : 'AI' }}
          </el-avatar>
          <div class="bubble" :class="{ error: item.error }">
            <span v-if="item.content">{{ item.content }}</span>
            <span v-else class="typing">思考中…</span>
            <div v-if="item.citations && item.citations.length" class="citations">
              <div class="citations-title">
                <el-icon><Files /></el-icon>
                参考了 {{ item.citations.length }} 个片段
              </div>
              <div
                v-for="(cite, i) in item.citations"
                :key="cite.chunk_id"
                class="citation"
              >
                <span class="citation-index">[{{ i + 1 }}]</span>
                <span class="citation-file">{{ cite.filename }}</span>
                <span class="citation-score">{{ (cite.score * 100).toFixed(0) }}%</span>
                <div class="citation-snippet">{{ cite.snippet }}</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="chat-input">
        <el-input
          v-model="draft"
          type="textarea"
          :rows="3"
          resize="none"
          maxlength="2000"
          show-word-limit
          placeholder="输入问题，Enter 发送，Shift + Enter 换行；同会话会自动带上上下文"
          :disabled="!canChat"
          @keydown="onKeydown"
        />
        <div class="input-actions">
          <el-button v-if="sending" :icon="VideoPause" @click="stop">停止</el-button>
          <el-button
            v-else
            type="primary"
            :icon="Promotion"
            :disabled="!draft.trim() || !canChat"
            @click="send()"
          >
            发送
          </el-button>
        </div>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.chat-page {
  display: flex;
  gap: 12px;
  height: calc(100vh - 100px);
  min-height: 520px;
}

.history-panel {
  display: flex;
  flex-direction: column;
  width: 260px;
  min-width: 220px;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  overflow: hidden;
}

.history-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  border-bottom: 1px solid #ebeef5;
}

.history-title {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.history-list {
  flex: 1;
  min-height: 0;
  padding: 8px;
  overflow-y: auto;
}

.history-item {
  display: flex;
  align-items: center;
  gap: 4px;
  width: 100%;
  padding: 10px 8px 10px 10px;
  margin-bottom: 4px;
  text-align: left;
  cursor: pointer;
  background: transparent;
  border: none;
  border-radius: 8px;
  transition: background 0.15s ease;
}

.history-item:hover {
  background: #f5f7fa;
}

.history-item.active {
  background: #ecf5ff;
}

.history-item-main {
  flex: 1;
  min-width: 0;
}

.history-item-title {
  display: block;
  overflow: hidden;
  font-size: 13px;
  line-height: 1.4;
  color: #303133;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.history-item-time {
  display: block;
  margin-top: 2px;
  font-size: 12px;
  color: #909399;
}

.history-item-actions {
  display: flex;
  flex: none;
  opacity: 0;
  transition: opacity 0.15s ease;
}

.history-item:hover .history-item-actions,
.history-item.active .history-item-actions {
  opacity: 1;
}

.chat-card {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  height: 100%;
}

.chat-card :deep(.el-card__body) {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  padding: 0;
}

.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.chat-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
}

.chat-icon {
  color: #409eff;
}

.chat-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
}

.elapsed {
  font-size: 12px;
  color: #909399;
}

.chat-list {
  flex: 1;
  min-height: 0;
  padding: 20px;
  overflow-y: auto;
}

.suggestions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
}

.suggestion {
  cursor: pointer;
}

.bubble-row {
  display: flex;
  gap: 10px;
  margin-bottom: 18px;
}

.bubble-row.user {
  flex-direction: row-reverse;
}

.bubble-avatar {
  flex: none;
  background: #409eff;
}

.bubble-row.user .bubble-avatar {
  background: #67c23a;
}

.bubble {
  max-width: 72%;
  padding: 10px 14px;
  font-size: 14px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
  background: #f4f4f5;
  border-radius: 10px;
}

.bubble-row.user .bubble {
  color: #fff;
  background: #409eff;
}

.bubble.error {
  color: #f56c6c;
  background: #fef0f0;
}

.typing {
  color: #909399;
}

.kb-select {
  width: 190px;
}

.citations {
  padding-top: 10px;
  margin-top: 10px;
  border-top: 1px dashed #dcdfe6;
}

.citations-title {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 8px;
  font-size: 12px;
  color: #909399;
}

.citation {
  padding: 6px 8px;
  margin-bottom: 6px;
  font-size: 12px;
  background: #fff;
  border-left: 3px solid #67c23a;
  border-radius: 4px;
}

.citation-index {
  font-weight: 600;
  color: #67c23a;
}

.citation-file {
  margin: 0 8px;
  color: #303133;
}

.citation-score {
  color: #909399;
}

.citation-snippet {
  margin-top: 3px;
  color: #606266;
  line-height: 1.6;
}

.chat-input {
  padding: 12px 20px 16px;
  border-top: 1px solid #ebeef5;
}

.input-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}

@media (max-width: 900px) {
  .chat-page {
    flex-direction: column;
    height: auto;
  }

  .history-panel {
    width: 100%;
    max-height: 220px;
  }
}
</style>
