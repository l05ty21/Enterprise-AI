import { apiClient } from './client'

import type { PageResult } from '@/types/api'
import type {
  AttendanceCheckPayload,
  AttendanceFaceImage,
  AttendanceRecord,
  FaceRegisterPayload,
  FaceStatus,
} from '@/types/attendance'

export const attendanceApi = {
  faceStatus() {
    return apiClient.get<FaceStatus>('/attendance/face/status')
  },

  registerFace(payload: FaceRegisterPayload) {
    return apiClient.post<FaceStatus>('/attendance/face/register', payload)
  },

  checkIn(payload: AttendanceCheckPayload) {
    return apiClient.post<AttendanceRecord>('/attendance/checkin', payload)
  },

  listRecords(params?: { page?: number; page_size?: number }) {
    return apiClient.get<PageResult<AttendanceRecord>>('/attendance/records', { params })
  },

  getRecordFace(recordId: number) {
    return apiClient.get<AttendanceFaceImage>(`/attendance/records/${recordId}/face`)
  },
}
