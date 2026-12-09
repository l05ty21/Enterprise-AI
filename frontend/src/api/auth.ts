import { apiClient } from './client'

import type { MessageResponse } from '@/types/api'
import type {
  CurrentUser,
  ForgotPasswordResetPayload,
  ForgotPasswordSendPayload,
  ForgotPasswordSendResult,
  LoginPayload,
  PasswordPayload,
  ProfilePayload,
  TokenPair,
} from '@/types/user'

export const authApi = {
  login(payload: LoginPayload) {
    return apiClient.post<TokenPair>('/auth/login', payload)
  },

  logout(refreshToken?: string | null) {
    // 退出演示要快：短超时 + 静默失败；本机未开 Redis 时后端也可能偏慢
    return apiClient.post<MessageResponse>(
      '/auth/logout',
      { refresh_token: refreshToken ?? undefined },
      { timeout: 3000, silent: true },
    )
  },

  me() {
    return apiClient.get<CurrentUser>('/auth/me')
  },

  updateProfile(payload: ProfilePayload) {
    return apiClient.put<CurrentUser>('/auth/me', payload)
  },

  changePassword(payload: PasswordPayload) {
    return apiClient.put<MessageResponse>('/auth/me/password', payload)
  },

  sendForgotPasswordCode(payload: ForgotPasswordSendPayload) {
    return apiClient.post<ForgotPasswordSendResult>('/auth/forgot-password/send-code', payload)
  },

  resetForgotPassword(payload: ForgotPasswordResetPayload) {
    return apiClient.post<MessageResponse>('/auth/forgot-password/reset', payload)
  },
}
