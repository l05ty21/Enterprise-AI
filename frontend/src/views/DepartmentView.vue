<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import {
  OfficeBuilding,
  Plus,
  Refresh,
  User,
} from '@element-plus/icons-vue'

import { resolveErrorMessage } from '@/api/client'
import { departmentsApi } from '@/api/roles'
import { usersApi } from '@/api/users'
import { useAuthStore } from '@/stores/auth'
import type { DepartmentNode } from '@/types/department'
import type { UserItem } from '@/types/user'

const auth = useAuthStore()

const loading = ref(false)
const membersLoading = ref(false)
const tree = ref<DepartmentNode[]>([])
const users = ref<UserItem[]>([])
const members = ref<UserItem[]>([])
const selectedId = ref<number | null>(null)

const dialogVisible = ref(false)
const submitting = ref(false)
const editing = ref<DepartmentNode | null>(null)
const formRef = ref<FormInstance>()

const form = reactive({
  name: '',
  parent_id: undefined as number | undefined,
  leader_id: undefined as number | undefined,
})

const canCreate = computed(() => auth.has('department:create'))
const canUpdate = computed(() => auth.has('department:update'))
const canDelete = computed(() => auth.has('department:delete'))
const canReadUsers = computed(() => auth.has('user:read'))
const canManage = computed(() => canCreate.value || canUpdate.value || canDelete.value)

const rules: FormRules = {
  name: [{ required: true, message: '请输入部门名称', trigger: 'blur' }],
}

function flattenTree(nodes: DepartmentNode[]): DepartmentNode[] {
  const list: DepartmentNode[] = []
  const walk = (items: DepartmentNode[]) => {
    for (const item of items) {
      list.push(item)
      if (item.children?.length) walk(item.children)
    }
  }
  walk(nodes)
  return list
}

const selected = computed(() => {
  if (selectedId.value == null) return null
  return flattenTree(tree.value).find((item) => item.id === selectedId.value) ?? null
})

const totalDepartments = computed(() => flattenTree(tree.value).length)
const totalMembers = computed(() =>
  flattenTree(tree.value).reduce((sum, item) => sum + (item.member_count || 0), 0),
)

async function loadTree(): Promise<void> {
  loading.value = true
  try {
    const { data } = await departmentsApi.tree()
    tree.value = data
    if (selectedId.value == null && data.length) {
      selectedId.value = data[0].id
    } else if (
      selectedId.value != null &&
      !flattenTree(data).some((item) => item.id === selectedId.value)
    ) {
      selectedId.value = data[0]?.id ?? null
    }
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '部门树加载失败'))
  } finally {
    loading.value = false
  }
}

async function loadUsers(): Promise<void> {
  if (!canReadUsers.value) return
  try {
    const { data } = await usersApi.list({ page: 1, page_size: 200, status: 1 })
    users.value = data.items
  } catch {
    users.value = []
  }
}

async function loadMembers(departmentId: number | null): Promise<void> {
  if (!departmentId || !canReadUsers.value) {
    members.value = []
    return
  }
  membersLoading.value = true
  try {
    const { data } = await usersApi.list({
      page: 1,
      page_size: 200,
      department_id: departmentId,
      status: 1,
    })
    members.value = data.items
  } catch {
    members.value = []
  } finally {
    membersLoading.value = false
  }
}

function resetForm(): void {
  form.name = ''
  form.parent_id = undefined
  form.leader_id = undefined
  formRef.value?.clearValidate()
}

function openCreate(parent?: DepartmentNode | null): void {
  editing.value = null
  resetForm()
  form.parent_id = parent?.id ?? selected.value?.id
  dialogVisible.value = true
}

function openEdit(row: DepartmentNode): void {
  editing.value = row
  form.name = row.name
  form.parent_id = row.parent_id ?? undefined
  form.leader_id = row.leader_id ?? undefined
  dialogVisible.value = true
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    if (editing.value) {
      await departmentsApi.update(editing.value.id, {
        name: form.name,
        parent_id: form.parent_id ?? null,
        leader_id: form.leader_id ?? null,
      })
      ElMessage.success('部门已更新')
      selectedId.value = editing.value.id
    } else {
      const { data } = await departmentsApi.create({
        name: form.name,
        parent_id: form.parent_id ?? null,
        leader_id: form.leader_id ?? null,
      })
      ElMessage.success('部门已创建')
      selectedId.value = data.id
    }
    dialogVisible.value = false
    await loadTree()
    await loadMembers(selectedId.value)
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '保存失败'))
  } finally {
    submitting.value = false
  }
}

async function handleDelete(row: DepartmentNode): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定要删除部门「${row.name}」吗？请先确保没有子部门和成员。`,
      '删除部门',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await departmentsApi.remove(row.id)
    ElMessage.success('部门已删除')
    if (selectedId.value === row.id) selectedId.value = null
    await loadTree()
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '删除失败'))
  }
}

function onNodeClick(data: DepartmentNode): void {
  selectedId.value = data.id
}

function formatRoles(roles: UserItem['roles'] | undefined): string {
  if (!roles?.length) return '—'
  return roles.map((item) => item.name).join('、')
}

function formatTime(value: string | null | undefined): string {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 19)
}

watch(selectedId, (id) => {
  void loadMembers(id)
})

onMounted(async () => {
  await Promise.all([loadTree(), loadUsers()])
  await loadMembers(selectedId.value)
})
</script>

<template>
  <div class="page-container dept-page">
    <el-card shadow="never" class="dept-toolbar-card">
      <div class="table-toolbar">
        <div>
          <div class="page-title">组织架构</div>
          <div class="text-muted">
            共 {{ totalDepartments }} 个部门 · {{ totalMembers }} 名在职成员。点击左侧部门查看成员，右侧可维护负责人与结构。
          </div>
        </div>
        <div class="spacer" />
        <el-button :icon="Refresh" @click="loadTree(); loadMembers(selectedId)">刷新</el-button>
        <el-button v-if="canCreate" type="primary" :icon="Plus" @click="openCreate()">
          新建部门
        </el-button>
      </div>
    </el-card>

    <el-row :gutter="16" class="dept-layout">
      <el-col :xs="24" :md="9">
        <el-card v-loading="loading" shadow="never" class="dept-panel">
          <template #header>
            <div class="panel-head">
              <span>部门树</span>
              <el-tag size="small" type="info" effect="plain">点选查看</el-tag>
            </div>
          </template>

          <el-empty
            v-if="!tree.length && !loading"
            description="还没有部门，先新建一个"
            :image-size="72"
          />
          <el-tree
            v-else
            :data="tree"
            node-key="id"
            default-expand-all
            highlight-current
            :current-node-key="selectedId ?? undefined"
            :props="{ label: 'name', children: 'children' }"
            class="dept-tree"
            @node-click="onNodeClick"
          >
            <template #default="{ data }">
              <div class="tree-node" :class="{ active: data.id === selectedId }">
                <div class="tree-node-main">
                  <el-icon class="tree-icon"><OfficeBuilding /></el-icon>
                  <span class="tree-name">{{ data.name }}</span>
                  <el-tag
                    v-if="!data.parent_id"
                    size="small"
                    type="primary"
                    effect="plain"
                  >
                    根
                  </el-tag>
                </div>
                <span class="tree-meta">{{ data.member_count || 0 }} 人</span>
              </div>
            </template>
          </el-tree>
        </el-card>
      </el-col>

      <el-col :xs="24" :md="15">
        <el-card shadow="never" class="dept-panel">
          <template v-if="selected">
            <div class="detail-head">
              <div>
                <h3 class="detail-title">{{ selected.name }}</h3>
                <p class="text-muted">
                  负责人：{{ selected.leader_name || '未指定' }}
                  · 成员 {{ selected.member_count || 0 }} 人
                  · 创建于 {{ formatTime(selected.created_at) }}
                </p>
              </div>
              <div v-if="canManage" class="detail-actions">
                <el-button v-if="canCreate" @click="openCreate(selected)">添加子部门</el-button>
                <el-button v-if="canUpdate" type="primary" plain @click="openEdit(selected)">
                  编辑
                </el-button>
                <el-button v-if="canDelete" type="danger" plain @click="handleDelete(selected)">
                  删除
                </el-button>
              </div>
            </div>

            <el-descriptions :column="2" border class="detail-desc">
              <el-descriptions-item label="部门名称">{{ selected.name }}</el-descriptions-item>
              <el-descriptions-item label="负责人">
                {{ selected.leader_name || '未指定' }}
              </el-descriptions-item>
              <el-descriptions-item label="成员数">
                {{ selected.member_count || 0 }}
              </el-descriptions-item>
              <el-descriptions-item label="创建时间">
                {{ formatTime(selected.created_at) }}
              </el-descriptions-item>
            </el-descriptions>

            <div class="members-block">
              <div class="panel-head members-head">
                <span>部门成员</span>
                <span class="text-muted">在「用户管理」里把用户挂到本部门</span>
              </div>
              <el-table
                v-loading="membersLoading"
                :data="members"
                border
                stripe
                empty-text="这个部门还没有成员"
              >
                <el-table-column label="姓名" min-width="120">
                  <template #default="{ row }">
                    <div class="member-name">
                      <el-icon><User /></el-icon>
                      {{ row.real_name || row.username }}
                    </div>
                  </template>
                </el-table-column>
                <el-table-column prop="username" label="用户名" min-width="120" />
                <el-table-column label="角色" min-width="140">
                  <template #default="{ row }">
                    {{ formatRoles(row.roles) }}
                  </template>
                </el-table-column>
                <el-table-column label="状态" width="90" align="center">
                  <template #default="{ row }">
                    <el-tag :type="row.status === 1 ? 'success' : 'info'" size="small">
                      {{ row.status === 1 ? '启用' : '禁用' }}
                    </el-tag>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </template>

          <el-empty
            v-else
            description="请从左侧选择一个部门"
            :image-size="80"
          />
        </el-card>
      </el-col>
    </el-row>

    <el-dialog
      v-model="dialogVisible"
      :title="editing ? '编辑部门' : '新建部门'"
      width="520px"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="部门名称" prop="name">
          <el-input v-model="form.name" placeholder="例如 前端组" />
        </el-form-item>
        <el-form-item label="上级部门">
          <el-tree-select
            v-model="form.parent_id"
            :data="tree"
            node-key="id"
            :props="{ label: 'name', children: 'children' }"
            check-strictly
            clearable
            placeholder="不选则为顶级部门"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item v-if="canReadUsers" label="负责人">
          <el-select
            v-model="form.leader_id"
            filterable
            clearable
            placeholder="可选"
            style="width: 100%"
          >
            <el-option
              v-for="user in users"
              :key="user.id"
              :label="user.real_name || user.username"
              :value="user.id"
            />
          </el-select>
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="handleSubmit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.dept-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.dept-toolbar-card :deep(.el-card__body) {
  padding-bottom: 14px;
}

.page-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 4px;
}

.dept-layout {
  align-items: stretch;
}

.dept-panel {
  min-height: 520px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.dept-tree {
  background: transparent;
}

.dept-tree :deep(.el-tree-node__content) {
  height: 42px;
  border-radius: 8px;
  margin-bottom: 4px;
}

.tree-node {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding-right: 8px;
  gap: 8px;
}

.tree-node-main {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.tree-icon {
  color: var(--el-color-primary);
  flex-shrink: 0;
}

.tree-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tree-meta {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  flex-shrink: 0;
}

.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.detail-title {
  margin: 0 0 6px;
  font-size: 20px;
}

.detail-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
}

.detail-desc {
  margin-bottom: 20px;
}

.members-head {
  margin-bottom: 12px;
}

.member-name {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

@media (max-width: 992px) {
  .dept-panel {
    min-height: auto;
    margin-bottom: 16px;
  }

  .detail-head {
    flex-direction: column;
  }

  .detail-actions {
    justify-content: flex-start;
  }
}
</style>
