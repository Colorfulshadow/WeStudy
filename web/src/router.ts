// 7 条路由、登录检查、未知地址回首页。
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import { useSessionStore } from '@/stores/session'

declare module 'vue-router' {
  interface RouteMeta {
    /** side：带侧边栏；focus：专注（课时页，无侧边栏）；bare：居中一张表单 */
    layout: 'side' | 'focus' | 'bare'
    /** 不登录也能进 */
    public?: boolean
  }
}

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/pages/auth/LoginPage.vue'),
    meta: { layout: 'bare', public: true },
  },
  {
    path: '/invite/:token',
    name: 'invite',
    component: () => import('@/pages/auth/InvitePage.vue'),
    props: true,
    meta: { layout: 'bare', public: true },
  },
  {
    path: '/',
    name: 'library',
    component: () => import('@/pages/library/LibraryPage.vue'),
    meta: { layout: 'side' },
  },
  {
    path: '/courses/:courseId(\\d+)',
    name: 'course',
    component: () => import('@/pages/course/CoursePage.vue'),
    props: (route) => ({ courseId: Number(route.params.courseId) }),
    meta: { layout: 'side' },
  },
  {
    path: '/lessons/:lessonId(\\d+)',
    name: 'lesson',
    component: () => import('@/pages/lesson/LessonPage.vue'),
    props: (route) => ({ lessonId: Number(route.params.lessonId) }),
    meta: { layout: 'focus' },
  },
  {
    path: '/review',
    name: 'review',
    component: () => import('@/pages/review/ReviewPage.vue'),
    meta: { layout: 'side' },
  },
  {
    path: '/settings/:section?',
    name: 'settings',
    component: () => import('@/pages/settings/SettingsPage.vue'),
    props: true,
    meta: { layout: 'side' },
  },
  // 其他任何地址：回到课程库
  { path: '/:rest(.*)*', redirect: '/' },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(to, from, saved) {
    if (saved) return saved
    // 同一页里只改了 query（切单元、切视图、筛选）时不动滚动位置
    if (to.path === from.path) return false
    return { top: 0 }
  },
})

router.beforeEach(async (to) => {
  const session = useSessionStore()
  await session.load()
  if (!to.meta.public && !session.user) {
    return { name: 'login', query: to.fullPath === '/' ? {} : { next: to.fullPath } }
  }
  if (to.name === 'login' && session.user) return { path: '/' }
  return true
})
