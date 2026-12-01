<script setup lang="ts">
// 外框：侧栏 + 当前页 + 上传托盘 + 拖放层 + 连接提示。
import { computed } from 'vue'
import { RouterView, useRoute } from 'vue-router'

import { online } from '@/api/client'
import AppSidebar from '@/components/AppSidebar.vue'
import DropOverlay from '@/components/DropOverlay.vue'
import UploadDialog from '@/components/UploadDialog.vue'
import UploadTray from '@/components/UploadTray.vue'
import Toast from '@/ui/Toast.vue'

const route = useRoute()
const layout = computed(() => route.meta.layout)
</script>

<template>
  <p v-if="!online" class="offline" role="status">连不上 WeStudy 服务，正在重试</p>
  <div v-if="layout === 'side'" class="shell">
    <AppSidebar />
    <main class="shell-main"><RouterView /></main>
  </div>
  <RouterView v-else />
  <template v-if="layout && layout !== 'bare'">
    <UploadDialog />
    <UploadTray />
    <DropOverlay />
  </template>
  <Toast />
</template>

<style scoped>
.offline {
  position: sticky;
  top: 0;
  z-index: 90;
  padding: calc(8px + var(--top)) 16px 8px;
  background: var(--amber);
  color: #fff;
  font-size: 14px;
  text-align: center;
}
.shell {
  display: grid;
  grid-template-columns: 232px minmax(0, 1fr);
  min-height: 100dvh;
}
.shell-main {
  min-width: 0;
}
@media (max-width: 1023px) {
  .shell {
    grid-template-columns: minmax(0, 1fr);
  }
  .shell-main {
    padding-bottom: calc(var(--tabbar-h) + var(--bottom));
  }
}
</style>
