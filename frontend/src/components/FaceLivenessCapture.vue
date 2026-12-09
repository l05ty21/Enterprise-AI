<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Camera, CircleCheck, RefreshRight, VideoCamera } from '@element-plus/icons-vue'

export type LivenessAction = 'turn_left' | 'turn_right' | 'blink'

export interface LivenessResult {
  face_image_base64: string
  liveness_passed: boolean
  liveness_actions: LivenessAction[]
}

const props = withDefaults(
  defineProps<{
    title?: string
    submitText?: string
  }>(),
  {
    title: '摄像头活体检测',
    submitText: '提交',
  },
)

const emit = defineEmits<{
  complete: [result: LivenessResult]
  cancel: []
}>()

const videoRef = ref<HTMLVideoElement | null>(null)
const canvasRef = ref<HTMLCanvasElement | null>(null)
const stream = ref<MediaStream | null>(null)
const cameraError = ref('')
const running = ref(false)
const submitting = ref(false)

const steps: { key: LivenessAction; title: string; tip: string }[] = [
  { key: 'turn_left', title: '向左转头', tip: '请缓慢向左转头，保持面部在框内' },
  { key: 'turn_right', title: '向右转头', tip: '请缓慢向右转头，保持面部在框内' },
  { key: 'blink', title: '眨眨眼', tip: '请对着摄像头自然眨眼 1～2 次' },
]

const stepIndex = ref(0)
const doneActions = ref<LivenessAction[]>([])
const previewUrl = ref('')
const detecting = ref(false)
const motionHint = ref('准备检测…')

const currentStep = computed(() => steps[stepIndex.value] ?? null)
const allDone = computed(() => doneActions.value.length >= steps.length)
const progress = computed(() => Math.round((doneActions.value.length / steps.length) * 100))

let detectTimer: number | undefined
let lastSamples: number[] = []
let baselineCentroid = 0.5

async function startCamera(): Promise<void> {
  cameraError.value = ''
  stopCamera()
  try {
    const media = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false,
    })
    stream.value = media
    if (videoRef.value) {
      videoRef.value.srcObject = media
      await videoRef.value.play()
    }
    running.value = true
    resetLiveness()
    startDetectLoop()
  } catch {
    cameraError.value = '无法打开摄像头，请允许浏览器摄像头权限后重试'
    ElMessage.error(cameraError.value)
  }
}

function stopCamera(): void {
  if (detectTimer) {
    window.clearInterval(detectTimer)
    detectTimer = undefined
  }
  stream.value?.getTracks().forEach((t) => t.stop())
  stream.value = null
  running.value = false
  detecting.value = false
}

function resetLiveness(): void {
  stepIndex.value = 0
  doneActions.value = []
  previewUrl.value = ''
  lastSamples = []
  baselineCentroid = 0.5
  motionHint.value = '请按提示完成动作'
  // 稍等画面稳定后再取基准
  window.setTimeout(() => {
    const sample = sampleFrame()
    if (sample) baselineCentroid = sample.centroidX
  }, 600)
}

function sampleFrame(): { avg: number; centroidX: number; upperAvg: number } | null {
  const video = videoRef.value
  const canvas = canvasRef.value
  if (!video || !canvas || video.readyState < 2) return null
  const w = 160
  const h = 120
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) return null
  ctx.drawImage(video, 0, 0, w, h)
  const data = ctx.getImageData(0, 0, w, h).data

  let sum = 0
  let weightX = 0
  let weight = 0
  let upperSum = 0
  let upperCount = 0
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4
      const gray = (data[i] + data[i + 1] + data[i + 2]) / 3
      sum += gray
      // 中间条带估计“脸”水平质心，用于转头
      if (y > h * 0.25 && y < h * 0.75) {
        weightX += x * gray
        weight += gray
      }
      if (y > h * 0.2 && y < h * 0.45) {
        upperSum += gray
        upperCount += 1
      }
    }
  }
  const pixels = w * h
  return {
    avg: sum / pixels,
    centroidX: weight > 0 ? weightX / weight / w : 0.5,
    upperAvg: upperCount ? upperSum / upperCount : sum / pixels,
  }
}

function startDetectLoop(): void {
  if (detectTimer) window.clearInterval(detectTimer)
  detecting.value = true
  detectTimer = window.setInterval(() => {
    if (allDone.value || !currentStep.value) return
    const sample = sampleFrame()
    if (!sample) return
    lastSamples.push(sample.upperAvg)
    if (lastSamples.length > 12) lastSamples.shift()

    const step = currentStep.value.key
    if (step === 'turn_left') {
      // 镜像预览：用户向左转头时，画面质心通常向右偏移
      const delta = sample.centroidX - baselineCentroid
      motionHint.value = delta > 0.03 ? '已检测到左转，请再保持一下…' : '请向左转头'
      if (delta > 0.06) markStepDone('turn_left')
    } else if (step === 'turn_right') {
      const delta = sample.centroidX - baselineCentroid
      motionHint.value = delta < -0.03 ? '已检测到右转，请再保持一下…' : '请向右转头'
      if (delta < -0.06) markStepDone('turn_right')
    } else if (step === 'blink') {
      if (lastSamples.length >= 6) {
        const max = Math.max(...lastSamples)
        const min = Math.min(...lastSamples)
        motionHint.value = max - min > 8 ? '检测到眨眼变化…' : '请眨眨眼'
        if (max - min > 12) markStepDone('blink')
      }
    }
  }, 180)
}

function markStepDone(action: LivenessAction): void {
  if (doneActions.value.includes(action)) return
  if (currentStep.value?.key !== action) return
  doneActions.value = [...doneActions.value, action]
  ElMessage.success(`已完成：${currentStep.value?.title}`)
  if (stepIndex.value < steps.length - 1) {
    stepIndex.value += 1
    lastSamples = []
    const sample = sampleFrame()
    if (sample) baselineCentroid = sample.centroidX
    motionHint.value = '请进行下一步动作'
  } else {
    motionHint.value = '活体动作已完成，请拍摄人脸'
    captureFace()
  }
}

function manualConfirmStep(): void {
  if (!currentStep.value || allDone.value) return
  markStepDone(currentStep.value.key)
}

function captureFace(): void {
  const video = videoRef.value
  if (!video || video.readyState < 2) {
    ElMessage.warning('摄像头尚未就绪')
    return
  }
  const canvas = document.createElement('canvas')
  const w = Math.min(640, video.videoWidth || 640)
  const h = Math.min(480, video.videoHeight || 480)
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.drawImage(video, 0, 0, w, h)
  previewUrl.value = canvas.toDataURL('image/jpeg', 0.85)
}

function submit(): void {
  if (!allDone.value) {
    ElMessage.warning('请先完成左右转头与眨眼')
    return
  }
  if (!previewUrl.value) {
    captureFace()
  }
  if (!previewUrl.value) {
    ElMessage.warning('请先拍摄人脸照片')
    return
  }
  submitting.value = true
  try {
    emit('complete', {
      face_image_base64: previewUrl.value,
      liveness_passed: true,
      liveness_actions: ['turn_left', 'turn_right', 'blink'],
    })
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  void startCamera()
})

onBeforeUnmount(() => {
  stopCamera()
})

defineExpose({ startCamera, stopCamera, resetLiveness })
</script>

<template>
  <div class="face-capture">
    <div class="face-header">
      <div class="face-title">{{ title }}</div>
      <el-tag v-if="allDone" type="success" effect="plain">活体已通过</el-tag>
      <el-tag v-else type="warning" effect="plain">进行中 {{ doneActions.length }}/3</el-tag>
    </div>

    <el-progress :percentage="progress" :stroke-width="8" style="margin-bottom: 12px" />

    <div class="steps">
      <div
        v-for="(s, idx) in steps"
        :key="s.key"
        class="step-item"
        :class="{
          active: idx === stepIndex && !allDone,
          done: doneActions.includes(s.key),
        }"
      >
        <el-icon v-if="doneActions.includes(s.key)"><CircleCheck /></el-icon>
        <span v-else>{{ idx + 1 }}</span>
        {{ s.title }}
      </div>
    </div>

    <div class="camera-box">
      <video ref="videoRef" class="camera-video" playsinline muted autoplay />
      <canvas ref="canvasRef" class="hidden-canvas" />
      <div v-if="cameraError" class="camera-mask">{{ cameraError }}</div>
      <div v-else-if="currentStep && !allDone" class="guide-banner">
        <strong>{{ currentStep.title }}</strong>
        <span>{{ currentStep.tip }}</span>
        <span class="hint">{{ motionHint }}</span>
      </div>
    </div>

    <div v-if="previewUrl" class="preview-row">
      <span>将存储的人脸快照（base64）：</span>
      <img :src="previewUrl" alt="face preview" class="preview-img" />
    </div>

    <div class="actions">
      <el-button :icon="VideoCamera" @click="startCamera">重开摄像头</el-button>
      <el-button :icon="RefreshRight" :disabled="!running" @click="resetLiveness">重做活体</el-button>
      <el-button
        v-if="!allDone"
        type="warning"
        :disabled="!running"
        @click="manualConfirmStep"
      >
        手动确认本步
      </el-button>
      <el-button v-if="allDone" :icon="Camera" @click="captureFace">重新拍摄</el-button>
      <el-button @click="emit('cancel')">取消</el-button>
      <el-button
        type="primary"
        :loading="submitting"
        :disabled="!allDone || !previewUrl"
        @click="submit"
      >
        {{ submitText }}
      </el-button>
    </div>
  </div>
</template>

<style scoped>
.face-capture {
  width: 100%;
}

.face-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}

.face-title {
  font-size: 16px;
  font-weight: 600;
}

.steps {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.step-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: 999px;
  background: #f2f3f5;
  color: #606266;
  font-size: 13px;
}

.step-item.active {
  background: #ecf5ff;
  color: #409eff;
  font-weight: 600;
}

.step-item.done {
  background: #f0f9eb;
  color: #67c23a;
}

.camera-box {
  position: relative;
  width: 100%;
  max-width: 520px;
  aspect-ratio: 4 / 3;
  margin: 0 auto 12px;
  overflow: hidden;
  border-radius: 12px;
  background: #111;
}

.camera-video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transform: scaleX(-1);
}

.hidden-canvas {
  display: none;
}

.camera-mask,
.guide-banner {
  position: absolute;
  inset: auto 0 0 0;
  padding: 12px 14px;
  color: #fff;
  background: linear-gradient(transparent, rgba(0, 0, 0, 0.75));
}

.guide-banner {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.guide-banner .hint {
  color: #ffd04b;
  font-size: 13px;
}

.preview-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  color: #606266;
  font-size: 13px;
}

.preview-img {
  width: 72px;
  height: 72px;
  border-radius: 8px;
  object-fit: cover;
  border: 1px solid #e4e7ed;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
