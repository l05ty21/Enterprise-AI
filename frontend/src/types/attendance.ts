export interface FaceStatus {
  registered: boolean
  registered_at?: string | null
}

export interface FaceRegisterPayload {
  face_image_base64: string
  liveness_passed: boolean
  liveness_actions: string[]
}

export interface AttendanceCheckPayload {
  check_type: 'check_in' | 'check_out'
  face_image_base64: string
  liveness_passed: boolean
  liveness_actions: string[]
  remark?: string | null
}

export interface AttendanceRecord {
  id: number
  organization_id: number
  user_id: number
  username?: string | null
  real_name?: string | null
  check_type: string
  checked_at: string
  liveness_passed: number
  liveness_actions?: string | null
  status: string
  remark?: string | null
  has_face_image: boolean
}

export interface AttendanceFaceImage {
  face_image_base64: string
}
