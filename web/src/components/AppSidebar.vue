<script setup lang="ts">
// 主导航。宽度 ≥ 1024px 是左侧边栏；更窄时换成底部标签栏（课程 · 错题本 · 设置）。
import { PhBookOpen, PhCaretDown, PhCheckSquare, PhGear } from '@phosphor-icons/vue'
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { coursesQuery, dueQuery } from '@/api/queries'
import { groupBySubject } from '@/lib/subjects'
import { useSessionStore } from '@/stores/session'
import Menu, { type MenuItem } from '@/ui/Menu.vue'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()

const section = computed(() => {
  if (route.name === 'review') return 'review'
  if (route.name === 'settings') return 'settings'
  return 'courses'
})

// 科目列表从已有课程自动生成
const courses = useQuery(coursesQuery())
const subjects = computed(() => groupBySubject(courses.data.value ?? []))
const currentSubject = computed(() =>
  route.name === 'library' && typeof route.query.subject === 'string' ? route.query.subject : '',
)

// 今天到期的题数：错题本旁边的红色数字
const due = useQuery(dueQuery())
const dueCount = computed(() => due.data.value?.length ?? 0)

const accountItems: MenuItem[] = [
  { key: 'password', label: '修改密码' },
  { key: 'logout', label: '退出' },
]

async function onAccount(key: string) {
  if (key === 'password') {
    await router.push('/settings/account')
    return
  }
  await session.logout()
  await router.replace({ name: 'login' })
}
</script>

<template>
  <aside class="sidebar">
    <RouterLink class="brand" to="/">WeStudy</RouterLink>
    <nav class="nav" aria-label="主导航">
      <p class="nav-h">课程</p>
      <RouterLink class="nav-item" :class="{ on: route.name === 'library' && !currentSubject }" to="/">
        全部
      </RouterLink>
      <RouterLink
        v-for="group in subjects"
        :key="group.subject"
        class="nav-item"
        :class="{ on: currentSubject === group.subject }"
        :to="{ name: 'library', query: { subject: group.subject } }"
      >
        {{ group.subject }}<span class="nav-count num">{{ group.courses.length }}</span>
      </RouterLink>
      <p class="nav-h" aria-hidden="true" />
      <RouterLink class="nav-item" :class="{ on: section === 'review' }" to="/review">
        错题本<span v-if="dueCount" class="badge nav-due" :aria-label="`今天到期 ${dueCount} 题`">{{ dueCount }}</span>
      </RouterLink>
    </nav>
    <div class="nav-foot">
      <RouterLink class="nav-item" :class="{ on: section === 'settings' }" to="/settings">设置</RouterLink>
      <Menu :items="accountItems" label="账号" align="start" @select="onAccount">
        <button type="button" class="nav-item nav-account">
          <span class="nav-name">{{ session.user?.name }}</span>
          <PhCaretDown :size="14" />
        </button>
      </Menu>
    </div>
  </aside>

  <nav class="tabbar" aria-label="主导航">
    <RouterLink class="tab" :class="{ on: section === 'courses' }" to="/">
      <PhBookOpen :size="24" :weight="section === 'courses' ? 'fill' : 'regular'" />课程
    </RouterLink>
    <RouterLink class="tab" :class="{ on: section === 'review' }" to="/review">
      <PhCheckSquare :size="24" :weight="section === 'review' ? 'fill' : 'regular'" />错题本
      <span v-if="dueCount" class="badge tab-due" :aria-label="`今天到期 ${dueCount} 题`">{{ dueCount }}</span>
    </RouterLink>
    <RouterLink class="tab" :class="{ on: section === 'settings' }" to="/settings">
      <PhGear :size="24" :weight="section === 'settings' ? 'fill' : 'regular'" />设置
    </RouterLink>
  </nav>
</template>

<style scoped>
.sidebar {
  position: sticky;
  top: 0;
  height: 100dvh;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 18px 12px;
  background: var(--side);
  border-right: 1px solid var(--line);
  overflow-y: auto;
}
.brand {
  padding: 4px 12px 14px;
  font-size: 17px;
  font-weight: 700;
}
.nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.nav-h {
  min-height: 12px;
  padding: 12px 12px 4px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink3);
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 34px;
  padding: 0 12px;
  border-radius: 8px;
  font-size: 14px;
  text-align: left;
}
.nav-item.on {
  background: var(--fill);
  font-weight: 600;
}
@media (hover: hover) {
  .nav-item:hover:not(.on) {
    background: color-mix(in srgb, var(--fill) 55%, transparent);
  }
}
.nav-count {
  margin-left: auto;
  font-size: 13px;
  font-weight: 400;
  color: var(--ink3);
}
.nav-due {
  margin-left: auto;
}
.tab-due {
  position: absolute;
  top: 2px;
  left: calc(50% + 6px);
}
.nav-foot {
  margin-top: auto;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.nav-account {
  color: var(--ink);
}
.nav-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tabbar {
  display: none;
}
@media (max-width: 1023px) {
  .sidebar {
    display: none;
  }
  .tabbar {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 20;
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    padding: 6px 0 calc(6px + var(--bottom));
    background: var(--glass);
    -webkit-backdrop-filter: saturate(180%) blur(20px);
    backdrop-filter: saturate(180%) blur(20px);
    border-top: 1px solid var(--line);
  }
  .tab {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 2px;
    min-height: 48px;
    font-size: 11px;
    color: var(--ink3);
  }
  .tab.on {
    color: var(--ink);
  }
}
</style>
