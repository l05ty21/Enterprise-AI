import { apiClient } from './client'

import type {
  OrganizationCreatePayload,
  OrganizationItem,
  OrganizationProvisionResult,
} from '@/types/organization'

export const organizationsApi = {
  list() {
    return apiClient.get<OrganizationItem[]>('/organizations')
  },

  provision(payload: OrganizationCreatePayload) {
    return apiClient.post<OrganizationProvisionResult>('/organizations', payload)
  },
}
