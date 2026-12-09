<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { Camera, UserFilled } from '@element-plus/icons-vue'

import FaceLivenessCapture, {
  type LivenessResult,
} from '@/components/FaceLivenessCapture.vue'
import { attendanceApi } from '@/api/attendance'
import { resolveErrorMessage } from '@/api/client'
import { authApi } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const forcePassword = computed(
  () => auth.user?.must_change_password || route.query.force_password === '1',
)
/** 平台超管免检；其余企业账号都可录入人脸 */
const canEnrollFace = computed(() => !auth.isSuperuser && Boolean(auth.user))

const profileRef = ref<FormInstance>()
const passwordRef = ref<FormInstance>()
const savingProfile = ref(false)
const savingPassword = ref(false)
const faceDialogVisible = ref(false)
const faceSubmitting = ref(false)

const profileForm = reactive({
  real_name: auth.user?.real_name ?? '',
  email: auth.user?.email ?? '',
  phone: auth.user?.phone ?? '',
})

const passwordForm = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

const profileRules: FormRules = {
  email: [
    { required: true, message: '请输入邮箱', trigger: 'blur' },
    { type: 'email', message: '邮箱格式不正确', trigger: 'blur' },
  ],
  phone: [
    { required: true, message: '请输入手机号', trigger: 'blur' },
    {
      pattern: /^1[3-9]\d{9}$/,
      message: '请输入 11 位有效手机号',
      trigger: 'blur',
    },
  ],
}

const passwordRules: FormRules = {
  old_password: [{ required: true, message: '请输入原密码', trigger: 'blur' }],
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) => {
        if (!value || value.length < 8 || !/[A-Za-z]/.test(value) || !/\d/.test(value)) {
          callback(new Error('至少 8 位，且同时包含字母和数字'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
  confirm_password: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) => {
        if (value !== passwordForm.new_password) {
          callback(new Error('两次输入的密码不一致'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
}

async function saveProfile(): Promise<void> {
  if (!profileRef.value) {
    return
  }
  const valid = await profileRef.value.validate().catch(() => false)
  if (!valid) {
    return
  }
  savingProfile.value = true
  try {
    const { data } = await authApi.updateProfile({
      real_name: profileForm.real_name || null,
      email: profileForm.email.trim(),
      phone: profileForm.phone.trim(),
    })
    auth.user = data
    ElMessage.success('资料已更新')
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '更新失败'))
  } finally {
    savingProfile.value = false
  }
}

function openFaceEnroll(): void {
  if (!canEnrollFace.value) {
    ElMessage.warning('当前账号无需或无权录入人脸')
    return
  }
  faceDialogVisible.value = true
}

async function submitFaceEnroll(result: LivenessResult): Promise<void> {
  faceSubmitting.value = true
  try {
    const { data } = await attendanceApi.registerFace(result)
    if (auth.user) {
      auth.user.face_registered = data.registered
    }
    faceDialogVisible.value = false
    ElMessage.success('人脸录入成功，可用于打卡')
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '人脸录入失败'))
  } finally {
    faceSubmitting.value = false
  }
}

async function changePassword(): Promise<void> {
  if (!passwordRef.value) {
    return
  }
  const valid = await passwordRef.value.validate().catch(() => false)
  if (!valid) {
    return
  }
  savingPassword.value = true
  try {
    const wasForced = Boolean(forcePassword.value)
    await authApi.changePassword({
      old_password: passwordForm.old_password,
      new_password: passwordForm.new_password,
    })
    passwordForm.old_password = ''
    passwordForm.new_password = ''
    passwordForm.confirm_password = ''
    passwordRef.value.resetFields()
    await auth.fetchMe()
    if (wasForced) {
      ElMessage.success('密码已修改，可以继续使用系统')
      await router.replace('/dashboard')
    } else {
      ElMessage.success('密码已修改')
    }
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '修改密码失败'))
  } finally {
    savingPassword.value = false
  }
}
</script>

<template>
  <div class="page-container">
    <el-alert
      v-if="forcePassword"
      type="warning"
      :closable="false"
      show-icon
      title="首次登录请先修改密码"
      description="出于安全考虑，使用初始密码登录后必须修改密码，完成后即可正常使用系统。"
      style="margin-bottom: 16px"
    />
    <el-row :gutter="16">
      <el-col :xs="24" :md="10">
        <el-card shadow="never" header="账号信息">
          <el-descriptions :column="1" border>
            <el-descriptions-item label="用户名">
              {{ auth.user?.username }}
            </el-descriptions-item>
            <el-descriptions-item label="姓名">
              {{ auth.user?.real_name || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="企业">
              {{ auth.user?.organization_name || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="部门">
              {{ auth.user?.department_name || '未分配' }}
            </el-descriptions-item>
            <el-descriptions-item label="角色">
              <el-tag
                v-for="role in auth.roles"
                :key="role.id"
                size="small"
                effect="plain"
                style="margin-right: 6px"
              >
                {{ role.name }}
              </el-tag>
              <span v-if="!auth.roles.length">—</span>
            </el-descriptions-item>
            <el-descriptions-item label="权限点">
              {{ auth.user?.permissions.length ?? 0 }} 项
            </el-descriptions-item>
            <el-descriptions-item v-if="!auth.isSuperuser" label="人脸档案">
              <div class="face-status-row">
                <el-tag
                  :type="auth.user?.face_registered ? 'success' : 'warning'"
                  size="small"
                >
                  {{ auth.user?.face_registered ? '已录入' : '未录入' }}
                </el-tag>
                <el-button type="primary" link :icon="Camera" @click="openFaceEnroll">
                  {{ auth.user?.face_registered ? '重新录入' : '录入人脸' }}
                </el-button>
              </div>
            </el-descriptions-item>
            <el-descriptions-item v-else label="人脸档案">
              <el-tag type="info" size="small">平台超管免检</el-tag>
            </el-descriptions-item>
          </el-descriptions>
        </el-card>

        <el-card
          v-if="canEnrollFace"
          shadow="never"
          header="人脸录入"
          style="margin-top: 16px"
        >
          <div class="face-enroll">
            <p class="face-enroll-tip">
              {{
                auth.user?.face_registered
                  ? '已录入人脸。可点下方按钮重新打开摄像头更新档案。'
                  : '尚未录入人脸。点击「录入人脸」打开摄像头，完成左右转头与眨眼后提交。'
              }}
            </p>
            <div class="face-enroll-actions">
              <el-button type="primary" size="large" :icon="Camera" @click="openFaceEnroll">
                {{ auth.user?.face_registered ? '重新录入人脸' : '录入人脸' }}
              </el-button>
              <el-button
                v-if="auth.has('menu:attendance')"
                :icon="UserFilled"
                @click="router.push('/attendance')"
              >
                去人脸打卡
              </el-button>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col :xs="24" :md="14">
        <el-card shadow="never" header="基本资料">
          <el-form ref="profileRef" :model="profileForm" :rules="profileRules" label-width="80px">
            <el-form-item label="姓名">
              <el-input v-model="profileForm.real_name" placeholder="真实姓名" />
            </el-form-item>
            <el-form-item label="邮箱" prop="email">
              <el-input v-model="profileForm.email" placeholder="必填，用于找回密码" />
            </el-form-item>
            <el-form-item label="手机号" prop="phone">
              <el-input v-model="profileForm.phone" placeholder="必填，11 位手机号" />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="savingProfile" @click="saveProfile">
                保存资料
              </el-button>
            </el-form-item>
          </el-form>
        </el-card>

        <el-card shadow="never" header="修改密码" style="margin-top: 16px">
          <el-form
            ref="passwordRef"
            :model="passwordForm"
            :rules="passwordRules"
            label-width="80px"
          >
            <el-form-item label="原密码" prop="old_password">
              <el-input v-model="passwordForm.old_password" type="password" show-password />
            </el-form-item>
            <el-form-item label="新密码" prop="new_password">
              <el-input v-model="passwordForm.new_password" type="password" show-password />
            </el-form-item>
            <el-form-item label="确认密码" prop="confirm_password">
              <el-input v-model="passwordForm.confirm_password" type="password" show-password />
            </el-form-item>
            <el-form-item>
              <el-button type="danger" :loading="savingPassword" @click="changePassword">
                修改密码
              </el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog
      v-model="faceDialogVisible"
      title="摄像头录入人脸"
      width="640px"
      destroy-on-close
      append-to-body
    >
      <FaceLivenessCapture
        title="活体采集（左转 / 右转 / 眨眼）"
        :submit-text="faceSubmitting ? '提交中…' : '提交录入'"
        @complete="submitFaceEnroll"
        @cancel="faceDialogVisible = false"
      />
    </el-dialog>
  </div>
</template>

<style scoped>
.face-status-row {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.face-enroll-tip {
  margin: 0 0 12px;
  color: #606266;
  font-size: 14px;
  line-height: 1.6;
}

.face-enroll-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
</style>
