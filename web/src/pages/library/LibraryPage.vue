<script setup lang="ts">
// 课程库（首页）：接着上次学；按科目找课；搜课程、课时、单元、资料。
import { PhMagnifyingGlass, PhUploadSimple } from '@phosphor-icons/vue'
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed, shallowRef, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api/client'
import {
  answerCourseInvite,
  courseInvitesQuery,
  coursesQuery,
  keys,
  modelSettingsQuery,
  queryClient,
} from '@/api/queries'
import { pickFiles } from '@/lib/files'
import { groupBySubject } from '@/lib/subjects'
import { useSessionStore } from '@/stores/session'
import { useUploadsStore } from '@/stores/uploads'
import Button from '@/ui/Button.vue'
import { toast } from '@/ui/toaster'

import ContinueShelf from './ContinueShelf.vue'
import CourseGrid from './CourseGrid.vue'
import SearchResults from './SearchResults.vue'
import SetupChecklist from './SetupChecklist.vue'

const route = useRoute()
const router = useRouter()

const courses = useQuery(coursesQuery())
const groups = computed(() => groupBySubject(courses.data.value ?? []))

// 筛选和搜索词写在地址里：/?subject=数学&q=分部
const subject = computed(() => (typeof route.query.subject === 'string' ? route.query.subject : ''))
const q = computed(() => (typeof route.query.q === 'string' ? route.query.q.trim() : ''))
const visibleGroups = computed(() =>
  subject.value ? groups.value.filter((group) => group.subject === subject.value) : groups.value,
)

const searchText = shallowRef(q.value)
watch(q, (value) => {
  if (value !== searchText.value.trim()) searchText.value = value
})

const uploads = useUploadsStore()
async function upload() {
  await uploads.offer(await pickFiles())
}

// 别人邀请我加入他的课程：接受 / 拒绝
const invites = useQuery(courseInvitesQuery())
const answer = useMutation({
  mutationFn: ({ id, accept }: { id: number; accept: boolean }) => answerCourseInvite(id, accept),
  onSuccess: () => {
    void queryClient.invalidateQueries({ queryKey: keys.courses })
    return queryClient.invalidateQueries({ queryKey: keys.courseInvites })
  },
  onError: (error) => toast(errorMessage(error)),
})

// 还没配置模型时提醒管理员一句（课程库是空的时候，这件事列在“开始前还需要”里）
const session = useSessionStore()
const model = useQuery(() => ({ ...modelSettingsQuery(), enabled: session.isAdmin }))
const needModel = computed(() => model.data.value?.tested_ok === false && groups.value.length > 0)

let searchTimer = 0
function onSearchInput() {
  window.clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => {
    router.replace({ query: { ...route.query, q: searchText.value.trim() || undefined } })
  }, 250)
}
</script>

<template>
  <div class="lib">
    <header class="lib-head">
      <h1>课程</h1>
      <label class="search">
        <PhMagnifyingGlass :size="16" />
        <input
          v-model="searchText"
          type="search"
          placeholder="搜索课程、课时、单元、资料"
          aria-label="搜索课程、课时、单元、资料"
          @input="onSearchInput"
        />
      </label>
      <Button class="upload" variant="solid" @click="upload"><PhUploadSimple :size="18" /><span>上传视频</span></Button>
    </header>

    <p v-for="invite in invites.data.value ?? []" :key="invite.id" class="notice invite" role="status">
      {{ invite.inviter_name }}邀请你加入「{{ invite.course_name }}」
      <span class="notice-actions">
        <Button variant="text" :disabled="answer.isPending.value" @click="answer.mutate({ id: invite.id, accept: false })">
          拒绝
        </Button>
        <Button variant="soft" :disabled="answer.isPending.value" @click="answer.mutate({ id: invite.id, accept: true })">
          接受
        </Button>
      </span>
    </p>

    <p v-if="needModel && !q" class="notice" role="status">
      还没有配置模型，视频只会识别字幕，不会整理成单元
      <Button variant="soft" to="/settings/model">去设置</Button>
    </p>

    <nav v-if="groups.length > 1 && !q" class="chips" aria-label="科目">
      <RouterLink class="chip" :class="{ on: !subject }" :to="{ query: {} }">全部</RouterLink>
      <RouterLink
        v-for="group in groups"
        :key="group.subject"
        class="chip"
        :class="{ on: subject === group.subject }"
        :to="{ query: { subject: group.subject } }"
      >
        {{ group.subject }}
      </RouterLink>
    </nav>

    <SearchResults v-if="q" :q="q" />
    <template v-else-if="courses.isSuccess.value">
      <ContinueShelf v-if="!subject" />
      <CourseGrid v-if="visibleGroups.length" :groups="visibleGroups" />
      <SetupChecklist v-else-if="!groups.length" />
      <p v-else class="empty">“{{ subject }}”下还没有课程</p>
    </template>
  </div>
</template>

<style scoped>
.lib {
  max-width: 1120px;
  padding: 28px 40px 120px;
}
.lib-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 24px;
}
.lib-head h1 {
  flex: 1;
}
.search {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 280px;
  min-height: 36px;
  padding: 0 12px;
  border-radius: var(--r-pill);
  background: var(--fill);
  color: var(--ink3);
}
.search:focus-within {
  outline: 2px solid var(--focus);
  outline-offset: 2px;
}
.search input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: none;
  font-size: 14px;
  color: var(--ink);
  outline: none;
}
.search input::placeholder {
  color: var(--ink3);
}
.search input::-webkit-search-cancel-button {
  cursor: pointer;
}
.chips {
  display: none;
}
.notice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 24px;
  padding: 8px 8px 8px 16px;
  border-radius: var(--r-card);
  background: var(--side);
  color: var(--amber);
}
.notice.invite {
  margin-bottom: 8px;
  color: var(--ink);
}
.notice.invite:last-of-type {
  margin-bottom: 24px;
}
.notice-actions {
  flex: none;
  display: flex;
  gap: 4px;
}
.empty {
  padding: 40px 0;
  color: var(--ink2);
}
@media (max-width: 1023px) {
  .lib {
    padding: 12px 20px 40px;
  }
  /* 科目变成标题下面一排可以横向滑动的标签 */
  .chips {
    display: flex;
    gap: 8px;
    margin: 0 -20px 22px;
    padding: 0 20px;
    overflow-x: auto;
    scrollbar-width: none;
  }
  .chips::-webkit-scrollbar {
    display: none;
  }
  .chip {
    flex: none;
    display: grid;
    place-items: center;
    min-height: 36px;
    padding: 0 14px;
    border-radius: var(--r-pill);
    background: var(--fill);
    font-size: 14px;
    font-weight: 500;
  }
  .chip.on {
    background: var(--ink);
    color: var(--on-solid);
  }
}
@media (max-width: 599px) {
  .lib-head {
    flex-wrap: wrap;
    margin: 8px 0 14px;
  }
  /* 手机上“上传视频”缩成一个圆形图标按钮 */
  .upload {
    width: 44px;
    padding: 0;
    background: var(--fill);
    color: var(--ink);
  }
  .upload span {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .search {
    order: 3;
    width: 100%;
    min-height: 40px;
  }
  .search input {
    font-size: 16px;
  }
}
</style>
