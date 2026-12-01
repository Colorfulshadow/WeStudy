<script setup lang="ts">
// 做题时的参考：宽屏是左栏（讲解 / 重点 / 例题三个小标签）；窄屏是题目下面一行「看例题和重点」，点开后展开。
import { PhCaretDown } from '@phosphor-icons/vue'
import { shallowRef, useId } from 'vue'

import type { UnitBody } from '@/api/queries'
import RichText from '@/components/RichText.vue'
import Segmented from '@/ui/Segmented.vue'

const { body, inline = false } = defineProps<{
  body: UnitBody
  inline?: boolean
}>()

const pane = shallowRef<'explain' | 'points' | 'examples'>('examples')
const expanded = shallowRef(false)
const panelId = useId()

const paneOptions = [
  { value: 'explain' as const, label: '讲解' },
  { value: 'points' as const, label: '重点' },
  { value: 'examples' as const, label: '例题' },
]
</script>

<template>
  <!-- 窄屏：收起的一行 -->
  <div v-if="inline" class="ref-inline">
    <button type="button" class="toggle" :aria-expanded="expanded" :aria-controls="panelId" @click="expanded = !expanded">
      看例题和重点<PhCaretDown :size="16" class="caret" />
    </button>
    <div v-if="expanded" :id="panelId" class="inline-body">
      <div v-for="(example, index) in body.examples" :key="`e${index}`" class="item">
        <p class="item-title"><span class="num">例 {{ index + 1 }}</span><RichText :source="example.title" inline /></p>
        <RichText v-if="example.body" :source="example.body" />
        <div v-for="(step, at) in example.steps" :key="at" class="step"><b>{{ step.label }}</b><RichText :source="step.body" /></div>
      </div>
      <div v-for="(line, index) in body.remember" :key="`r${index}`" class="step"><b>记住</b><RichText :source="line" /></div>
      <div v-for="(point, index) in body.points" :key="`p${index}`" class="step"><b>{{ point.label }}</b><RichText :source="point.body" /></div>
    </div>
  </div>

  <!-- 宽屏：左栏 -->
  <aside v-else class="ref" aria-label="参考">
    <Segmented v-model="pane" class="ref-tabs" size="sm" label="参考内容" :options="paneOptions" />
    <div v-if="pane === 'explain'">
      <div v-for="(term, index) in body.terms" :key="`t${index}`" class="step"><b>{{ term.term }}</b><RichText :source="term.body" /></div>
      <div v-for="(block, index) in body.explain" :key="index" class="item">
        <p class="item-title"><RichText :source="block.title" inline /></p>
        <RichText :source="block.body" />
      </div>
    </div>
    <div v-else-if="pane === 'examples'">
      <div v-for="(example, index) in body.examples" :key="index" class="item">
        <p class="item-title"><span class="num">例 {{ index + 1 }}</span><RichText :source="example.title" inline /></p>
        <RichText v-if="example.body" :source="example.body" />
        <div v-for="(step, at) in example.steps" :key="at" class="step"><b>{{ step.label }}</b><RichText :source="step.body" /></div>
      </div>
    </div>
    <div v-else>
      <div v-for="(line, index) in body.remember" :key="`r${index}`" class="step"><b>记住</b><RichText :source="line" /></div>
      <div v-for="(point, index) in body.points" :key="`p${index}`" class="step"><b>{{ point.label }}</b><RichText :source="point.body" /></div>
    </div>
  </aside>
</template>

<style scoped>
.ref {
  padding: 14px 16px;
  border-radius: var(--r-card);
  background: var(--side);
  font-size: 15px;
  line-height: 26px;
}
.ref-tabs {
  display: inline-grid;
  margin-bottom: 10px;
}
.item + .item {
  margin-top: 10px;
}
.item-title {
  display: flex;
  gap: 10px;
  font-weight: 600;
}
.item-title .num {
  flex: none;
  color: var(--ink2);
}
.step {
  display: flex;
  gap: 10px;
}
.step b {
  flex: none;
  font-weight: 600;
  color: var(--ink2);
}
.toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  min-height: 44px;
  margin-top: 12px;
  padding: 0 12px;
  border-radius: 10px;
  background: var(--side);
  font-size: 14px;
  color: var(--ink2);
}
.caret {
  margin-left: auto;
  transition: transform 0.2s;
}
.toggle[aria-expanded='true'] .caret {
  transform: rotate(180deg);
}
.inline-body {
  margin-top: 8px;
  padding: 12px 14px;
  border-radius: var(--r-card);
  background: var(--side);
  font-size: 15px;
  line-height: 26px;
}
</style>
