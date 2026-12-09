<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, TrendCharts } from '@element-plus/icons-vue'

import { resolveErrorMessage } from '@/api/client'
import { iotApi } from '@/api/iot'
import type { SensorHistoryPoint, SensorReading } from '@/types/iot'

const loading = ref(false)
const hours = ref(6)
const status = ref<SensorReading | null>(null)
const history = ref<SensorHistoryPoint[]>([])
let pollTimer: ReturnType<typeof setInterval> | null = null

const threshold = computed(() => status.value?.threshold_celsius ?? 35)

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString()
}

function shortTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
  })
}

type ChartLabel = { i: number; text: string }

/** 简易 SVG 折线（不依赖 echarts，避免依赖未安装导致整页白屏） */
const chartGeometry = computed(() => {
  const points = history.value
  const width = 900
  const height = 360
  const pad = { top: 28, right: 24, bottom: 36, left: 48 }
  const innerW = width - pad.left - pad.right
  const innerH = height - pad.top - pad.bottom
  const xAtEmpty = (_i: number) => pad.left

  if (!points.length) {
    return {
      width,
      height,
      pad,
      tempPath: '',
      humPath: '',
      thresholdY: 0,
      labels: [] as ChartLabel[],
      ticks: [] as number[],
      xAt: xAtEmpty,
    }
  }

  const temps = points.map((p) => p.temperature)
  const hums = points.map((p) => p.humidity)
  const minT = Math.min(...temps, threshold.value) - 2
  const maxT = Math.max(...temps, threshold.value) + 2
  const spanT = Math.max(maxT - minT, 1)

  const xAt = (i: number) =>
    pad.left + (points.length === 1 ? innerW / 2 : (i / (points.length - 1)) * innerW)
  const yTemp = (v: number) => pad.top + ((maxT - v) / spanT) * innerH
  const yHum = (v: number) => pad.top + ((100 - Math.min(100, Math.max(0, v))) / 100) * innerH

  const toPath = (ys: number[]) =>
    ys
      .map((y, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${y.toFixed(1)}`)
      .join(' ')

  const labelStep = Math.max(1, Math.floor(points.length / 6))
  const labels = points
    .map((p, i) => ({ i, text: shortTime(p.created_at) }))
    .filter((item) => item.i % labelStep === 0 || item.i === points.length - 1)

  const ticks = [0, 0.25, 0.5, 0.75, 1].map((r) => maxT - r * spanT)

  return {
    width,
    height,
    pad,
    tempPath: toPath(temps.map(yTemp)),
    humPath: toPath(hums.map(yHum)),
    thresholdY: yTemp(threshold.value),
    labels,
    ticks,
    xAt,
  }
})

async function load(silent = false): Promise<void> {
  if (!silent) loading.value = true
  try {
    const [statusRes, historyRes] = await Promise.all([
      iotApi.status(),
      iotApi.history({ hours: hours.value, limit: 800 }),
    ])
    status.value = statusRes.data
    history.value = historyRes.data
  } catch (error) {
    if (!silent) {
      ElMessage.error(resolveErrorMessage(error, '加载现场监测数据失败'))
    }
  } finally {
    loading.value = false
  }
}

watch(hours, () => {
  void load()
})

onMounted(() => {
  void load()
  pollTimer = setInterval(() => {
    void load(true)
  }, 5000)
})

onUnmounted(() => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
})
</script>

<template>
  <div class="page-container" v-loading="loading">
    <el-card shadow="never" class="head-card">
      <div class="table-toolbar">
        <div>
          <div class="page-title">现场监测</div>
          <div class="text-muted">ESP32 / DHT11 温湿度实时状态与历史曲线</div>
        </div>
        <div class="spacer" />
        <el-radio-group v-model="hours" size="small">
          <el-radio-button :value="1">近 1 小时</el-radio-button>
          <el-radio-button :value="6">近 6 小时</el-radio-button>
          <el-radio-button :value="24">近 24 小时</el-radio-button>
        </el-radio-group>
        <el-button :icon="Refresh" @click="load()">刷新</el-button>
      </div>
    </el-card>

    <el-row :gutter="16" class="stat-row">
      <el-col :xs="24" :sm="12" :md="6">
        <el-card shadow="hover" class="metric-card">
          <div class="metric-label">当前温度</div>
          <div class="metric-value" :class="{ hot: status?.over_threshold }">
            {{ status ? `${status.temperature.toFixed(1)}°C` : '—' }}
          </div>
          <div class="metric-hint">阈值 {{ threshold }}°C</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="6">
        <el-card shadow="hover" class="metric-card">
          <div class="metric-label">当前湿度</div>
          <div class="metric-value cool">
            {{ status ? `${status.humidity.toFixed(0)}%` : '—' }}
          </div>
          <div class="metric-hint">相对湿度</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="6">
        <el-card shadow="hover" class="metric-card">
          <div class="metric-label">设备状态</div>
          <div class="metric-tags">
            <el-tag v-if="!status" type="info" size="large">未接入</el-tag>
            <el-tag v-else-if="status.online" type="success" size="large">在线</el-tag>
            <el-tag v-else type="warning" size="large">离线</el-tag>
            <el-tag v-if="status?.over_threshold" type="danger" size="large" effect="dark">
              超温
            </el-tag>
          </div>
          <div class="metric-hint">{{ status?.device_id || '暂无设备' }}</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="6">
        <el-card shadow="hover" class="metric-card">
          <div class="metric-label">最近上报</div>
          <div class="metric-time">{{ formatTime(status?.created_at) }}</div>
          <div class="metric-hint">来源 {{ status?.source || '—' }}</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never">
      <div class="chart-head">
        <div class="chart-title">
          <el-icon><TrendCharts /></el-icon>
          温湿度曲线
        </div>
        <span class="text-muted">共 {{ history.length }} 个采样点 · 约每 5 秒自动刷新</span>
      </div>

      <div v-if="history.length" class="chart-wrap">
        <svg
          class="chart-svg"
          :viewBox="`0 0 ${chartGeometry.width} ${chartGeometry.height}`"
          preserveAspectRatio="none"
        >
          <line
            v-for="(tick, idx) in chartGeometry.ticks"
            :key="`g-${idx}`"
            :x1="chartGeometry.pad.left"
            :x2="chartGeometry.width - chartGeometry.pad.right"
            :y1="
              chartGeometry.pad.top +
              (idx / Math.max(chartGeometry.ticks.length - 1, 1)) *
                (chartGeometry.height - chartGeometry.pad.top - chartGeometry.pad.bottom)
            "
            :y2="
              chartGeometry.pad.top +
              (idx / Math.max(chartGeometry.ticks.length - 1, 1)) *
                (chartGeometry.height - chartGeometry.pad.top - chartGeometry.pad.bottom)
            "
            class="grid-line"
          />
          <text
            v-for="(tick, idx) in chartGeometry.ticks"
            :key="`t-${idx}`"
            :x="chartGeometry.pad.left - 8"
            :y="
              chartGeometry.pad.top +
              (idx / Math.max(chartGeometry.ticks.length - 1, 1)) *
                (chartGeometry.height - chartGeometry.pad.top - chartGeometry.pad.bottom) +
              4
            "
            class="axis-label"
            text-anchor="end"
          >
            {{ tick.toFixed(1) }}
          </text>
          <line
            :x1="chartGeometry.pad.left"
            :x2="chartGeometry.width - chartGeometry.pad.right"
            :y1="chartGeometry.thresholdY"
            :y2="chartGeometry.thresholdY"
            class="threshold-line"
          />
          <text
            :x="chartGeometry.width - chartGeometry.pad.right"
            :y="chartGeometry.thresholdY - 6"
            class="threshold-label"
            text-anchor="end"
          >
            阈值 {{ threshold }}°C
          </text>
          <path :d="chartGeometry.humPath" class="hum-line" fill="none" />
          <path :d="chartGeometry.tempPath" class="temp-line" fill="none" />
          <text
            v-for="item in chartGeometry.labels"
            :key="`x-${item.i}`"
            :x="chartGeometry.xAt(item.i)"
            :y="chartGeometry.height - 12"
            class="axis-label"
            text-anchor="middle"
          >
            {{ item.text }}
          </text>
        </svg>
        <div class="legend">
          <span class="legend-temp">温度 °C</span>
          <span class="legend-hum">湿度 %</span>
        </div>
      </div>
      <el-empty v-else description="暂无历史数据，请确认设备已上报" />
    </el-card>
  </div>
</template>

<style scoped>
.page-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 4px;
}

.head-card {
  margin-bottom: 16px;
}

.stat-row {
  margin-bottom: 16px;
}

.metric-card {
  margin-bottom: 16px;
  min-height: 120px;
}

.metric-label {
  color: #909399;
  font-size: 13px;
}

.metric-value {
  margin-top: 8px;
  font-size: 32px;
  font-weight: 700;
  color: #1f2d3d;
}

.metric-value.hot {
  color: #c45656;
}

.metric-value.cool {
  color: #409eff;
}

.metric-time {
  margin-top: 10px;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.metric-hint {
  margin-top: 8px;
  color: #c0c4cc;
  font-size: 12px;
}

.metric-tags {
  margin-top: 12px;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.chart-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}

.chart-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 15px;
  font-weight: 600;
}

.chart-wrap {
  width: 100%;
  height: 420px;
  display: flex;
  flex-direction: column;
}

.chart-svg {
  width: 100%;
  flex: 1;
  background: #fafbfc;
  border-radius: 8px;
}

.grid-line {
  stroke: #ebeef5;
  stroke-dasharray: 4 4;
}

.axis-label {
  fill: #909399;
  font-size: 11px;
}

.threshold-line {
  stroke: #f56c6c;
  stroke-dasharray: 6 4;
  stroke-width: 1.5;
}

.threshold-label {
  fill: #f56c6c;
  font-size: 11px;
}

.temp-line {
  stroke: #e6a23c;
  stroke-width: 2.5;
}

.hum-line {
  stroke: #409eff;
  stroke-width: 2;
  opacity: 0.85;
}

.legend {
  display: flex;
  gap: 16px;
  justify-content: center;
  margin-top: 8px;
  font-size: 13px;
}

.legend-temp::before,
.legend-hum::before {
  content: '';
  display: inline-block;
  width: 14px;
  height: 3px;
  margin-right: 6px;
  vertical-align: middle;
  border-radius: 2px;
}

.legend-temp::before {
  background: #e6a23c;
}

.legend-hum::before {
  background: #409eff;
}
</style>
