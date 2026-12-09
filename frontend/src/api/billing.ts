import { apiClient } from './client'

import type { PageResult } from '@/types/api'
import type {
  AdminOrderQuery,
  BillingOrder,
  BillingPlan,
  SubscriptionInfo,
} from '@/types/billing'

export const billingApi = {
  listPlans() {
    return apiClient.get<BillingPlan[]>('/billing/plans')
  },

  getSubscription() {
    return apiClient.get<SubscriptionInfo>('/billing/subscription')
  },

  createOrder(planId: number) {
    return apiClient.post<BillingOrder>('/billing/orders', { plan_id: planId })
  },

  getOrder(orderNo: string) {
    return apiClient.get<BillingOrder>(`/billing/orders/${orderNo}`)
  },

  mockPay(orderNo: string) {
    return apiClient.post<BillingOrder>(`/billing/orders/${orderNo}/mock-pay`)
  },

  confirmPay(orderNo: string) {
    return apiClient.post<BillingOrder>(`/billing/orders/${orderNo}/confirm-pay`)
  },

  /** 平台超管：跨企业订单列表 */
  listAdminOrders(params?: AdminOrderQuery) {
    return apiClient.get<PageResult<BillingOrder>>('/billing/admin/orders', {
      params: {
        page: params?.page,
        page_size: params?.page_size,
        status: params?.status,
        pay_status: params?.pay_status,
        keyword: params?.keyword,
      },
    })
  },

  /** 平台超管：手动确认到账并开通套餐 */
  adminConfirmOrder(orderNo: string, note?: string) {
    return apiClient.post<BillingOrder>(`/billing/admin/orders/${orderNo}/confirm`, {
      note: note || null,
    })
  },
}
