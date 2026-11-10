<script setup>
// 整体布局：顶部工具栏 + 左侧菜单栏 + 右侧工作区（router-view）
// 对应需求文档 6.3 节的前端整体布局。
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()

// ---------------- 顶部日期时间 ----------------
function formatNow() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  const week = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()]
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} 星期${week} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

const now = ref(formatNow())
let timer = null

onMounted(() => {
  timer = setInterval(() => {
    now.value = formatNow()
  }, 1000)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
})

// ---------------- 菜单高亮 ----------------
const activeMenu = computed(() => route.path)
const pageTitle = computed(() => route.meta?.title || '')
</script>

<template>
  <el-container class="layout">
    <!-- 顶部工具栏 -->
    <el-header class="layout-header">
      <div class="brand">
        <div class="brand-logo">考</div>
        <div class="brand-text">
          <div class="brand-title">学生刷脸考勤系统</div>
          <div class="brand-sub">第一阶段 · 学生信息录入与管理</div>
        </div>
      </div>

      <div class="header-right">
        <el-tag v-if="pageTitle" type="primary" effect="plain" round>{{ pageTitle }}</el-tag>
        <span class="clock">{{ now }}</span>
      </div>
    </el-header>

    <el-container class="layout-body">
      <!-- 左侧菜单栏 -->
      <el-aside width="220px" class="layout-aside">
        <el-menu :default-active="activeMenu" router class="aside-menu">
          <el-menu-item index="/students">学生管理</el-menu-item>
          <el-menu-item index="/faces">人脸录入</el-menu-item>
        </el-menu>

        <div class="aside-tip">
          <div class="aside-tip-title">后续模块</div>
          <div>信息汇总</div>
          <div>公告管理</div>
          <div class="aside-tip-note">后端接口就绪后接入</div>
        </div>
      </el-aside>

      <!-- 右侧工作区 -->
      <el-main class="layout-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.layout {
  height: 100%;
}

/* ---------- 顶部 ---------- */
.layout-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 64px;
  padding: 0 24px;
  background: #ffffff;
  border-bottom: 1px solid #e4e7ed;
  box-shadow: 0 1px 4px rgba(0, 21, 41, 0.06);
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-logo {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: linear-gradient(135deg, #409eff, #2563eb);
  color: #fff;
  font-size: 20px;
  font-weight: 700;
}

.brand-title {
  font-size: 17px;
  font-weight: 700;
  color: #1f2d3d;
  line-height: 1.3;
}

.brand-sub {
  font-size: 12px;
  color: #909399;
  line-height: 1.3;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 14px;
}

.clock {
  font-variant-numeric: tabular-nums;
  color: #606266;
  font-size: 13px;
}

/* ---------- 主体 ---------- */
.layout-body {
  height: calc(100% - 64px);
}

.layout-aside {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background: #ffffff;
  border-right: 1px solid #e4e7ed;
}

.aside-menu {
  border-right: none;
}

.aside-tip {
  margin: 12px;
  padding: 12px 14px;
  border-radius: 8px;
  background: #f7f8fa;
  border: 1px dashed #dcdfe6;
  color: #c0c4cc;
  font-size: 12px;
  line-height: 1.9;
}

.aside-tip-title {
  color: #909399;
  font-weight: 600;
  margin-bottom: 2px;
}

.aside-tip-note {
  margin-top: 6px;
  color: #c0c4cc;
}

/* ---------- 工作区 ---------- */
.layout-main {
  padding: 16px;
  overflow: auto;
  background: #f5f7fa;
}
</style>
