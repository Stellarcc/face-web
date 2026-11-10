<script setup>
// 摄像头采集组件（可复用）
//
// 职责：开流 → 实时预览 → 拍照（canvas 抓帧）→ 重拍 / 确认。
// 不负责上传 —— 拍到的图通过 captured 事件交给父组件处理。
//
// 【两个容易踩的坑，都在这里处理掉了】
// 1. 前置摄像头必须镜像：预览用 CSS scaleX(-1) 翻转，用户才觉得"像照镜子"；
//    但 canvas 抓帧拿到的是**没翻转的原图**，所以拍照时用同样的方向再翻一次，
//    保证"所见即所存"。录入与将来识别的方向口径也就一致了。
// 2. MediaStream 必须在组件卸载 / 关闭时 stop 掉所有 track，
//    否则摄像头指示灯一直亮着，设备也被一直占用。
//
// 注意：浏览器只在**安全上下文**（https 或 localhost / 127.0.0.1）才给 getUserMedia。

import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps({
  // 预览是否镜像（前置摄像头建议开）
  mirrorPreview: { type: Boolean, default: true },
  // 画面尺寸（正方形预览更接近人脸框，默认 4:3）
  aspect: { type: String, default: '4 / 3' },
})

const emit = defineEmits(['captured', 'error'])

// ---------------- 状态 ----------------
const videoRef = ref(null)
const stream = shallowRef(null) // MediaStream 不做深度响应式，避免被 Proxy 包坏
const status = ref('idle') // idle | starting | ready | error
const errorMsg = ref('')
const mirror = ref(props.mirrorPreview)

const devices = ref([])
const deviceId = ref('')
const deviceLabel = ref('')
const videoSize = ref({ w: 0, h: 0 })

const shot = ref(null) // 已拍下的照片（dataUrl）；非空时定格显示，等待 重拍 / 确认

const isBusy = computed(() => status.value === 'starting')
const isLive = computed(() => status.value === 'ready' && !shot.value)

// ---------------- 错误翻译 ----------------
function mapError(err) {
  const name = err?.name || 'Error'
  const table = {
    NotAllowedError:
      '摄像头权限被拒绝。请点浏览器地址栏左侧的「摄像头」图标，把权限改成「允许」，再重新打开。',
    PermissionDeniedError:
      '摄像头权限被拒绝。请点浏览器地址栏左侧的「摄像头」图标，把权限改成「允许」，再重新打开。',
    NotFoundError: '没有检测到摄像头设备。请确认笔记本摄像头没有被禁用。',
    DevicesNotFoundError: '没有检测到摄像头设备。请确认笔记本摄像头没有被禁用。',
    NotReadableError:
      '摄像头被其他程序占用了（腾讯会议 / 钉钉 / 相机应用等）。先把它们关掉再试。',
    TrackStartError: '摄像头启动失败，可能被其他程序占用。',
    OverconstrainedError: '选中的摄像头不可用，请在上方换一个设备。',
    SecurityError: '摄像头被安全策略拦住了。请用 http://127.0.0.1:5173 或 localhost 打开页面。',
  }
  return table[name] || `摄像头打开失败：${name}${err?.message ? ' - ' + err.message : ''}`
}

// ---------------- 设备枚举 ----------------
// 注意：授权之前拿到的 label 是空的，所以 start() 成功后会再枚举一次。
async function refreshDevices() {
  if (!navigator.mediaDevices?.enumerateDevices) return
  try {
    const all = await navigator.mediaDevices.enumerateDevices()
    const cams = all.filter((d) => d.kind === 'videoinput')
    devices.value = cams.map((d, i) => ({
      deviceId: d.deviceId,
      label: d.label || `摄像头 ${i + 1}`,
    }))
    if (!deviceId.value && devices.value.length) {
      deviceId.value = devices.value[0].deviceId
    }
  } catch {
    /* 枚举失败不致命，忽略 */
  }
}

// ---------------- 开 / 关 ----------------
function stopStream() {
  const s = stream.value
  if (s) {
    s.getTracks().forEach((t) => t.stop())
    stream.value = null
  }
  if (videoRef.value) {
    videoRef.value.srcObject = null
  }
  videoSize.value = { w: 0, h: 0 }
  deviceLabel.value = ''
}

async function start() {
  if (!navigator.mediaDevices?.getUserMedia) {
    // 非安全上下文（比如用 192.168.x.x 打开）时，mediaDevices 直接就是 undefined
    status.value = 'error'
    errorMsg.value =
      '当前环境拿不到摄像头接口。请确认是用 http://127.0.0.1:5173 或 localhost 打开的（浏览器只在 https 或 localhost 下才允许开摄像头）。'
    emit('error', errorMsg.value)
    return
  }

  status.value = 'starting'
  errorMsg.value = ''
  stopStream()

  try {
    const video = deviceId.value
      ? { deviceId: { exact: deviceId.value } }
      : { facingMode: 'user' }
    const s = await navigator.mediaDevices.getUserMedia({ audio: false, video })
    stream.value = s

    if (videoRef.value) {
      videoRef.value.srcObject = s
      await videoRef.value.play().catch(() => {
        /* 自动播放被拦时用户手动点一下画面也能播 */
      })
    }

    await refreshDevices() // 授权后再枚举，才能拿到真实设备名

    const track = s.getVideoTracks()[0]
    const st = track?.getSettings?.() || {}
    videoSize.value = { w: st.width || 0, h: st.height || 0 }
    deviceLabel.value = track?.label || ''
    status.value = 'ready'
  } catch (err) {
    stopStream()
    status.value = 'error'
    errorMsg.value = mapError(err)
    emit('error', errorMsg.value)
  }
}

function stop() {
  stopStream()
  shot.value = null
  status.value = 'idle'
  errorMsg.value = ''
}

// 切换设备时如果正在直播，直接重启流。
//
// ⚠️ 这里刻意用「用户手动改下拉」的 @change 事件，而不是 watch(deviceId)。
// 原因：start() 内部会调 refreshDevices()，而它在 deviceId 为空时会自动写入
// 第一个设备；如果用 watch(deviceId) 监听，这条内部写入也会触发重启 ——
// 于是「点一次打开摄像头」变成开两次流（先取到的流立刻被 stop 掉）。
// 真机首次访问时正好就是这条路：授权前 enumerateDevices 返回空 → deviceId 为空
// → 授权后 refreshDevices() 写入 deviceId → 触发多余的第二次 getUserMedia。
// 实测：用 watch 是 2 次，改成用户事件后是 1 次。
function onDeviceChange() {
  if (status.value === 'ready') {
    start()
  }
}

// ---------------- 拍照 ----------------
function capture() {
  const video = videoRef.value
  if (!video || !video.videoWidth || !video.videoHeight) {
    ElMessage.warning('画面还没就绪，稍等一下再拍')
    return
  }

  const canvas = document.createElement('canvas')
  canvas.width = video.videoWidth
  canvas.height = video.videoHeight
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    ElMessage.error('浏览器不支持 canvas，无法拍照')
    return
  }

  if (mirror.value) {
    // 与预览同一方向翻转，做到「所见即所存」
    ctx.translate(canvas.width, 0)
    ctx.scale(-1, 1)
  }
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height)

  shot.value = canvas.toDataURL('image/jpeg', 0.92)
  videoSize.value = { w: canvas.width, h: canvas.height }
}

function retake() {
  shot.value = null
}

function confirmShot() {
  if (!shot.value) return
  emit('captured', shot.value)
  retake() // 确认后立刻回到直播画面，方便接着拍下一张
}

// ---------------- 生命周期 ----------------
onBeforeUnmount(stopStream)

// 父组件可以用到的方法
defineExpose({ start, stop, capture, retake, confirmShot, refreshDevices })

// 首次进来先枚举一次设备（没授权时只能拿到数量，拿不到名字）
refreshDevices()
</script>

<template>
  <div class="cam">
    <!-- 工具栏 -->
    <div class="cam-bar">
      <el-select
        v-model="deviceId"
        class="cam-device"
        placeholder="选择摄像头"
        size="small"
        :disabled="isBusy"
        @change="onDeviceChange"
      >
        <!-- 还没授权时枚举不到设备（浏览器不给 label），给一句提示避免看着像坏了 -->
        <el-option
          v-if="devices.length === 0"
          disabled
          value=""
          label="先点「打开摄像头」授权后再选设备"
        />
        <el-option
          v-for="(d, i) in devices"
          :key="d.deviceId || i"
          :label="d.label"
          :value="d.deviceId"
        />
      </el-select>

      <el-switch v-model="mirror" size="small" active-text="镜像" :disabled="!!shot" />

      <el-button
        v-if="status !== 'ready'"
        type="primary"
        size="small"
        :loading="isBusy"
        @click="start"
      >
        打开摄像头
      </el-button>
      <el-button v-else size="small" @click="stop">关闭摄像头</el-button>

      <el-button v-if="isLive" type="success" size="small" @click="capture">拍照</el-button>
      <template v-if="shot">
        <el-button size="small" @click="retake">重拍</el-button>
        <el-button type="success" size="small" @click="confirmShot">确认这张</el-button>
      </template>
    </div>

    <!-- 画面区 -->
    <div class="cam-stage" :style="{ aspectRatio: aspect }">
      <!-- 直播预览 -->
      <video
        v-show="!shot"
        ref="videoRef"
        class="cam-media"
        :class="{ mirrored: mirror }"
        autoplay
        playsinline
        muted
      />
      <!-- 定格照片 -->
      <img v-if="shot" class="cam-media" :src="shot" alt="已拍摄" />

      <!-- 未开启占位 -->
      <div v-if="status === 'idle'" class="cam-cover">
        <div class="cam-cover-icon">📷</div>
        <div class="cam-cover-title">摄像头未开启</div>
        <div class="cam-cover-sub">点上方「打开摄像头」，浏览器会弹出授权询问，选「允许」</div>
      </div>

      <!-- 正在开启 -->
      <div v-else-if="status === 'starting'" class="cam-cover">
        <div class="cam-cover-title">正在打开摄像头…</div>
      </div>

      <!-- 出错 -->
      <div v-else-if="status === 'error'" class="cam-cover cam-cover-error">
        <div class="cam-cover-icon">⚠️</div>
        <div class="cam-cover-title">无法打开摄像头</div>
        <div class="cam-cover-sub">{{ errorMsg }}</div>
      </div>

      <!-- 定格时的角标 -->
      <div v-if="shot" class="cam-badge">已定格，等待确认</div>
    </div>

    <!-- 状态行 -->
    <div class="cam-meta">
      <span v-if="status === 'ready'">
        设备：{{ deviceLabel || '默认摄像头' }}
        <template v-if="videoSize.w"> · 分辨率 {{ videoSize.w }}×{{ videoSize.h }}</template>
      </span>
      <span v-else class="cam-meta-idle">未开启</span>
      <span class="cam-meta-tip">
        {{ mirror ? '预览已镜像（像照镜子），保存时按同方向翻转，所见即所存' : '预览未镜像' }}
      </span>
    </div>
  </div>
</template>

<style scoped>
.cam {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.cam-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.cam-device {
  width: 220px;
}

.cam-stage {
  position: relative;
  width: 100%;
  background: #1f2733;
  border-radius: 10px;
  overflow: hidden;
}

.cam-media {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.mirrored {
  transform: scaleX(-1);
}

.cam-cover {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 20px;
  text-align: center;
  background: #1f2733;
  color: #dcdfe6;
}

.cam-cover-error {
  background: #2b1d1f;
}

.cam-cover-icon {
  font-size: 30px;
}

.cam-cover-title {
  font-size: 15px;
  font-weight: 600;
}

.cam-cover-sub {
  max-width: 420px;
  font-size: 12px;
  line-height: 1.7;
  color: #a3a6ad;
}

.cam-badge {
  position: absolute;
  top: 10px;
  left: 10px;
  padding: 2px 10px;
  border-radius: 999px;
  background: #e6a23c;
  color: #fff;
  font-size: 12px;
}

.cam-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 12px;
  color: #606266;
}

.cam-meta-idle {
  color: #c0c4cc;
}

.cam-meta-tip {
  color: #909399;
}
</style>
