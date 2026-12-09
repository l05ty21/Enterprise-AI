<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CreditCard, Refresh } from '@element-plus/icons-vue'

import { billingApi } from '@/api/billing'
import { resolveErrorMessage } from '@/api/client'
import type { BillingPlan, SubscriptionInfo } from '@/types/billing'

const route = useRoute()
const router = useRouter()

const loading = ref(false)
const paying = ref(false)
const period = ref<'month' | 'year'>('month')
const plans = ref<BillingPlan[]>([])
const subscription = ref<SubscriptionInfo | null>(null)

const visiblePlans = computed(() =>
  plans.value.filter((item) => item.billing_period === period.value),
)

function formatMoney(cent: number): string {
  return `¥${(cent / 100).toFixed(2)}`
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 19)
}

function statusText(sub: SubscriptionInfo): string {
  if (sub.is_expired || sub.billing_status === 'expired') return '已到期'
  if (sub.billing_status === 'trial') return '试用中'
  if (sub.billing_status === 'active') return '已订阅'
  return sub.billing_status
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const [planRes, subRes] = await Promise.all([
      billingApi.listPlans(),
      billingApi.getSubscription(),
    ])
    plans.value = planRes.data
    subscription.value = subRes.data
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '加载订阅信息失败'))
  } finally {
    loading.value = false
  }
}

async function showPayResult(orderNo: string): Promise<void> {
  try {
    // 向支付宝查单：已付会记下流水，未付保持 unpaid（不会开通套餐）
    const { data } = await billingApi.confirmPay(orderNo)
    const status = data.pay_status || 'unpaid'

    if (status === 'activated') {
      await ElMessageBox.alert(
        `订单 ${orderNo} 已由平台开通，刷新后可看到最新套餐。`,
        '开通成功',
        { confirmButtonText: '知道了', type: 'success' },
      )
      sessionStorage.removeItem('billing_pending_order')
      return
    }

    if (status === 'awaiting_confirm') {
      await ElMessageBox.alert(
        `订单 ${orderNo}\n金额：${formatMoney(data.amount_cent)}\n\n支付宝侧已支付成功。套餐需平台在「订单确认」核实后才会生效；开通前本页到期时间不会变化。`,
        '支付成功，等待平台确认',
        { confirmButtonText: '知道了', type: 'success' },
      )
      sessionStorage.removeItem('billing_pending_order')
      return
    }

    await ElMessageBox.alert(
      `订单 ${orderNo}\n金额：${formatMoney(data.amount_cent)}\n\n尚未检测到成功付款。若已在支付宝支付，请稍等几秒再点刷新；若未支付，请重新购买并完成付款。`,
      '尚未支付',
      { confirmButtonText: '知道了', type: 'warning' },
    )
  } catch (error) {
    ElMessage.warning(resolveErrorMessage(error, '未能核对支付结果，请稍后点刷新重试'))
  }
}

async function buy(plan: BillingPlan): Promise<void> {
  paying.value = true
  try {
    const { data } = await billingApi.createOrder(plan.id)
    sessionStorage.setItem('billing_pending_order', data.order_no)

    if (data.pay_html) {
      const payWindow = window.open('', '_blank')
      if (payWindow) {
        payWindow.document.open()
        payWindow.document.write(data.pay_html)
        payWindow.document.close()
      } else {
        const box = document.createElement('div')
        box.style.display = 'none'
        box.innerHTML = data.pay_html
        document.body.appendChild(box)
        const form = box.querySelector('form')
        if (form) form.submit()
      }

      try {
        await ElMessageBox.confirm(
          `订单 ${data.order_no} 已创建，金额 ${formatMoney(data.amount_cent)}。\n\n请在支付宝完成支付。支付完成后点「我已完成支付」核对；若关闭了支付页且未付款，点「稍后再说」即可。`,
          '请完成支付宝支付',
          {
            confirmButtonText: '我已完成支付',
            cancelButtonText: '稍后再说',
            type: 'info',
            distinguishCancelAndClose: true,
          },
        )
        await showPayResult(data.order_no)
      } catch (action) {
        if (action === 'cancel') {
          ElMessage.info('订单仍为未支付。完成付款后可点右上角「刷新」核对状态。')
        }
      }
      await load()
      return
    }

    // 无支付宝：仅创建待确认订单，不假装已付款
    await ElMessageBox.alert(
      `订单已创建：${data.order_no}\n金额：${formatMoney(data.amount_cent)}\n套餐：${plan.name}\n\n当前未对接在线支付结果。请完成线下付款后，由平台在「订单确认」开通；开通前本页不会变化。`,
      '订单已创建（待付款）',
      { confirmButtonText: '知道了', type: 'warning' },
    )
    await load()
  } catch (error) {
    ElMessage.error(resolveErrorMessage(error, '下单失败'))
  } finally {
    paying.value = false
  }
}

onMounted(async () => {
  await load()
  const orderFromQuery =
    typeof route.query.order_no === 'string'
      ? route.query.order_no
      : typeof route.query.out_trade_no === 'string'
        ? route.query.out_trade_no
        : ''
  const pending = orderFromQuery || sessionStorage.getItem('billing_pending_order') || ''
  const fromAlipay =
    route.query.alipay_paid === '0' ||
    route.query.alipay_paid === '1' ||
    route.query.paid === '0' ||
    route.query.paid === '1' ||
    !!orderFromQuery

  if (fromAlipay && pending) {
    await showPayResult(pending)
    void router.replace({ path: '/billing' })
    await load()
  }
})

async function refreshAndConfirm(): Promise<void> {
  const pending = sessionStorage.getItem('billing_pending_order')
  if (pending) {
    await showPayResult(pending)
  }
  await load()
}
</script>

<template>
  <div class="page-container" v-loading="loading">
    <el-card shadow="never" class="sub-card">
      <div class="table-toolbar">
        <div>
          <div class="page-title">订阅计费</div>
          <div class="text-muted">
            购买或续费企业套餐（月付 / 年付）。下单后套餐不会立刻变更，须平台在「订单确认」核实到账后才会开通；开通后点刷新即可看到。
          </div>
        </div>
        <div class="spacer" />
        <el-button :icon="Refresh" @click="refreshAndConfirm">刷新</el-button>
      </div>

      <div v-if="subscription" class="sub-summary">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="企业">
            {{ subscription.organization_name }}（{{ subscription.organization_code }}）
          </el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag
              :type="
                subscription.is_expired
                  ? 'danger'
                  : subscription.billing_status === 'trial'
                    ? 'warning'
                    : 'success'
              "
              size="small"
            >
              {{ statusText(subscription) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="当前套餐">
            {{ subscription.plan_name || '试用' }}
          </el-descriptions-item>
          <el-descriptions-item label="到期时间">
            {{ formatTime(subscription.expires_at) }}
            <span v-if="subscription.days_left != null" class="days-left">
              （剩余 {{ subscription.days_left }} 天）
            </span>
          </el-descriptions-item>
          <el-descriptions-item label="席位">
            {{ subscription.seat_used }} / {{ subscription.seat_limit }}
          </el-descriptions-item>
        </el-descriptions>
      </div>
    </el-card>

    <el-card shadow="never">
      <div class="period-switch">
        <span>计费周期</span>
        <el-radio-group v-model="period" size="small">
          <el-radio-button value="month">月付</el-radio-button>
          <el-radio-button value="year">年付</el-radio-button>
        </el-radio-group>
      </div>

      <el-row :gutter="16">
        <el-col v-for="plan in visiblePlans" :key="plan.id" :xs="24" :sm="12" :md="12">
          <el-card
            shadow="hover"
            class="plan-card"
            :class="{ 'plan-card-current': subscription?.plan_code === plan.code }"
          >
            <div class="plan-name">
              {{ plan.name }}
              <el-tag
                v-if="subscription?.plan_code === plan.code && !subscription.is_expired"
                type="success"
                size="small"
                class="current-tag"
              >
                当前套餐
              </el-tag>
            </div>
            <div class="plan-price">{{ formatMoney(plan.price_cent) }}</div>
            <div class="plan-meta">{{ plan.seat_limit }} 席位 · {{ plan.description || '' }}</div>
            <el-button
              type="primary"
              :icon="CreditCard"
              :loading="paying"
              class="buy-btn"
              @click="buy(plan)"
            >
              {{ subscription?.plan_code === plan.code ? '续费' : '购买 / 升级' }}
            </el-button>
          </el-card>
        </el-col>
      </el-row>

      <el-empty v-if="!visiblePlans.length && !loading" description="暂无可购套餐，请先执行种子脚本" />
    </el-card>
  </div>
</template>

<style scoped>
.page-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 4px;
}

.sub-card {
  margin-bottom: 16px;
}

.sub-summary {
  margin-top: 8px;
}

.days-left {
  color: var(--el-text-color-secondary);
  margin-left: 4px;
}

.period-switch {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.plan-card {
  margin-bottom: 16px;
  min-height: 180px;
}

.plan-card-current {
  border-color: var(--el-color-primary);
}

.plan-name {
  font-size: 16px;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 8px;
}

.current-tag {
  flex-shrink: 0;
}

.plan-price {
  margin-top: 8px;
  font-size: 28px;
  font-weight: 700;
  color: var(--el-color-primary);
}

.plan-meta {
  margin-top: 8px;
  color: var(--el-text-color-secondary);
  min-height: 40px;
}

.buy-btn {
  margin-top: 16px;
  width: 100%;
}
</style>
