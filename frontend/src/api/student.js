// 学生模块接口封装（对应后端 api/students.py 的 7 个接口）
//
// 注意：本项目后端是「非 RESTful」风格 ——
//   查详情 / 删除 用 GET + query 传 id，修改用 POST /update 且 id 放在 body 里，
//   不用路径参数。前端必须跟着后端走。

import request from './request'

/** ① 分页查询学生列表 GET /api/students?skip=&limit= */
export function listStudents({ skip = 0, limit = 20 } = {}) {
  return request.get('/students', { params: { skip, limit } })
}

/** ② 按主键查单个学生 GET /api/students/detail?id=（查不到后端返回 404） */
export function getStudentById(id) {
  return request.get('/students/detail', { params: { id } })
}

/** ③ 按学号查单个学生 GET /api/students/detail_by_no?student_no= */
export function getStudentByNo(studentNo) {
  return request.get('/students/detail_by_no', { params: { student_no: studentNo } })
}

/** ④ 组合查询 POST /api/students/search（body：各字段 + skip / limit） */
export function searchStudents(payload) {
  return request.post('/students/search', payload)
}

/** ⑤ 新增学生 POST /api/students（成功返回 201；学号重复返回 400） */
export function createStudent(payload) {
  return request.post('/students', payload)
}

/** ⑥ 修改学生 POST /api/students/update（body 内含 id；id 不存在返回 400） */
export function updateStudent(payload) {
  return request.post('/students/update', payload)
}

/** ⑦ 删除学生 GET /api/students/delete?id=（后端不校验存在性，删不存在的也返回成功） */
export function deleteStudent(id) {
  return request.get('/students/delete', { params: { id } })
}
