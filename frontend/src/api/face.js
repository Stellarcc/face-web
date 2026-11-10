// 人脸（脸照）模块接口封装（对应后端 api/faces.py 的 3 个接口）
//
// 和 student.js 一样，跟着后端的「非 RESTful」风格走：
// 资源标识一律走 query，不用路径参数。
// （需求文档 10.1 写的是 POST /api/students/{id}/faces 这种路径参数写法，
//   但学生那 7 个接口已经统一成 query 风格了，这里保持一致。）

import request from './request'

/**
 * ① 上传一张脸照 POST /api/faces?student_id=
 *    用 multipart/form-data，字段名 file。
 *    注意：不要自己设 Content-Type —— 交给 axios，它才会带上 multipart 的 boundary。
 *    超时给到 30s：图片最大 5MB，本地虽快，但也别用默认的 10s 卡住。
 */
export function uploadFace(studentId, blob, filename = 'face.jpg') {
  const form = new FormData()
  form.append('file', blob, filename)
  return request.post('/faces', form, {
    params: { student_id: studentId },
    timeout: 30000,
  })
}

/** ② 查某学生的脸照列表 GET /api/faces?student_id=（学生不存在返回 404） */
export function listFaces(studentId) {
  return request.get('/faces', { params: { student_id: studentId } })
}

/** ③ 删除单张脸照 GET /api/faces/delete?id=<face_id>（face_id 不存在返回 404） */
export function deleteFace(faceId) {
  return request.get('/faces/delete', { params: { id: faceId } })
}
