<script setup lang="ts">
// 错题面板：之前的作答和评价、要点、再做一次；随时可以「换一道同类题」，也可以移出错题本。
import { useQuery } from '@tanstack/vue-query'
import { computed, shallowRef } from 'vue'

import { errorMessage } from '@/api/client'
import { keys, markMistake, type MistakeOut, queryClient, unitQuery } from '@/api/queries'
import PracticeCard from '@/components/PracticeCard.vue'
import RichText from '@/components/RichText.vue'
import Button from '@/ui/Button.vue'
import Sheet from '@/ui/Sheet.vue'
import { toast } from '@/ui/toaster'

import { useVariant } from './useVariant'

const { mistake } = defineProps<{ mistake: MistakeOut | null }>()
const open = defineModel<boolean>('open', { required: true })

const title = computed(() => {
  if (!mistake) return '错题'
  const lesson = mistake.lesson_title.split(/[：:]/)[0]!.trim()
  return `${mistake.method || '错题'} · ${mistake.course_name} ${lesson}`
})

const { itemId, isVariant, swapping, swap, backToOriginal } = useVariant(() => mistake?.item_id ?? null)

// 要点来自这道题所在的单元：要记住的几条和老师的重点（以前的讲义是方法的三条）
const unit = useQuery(() => ({ ...unitQuery(mistake?.unit_id ?? 0), enabled: !!mistake && open.value }))
const points = computed(() => {
  const body = unit.data.value?.body
  if (!body) return []
  return [...body.remember.map((line) => ({ label: '记住', body: line })), ...body.points]
})

// 移出的是错题本里的那道原题（正在做的可能是换出来的同类题）
const removing = shallowRef(false)
async function remove() {
  if (!mistake || removing.value) return
  removing.value = true
  try {
    await markMistake(mistake.item_id, false)
    toast('已移出错题本')
    open.value = false
    void queryClient.invalidateQueries({ queryKey: keys.mistakes })
    void queryClient.invalidateQueries({ queryKey: keys.practice(mistake.item_id) })
    void queryClient.invalidateQueries({ queryKey: keys.courses })
  } catch (error) {
    toast(errorMessage(error))
  } finally {
    removing.value = false
  }
}
</script>

<template>
  <Sheet v-model:open="open" :title="title" wide>
    <PracticeCard v-if="mistake && itemId !== null" :key="itemId" :item-id="itemId" review>
      <template #reference>
        <section v-if="points.length" class="method">
          <header class="method-head">
            <h3>要点</h3>
            <Button
              v-if="mistake.unit_idx !== null"
              variant="text"
              :to="{ name: 'lesson', params: { lessonId: mistake.lesson_id }, query: { unit: mistake.unit_idx } }"
            >
              回到单元 ›
            </Button>
          </header>
          <dl>
            <div v-for="(point, index) in points" :key="index">
              <dt>{{ point.label }}</dt>
              <dd><RichText :source="point.body" /></dd>
            </div>
          </dl>
        </section>
      </template>
      <template #extra-actions>
        <Button v-if="isVariant" variant="text" @click="backToOriginal">回到原题</Button>
        <Button variant="text" :busy="swapping" @click="swap">换一道同类题</Button>
      </template>
      <template #failed-actions>
        <Button variant="text" @click="backToOriginal">回到原题</Button>
        <Button variant="soft" :busy="swapping" @click="swap">再试一次</Button>
      </template>
    </PracticeCard>
    <footer v-if="mistake" class="foot">
      <Button variant="text" :busy="removing" @click="remove">移出错题本</Button>
    </footer>
  </Sheet>
</template>

<style scoped>
.foot {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
}
.method {
  margin-top: 16px;
  padding: 10px 14px 12px;
  border-radius: var(--r-card);
  background: var(--side);
}
.method-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 36px;
}
.method h3 {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink2);
}
.method dl {
  display: grid;
  gap: 6px;
  font-size: 15px;
  line-height: 26px;
}
.method dl div {
  display: flex;
  gap: 12px;
}
.method dt {
  flex: none;
  width: 80px;
  color: var(--ink2);
}
.method dd {
  min-width: 0;
}
@media (max-width: 599px) {
  .method dl div {
    flex-direction: column;
    gap: 0;
  }
  .method dt {
    width: auto;
    font-size: 13px;
  }
}
</style>
