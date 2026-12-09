<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'

import { authApi } from '@/api/auth'
import { resolveErrorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const formRef = ref<FormInstance>()
const loading = ref(false)

const form = reactive({
  organization_code: '',
  username: '',
  password: '',
})

const forgotVisible = ref(false)
const forgotStep = ref<1 | 2>(1)
const sendingCode = ref(false)
const resetting = ref(false)
const forgotRef = ref<FormInstance>()
const forgotForm = reactive({
  organization_code: '',
  channel: 'email' as 'email' | 'phone',
  account: '',
  code: '',
  new_password: '',
  confirm_password: '',
  masked_target: '',
})

// 演示账号：领导演示期间固定展示；正式对外可改回读 VITE_SHOW_DEMO_ACCOUNT
const SHOW_DEMO_ACCOUNT = true
const DEMO_ACCOUNT = {
  organization_code: 'demo',
  username: 'admin',
  password: 'Admin@123456',
}

function fillDemo(): void {
  form.organization_code = DEMO_ACCOUNT.organization_code
  form.username = DEMO_ACCOUNT.username
  form.password = DEMO_ACCOUNT.password
  formRef.value?.clearValidate()
  ElMessage.success('已填入演示账号，直接点登录即可')
}

const rules: FormRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

const forgotRules: FormRules = {
  organization_code: [{ required: true, message: '请输入企业编码', trigger: 'blur' }],
  account: [
    { required: true, message: '请输入邮箱或手机号', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) => {
        const v = (value || '').trim()
        if (forgotForm.channel === 'email') {
          if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)) {
            callback(new Error('请输入有效邮箱'))
            return
          }
        } else if (!/^1[3-9]\d{9}$/.test(v)) {
          callback(new Error('请输入 11 位手机号'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
  code: [{ required: true, message: '请输入验证码', trigger: 'blur' }],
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
        if (value !== forgotForm.new_password) {
          callback(new Error('两次密码不一致'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
}

function openForgot(): void {
  forgotStep.value = 1
  forgotForm.organization_code = form.organization_code || DEMO_ACCOUNT.organization_code
  forgotForm.channel = 'email'
  forgotForm.account = ''
  forgotForm.code = ''
  forgotForm.new_password = ''
  forgotForm.confirm_password = ''
  forgotForm.masked_target = ''
  forgotVisible.value = true
}

async function sendForgotCode(): Promise<void> {
  if (!forgotRef.value) return
  const ok = await forgotRef.value
    .validateField(['organization_code', 'account'])
    .then(() => true)
    .catch(() => false)
  if (!ok) return
  sendingCode.value = true
  try {
    const { data } = await authApi.sendForgotPasswordCode({
      organization_code: forgotForm.organization_code.trim(),
      channel: forgotForm.channel,
      account: forgotForm.account.trim(),
    })
    forgotForm.masked_target = data.masked_target
    // 真实邮件/短信：验证码只发到邮箱或手机，绝不回填到页面
    forgotForm.code = ''
    forgotStep.value = 2
    ElMessage.success(data.message || '验证码已发送，请查收邮箱或短信')
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '发送验证码失败'))
  } finally {
    sendingCode.value = false
  }
}

async function submitForgotReset(): Promise<void> {
  if (!forgotRef.value) return
  const valid = await forgotRef.value.validate().catch(() => false)
  if (!valid) return
  resetting.value = true
  try {
    await authApi.resetForgotPassword({
      organization_code: forgotForm.organization_code.trim(),
      channel: forgotForm.channel,
      account: forgotForm.account.trim(),
      code: forgotForm.code.trim(),
      new_password: forgotForm.new_password,
    })
    ElMessage.success('密码已重置，请使用新密码登录')
    forgotVisible.value = false
    form.password = ''
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '重置失败'))
  } finally {
    resetting.value = false
  }
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value || loading.value) {
    // loading 期间重复点击/回车直接忽略，避免发出两次登录请求
    return
  }
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) {
    return
  }

  loading.value = true
  try {
    await auth.login({
      username: form.username.trim(),
      password: form.password,
      organization_code: form.organization_code.trim() || undefined,
    })
    ElMessage.success(
      auth.isSuperuser || auth.user?.face_registered
        ? '登录成功'
        : '登录成功。检测到尚未注册人脸，请尽快在「人脸打卡」完成注册',
    )
    const redirect = (route.query.redirect as string) || '/dashboard'
    await router.replace(redirect)
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '登录失败，请检查账号密码'))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <section class="login-brand">
      <div class="brand-inner">
        <div class="brand-logo">智</div>
        <h1>智企协同</h1>
        <p class="brand-subtitle">Enterprise AI · 企业级 AI SaaS 平台</p>
        <ul class="brand-points">
          <li>统一身份与 RBAC 权限，多企业数据隔离</li>
          <li>云端 + 本地模型自由切换的 AI 网关</li>
          <li>知识库 RAG、工单、审批一体化协同</li>
        </ul>
        <p class="brand-footer">第二阶段已上线：AI 模型网关 · 流式对话</p>
      </div>
    </section>

    <section class="login-panel">
      <div class="login-card">
        <h2>欢迎回来</h2>
        <p class="login-tip">请使用企业账号登录管理后台</p>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          size="large"
          label-position="top"
          @submit.prevent="handleSubmit"
        >
          <el-form-item label="企业编码" prop="organization_code">
            <el-input v-model="form.organization_code" placeholder="例如 demo" clearable />
          </el-form-item>

          <el-form-item label="用户名" prop="username">
            <el-input v-model="form.username" placeholder="请输入用户名" :prefix-icon="User" clearable />
          </el-form-item>

          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              type="password"
              placeholder="请输入密码"
              :prefix-icon="Lock"
              show-password
            />
          </el-form-item>

          <div class="login-extra">
            <button type="button" class="link-btn" @click="openForgot">忘记密码？</button>
          </div>

          <el-button
            type="primary"
            class="login-button"
            :loading="loading"
            native-type="submit"
          >
            登录
          </el-button>
        </el-form>

        <p class="login-tip">账号由企业管理员在「组织管理 → 用户管理」中创建，如需开通请联系管理员。</p>

        <el-dialog
          v-model="forgotVisible"
          title="找回密码"
          width="460px"
          destroy-on-close
          append-to-body
        >
          <el-form ref="forgotRef" :model="forgotForm" :rules="forgotRules" label-width="96px">
            <el-form-item label="企业编码" prop="organization_code">
              <el-input v-model="forgotForm.organization_code" placeholder="例如 demo" />
            </el-form-item>
            <el-form-item label="验证方式">
              <el-radio-group v-model="forgotForm.channel" :disabled="forgotStep === 2">
                <el-radio-button value="email">邮箱</el-radio-button>
                <el-radio-button value="phone">手机号</el-radio-button>
              </el-radio-group>
            </el-form-item>
            <el-form-item
              :label="forgotForm.channel === 'email' ? '邮箱' : '手机号'"
              prop="account"
            >
              <el-input
                v-model="forgotForm.account"
                :placeholder="forgotForm.channel === 'email' ? '注册邮箱' : '11 位手机号'"
                :disabled="forgotStep === 2"
              />
            </el-form-item>

            <template v-if="forgotStep === 2">
              <el-alert
                type="success"
                :closable="false"
                show-icon
                style="margin-bottom: 12px"
                :title="`验证码已发送至 ${forgotForm.masked_target || '账号'}`"
                :description="
                  forgotForm.channel === 'email'
                    ? '请到该邮箱查收（含垃圾箱/订阅邮件）；发件人是系统 SMTP 邮箱，10 分钟内有效'
                    : '请查收手机短信，10 分钟内有效'
                "
              />
              <el-form-item label="验证码" prop="code">
                <el-input
                  v-model="forgotForm.code"
                  placeholder="请到邮箱/手机查看后手动填写"
                  autocomplete="one-time-code"
                  maxlength="6"
                />
              </el-form-item>
              <el-form-item label="新密码" prop="new_password">
                <el-input
                  v-model="forgotForm.new_password"
                  type="password"
                  show-password
                  placeholder="至少 8 位，含字母和数字"
                />
              </el-form-item>
              <el-form-item label="确认密码" prop="confirm_password">
                <el-input
                  v-model="forgotForm.confirm_password"
                  type="password"
                  show-password
                />
              </el-form-item>
            </template>
          </el-form>
          <template #footer>
            <el-button @click="forgotVisible = false">取消</el-button>
            <el-button
              v-if="forgotStep === 1"
              type="primary"
              :loading="sendingCode"
              @click="sendForgotCode"
            >
              发送验证码
            </el-button>
            <template v-else>
              <el-button @click="forgotStep = 1">返回</el-button>
              <el-button type="primary" :loading="resetting" @click="submitForgotReset">
                重置密码
              </el-button>
            </template>
          </template>
        </el-dialog>

        <div v-if="SHOW_DEMO_ACCOUNT" class="demo-box">
          <span class="demo-label">演示账号</span>
          <span class="demo-values">
            <code>{{ DEMO_ACCOUNT.organization_code }}</code>
            <span class="demo-sep">/</span>
            <code>{{ DEMO_ACCOUNT.username }}</code>
            <span class="demo-sep">/</span>
            <code>{{ DEMO_ACCOUNT.password }}</code>
          </span>
          <button type="button" class="demo-fill" @click="fillDemo">一键填充</button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.login-page {
  display: flex;
  min-height: 100vh;
}

.login-brand {
  flex: 1.1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48px;
  color: #fff;
  background: linear-gradient(135deg, #1f2d3d 0%, #2b3a55 45%, #4a3f7a 100%);
}

.brand-inner {
  max-width: 420px;
}

.brand-logo {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background: linear-gradient(135deg, #409eff, #6f42c1);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24px;
  font-weight: 700;
  margin-bottom: 24px;
}

.brand-inner h1 {
  margin: 0 0 8px;
  font-size: 34px;
  letter-spacing: 2px;
}

.brand-subtitle {
  margin: 0 0 32px;
  color: #b1b3b8;
}

.brand-points {
  margin: 0;
  padding-left: 20px;
  line-height: 2;
  color: #dcdfe6;
}

.brand-footer {
  margin-top: 40px;
  font-size: 13px;
  color: #8d9095;
}

.login-panel {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40px;
  background: #fff;
}

.login-card {
  width: 100%;
  max-width: 380px;
}

.login-card h2 {
  margin: 0 0 8px;
  font-size: 26px;
}

.login-tip {
  margin: 0 0 28px;
  color: #909399;
  font-size: 14px;
}

.login-extra {
  display: flex;
  justify-content: flex-end;
  margin: -4px 0 8px;
}

.link-btn {
  padding: 0;
  border: none;
  background: none;
  color: #409eff;
  cursor: pointer;
  font-size: 13px;
}

.link-btn:hover {
  text-decoration: underline;
}

.login-button {
  width: 100%;
  margin-top: 8px;
}

.login-tip {
  margin: 20px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: #909399;
  text-align: center;
}

.demo-box {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 24px;
  padding: 10px 14px;
  font-size: 13px;
  background: #f5f9ff;
  border: 1px dashed #c6e2ff;
  border-radius: 10px;
}

.demo-label {
  flex: none;
  color: #606266;
}

.demo-values {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.demo-values code {
  padding: 2px 7px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  color: #409eff;
  background: #fff;
  border-radius: 5px;
}

.demo-sep {
  color: #c0c4cc;
}

.demo-fill {
  flex: none;
  margin-left: auto;
  padding: 0;
  font-size: 13px;
  color: #409eff;
  background: none;
  border: none;
  cursor: pointer;
}

.demo-fill:hover {
  text-decoration: underline;
}

@media (max-width: 900px) {
  .login-brand {
    display: none;
  }
}
</style>
