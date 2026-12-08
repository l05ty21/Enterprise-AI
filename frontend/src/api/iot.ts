import { apiClient } from './client'

import type { SensorReading } from '@/types/iot'

export const iotApi = {
  latest() {
    return apiClient.get<SensorReading | null>('/iot/readings/latest')
  },
}
