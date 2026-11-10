<script setup>
// 人脸录入页
//
// 对应需求文档「模块 2：人脸信息录入」：
//   1️⃣ 打开摄像头 → 2️⃣ 拍照预览 → 3️⃣ 提交后端
// 三步全通 —— 后端 api/faces.py 提供上传 / 列表 / 删除 / 引擎状态四个接口。
//
// 【后端上传时会做哪些把关（前端只需要把中文提示展示出来）】
//   1) 是张合法图片（content_type + 文件头 magic bytes + ≤5MB）
//   2) insightface 真检测：图里必须有脸 —— 无脸直接拒收
//   3) 质量门槛：检测置信度 ≥ 0.5、人脸框最短边 ≥ 80 像素，否则让用户重拍
//   4) 多张脸时**只取最大脸**（需求文档 7.6）
//   5) 提出 512 维特征向量并暂存为图片旁的 .npy
//   6) 数量配额：一个学生最多 10 张
//
// 【还没做的一步】向量入库 Milvus：
//   512 维向量已经算出来并落盘成 .npy，但 Milvus 还没接，所以还没写向量库。
//   .npy 是过渡产物，接 Milvus 时可以直接读出来批量灌进集合，不用重跑推理。

import { computed, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { deleteFace, listFaces, uploadFace } from '../api/face'
import { getStudentByNo, listStudents } from '../api/student'
import CameraCapture from '../components/CameraCapture.vue'

// ============================ 选学生 ============================
const students = ref([])
const loadingStudents = ref(false)
const selectedId = ref(null)

const selected = computed(() => students.value.find((s) => s.id === selectedId.value) || null)

async function loadStudents() {
  loadingStudents.value = true
  try {
    // 后端 limit 上限就是 200；一个班/一个专业的人数远小于此，够用
    const body = await listStudents({ skip: 0, limit: 200 })
    students.value = Array.isArray(body.data) ? body.data : []
  } catch {
    students.value = []
  } finally {
    loadingStudents.value = false
  }
}

/** 按学号精确查一个学生并直接选中（走 students 的 detail_by_no 接口） */
async function pickByNo() {
  let input
  try {
    const res = await ElMessageBox.prompt('请输入完整学号（精确匹配）', '按学号精确查学生', {
      confirmButtonText: '查询',
      cancelButtonText: '取消',
      inputPlaceholder: '例如 202301001',
      inputValidator: (v) => (v && v.trim() ? true : '学号不能为空'),
    })
    input = res.value
  } catch {
    return
  }

  try {
    const body = await getStudentByNo(input.trim())
    const stu = body.data
    // 名单里没有就补进去，保证下拉能显示出这个人
    if (!students.value.some((s) => s.id === stu.id)) {
      students.value = [stu, ...students.value]
    }
    selectedId.value = stu.id
    ElMessage.success(`已选中：${stu.name}（${stu.student_no}）`)
  } catch {
    /* 404「学生不存在」已由拦截器提示 */
  }
}

// ============================ 待提交（本地） ============================
const camRef = ref(null)
const shots = ref([]) // [{ id, dataUrl, at }]
let shotSeq = 0

// 换学生就把待提交清掉 —— 照片是给具体某个人拍的，留着会张冠李戴
watch(selectedId, () => {
  if (shots.value.length > 0) {
    shots.value = []
    ElMessage.info('已切换学生，待提交的照片已清空（避免张冠李戴）')
  }
  loadEnrolled()
})

function onCaptured(dataUrl) {
  shotSeq += 1
  shots.value.push({ id: shotSeq, dataUrl, at: new Date() })
  ElMessage.success(`已加入待提交，当前 ${shots.value.length} 张`)
}

function removeShot(id) {
  shots.value = shots.value.filter((s) => s.id !== id)
}

function clearShots() {
  if (shots.value.length === 0) return
  shots.value = []
  ElMessage.info('已清空待提交照片')
}

function formatTime(d) {
  const p = (n) => String(n).padStart(2, '0')
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

/** 后端时间字段是 ISO 字符串（2026-09-23T16:12:41），显示时把 T 换成空格 */
function formatIso(s) {
  return s ? String(s).replace('T', ' ') : '—'
}

// ============================ 提交给后端 ============================
const submitting = ref(false)

/** dataURL → Blob：FormData 要的是二进制，不能直接把 base64 字符串塞进去 */
function dataUrlToBlob(dataUrl) {
  const [meta, b64] = dataUrl.split(',')
  const mime = meta.match(/data:(.*?);base64/)?.[1] || 'image/jpeg'
  const bin = atob(b64)
  const bytes = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i)
  return new Blob([bytes], { type: mime })
}

const canSubmit = computed(() => !!selectedId.value && shots.value.length > 0 && !submitting.value)

async function submit() {
  if (!selectedId.value) {
    ElMessage.warning('请先选择要给哪个学生录脸')
    return
  }
  if (shots.value.length === 0) {
    ElMessage.warning('还没有拍任何照片')
    return
  }

  submitting.value = true
  let done = 0
  const failedIds = []
  const results = [] // 每次成功的检测结果，用来给一句更实在的提示

  try {
    // 一张一张传：每张单独入库、单独拿一个 face_id，
    // 这样某张失败不影响其它张（失败的留在列表里让你重试）。
    for (const s of [...shots.value]) {
      try {
        const body = await uploadFace(selectedId.value, dataUrlToBlob(s.dataUrl), `face-${s.id}.jpg`)
        results.push(body.data || {})
        done += 1
      } catch {
        // 具体原因（无脸 / 清晰度不够 / 人脸太小 / 太大 / 超配额）已由拦截器弹过中文提示
        failedIds.push(s.id)
      }
    }
  } finally {
    submitting.value = false
  }

  // 成功的从待提交里移除，失败的保留
  shots.value = shots.value.filter((s) => failedIds.includes(s.id))

  if (done > 0) {
    // 把后端真正的检测结果讲给用户听，而不是干巴巴一句「已上传」
    const first = results[0] || {}
    const parts = []
    if (typeof first.det_score === 'number') parts.push(`置信度 ${first.det_score.toFixed(2)}`)
    if (first.embedding_dim) parts.push(`已提取 ${first.embedding_dim} 维特征向量`)
    if (first.faces_in_image > 1) parts.push(`图里有 ${first.faces_in_image} 张脸，已取最大的一张`)

    ElMessage.success(
      `已上传 ${done} 张（检测到人脸${parts.length ? '：' + parts.join('，') : ''}）` +
        (failedIds.length ? `；${failedIds.length} 张被拒收，已保留在列表里可重试` : '')
    )
    await loadEnrolled()
    await loadStudents() // face_status 变了，刷新名单让左侧状态同步
  }
}

// ============================ 已录入（后端） ============================
const enrolled = ref([])
const enrolledLoading = ref(false)

async function loadEnrolled() {
  if (!selectedId.value) {
    enrolled.value = []
    return
  }
  enrolledLoading.value = true
  try {
    const body = await listFaces(selectedId.value)
    enrolled.value = Array.isArray(body.data) ? body.data : []
  } catch {
    enrolled.value = []
  } finally {
    enrolledLoading.value = false
  }
}

async function handleDeleteFace(face) {
  try {
    await ElMessageBox.confirm(
      `确定删除这张脸照吗？\nface_id = ${face.face_id}，录入于 ${formatIso(face.created_at)}`,
      '删除脸照',
      { type: 'warning', confirmButtonText: '确定删除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }

  try {
    const body = await deleteFace(face.face_id)
    ElMessage.success(body.message || '删除成功')
    await loadEnrolled()
    await loadStudents() // 删光后 face_status 会回到 0，同步左侧状态
  } catch {
    /* 404「脸照不存在」已由拦截器提示 */
  }
}

function onCameraError(msg) {
  ElMessage.warning(msg)
}

loadStudents()
</script>

<template>
  <div class="page">
    <el-row :gutter="16">
      <!-- ============ 左：选学生 ============ -->
      <el-col :xs="24" :md="8">
        <el-card shadow="never" class="card">
          <template #header>
            <div class="card-header">
              <span class="card-title">① 选择学生</span>
              <el-button link type="primary" size="small" @click="loadStudents">刷新名单</el-button>
            </div>
          </template>

          <el-form label-position="top">
            <el-form-item label="录给谁">
              <el-select
                v-model="selectedId"
                filterable
                clearable
                :loading="loadingStudents"
                placeholder="按学号或姓名筛选"
                style="width: 100%"
              >
                <el-option
                  v-for="s in students"
                  :key="s.id"
                  :label="`${s.student_no}　${s.name}`"
                  :value="s.id"
                >
                  <span class="opt-no">{{ s.student_no }}</span>
                  <span class="opt-name">{{ s.name }}</span>
                  <span class="opt-class">{{ s.class_name || '—' }}</span>
                </el-option>
              </el-select>
            </el-form-item>

            <el-form-item>
              <el-button style="width: 100%" @click="pickByNo">按学号精确查</el-button>
            </el-form-item>
          </el-form>

          <el-descriptions v-if="selected" :column="1" border size="small">
            <el-descriptions-item label="学号">{{ selected.student_no }}</el-descriptions-item>
            <el-descriptions-item label="姓名">{{ selected.name }}</el-descriptions-item>
            <el-descriptions-item label="班级">{{ selected.class_name || '—' }}</el-descriptions-item>
            <el-descriptions-item label="专业">{{ selected.major || '—' }}</el-descriptions-item>
            <el-descriptions-item label="人脸状态">
              <el-tag :type="selected.face_status === 1 ? 'success' : 'info'" size="small" effect="light">
                {{ selected.face_status === 1 ? '已录入' : '未录入' }}
              </el-tag>
              <span class="status-hint">后端已存 {{ enrolled.length }} 张</span>
            </el-descriptions-item>
          </el-descriptions>

          <el-empty v-else description="还没选学生" :image-size="70" />

          <el-alert
            class="left-tip"
            type="info"
            :closable="false"
            show-icon
            title="建议一个学生录 2~3 张：正脸 / 微侧脸 / 戴眼镜。多张脸能明显提高后面识别的成功率。"
          />
        </el-card>
      </el-col>

      <!-- ============ 右：摄像头 ============ -->
      <el-col :xs="24" :md="16">
        <el-card shadow="never" class="card">
          <template #header>
            <div class="card-header">
              <span class="card-title">② 打开摄像头并拍照</span>
              <el-tag v-if="selected" size="small" effect="plain">
                当前学生：{{ selected.name }}
              </el-tag>
              <el-tag v-else size="small" type="warning" effect="plain">还没选学生</el-tag>
            </div>
          </template>

          <CameraCapture ref="camRef" @captured="onCaptured" @error="onCameraError" />
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16">
      <!-- ============ 待提交 ============ -->
      <el-col :xs="24" :md="12">
        <el-card shadow="never" class="card tall">
          <template #header>
            <div class="card-header">
              <div class="card-header-left">
                <span class="card-title">③ 待提交（{{ shots.length }} 张）</span>
                <el-tag size="small" type="info" effect="plain">本地暂存</el-tag>
              </div>
              <div class="card-header-right">
                <el-button size="small" :disabled="shots.length === 0" @click="clearShots">清空</el-button>
                <el-button type="primary" size="small" :loading="submitting" :disabled="!canSubmit" @click="submit">
                  上传到后端
                </el-button>
              </div>
            </div>
          </template>

          <div v-if="shots.length === 0" class="empty-wrap">
            <el-empty description="还没拍照。选好学生 → 打开摄像头 → 点「拍照」→「确认这张」" :image-size="70" />
          </div>

          <div v-else class="shot-grid">
            <div v-for="(s, i) in shots" :key="s.id" class="shot-item">
              <img :src="s.dataUrl" :alt="`第 ${i + 1} 张`" />
              <div class="shot-bar">
                <span class="shot-idx">#{{ i + 1 }}</span>
                <span class="shot-time">{{ formatTime(s.at) }}</span>
                <el-button link type="danger" size="small" @click="removeShot(s.id)">删除</el-button>
              </div>
            </div>
          </div>
        </el-card>
      </el-col>

      <!-- ============ 已录入 ============ -->
      <el-col :xs="24" :md="12">
        <el-card shadow="never" class="card tall">
          <template #header>
            <div class="card-header">
              <div class="card-header-left">
                <span class="card-title">④ 已录入（{{ enrolled.length }} 张）</span>
                <el-tag size="small" effect="plain" type="success">来自后端</el-tag>
              </div>
              <el-button
                link
                type="primary"
                size="small"
                :disabled="!selectedId"
                :loading="enrolledLoading"
                @click="loadEnrolled"
              >
                刷新
              </el-button>
            </div>
          </template>

          <div v-if="!selectedId" class="empty-wrap">
            <el-empty description="先在上面选一个学生" :image-size="70" />
          </div>
          <div v-else-if="enrolled.length === 0" class="empty-wrap">
            <el-empty description="这个学生还没有脸照" :image-size="70" />
          </div>

          <div v-else v-loading="enrolledLoading" class="shot-grid">
            <div v-for="f in enrolled" :key="f.id" class="shot-item">
              <!-- image_path 是后端返回的 /static/faces/... ，由 vite 代理转发到 8000 -->
              <img :src="f.image_path" :alt="`face_id ${f.face_id}`" />
              <div class="shot-bar">
                <span class="shot-idx">id {{ f.face_id }}</span>
                <span class="shot-time">{{ formatIso(f.created_at) }}</span>
                <el-button link type="danger" size="small" @click="handleDeleteFace(f)">删除</el-button>
              </div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" class="card">
      <el-alert
        type="success"
        :closable="false"
        show-icon
        title="人脸检测已接入（insightface · buffalo_l）：上传时会真的判断图里有没有人脸。无脸、拍糊了（置信度 < 0.5）、人脸太小（最短边 < 80 像素）都会被拒收，并告诉你具体原因让你重拍；多张脸时只取最大的那张。"
        description="512 维特征向量已经算出来并存成了图片旁的 .npy（Milvus 尚未接入，所以还没写向量库）。向量不返回给前端 —— 几百个浮点数发到浏览器没用，只返回维度与是否落盘。"
      />
    </el-card>
  </div>
</template>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.card {
  border-radius: 10px;
}

/* 两张下卡等高 */
.tall {
  height: 100%;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.card-header-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.card-header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.card-title {
  font-size: 15px;
  font-weight: 700;
  color: #1f2d3d;
}

.status-hint {
  margin-left: 8px;
  color: #909399;
  font-size: 12px;
}

.left-tip {
  margin-top: 12px;
}

/* 下拉里三列对齐 */
.opt-no {
  display: inline-block;
  width: 110px;
  color: #606266;
  font-variant-numeric: tabular-nums;
}

.opt-name {
  display: inline-block;
  width: 90px;
  color: #303133;
}

.opt-class {
  color: #909399;
  font-size: 12px;
}

.empty-wrap {
  padding: 4px 0;
}

/* 缩略图网格 */
.shot-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 12px;
}

.shot-item {
  border: 1px solid #e4e7ed;
  border-radius: 8px;
  overflow: hidden;
  background: #fff;
}

.shot-item img {
  display: block;
  width: 100%;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  background: #f5f7fa;
}

.shot-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  padding: 4px 8px;
  font-size: 12px;
  color: #909399;
}

.shot-idx {
  color: #409eff;
  font-weight: 600;
  white-space: nowrap;
}

.shot-time {
  font-variant-numeric: tabular-nums;
  font-size: 11px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
