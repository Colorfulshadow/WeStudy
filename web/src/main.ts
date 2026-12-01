// 创建应用，装上路由、Pinia、Query。
import './styles/tokens.css'
import './styles/base.css'

import { VueQueryPlugin } from '@tanstack/vue-query'
import { createPinia } from 'pinia'
import { createApp, watch } from 'vue'

import { online, setUnauthorizedHandler } from './api/client'
import { queryClient } from './api/queries'
import App from './App.vue'
import { router } from './router'
import { useSessionStore } from './stores/session'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(VueQueryPlugin, { queryClient })

// 登录过期：清掉这个人的数据，回到登录页，登录后回到原来的地址
setUnauthorizedHandler(() => {
  const session = useSessionStore()
  if (!session.user) return
  session.clear()
  const current = router.currentRoute.value
  if (!current.meta.public) router.replace({ name: 'login', query: { next: current.fullPath } })
})

// 连接恢复后，把断开期间没取到的数据重新取一遍
watch(online, (value) => {
  if (value) queryClient.invalidateQueries()
})

app.mount('#app')
