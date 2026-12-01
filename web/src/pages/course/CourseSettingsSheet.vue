<script setup lang="ts">
// 课程设置：名称、科目、分类、到期重做开关、删除课程。
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed, reactive, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { errorMessage } from '@/api/client'
import { type CourseDetail, coursesQuery, deleteCourse, keys, patchCourse, queryClient } from '@/api/queries'
import Button from '@/ui/Button.vue'
import Dialog from '@/ui/Dialog.vue'
import Field from '@/ui/Field.vue'
import Sheet from '@/ui/Sheet.vue'
import Toggle from '@/ui/Toggle.vue'

const { course } = defineProps<{ course: CourseDetail }>()
const open = defineModel<boolean>('open', { required: true })

const router = useRouter()
const form = reactive({ name: '', subject: '', category: '', review_enabled: false })
watch(
  open,
  (value) => {
    if (value) {
      Object.assign(form, {
        name: course.name,
        subject: course.subject,
        category: course.category,
        review_enabled: course.review_enabled,
      })
    }
  },
  { immediate: true },
)

// 输入时提示已有的科目，和这个科目下已有的分类
const courses = useQuery(coursesQuery())
const subjects = computed(() => {
  const existing = (courses.data.value ?? []).map((c) => c.subject).filter(Boolean)
  return [...new Set([...existing, '数学', '英语', '政治', '计算机'])]
})
const categories = computed(() => [
  ...new Set(
    (courses.data.value ?? [])
      .filter((c) => c.subject === form.subject.trim() && c.category)
      .map((c) => c.category),
  ),
])

const save = useMutation({
  mutationFn: () => patchCourse(course.id, { ...form }),
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: keys.courses })
    open.value = false
  },
})

const confirmingDelete = shallowRef(false)
const remove = useMutation({
  mutationFn: () => deleteCourse(course.id),
  onSuccess: async () => {
    confirmingDelete.value = false
    open.value = false
    await router.replace({ name: 'library' })
    queryClient.removeQueries({ queryKey: keys.course(course.id) })
    await queryClient.invalidateQueries({ queryKey: keys.courses })
  },
})
</script>

<template>
  <Sheet v-model:open="open" title="课程设置">
    <form id="course-settings" class="form" @submit.prevent="save.mutate()">
      <Field v-model="form.name" label="名称" required :maxlength="120" />
      <Field v-model="form.subject" label="科目" :suggestions="subjects" :maxlength="40" />
      <Field v-model="form.category" label="分类" :suggestions="categories" :maxlength="40" />
      <Toggle v-model="form.review_enabled" label="到期重做" hint="答错的题过几天再做一遍" />
      <p v-if="save.isError.value" class="error" role="alert">{{ errorMessage(save.error.value) }}</p>
    </form>
    <div v-if="course.role === 'owner'" class="danger-zone">
      <Button variant="text" class="delete" @click="confirmingDelete = true">删除课程</Button>
    </div>
    <template #footer>
      <Button variant="text" @click="open = false">取消</Button>
      <Button variant="solid" type="submit" form="course-settings" :busy="save.isPending.value">保存</Button>
    </template>
  </Sheet>

  <Dialog v-model:open="confirmingDelete" :title="`删除「${course.name}」？`" size="sm">
    <p class="confirm-text">这门课的课时、视频、字幕、单元和所有人的作答都会删除。</p>
    <p v-if="remove.isError.value" class="error" role="alert">{{ errorMessage(remove.error.value) }}</p>
    <template #footer>
      <Button variant="text" @click="confirmingDelete = false">取消</Button>
      <Button variant="danger" :busy="remove.isPending.value" @click="remove.mutate()">删除</Button>
    </template>
  </Dialog>
</template>

<style scoped>
.form {
  display: grid;
  gap: 16px;
}
.error {
  font-size: 14px;
  color: var(--red);
}
.danger-zone {
  margin-top: 28px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.delete {
  padding: 0;
  color: var(--red);
}
.confirm-text {
  color: var(--ink2);
}
</style>
