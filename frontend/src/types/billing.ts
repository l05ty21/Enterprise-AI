export interface BillingPlan {
  id: number
  code: string
  name: string
  billing_period: 'month' | 'year' | string
  price_cent: number
  seat_limit: number
  description?: string | null
  is_enabled: number
}

export interface SubscriptionInfo {
  organization_id: number
  organization_name: string
  organization_code: string
  plan_code?: string | null
  plan_name?: string | null
  seat_limit: number
  seat_used: number
  expires_at?: string | null
  billing_status: string
  is_expired: boolean
  days_left?: number | null
}

export interface BillingOrder {
  id: number
  order_no: string
  organization_id: number
  organization_name?: string | null
  organization_code?: string | null
  plan_id: number
  plan_name?: string | null
  plan_code?: string | null
  billing_period?: string | null
  amount_cent: number
  status: string
  alipay_trade_no?: string | null
  paid_at?: string | null
  subject: string
  created_at?: string | null
  payment_channel?: string | null
  confirm_note?: string | null
  confirmed_by?: number | null
  pay_url?: string | null
  pay_html?: string | null
  mock_pay_available: boolean
  /** unpaid=未支付 / awaiting_confirm=已付款待后台确认 / activated=已开通 */
  pay_status?: 'unpaid' | 'awaiting_confirm' | 'activated' | string
}

export interface AdminOrderQuery {
  page?: number
  page_size?: number
  status?: string
  /** unpaid / awaiting_confirm / activated */
  pay_status?: string
  keyword?: string
}
