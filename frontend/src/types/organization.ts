export interface OrganizationItem {
  id: number
  name: string
  code: string
  status: number
  created_at?: string | null
  user_count: number
  admin_username?: string | null
}

export interface OrganizationCreatePayload {
  name: string
  code: string
  admin_username: string
  admin_password: string
  admin_real_name?: string | null
  admin_email?: string | null
  with_sample_departments?: boolean
}

export interface OrganizationProvisionResult {
  organization: OrganizationItem
  admin_username: string
  message: string
}
