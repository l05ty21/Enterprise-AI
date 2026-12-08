export interface SensorReading {
  id: number
  device_id: string
  temperature: number
  humidity: number
  source: string
  created_at: string
  over_threshold: boolean
  threshold_celsius: number
}
