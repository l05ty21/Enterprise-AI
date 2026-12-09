import { apiClient } from './client'

import type { SensorHistoryPoint, SensorReading } from '@/types/iot'

export const iotApi = {
  latest() {
    return apiClient.get<SensorReading | null>('/iot/readings/latest')
  },

  status() {
    return apiClient.get<SensorReading | null>('/iot/readings/status')
  },

  history(params?: { hours?: number; limit?: number; device_id?: string }) {
    return apiClient.get<SensorHistoryPoint[]>('/iot/readings/history', { params })
  },
}
