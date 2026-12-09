<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowDown,
  Bell,
  Camera,
  ChatDotRound,
  Checked,
  Expand,
  Files,
  Fold,
  Odometer,
  OfficeBuilding,
  Setting,
  Tickets,
  TrendCharts,
  User,
} from '@element-plus/icons-vue'

import { resolveErrorMessage } from '@/api/client'
import { notificationsApi } from '@/api/notifications'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import type { NotificationItem } from '@/types/notification'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const app = useAppStore()

const activeMenu = computed(() => route.path)
const currentTitle = computed(() => (route.meta.title as string) ?? '')

const canUser = computed(() => auth.has('user:read'))
const canRole = computed(() => auth.has('role:read'))
const canDepartment = computed(() => auth.has('department:read'))
const canOrganization = computed(() => canUser.value || canRole.value || canDepartment.value)
const canSystem = computed(
  () => auth.has('system:config') || auth.isSuperuser,
)

const unreadCount = ref(0)
const notifyLoading = ref(false)
const notifications = ref<NotificationItem[]>([])
const notifyVisible = ref(false)
let pollTimer: number | undefined

async function loadUnread(): Promise<void> {
  try {
    const { data } = await notificationsApi.unreadCount()
    unreadCount.value = data.count
  } catch {
    // 轮询失败不打断主流程
  }
}

async function loadNotifications(): Promise<void> {
  notifyLoading.value = true
  try {
    const { data } = await notificationsApi.list({ page: 1, page_size: 12 })
    notifications.value = data.items
  } catch (error) {
    ElMessage.warning(resolveErrorMessage(error, '通知加载失败'))
  } finally {
    notifyLoading.value = false
  }
}

async function openNotify(): Promise<void> {
  notifyVisible.value = true
  await Promise.all([loadNotifications(), loadUnread()])
}

async function handleNotifyClick(item: NotificationItem): Promise<void> {
  if (!item.is_read) {
    try {
      await notificationsApi.markRead(item.id)
      item.is_read = true
      unreadCount.value = Math.max(0, unreadCount.value - 1)
    } catch {
      // ignore
    }
  }
  notifyVisible.value = false
  if (item.link_type === 'ticket' && item.link_id) {
    void router.push({ path: '/tickets' })
  } else if (item.link_type === 'approval' && item.link_id) {
    void router.push({ path: '/approvals', query: { scope: 'todo' } })
  }
}

async function markAllRead(): Promise<void> {
  try {
    await notificationsApi.markAllRead()
    unreadCount.value = 0
    notifications.value = notifications.value.map((item) => ({ ...item, is_read: true }))
    ElMessage.success('已全部标记为已读')
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '操作失败'))
  }
}

async function handleLogout(): Promise<void> {
  try {
    await ElMessageBox.confirm('确定要退出登录吗？', '提示', {
      type: 'warning',
      confirmButtonText: '退出',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  await auth.logout()
  ElMessage.success('已退出登录')
  router.push('/login')
}

function handleCommand(command: string): void {
  if (command === 'logout') {
    void handleLogout()
  } else if (command === 'profile') {
    router.push('/profile')
  }
}

onMounted(() => {
  void loadUnread()
  pollTimer = window.setInterval(() => {
    void loadUnread()
  }, 60000)
})

onBeforeUnmount(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>

<template>
  <el-container class="layout">
    <el-aside :width="app.sidebarCollapsed ? '64px' : '220px'" class="layout-aside">
      <div class="logo">
        <div class="logo-mark">智</div>
        <div v-show="!app.sidebarCollapsed" class="logo-text">
          <strong>智企协同</strong>
          <span>Enterprise AI</span>
        </div>
      </div>

      <el-menu
        :default-active="activeMenu"
        :collapse="app.sidebarCollapsed"
        :collapse-transition="false"
        router
        background-color="#1f2d3d"
        text-color="#c0c4cc"
        active-text-color="#ffffff"
        class="layout-menu"
      >
        <el-menu-item v-if="auth.has('menu:dashboard')" index="/dashboard">
          <el-icon><Odometer /></el-icon>
          <template #title>工作台</template>
        </el-menu-item>

        <el-menu-item v-if="auth.has('ai:chat')" index="/ai-chat">
          <el-icon><ChatDotRound /></el-icon>
          <template #title>AI 助手</template>
        </el-menu-item>

        <el-sub-menu v-if="canOrganization" index="organization">
          <template #title>
            <el-icon><OfficeBuilding /></el-icon>
            <span>组织管理</span>
          </template>
          <el-menu-item v-if="canUser" index="/users">用户管理</el-menu-item>
          <el-menu-item v-if="canRole" index="/roles">角色权限</el-menu-item>
          <el-menu-item v-if="canDepartment" index="/departments">部门管理</el-menu-item>
        </el-sub-menu>

        <el-sub-menu v-if="canSystem" index="system">
          <template #title>
            <el-icon><Setting /></el-icon>
            <span>系统设置</span>
          </template>
          <el-menu-item v-if="auth.has('system:config')" index="/ai-models">
            AI 模型配置
          </el-menu-item>
          <el-menu-item v-if="auth.has('system:config')" index="/billing">
            订阅计费
          </el-menu-item>
          <el-menu-item v-if="auth.isSuperuser" index="/organizations">
            开通企业
          </el-menu-item>
          <el-menu-item v-if="auth.isSuperuser" index="/billing-orders">
            订单确认
          </el-menu-item>
        </el-sub-menu>

        <el-menu-item v-if="auth.has('knowledge:read')" index="/knowledge">
          <el-icon><Files /></el-icon>
          <template #title>知识库</template>
        </el-menu-item>
        <el-menu-item v-if="auth.has('iot:read')" index="/iot">
          <el-icon><TrendCharts /></el-icon>
          <template #title>现场监测</template>
        </el-menu-item>
        <el-menu-item v-if="!auth.isSuperuser" index="/attendance">
          <el-icon><Camera /></el-icon>
          <template #title>人脸打卡</template>
        </el-menu-item>
        <el-menu-item v-if="auth.has('ticket:read')" index="/tickets">
          <el-icon><Tickets /></el-icon>
          <template #title>工单</template>
        </el-menu-item>
        <el-menu-item v-if="auth.has('approval:read')" index="/approvals">
          <el-icon><Checked /></el-icon>
          <template #title>审批</template>
        </el-menu-item>

        <el-menu-item index="/profile">
          <el-icon><Setting /></el-icon>
          <template #title>个人中心</template>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="layout-header">
        <div class="header-left">
          <el-icon class="collapse-btn" @click="app.toggleSidebar">
            <Expand v-if="app.sidebarCollapsed" />
            <Fold v-else />
          </el-icon>
          <el-breadcrumb separator="/">
            <el-breadcrumb-item :to="{ path: '/dashboard' }">首页</el-breadcrumb-item>
            <el-breadcrumb-item v-if="currentTitle && route.path !== '/dashboard'">
              {{ currentTitle }}
            </el-breadcrumb-item>
          </el-breadcrumb>
        </div>

        <div class="header-right">
          <el-tag v-if="auth.user?.organization_name" type="info" effect="plain">
            {{ auth.user.organization_name }}
          </el-tag>

          <el-popover
            :visible="notifyVisible"
            placement="bottom-end"
            :width="360"
            trigger="click"
            @update:visible="(v: boolean) => (notifyVisible = v)"
          >
            <template #reference>
              <el-badge :value="unreadCount" :hidden="!unreadCount" :max="99">
                <el-button circle :icon="Bell" @click="openNotify" />
              </el-badge>
            </template>
            <div class="notify-panel">
              <div class="notify-head">
                <strong>站内通知</strong>
                <el-button link type="primary" @click="markAllRead">全部已读</el-button>
              </div>
              <div v-loading="notifyLoading" class="notify-list">
                <el-empty
                  v-if="!notifications.length"
                  description="暂无通知"
                  :image-size="56"
                />
                <button
                  v-for="item in notifications"
                  :key="item.id"
                  type="button"
                  class="notify-item"
                  :class="{ unread: !item.is_read }"
                  @click="handleNotifyClick(item)"
                >
                  <div class="notify-title">{{ item.title }}</div>
                  <div class="notify-content">{{ item.content || '点击查看详情' }}</div>
                  <div class="notify-time">{{ item.created_at }}</div>
                </button>
              </div>
            </div>
          </el-popover>

          <el-dropdown trigger="click" @command="handleCommand">
            <span class="user-entry">
              <el-avatar :size="30" :src="auth.user?.avatar ?? undefined">
                {{ auth.displayName.slice(0, 1) }}
              </el-avatar>
              <span class="user-name">{{ auth.displayName }}</span>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="profile">个人中心</el-dropdown-item>
                <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>

      <el-main class="layout-main">
        <el-alert
          v-if="
            !auth.isSuperuser &&
            auth.user &&
            !auth.user.face_registered &&
            route.path !== '/attendance' &&
            route.path !== '/profile'
          "
          type="warning"
          show-icon
          :closable="false"
          style="margin-bottom: 12px"
          title="尚未注册人脸（与已注册账号不同：未注册无法打卡）"
        >
          <el-button type="warning" size="small" @click="router.push('/profile')">
            去录入人脸
          </el-button>
        </el-alert>
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.layout {
  height: 100vh;
}

.layout-aside {
  background-color: #1f2d3d;
  transition: width 0.2s;
  overflow-x: hidden;
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 60px;
  padding: 0 16px;
  color: #fff;
  border-bottom: 1px solid rgb(255 255 255 / 8%);
  overflow: hidden;
}

.logo-mark {
  flex: none;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: linear-gradient(135deg, #409eff, #6f42c1);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
}

.logo-text {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
  white-space: nowrap;
}

.logo-text span {
  font-size: 11px;
  color: #909399;
}

.layout-menu {
  border-right: none;
}

.layout-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 60px;
  padding: 0 20px;
  background: #fff;
  border-bottom: 1px solid #ebeef5;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;
}

.collapse-btn {
  font-size: 20px;
  cursor: pointer;
  color: #606266;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.user-entry {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  outline: none;
}

.user-name {
  font-size: 14px;
  color: #303133;
}

.layout-main {
  padding: 20px;
  background: #f5f7fa;
  overflow-y: auto;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.15s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.notify-panel {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.notify-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.notify-list {
  max-height: 360px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.notify-item {
  text-align: left;
  border: none;
  background: #f8fafc;
  border-radius: 8px;
  padding: 10px;
  cursor: pointer;
}

.notify-item.unread {
  background: #eef5ff;
}

.notify-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}

.notify-content {
  margin-top: 4px;
  font-size: 12px;
  color: #606266;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.notify-time {
  margin-top: 4px;
  font-size: 11px;
  color: #909399;
}
</style>
