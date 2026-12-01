<script setup lang="ts">
// 拖放层：把文件拖进窗口任意位置时出现。在课程页显示“松手上传到「…」”，在别处显示“松手上传”。
import { useQueryClient } from '@tanstack/vue-query'
import { computed, onBeforeUnmount, onMounted, shallowRef } from 'vue'
import { useRoute } from 'vue-router'

import { type CourseDetail, keys } from '@/api/queries'
import { droppedFiles } from '@/lib/files'
import { useSessionStore } from '@/stores/session'
import { useUploadsStore } from '@/stores/uploads'

const route = useRoute()
const session = useSessionStore()
const uploads = useUploadsStore()
const queryClient = useQueryClient()

const visible = shallowRef(false)
// dragenter / dragleave 在每个子元素上都会触发，用计数判断是不是真的离开了窗口
let depth = 0

const courseId = computed(() => (route.name === 'course' ? Number(route.params.courseId) : null))
const courseName = computed(() =>
  courseId.value === null ? '' : (queryClient.getQueryData<CourseDetail>(keys.course(courseId.value))?.name ?? ''),
)

function hasFiles(event: DragEvent): boolean {
  return !!session.user && [...(event.dataTransfer?.types ?? [])].includes('Files')
}

function onEnter(event: DragEvent) {
  if (!hasFiles(event)) return
  depth += 1
  visible.value = true
}
function onOver(event: DragEvent) {
  if (!hasFiles(event)) return
  event.preventDefault() // 不拦下来，浏览器会直接打开这个文件
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy'
}
function onLeave(event: DragEvent) {
  if (!hasFiles(event)) return
  depth = Math.max(0, depth - 1)
  if (!depth) visible.value = false
}
async function onDrop(event: DragEvent) {
  if (!hasFiles(event)) return
  event.preventDefault()
  depth = 0
  visible.value = false
  const dropped = await droppedFiles(event.dataTransfer!)
  await uploads.offer(dropped.files, { folder: dropped.folder, courseId: courseId.value })
}

onMounted(() => {
  window.addEventListener('dragenter', onEnter)
  window.addEventListener('dragover', onOver)
  window.addEventListener('dragleave', onLeave)
  window.addEventListener('drop', onDrop)
})
onBeforeUnmount(() => {
  window.removeEventListener('dragenter', onEnter)
  window.removeEventListener('dragover', onOver)
  window.removeEventListener('dragleave', onLeave)
  window.removeEventListener('drop', onDrop)
})
</script>

<template>
  <Transition name="drop">
    <div v-if="visible" class="drop" aria-hidden="true">
      <p>{{ courseName ? `松手上传到「${courseName}」` : '松手上传' }}</p>
    </div>
  </Transition>
</template>

<style scoped>
.drop {
  position: fixed;
  inset: 12px;
  z-index: 70;
  display: grid;
  place-items: center;
  border-radius: 20px;
  border: 2px dashed var(--ink);
  background: var(--glass);
  -webkit-backdrop-filter: blur(8px);
  backdrop-filter: blur(8px);
  pointer-events: none;
  font-size: 24px;
  font-weight: 600;
}
.drop-enter-active,
.drop-leave-active {
  transition: opacity 0.15s;
}
.drop-enter-from,
.drop-leave-to {
  opacity: 0;
}
</style>
