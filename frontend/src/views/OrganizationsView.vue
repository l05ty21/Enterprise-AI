<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { OfficeBuilding, Plus, Refresh } from '@element-plus/icons-vue'

import { resolveErrorMessage } from '@/api/client'
import { organizationsApi } from '@/api/organizations'
import type { OrganizationItem } from '@/types/organization'

const loading = ref(false)
const submitting = ref(false)
const dialogVisible = ref(false)
const items = ref<OrganizationItem[]>([])
const formRef = ref<FormInstance>()

const form = reactive({
  name: '',
  code: '',
  admin_username: 'admin',
  admin_password: '',
  admin_real_name: '企业管理员',
  admin_email: '',
  with_sample_departments: true,
})

const rules: FormRules = {
  name: [{ required: true, message: '请输入企业名称', trigger: 'blur' }],
  code: [
    { required: true, message: '请输入企业编码', trigger: 'blur' },
    {
      pattern: /^[a-zA-Z0-9_-]+$/,
      message: '仅字母、数字、下划线和短横线',
      trigger: 'blur',
    },
  ],
  admin_username: [{ required: true, message: '请输入管理员用户名', trigger: 'blur' }],
  admin_password: [
    { required: true, message: '请输入初始密码', trigger: 'blur' },
    { min: 8, message: '密码至少 8 位', trigger: 'blur' },
  ],
}

async function loadList(): Promise<void> {
  loading.value = true
  try {
    const { data } = await organizationsApi.list()
    items.value = data
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '企业列表加载失败'))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  form.name = ''
  form.code = ''
  form.admin_username = 'admin'
  form.admin_password = ''
  form.admin_real_name = '企业管理员'
  form.admin_email = ''
  form.with_sample_departments = true
  formRef.value?.clearValidate()
  dialogVisible.value = true
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    const { data } = await organizationsApi.provision({
      name: form.name.trim(),
      code: form.code.trim().toLowerCase(),
      admin_username: form.admin_username.trim(),
      admin_password: form.admin_password,
      admin_real_name: form.admin_real_name.trim() || null,
      admin_email: form.admin_email.trim() || null,
      with_sample_departments: form.with_sample_departments,
    })
    dialogVisible.value = false
    await loadList()
    await ElMessageBox.alert(
      `${data.message}\n\n企业：${data.organization.name}\n编码：${data.organization.code}\n管理员：${data.admin_username}\n\n默认试用 14 天。到期前请用该企业管理员登录，打开「系统设置 → 订阅计费」购买月/年套餐。`,
      '开通成功',
      { confirmButtonText: '知道了', type: 'success' },
    )
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '开通失败'))
  } finally {
    submitting.value = false
  }
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 19)
}

onMounted(() => {
  void loadList()
})
</script>

<template>
  <div class="page-container">
    <el-card shadow="never">
      <div class="table-toolbar">
        <div>
          <div class="page-title">开通企业</div>
          <div class="text-muted">
            平台超级管理员可为多家公司分别开通租户。每家默认试用 14 天；企业下单后请到「订单确认」核实到账并开通套餐。
          </div>
        </div>
        <div class="spacer" />
        <el-button :icon="Refresh" @click="loadList">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">开通企业</el-button>
      </div>

      <el-table v-loading="loading" :data="items" border stripe>
        <el-table-column label="企业" min-width="200">
          <template #default="{ row }">
            <div class="org-name">
              <el-icon><OfficeBuilding /></el-icon>
              <span>{{ row.name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="code" label="企业编码" min-width="120">
          <template #default="{ row }">
            <el-tag type="info" effect="plain">{{ row.code }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="admin_username" label="管理员账号" min-width="120">
          <template #default="{ row }">{{ row.admin_username || '—' }}</template>
        </el-table-column>
        <el-table-column prop="user_count" label="用户数" width="90" align="center" />
        <el-table-column label="状态" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="row.status === 1 ? 'success' : 'info'" size="small">
              {{ row.status === 1 ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" min-width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" title="开通新企业" width="560px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
        <el-form-item label="企业名称" prop="name">
          <el-input v-model="form.name" placeholder="例如 星河科技有限公司" />
        </el-form-item>
        <el-form-item label="企业编码" prop="code">
          <el-input
            v-model="form.code"
            placeholder="登录时填写，例如 xinghe"
            @blur="form.code = form.code.trim().toLowerCase()"
          />
        </el-form-item>
        <el-form-item label="管理员用户名" prop="admin_username">
          <el-input v-model="form.admin_username" placeholder="该公司的企业管理员账号" />
        </el-form-item>
        <el-form-item label="初始密码" prop="admin_password">
          <el-input
            v-model="form.admin_password"
            type="password"
            show-password
            placeholder="至少 8 位"
          />
        </el-form-item>
        <el-form-item label="管理员姓名">
          <el-input v-model="form.admin_real_name" placeholder="可选" />
        </el-form-item>
        <el-form-item label="管理员邮箱">
          <el-input v-model="form.admin_email" placeholder="可选" />
        </el-form-item>
        <el-form-item label="示例部门">
          <el-switch
            v-model="form.with_sample_departments"
            active-text="创建 总公司/技术/产品/市场"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="handleSubmit">开通</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 4px;
}

.org-name {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
</style>
