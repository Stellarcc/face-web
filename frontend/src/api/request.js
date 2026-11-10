// axios 实例 + 统一响应拦截器
//
// 后端的统一响应约定（见后端 common/response.py）：
//     成功  { "code": 0,   "message": "ok",      "data": ... }
//     失败  { "code": 400, "message": "学号已存在", "data": null }
//
// 所以前端只需要在这一处写解析逻辑，所有页面都通吃：
//   - code === 0  -> 把整个 body 交给业务代码（业务里取 res.data / res.message）
//   - code !== 0  -> 弹红条提示，并把 Promise 置为 reject
//
// 另一条路径：失败时后端也会把 HTTP 状态码设成 400/404/422/500，
// 所以 axios 会走 error 分支，这里同样从 body 里取 message，保证提示不丢。

import axios from 'axios'
import { ElMessage } from 'element-plus'

const request = axios.create({
  baseURL: '/api', // 由 vite.config.js 代理到 http://127.0.0.1:8000
  timeout: 10000,
})

request.interceptors.response.use(
  // ---- HTTP 2xx：业务上未必成功，要看 code ----
  (response) => {
    const body = response.data

    // 不是统一响应结构，说明后端某个接口漏包了 ApiResponse
    if (!body || typeof body !== 'object' || !('code' in body)) {
      ElMessage.error('响应格式不符合统一约定 {code, message, data}')
      return Promise.reject(new Error('响应格式异常'))
    }

    if (body.code === 0) {
      return body
    }

    ElMessage.error(body.message || '请求失败')
    return Promise.reject(new Error(body.message || '请求失败'))
  },

  // ---- HTTP 4xx / 5xx：后端全局异常处理器已经包好了 message ----
  (error) => {
    const body = error.response?.data
    let message = body?.message

    if (!message) {
      if (error.code === 'ECONNABORTED') {
        message = '请求超时，请检查后端是否响应缓慢'
      } else if (!error.response) {
        message = '连不上后端，请确认 8000 端口的 uvicorn 已启动'
      } else {
        message = `请求失败（HTTP ${error.response.status}）`
      }
    }

    ElMessage.error(message)
    return Promise.reject(error)
  }
)

export default request
