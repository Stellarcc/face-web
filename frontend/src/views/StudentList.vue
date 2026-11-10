<script setup>
// 学生管理页：表格 CRUD + 组合搜索 + 分页
//
// 覆盖后端 api/students.py 的 7 个接口：
//   列表   GET  /api/students               -> listStudents
//   详情   GET  /api/students/detail?id=    -> getStudentById
//   按学号 GET  /api/students/detail_by_no  -> getStudentByNo
//   搜索   POST /api/students/search        -> searchStudents
//   新增   POST /api/students               -> createStudent
//   修改   POST /api/students/update        -> updateStudent
//   删除   GET  /api/students/delete?id=    -> deleteStudent

import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import {
  createStudent,
  deleteStudent,
  getStudentById,
  getStudentByNo,
  listStudents,
  searchStudents,
  updateStudent,
} from '../api/student'
import { CLASS_OPTIONS, FACE_STATUS_OPTIONS, GENDER_OPTIONS, MAJOR_OPTIONS } from '../constants/enums'

// ============================ 查询条件 ============================
const query = reactive({
  student_no: '',
  name: '',
  gender: '',
  class_name: '',
  major: '',
  face_status: '', // 0 = 未录入，1 = 已录入；'' = 不限
})

// 0 是合法值，不能用 if (v) 判断，统一走这个函数
function hasValue(v) {
  return v !== null && v !== undefined && v !== ''
}

/** 把填了的条件挑出来，作为 search 接口的请求体 */
function buildFilters() {
  const filters = {}
  if (query.student_no.trim()) filters.student_no = query.student_no.trim()
  if (query.name.trim()) filters.name = query.name.trim()
  if (hasValue(query.gender)) filters.gender = query.gender
  if (hasValue(query.class_name)) filters.class_name = query.class_name
  if (hasValue(query.major)) filters.major = query.major
  if (hasValue(query.face_status)) filters.face_status = query.face_status
  return filters
}

// ============================ 表格与分页 ============================
const loading = ref(false)
const rows = ref([]) // 当前页要展示的学生（已裁掉「多取的那一条」）
const page = ref(1)
const pageSize = ref(10)
const hasNext = ref(false) // 是否还有下一页
const fromSearch = ref(false) // 当前数据是走 search 还是走 list（仅用于页面提示）

const hasPrev = computed(() => page.value > 1)

const PAGE_SIZE_OPTIONS = [5, 10, 20, 50]

/**
 * 拉取当前页数据。
 *
 * 关于分页：后端 GET /api/students 只返回数组、不返回总数，
 * 做不出「共 N 条 / 第 X 页」的完整分页条。
 * 这里用「多取一条」的办法判断还有没有下一页：
 *   请求 limit = pageSize + 1，拿回来若超过 pageSize 条，说明后面还有数据。
 */
async function loadData() {
  loading.value = true
  try {
    const fetchSize = pageSize.value + 1
    const skip = (page.value - 1) * pageSize.value
    const filters = buildFilters()

    let body
    if (Object.keys(filters).length > 0) {
      // 带条件 -> 走组合查询（条件可叠加，模糊 + 精确混合）
      fromSearch.value = true
      body = await searchStudents({ ...filters, skip, limit: fetchSize })
    } else {
      // 无条件 -> 走普通分页列表
      fromSearch.value = false
      body = await listStudents({ skip, limit: fetchSize })
    }

    const list = Array.isArray(body.data) ? body.data : []
    hasNext.value = list.length > pageSize.value
    rows.value = list.slice(0, pageSize.value)
  } catch {
    // 具体错误提示已由 api/request.js 的拦截器统一弹出
    rows.value = []
    hasNext.value = false
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  loadData()
}

function handleReset() {
  query.student_no = ''
  query.name = ''
  query.gender = ''
  query.class_name = ''
  query.major = ''
  query.face_status = ''
  page.value = 1
  loadData()
}

function handlePageSizeChange() {
  page.value = 1
  loadData()
}

function prevPage() {
  if (!hasPrev.value) return
  page.value -= 1
  loadData()
}

function nextPage() {
  if (!hasNext.value) return
  page.value += 1
  loadData()
}

// ============================ 新增 / 修改 ============================
const dialogVisible = ref(false)
const dialogMode = ref('create') // 'create' | 'edit'
const submitting = ref(false)
const formRef = ref(null)

const form = reactive({
  id: null,
  student_no: '',
  name: '',
  gender: '',
  class_name: '',
  major: '',
  age: null,
  phone: '',
})

const rules = {
  student_no: [
    { required: true, message: '请输入学号', trigger: 'blur' },
    { max: 20, message: '学号不能超过 20 个字符', trigger: 'blur' },
  ],
  name: [
    { required: true, message: '请输入姓名', trigger: 'blur' },
    { max: 50, message: '姓名不能超过 50 个字符', trigger: 'blur' },
  ],
  phone: [{ max: 20, message: '联系方式不能超过 20 个字符', trigger: 'blur' }],
}

const dialogTitle = computed(() => (dialogMode.value === 'create' ? '新增学生' : '修改学生'))

/** 空字符串转 null：新增时不想往库里塞空串 */
function blankToNull(v) {
  return hasValue(v) ? v : null
}

function resetForm() {
  form.id = null
  form.student_no = ''
  form.name = ''
  form.gender = ''
  form.class_name = ''
  form.major = ''
  form.age = null
  form.phone = ''
  formRef.value?.clearValidate()
}

function openCreate() {
  dialogMode.value = 'create'
  resetForm()
  dialogVisible.value = true
  // 等弹窗渲染出来再清一次校验状态，避免上一次的红字残留
  nextTick(() => formRef.value?.clearValidate())
}

function openEdit(row) {
  dialogMode.value = 'edit'
  form.id = row.id
  form.student_no = row.student_no
  form.name = row.name ?? ''
  form.gender = row.gender ?? ''
  form.class_name = row.class_name ?? ''
  form.major = row.major ?? ''
  form.age = row.age ?? null
  form.phone = row.phone ?? ''
  dialogVisible.value = true
  nextTick(() => formRef.value?.clearValidate())
}

async function submitForm() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    if (dialogMode.value === 'create') {
      const body = await createStudent({
        student_no: form.student_no.trim(),
        name: form.name.trim(),
        gender: blankToNull(form.gender),
        class_name: blankToNull(form.class_name),
        major: blankToNull(form.major),
        age: form.age ?? null,
        phone: blankToNull(form.phone),
      })
      ElMessage.success(`新增成功：${body.data?.name ?? ''}`)
    } else {
      // 后端 update 的规则是「只更新非 None 字段」：
      // 传了的字段才会写库，所以这里把可改字段全部带上（空串表示清空）。
      // 学号是唯一键，不支持修改，所以不带 student_no。
      const body = await updateStudent({
        id: form.id,
        name: form.name.trim(),
        gender: form.gender ?? '',
        class_name: form.class_name ?? '',
        major: form.major ?? '',
        age: form.age ?? null,
        phone: form.phone ?? '',
      })
      ElMessage.success(body.message || '修改成功')
    }
    dialogVisible.value = false
    loadData()
  } catch {
    // 失败提示已由拦截器弹出（如「学号 xxx 已存在」「学生 id=x 不存在」）
  } finally {
    submitting.value = false
  }
}

// ============================ 删除 ============================
async function handleDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确定删除学生「${row.name}」（学号 ${row.student_no}）吗？其脸照记录会一并删除。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '确定删除', cancelButtonText: '取消' }
    )
  } catch {
    return // 用户点了取消
  }

  try {
    const body = await deleteStudent(row.id)
    ElMessage.success(body.message || '删除成功')
    // 删掉的正好是本页唯一一条时，回退一页，避免停在空白页
    if (rows.value.length === 1 && page.value > 1) {
      page.value -= 1
    }
    loadData()
  } catch {
    /* 拦截器已提示 */
  }
}

// ============================ 详情 / 按学号精确查 ============================
const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref(null)

async function openDetail(row) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  try {
    const body = await getStudentById(row.id)
    detail.value = body.data
  } catch {
    detailVisible.value = false
  } finally {
    detailLoading.value = false
  }
}

/** 按学号精确查询：用 ElMessageBox.prompt 收学号，命中就直接弹详情 */
async function handleQueryByNo() {
  let input
  try {
    const res = await ElMessageBox.prompt('请输入完整学号（精确匹配，需一字不差）', '按学号精确查询', {
      confirmButtonText: '查询',
      cancelButtonText: '取消',
      inputPlaceholder: '例如 202301001',
      inputValidator: (v) => (v && v.trim() ? true : '学号不能为空'),
    })
    input = res.value
  } catch {
    return // 用户取消
  }

  try {
    const body = await getStudentByNo(input.trim())
    detail.value = body.data
    detailVisible.value = true
    ElMessage.success(`已精确匹配到：${body.data?.name ?? ''}`)
  } catch {
    /* 404「学生不存在」已由拦截器提示 */
  }
}

// ============================ 展示辅助 ============================
function formatTime(v) {
  if (!v) return '—'
  return String(v).replace('T', ' ')
}

function genderTagType(gender) {
  if (gender === '男') return 'primary'
  if (gender === '女') return 'danger'
  return 'info'
}

onMounted(loadData)
</script>

<template>
  <div class="page">
    <!-- ============ 搜索区 ============ -->
    <el-card shadow="never" class="card">
      <el-form :model="query" inline @submit.prevent>
        <el-form-item label="学号">
          <el-input v-model="query.student_no" placeholder="模糊匹配" clearable style="width: 150px" />
        </el-form-item>

        <el-form-item label="姓名">
          <el-input v-model="query.name" placeholder="模糊匹配" clearable style="width: 130px" />
        </el-form-item>

        <el-form-item label="性别">
          <el-select v-model="query.gender" placeholder="不限" clearable style="width: 100px">
            <el-option v-for="g in GENDER_OPTIONS" :key="g" :label="g" :value="g" />
          </el-select>
        </el-form-item>

        <el-form-item label="班级">
          <el-select v-model="query.class_name" placeholder="不限" clearable filterable style="width: 150px">
            <el-option v-for="c in CLASS_OPTIONS" :key="c" :label="c" :value="c" />
          </el-select>
        </el-form-item>

        <el-form-item label="专业">
          <el-select v-model="query.major" placeholder="不限" clearable filterable style="width: 190px">
            <el-option v-for="m in MAJOR_OPTIONS" :key="m" :label="m" :value="m" />
          </el-select>
        </el-form-item>

        <el-form-item label="人脸">
          <el-select v-model="query.face_status" placeholder="不限" clearable style="width: 110px">
            <el-option
              v-for="s in FACE_STATUS_OPTIONS"
              :key="s.value"
              :label="s.label"
              :value="s.value"
            />
          </el-select>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" @click="handleSearch">查询</el-button>
          <el-button @click="handleReset">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- ============ 表格区 ============ -->
    <el-card shadow="never" class="card">
      <template #header>
        <div class="card-header">
          <div class="card-header-left">
            <span class="card-title">学生列表</span>
            <el-tag size="small" effect="plain" type="info">
              {{ fromSearch ? '组合查询结果' : '分页列表' }}
            </el-tag>
          </div>
          <div class="card-header-right">
            <el-button type="primary" @click="openCreate">新增学生</el-button>
            <el-button @click="handleQueryByNo">按学号精确查</el-button>
            <el-button :loading="loading" @click="loadData">刷新</el-button>
          </div>
        </div>
      </template>

      <el-table v-loading="loading" :data="rows" border stripe style="width: 100%">
        <el-table-column prop="id" label="ID" width="70" align="center" />
        <el-table-column prop="student_no" label="学号" width="120">
          <template #default="{ row }">
            <span class="num-col">{{ row.student_no }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="name" label="姓名" width="110" />
        <el-table-column label="性别" width="80" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.gender" :type="genderTagType(row.gender)" size="small" effect="light">
              {{ row.gender }}
            </el-tag>
            <span v-else>—</span>
          </template>
        </el-table-column>
        <el-table-column prop="class_name" label="班级" width="130">
          <template #default="{ row }">{{ row.class_name || '—' }}</template>
        </el-table-column>
        <el-table-column prop="major" label="专业" min-width="170">
          <template #default="{ row }">{{ row.major || '—' }}</template>
        </el-table-column>
        <el-table-column prop="age" label="年龄" width="100" align="center">
          <template #default="{ row }">{{ row.age ?? '—' }}</template>
        </el-table-column>
        <el-table-column prop="phone" label="联系方式" width="130">
          <template #default="{ row }">
            <span class="num-col">{{ row.phone || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="人脸状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="row.face_status === 1 ? 'success' : 'info'" size="small" effect="light">
              {{ row.face_status === 1 ? '已录入' : '未录入' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">
            <span class="num-col time-col">{{ formatTime(row.created_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="190" fixed="right" align="center">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>

        <template #empty>
          <el-empty description="没有查到学生数据" :image-size="90" />
        </template>
      </el-table>

      <!-- 分页：后端未返回 total，所以是上一页 / 下一页模式 -->
      <div class="pager">
        <div class="pager-info">
          第 <b>{{ page }}</b> 页 · 本页 <b>{{ rows.length }}</b> 条
          <span v-if="hasNext" class="pager-more">（后面还有数据）</span>
          <span v-else class="pager-more">（已到最后一页）</span>
        </div>
        <div class="pager-ctrl">
          <span class="pager-label">每页</span>
          <el-select v-model="pageSize" style="width: 90px" @change="handlePageSizeChange">
            <el-option v-for="n in PAGE_SIZE_OPTIONS" :key="n" :label="`${n} 条`" :value="n" />
          </el-select>
          <el-button :disabled="!hasPrev" @click="prevPage">上一页</el-button>
          <el-button :disabled="!hasNext" @click="nextPage">下一页</el-button>
        </div>
      </div>

      <el-alert
        type="info"
        :closable="false"
        show-icon
        class="tip"
        title="分页说明：后端 GET /api/students 只返回数组、不返回总数，因此这里用「多取一条」判断是否还有下一页，显示不了「共 N 条 / 跳转到第 X 页」。"
      />
    </el-card>

    <!-- ============ 新增 / 修改对话框 ============ -->
    <el-dialog v-model="dialogVisible" :title="dialogTitle" width="560px" @closed="resetForm">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="学号" prop="student_no">
          <el-input
            v-model="form.student_no"
            :disabled="dialogMode === 'edit'"
            placeholder="必填，唯一"
            maxlength="20"
          />
          <div v-if="dialogMode === 'edit'" class="form-hint">学号是唯一键，后端不支持修改</div>
        </el-form-item>

        <el-form-item label="姓名" prop="name">
          <el-input v-model="form.name" placeholder="必填" maxlength="50" />
        </el-form-item>

        <el-form-item label="性别" prop="gender">
          <el-select v-model="form.gender" placeholder="请选择" clearable style="width: 100%">
            <el-option v-for="g in GENDER_OPTIONS" :key="g" :label="g" :value="g" />
          </el-select>
        </el-form-item>

        <el-form-item label="班级" prop="class_name">
          <el-select v-model="form.class_name" placeholder="请选择" clearable filterable style="width: 100%">
            <el-option v-for="c in CLASS_OPTIONS" :key="c" :label="c" :value="c" />
          </el-select>
        </el-form-item>

        <el-form-item label="专业" prop="major">
          <el-select v-model="form.major" placeholder="请选择" clearable filterable style="width: 100%">
            <el-option v-for="m in MAJOR_OPTIONS" :key="m" :label="m" :value="m" />
          </el-select>
        </el-form-item>

        <el-form-item label="年龄" prop="age">
          <el-input-number v-model="form.age" :min="18" :max="28" :controls="false" style="width: 160px" />
        </el-form-item>

        <el-form-item label="联系方式" prop="phone">
          <el-input v-model="form.phone" placeholder="选填" maxlength="20" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">
          {{ dialogMode === 'create' ? '确定新增' : '保存修改' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- ============ 详情抽屉 ============ -->
    <el-drawer v-model="detailVisible" title="学生详情" size="440px">
      <div v-loading="detailLoading" class="detail-wrap">
        <el-descriptions v-if="detail" :column="1" border>
          <el-descriptions-item label="ID">{{ detail.id }}</el-descriptions-item>
          <el-descriptions-item label="学号">{{ detail.student_no }}</el-descriptions-item>
          <el-descriptions-item label="姓名">{{ detail.name }}</el-descriptions-item>
          <el-descriptions-item label="性别">{{ detail.gender || '—' }}</el-descriptions-item>
          <el-descriptions-item label="班级">{{ detail.class_name || '—' }}</el-descriptions-item>
          <el-descriptions-item label="专业">{{ detail.major || '—' }}</el-descriptions-item>
          <el-descriptions-item label="年龄">{{ detail.age ?? '—' }}</el-descriptions-item>
          <el-descriptions-item label="联系方式">{{ detail.phone || '—' }}</el-descriptions-item>
          <el-descriptions-item label="人脸状态">
            <el-tag :type="detail.face_status === 1 ? 'success' : 'info'" size="small" effect="light">
              {{ detail.face_status === 1 ? '已录入' : '未录入' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatTime(detail.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(detail.updated_at) }}</el-descriptions-item>
        </el-descriptions>
      </div>
    </el-drawer>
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

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.card-header-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.card-title {
  font-size: 15px;
  font-weight: 700;
  color: #1f2d3d;
}

.card-header-right {
  display: flex;
  gap: 8px;
}

.time-col {
  color: #909399;
  font-size: 12px;
}

/* ---------- 分页 ---------- */
.pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 14px;
}

.pager-info {
  color: #606266;
}

.pager-info b {
  color: #409eff;
  padding: 0 2px;
}

.pager-more {
  color: #909399;
  font-size: 12px;
}

.pager-ctrl {
  display: flex;
  align-items: center;
  gap: 8px;
}

.pager-label {
  color: #606266;
}

.tip {
  margin-top: 14px;
}

.form-hint {
  margin-top: 4px;
  color: #909399;
  font-size: 12px;
  line-height: 1.4;
}

.detail-wrap {
  min-height: 200px;
}
</style>
