import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// Vite 配置
// 关键点：dev 代理。前端跑在 5173，后端跑在 8000，
// 浏览器直接请求跨端口会被同源策略拦掉；
// 把这两个前缀代理给后端，浏览器眼里就还是同源，后端一行代码都不用改。
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    // 后端地址（main.py 用 uvicorn --port 8000 起）
    proxy: {
      // 业务接口
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      // 脸照静态目录：/static/faces/<学号>/xxx.jpg
      // 不代理的话，<img :src="image_path"> 会去 5173 找图，直接 404。
      '/static': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
