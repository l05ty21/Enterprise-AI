<script setup lang="ts">
import { onMounted, onUnmounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CreditCard, Refresh, Search } from '@element-plus/icons-vue'

import { billingApi } from '@/api/billing'
import { resolveErrorMessage } from '@/api/client'
import type { BillingOrder } from '@/types/billing'

const loading = ref(false)
const confirming = ref<string | null>(null)
const items = ref<BillingOrder[]>([])
const total = ref(0)
const autoRefresh = ref(true)

const query = reactive({
  page: 1,
  page_size: 20,
  // 默认只看「已付款、待后台确认」，未支付不会混进来
  pay_status: 'awaiting_confirm' as string,
  keyword: '',
})

let timer: ReturnType<typeof setInterval> | null = null

function formatMoney(cent: number): string {
  return `¥${(cent / 100).toFixed(2)}`
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 19)
}

function resolvePayStatus(row: BillingOrder): string {
  if (row.pay_status) return row.pay_status
  if (row.status === 'paid') return 'activated'
  if (row.status === 'closed') return 'closed'
  if (row.alipay_trade_no) return 'awaiting_confirm'
  return 'unpaid'
}

function statusLabel(row: BillingOrder): string {
  const ps = resolvePayStatus(row)
  if (ps === 'unpaid') return '未支付'
  if (ps === 'awaiting_confirm') return '待确认'
  if (ps === 'activated') return '已开通'
  if (ps === 'closed') return '已关闭'
  return row.status
}

function statusType(row: BillingOrder): 'danger' | 'warning' | 'success' | 'info' {
  const ps = resolvePayStatus(row)
  if (ps === 'unpaid') return 'danger'
  if (ps === 'awaiting_confirm') return 'warning'
  if (ps === 'activated') return 'success'
  return 'info'
}

function channelLabel(channel?: string | null): string {
  if (channel === 'manual') return '手动确认'
  if (channel === 'alipay') return '支付宝'
  if (channel === 'mock') return '模拟支付'
  return '—'
}

function periodLabel(period?: string | null): string {
  if (period === 'month') return '月付'
  if (period === 'year') return '年付'
  return period || '—'
}

async function loadList(silent = false): Promise<void> {
  if (!silent) loading.value = true
  try {
    const { data } = await billingApi.listAdminOrders({
      page: query.page,
      page_size: query.page_size,
      pay_status: query.pay_status || undefined,
      keyword: query.keyword.trim() || undefined,
    })
    items.value = data.items
    total.value = data.total
  } catch (error) {
    if (!silent) {
      ElMessage.error(resolveErrorMessage(error, '订单列表加载失败'))
    }
  } finally {
    if (!silent) loading.value = false
  }
}

function handleSearch(): void {
  query.page = 1
  void loadList()
}

async function handleConfirm(row: BillingOrder, offline = false): Promise<void> {
  const payStatus = resolvePayStatus(row)
  if (payStatus === 'unpaid' && !offline) {
    ElMessage.warning('该订单尚未支付成功，不能按已付款确认。可切换到「未支付」后使用线下到账确认。')
    return
  }

  const tip = offline
    ? `支付宝未检测到付款。确认企业「${row.organization_name || row.organization_id}」已线下支付 ${formatMoney(row.amount_cent)}，并开通「${row.plan_name || '套餐'}」？`
    : `确认企业「${row.organization_name || row.organization_id}」已支付 ${formatMoney(row.amount_cent)}，开通「${row.plan_name || '套餐'}」？`

  try {
    const { value } = await ElMessageBox.prompt(tip, offline ? '线下到账确认' : '确认到账', {
      confirmButtonText: '确认开通',
      cancelButtonText: '取消',
      inputPlaceholder: offline ? '必填：线下转账流水号/备注' : '可选：到账备注',
      inputValue: '',
      inputValidator: offline
        ? (v) => (!!v && !!String(v).trim()) || '线下确认请填写到账备注'
        : undefined,
      type: 'warning',
    })
    confirming.value = row.order_no
    try {
      await billingApi.adminConfirmOrder(row.order_no, value?.trim() || undefined)
      ElMessage.success('已确认到账，企业套餐已开通。对方刷新「订阅计费」即可看到。')
      await loadList()
    } catch (error) {
      ElMessage.error(resolveErrorMessage(error, '确认失败'))
    } finally {
      confirming.value = null
    }
  } catch {
    // 用户取消
  }
}

function startAutoRefresh(): void {
  stopAutoRefresh()
  timer = setInterval(() => {
    if (autoRefresh.value) void loadList(true)
  }, 8000)
}

function stopAutoRefresh(): void {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}

onMounted(() => {
  void loadList()
  startAutoRefresh()
})

onUnmounted(() => {
  stopAutoRefresh()
})
</script>

<template>
  <div class="page-container">
    <el-card shadow="never">
      <div class="table-toolbar">
        <div>
          <div class="page-title">订单确认</div>
          <div class="text-muted">
            默认只显示「已付款、待确认」订单。未支付成功的订单请到「未支付」查看，不会出现在待确认队列。
          </div>
        </div>
        <div class="spacer" />
        <el-switch
          v-model="autoRefresh"
          inline-prompt
          active-text="自动刷新"
          inactive-text="已暂停"
        />
        <el-button :icon="Refresh" @click="loadList()">刷新</el-button>
      </div>

      <div class="filter-bar">
        <el-select
          v-model="query.pay_status"
          placeholder="支付状态"
          style="width: 180px"
          @change="handleSearch"
        >
          <el-option label="待确认（已付款）" value="awaiting_confirm" />
          <el-option label="未支付" value="unpaid" />
          <el-option label="已开通" value="activated" />
          <el-option label="已关闭" value="closed" />
          <el-option label="全部" value="" />
        </el-select>
        <el-input
          v-model="query.keyword"
          clearable
          placeholder="订单号 / 企业名 / 企业编码"
          style="width: 260px"
          :prefix-icon="Search"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />
        <el-button type="primary" @click="handleSearch">查询</el-button>
      </div>

      <el-table v-loading="loading" :data="items" border stripe>
        <el-table-column label="下单时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="企业" min-width="180">
          <template #default="{ row }">
            <div class="org-cell">
              <span class="org-name">{{ row.organization_name || '—' }}</span>
              <el-tag v-if="row.organization_code" type="info" effect="plain" size="small">
                {{ row.organization_code }}
              </el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="套餐" min-width="160">
          <template #default="{ row }">
            <div>{{ row.plan_name || '—' }}</div>
            <div class="text-muted period">{{ periodLabel(row.billing_period) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="金额" width="110" align="right">
          <template #default="{ row }">
            <span class="amount">{{ formatMoney(row.amount_cent) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="order_no" label="订单号" min-width="200" show-overflow-tooltip />
        <el-table-column label="状态" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="statusType(row)" size="small">
              {{ statusLabel(row) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="支付方式" width="110" align="center">
          <template #default="{ row }">{{ channelLabel(row.payment_channel) }}</template>
        </el-table-column>
        <el-table-column label="开通时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.paid_at) }}</template>
        </el-table-column>
        <el-table-column label="备注" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.confirm_note || '—' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right" align="center">
          <template #default="{ row }">
            <el-button
              v-if="resolvePayStatus(row) === 'awaiting_confirm'"
              type="primary"
              link
              :loading="confirming === row.order_no"
              @click="handleConfirm(row)"
            >
              <el-icon><CreditCard /></el-icon>
              确认到账
            </el-button>
            <el-button
              v-else-if="resolvePayStatus(row) === 'unpaid'"
              type="warning"
              link
              :loading="confirming === row.order_no"
              @click="handleConfirm(row, true)"
            >
              线下确认
            </el-button>
            <span v-else class="text-muted">—</span>
          </template>
        </el-table-column>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.page_size"
          background
          layout="total, sizes, prev, pager, next"
          :total="total"
          :page-sizes="[10, 20, 50]"
          @current-change="loadList()"
          @size-change="
            () => {
              query.page = 1
              loadList()
            }
          "
        />
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.page-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 4px;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 16px;
  align-items: center;
}

.org-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-items: flex-start;
}

.org-name {
  font-weight: 500;
}

.period {
  font-size: 12px;
}

.amount {
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>
