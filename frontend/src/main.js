// 前端入口：挂载 Element Plus / pinia / router，然后启动 App.vue
import { createApp } from 'vue'
import { createPinia } from 'pinia'

// Element Plus 全量引入（学习阶段够用；正式项目可按需引入减小体积）
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'

import App from './App.vue'
import router from './router'
import './styles/global.css'

const app = createApp(App)

app.use(createPinia())
app.use(router)
// locale: zhCn -> 分页、日期、确认框等内置文案全变中文
app.use(ElementPlus, { locale: zhCn })

app.mount('#app')
