<script setup lang="ts">
// 课程成员：所有者搜已注册的人、选角色发邀请，改角色、移出；其他成员只看名单，可以自己退出。
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { errorMessage } from '@/api/client'
import {
  changeMemberRole,
  type CourseDetail,
  inviteMember,
  keys,
  type MembersOut,
  membersQuery,
  queryClient,
  removeMember,
  searchCandidates,
} from '@/api/queries'
import Button from '@/ui/Button.vue'
import Field from '@/ui/Field.vue'
import Menu, { type MenuItem } from '@/ui/Menu.vue'
import Segmented from '@/ui/Segmented.vue'
import Sheet from '@/ui/Sheet.vue'
import { toast } from '@/ui/toaster'

type InviteRole = 'editor' | 'viewer'

const { course } = defineProps<{ course: CourseDetail }>()
const open = defineModel<boolean>('open', { required: true })

const router = useRouter()
const isOwner = computed(() => course.role === 'owner')

const query = useQuery(() => ({ ...membersQuery(course.id), enabled: open.value }))
const data = computed(() => query.data.value)
const store = (result: MembersOut) => queryClient.setQueryData(keys.members(course.id), result)
const fail = (error: unknown) => toast(errorMessage(error))

const ROLES = { owner: '所有者', editor: '协作者', viewer: '学员' } as const

// ---------- 邀请 ----------

const text = shallowRef('')
const role = shallowRef<InviteRole>('viewer')
const candidates = shallowRef<Awaited<ReturnType<typeof searchCandidates>>>([])
const searched = shallowRef('')
let timer = 0
watch(text, (value) => {
  window.clearTimeout(timer)
  const q = value.trim()
  if (!q) {
    candidates.value = []
    searched.value = ''
    return
  }
  timer = window.setTimeout(async () => {
    try {
      candidates.value = await searchCandidates(course.id, q)
      searched.value = q
    } catch (error) {
      fail(error)
    }
  }, 250)
})

const invite = useMutation({
  mutationFn: (userId: number) => inviteMember(course.id, { user_id: userId, role: role.value }),
  onSuccess: (result) => {
    store(result)
    text.value = ''
    toast('已发出邀请，对方接受后加入')
  },
  onError: fail,
})

const roleOptions: { value: InviteRole; label: string }[] = [
  { value: 'viewer', label: '学员' },
  { value: 'editor', label: '协作者' },
]

// ---------- 改角色、移出、退出 ----------

const change = useMutation({
  mutationFn: ({ userId, next }: { userId: number; next: InviteRole }) => changeMemberRole(course.id, userId, next),
  onSuccess: store,
  onError: fail,
})
const remove = useMutation({
  mutationFn: (userId: number) => removeMember(course.id, userId),
  onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.members(course.id) }),
  onError: fail,
})
const leave = useMutation({
  mutationFn: (userId: number) => removeMember(course.id, userId),
  onSuccess: async () => {
    open.value = false
    await router.replace('/')
    void queryClient.invalidateQueries({ queryKey: keys.courses })
  },
  onError: fail,
})

function memberItems(current: 'editor' | 'viewer'): MenuItem[] {
  return [
    current === 'viewer' ? { key: 'editor', label: '改为协作者' } : { key: 'viewer', label: '改为学员' },
    { key: 'remove', label: '移出课程', danger: true, divided: true },
  ]
}
function onMember(userId: number, key: string) {
  if (key === 'remove') remove.mutate(userId)
  else change.mutate({ userId, next: key as InviteRole })
}
</script>

<template>
  <Sheet v-model:open="open" :title="`「${course.name}」的成员`">
    <form v-if="isOwner" class="invite" @submit.prevent>
      <Field v-model="text" label="邀请已注册的人" placeholder="搜名字或邮箱" />
      <div class="invite-role">
        <span>加入后是</span>
        <Segmented v-model="role" :options="roleOptions" label="角色" size="sm" />
        <span class="role-note">{{ role === 'editor' ? '能上传和整理课时' : '只学习' }}</span>
      </div>
      <ul v-if="candidates.length" class="rows">
        <li v-for="person in candidates" :key="person.id" class="row">
          <span class="row-main">{{ person.name }}<span class="email">{{ person.email }}</span></span>
          <Button :busy="invite.isPending.value" @click="invite.mutate(person.id)">邀请</Button>
        </li>
      </ul>
      <p v-else-if="searched && text.trim() === searched" class="empty">
        没有找到“{{ searched }}”。对方要先注册：请管理员在 设置 → 成员 里生成邀请链接
      </p>
    </form>

    <template v-if="data">
      <ul class="rows">
        <li v-for="member in data.members" :key="member.user_id" class="row">
          <span class="row-main">
            {{ member.name }}<span v-if="member.me" class="me">（我）</span><span class="email">{{ member.email }}</span>
          </span>
          <span class="role">{{ ROLES[member.role] }}</span>
          <Menu
            v-if="isOwner && member.role !== 'owner'"
            :items="memberItems(member.role)"
            :label="`${member.name}的更多操作`"
            @select="onMember(member.user_id, $event)"
          />
        </li>
        <li v-for="person in data.pending" :key="`p${person.invite_id}`" class="row pending">
          <span class="row-main">{{ person.name }}<span class="email">{{ person.email }}</span></span>
          <span class="role">已邀请 · {{ ROLES[person.role] }}</span>
          <Button variant="text" @click="remove.mutate(person.user_id)">撤回</Button>
        </li>
      </ul>
      <div v-if="!isOwner" class="leave">
        <Button
          variant="text"
          :busy="leave.isPending.value"
          @click="leave.mutate(data.members.find((member) => member.me)!.user_id)"
        >
          退出这门课
        </Button>
      </div>
    </template>
  </Sheet>
</template>

<style scoped>
.invite {
  display: grid;
  gap: 12px;
  margin-bottom: 8px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--line);
}
.invite-role {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: 14px;
  color: var(--ink2);
}
.row {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 52px;
  border-bottom: 1px solid var(--line);
}
.rows .row:last-child {
  border-bottom: 0;
}
.row-main {
  flex: 1;
  min-width: 0;
}
.email {
  display: block;
  font-size: 13px;
  color: var(--ink2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.me {
  color: var(--ink2);
}
.role {
  flex: none;
  font-size: 13px;
  color: var(--ink2);
}
.pending .row-main {
  color: var(--ink2);
}
.empty {
  font-size: 14px;
  color: var(--ink2);
}
.leave {
  margin-top: 16px;
}
</style>
