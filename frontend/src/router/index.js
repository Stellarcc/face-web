// 路由表
//
// 需求文档里规划了四个菜单（学生管理 / 人脸录入 / 信息汇总 / 公告管理）。
// 已完成：学生管理（后端学生模块）、人脸录入（前端采集部分）。
// 未注册：信息汇总 / 公告管理 —— 后端 stats / notices 模块还没实现。

import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/students' },
  {
    path: '/students',
    name: 'students',
    component: () => import('../views/StudentList.vue'),
    meta: { title: '学生管理' },
  },
  {
    path: '/faces',
    name: 'faces',
    component: () => import('../views/FaceEnroll.vue'),
    meta: { title: '人脸录入' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 顺手把页面标题带上菜单名，切路由时标签页标题跟着变
router.afterEach((to) => {
  document.title = to.meta?.title ? `${to.meta.title} · 学生刷脸考勤系统` : '学生刷脸考勤系统'
})

export default router
