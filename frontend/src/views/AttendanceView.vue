<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Camera, Refresh, UserFilled } from '@element-plus/icons-vue'

import FaceLivenessCapture, {
  type LivenessResult,
} from '@/components/FaceLivenessCapture.vue'
import { attendanceApi } from '@/api/attendance'
import { resolveErrorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import type { AttendanceRecord, FaceStatus } from '@/types/attendance'

const auth = useAuthStore()

const loading = ref(false)
const faceStatus = ref<FaceStatus | null>(null)
const records = ref<AttendanceRecord[]>([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 10 })

const dialogVisible = ref(false)
const dialogMode = ref<'register' | 'check_in' | 'check_out'>('register')
const submitting = ref(false)
const previewVisible = ref(false)
const previewImage = ref('')

function formatTime(value?: string | null): string {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 19)
}

function checkTypeLabel(type: string): string {
  return type === 'check_out' ? '下班打卡' : '上班打卡'
}

async function loadStatus(): Promise<void> {
  const { data } = await attendanceApi.faceStatus()
  faceStatus.value = data
  if (auth.user) {
    auth.user.face_registered = data.registered
  }
}

async function loadRecords(): Promise<void> {
  const { data } = await attendanceApi.listRecords({
    page: query.page,
    page_size: query.page_size,
  })
  records.value = data.items
  total.value = data.total
}

async function refreshAll(): Promise<void> {
  loading.value = true
  try {
    await Promise.all([loadStatus(), loadRecords()])
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '加载打卡信息失败'))
  } finally {
    loading.value = false
  }
}

function openDialog(mode: 'register' | 'check_in' | 'check_out'): void {
  if (mode !== 'register' && !faceStatus.value?.registered) {
    ElMessage.warning('请先注册人脸后再打卡')
    dialogMode.value = 'register'
  } else {
    dialogMode.value = mode
  }
  dialogVisible.value = true
}

async function handleCapture(result: LivenessResult): Promise<void> {
  submitting.value = true
  try {
    if (dialogMode.value === 'register') {
      const { data } = await attendanceApi.registerFace(result)
      faceStatus.value = data
      if (auth.user) auth.user.face_registered = data.registered
      ElMessage.success('人脸注册成功，可用于打卡')
    } else {
      const record = await attendanceApi.checkIn({
        check_type: dialogMode.value,
        ...result,
      })
      ElMessage.success(
        `${checkTypeLabel(dialogMode.value)}成功（${formatTime(record.data.checked_at)}）`,
      )
      await loadRecords()
    }
    dialogVisible.value = false
    await loadStatus()
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '操作失败'))
  } finally {
    submitting.value = false
  }
}

async function viewFace(row: AttendanceRecord): Promise<void> {
  try {
    const { data } = await attendanceApi.getRecordFace(row.id)
    const raw = data.face_image_base64
    previewImage.value = raw.startsWith('data:')
      ? raw
      : `data:image/jpeg;base64,${raw}`
    previewVisible.value = true
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '无法加载人脸快照'))
  }
}

async function confirmReregister(): Promise<void> {
  try {
    await ElMessageBox.confirm('重新注册将覆盖已有人脸档案，是否继续？', '重新注册人脸', {
      type: 'warning',
    })
    openDialog('register')
  } catch {
    // cancel
  }
}

onMounted(() => {
  void refreshAll()
})
</script>

<template>
  <div class="page-container" v-loading="loading">
    <el-alert
      v-if="faceStatus && !faceStatus.registered"
      type="warning"
      show-icon
      :closable="false"
      title="尚未注册人脸"
      description="未注册人脸的账号不能打卡。请先完成摄像头活体检测并注册人脸（左右转头 + 眨眼）。"
      style="margin-bottom: 16px"
    />
    <el-alert
      v-else-if="faceStatus?.registered"
      type="success"
      show-icon
      :closable="false"
      title="人脸已注册"
      :description="`注册时间：${formatTime(faceStatus.registered_at)}。可以直接进行上下班打卡。`"
      style="margin-bottom: 16px"
    />

    <el-card shadow="never" class="status-card">
      <div class="table-toolbar">
        <div>
          <div class="page-title">人脸打卡</div>
          <div class="text-muted">
            摄像头活体检测（左转 / 右转 / 眨眼）通过后，人脸以 base64 存档，用于打卡核验。
          </div>
        </div>
        <div class="spacer" />
        <el-button :icon="Refresh" @click="refreshAll">刷新</el-button>
      </div>

      <div class="action-row">
        <el-button
          v-if="!faceStatus?.registered"
          type="primary"
          size="large"
          :icon="UserFilled"
          @click="openDialog('register')"
        >
          录入人脸
        </el-button>
        <template v-else>
          <el-button type="primary" :icon="Camera" @click="openDialog('check_in')">
            上班打卡
          </el-button>
          <el-button type="success" :icon="Camera" @click="openDialog('check_out')">
            下班打卡
          </el-button>
          <el-button :icon="UserFilled" @click="confirmReregister">重新录入人脸</el-button>
        </template>
      </div>
    </el-card>

    <el-card shadow="never" style="margin-top: 16px">
      <div class="page-title" style="margin-bottom: 12px">我的打卡记录</div>
      <el-table :data="records" border stripe>
        <el-table-column label="时间" min-width="170">
          <template #default="{ row }">{{ formatTime(row.checked_at) }}</template>
        </el-table-column>
        <el-table-column label="类型" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="row.check_type === 'check_out' ? 'success' : 'primary'" size="small">
              {{ checkTypeLabel(row.check_type) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="活体" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="row.liveness_passed ? 'success' : 'info'" size="small">
              {{ row.liveness_passed ? '通过' : '—' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="动作" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.liveness_actions || '—' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">{{ row.status || '—' }}</template>
        </el-table-column>
        <el-table-column label="人脸快照" width="110" align="center">
          <template #default="{ row }">
            <el-button
              v-if="row.has_face_image"
              type="primary"
              link
              @click="viewFace(row)"
            >
              查看
            </el-button>
            <span v-else>—</span>
          </template>
        </el-table-column>
      </el-table>
      <div class="pager">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.page_size"
          background
          layout="total, prev, pager, next"
          :total="total"
          @current-change="loadRecords()"
        />
      </div>
    </el-card>

    <el-dialog
      v-model="dialogVisible"
      :title="
        dialogMode === 'register'
          ? '注册人脸'
          : dialogMode === 'check_out'
            ? '下班打卡'
            : '上班打卡'
      "
      width="640px"
      destroy-on-close
      @closed="submitting = false"
    >
      <FaceLivenessCapture
        :title="dialogMode === 'register' ? '注册活体采集' : '打卡活体采集'"
        :submit-text="
          dialogMode === 'register' ? '提交注册' : submitting ? '提交中…' : '提交打卡'
        "
        @complete="handleCapture"
        @cancel="dialogVisible = false"
      />
    </el-dialog>

    <el-dialog v-model="previewVisible" title="打卡人脸快照" width="420px">
      <img v-if="previewImage" :src="previewImage" alt="face" class="face-full" />
    </el-dialog>
  </div>
</template>

<style scoped>
.page-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 4px;
}

.action-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 8px;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}

.face-full {
  width: 100%;
  border-radius: 8px;
}
</style>
