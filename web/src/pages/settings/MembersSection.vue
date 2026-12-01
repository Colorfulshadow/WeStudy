<script setup lang="ts">
// 成员（只有管理员）：允许局域网访问、生成邀请链接、已有的账号。
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed, shallowRef } from 'vue'

import { errorMessage } from '@/api/client'
import {
  adminInvitesQuery,
  adminUsersQuery,
  createInvite,
  keys,
  networkQuery,
  patchUser,
  putNetwork,
  queryClient,
  revokeInvite,
  type UserRow,
} from '@/api/queries'
import { shortDate } from '@/lib/time'
import { useSessionStore } from '@/stores/session'
import Button from '@/ui/Button.vue'
import Menu, { type MenuItem } from '@/ui/Menu.vue'
import { toast } from '@/ui/toaster'
import Toggle from '@/ui/Toggle.vue'

const session = useSessionStore()
const fail = (error: unknown) => toast(errorMessage(error))

// ---------- 允许局域网访问 ----------

const network = useQuery(networkQuery())
const restarting = shallowRef(false)
const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms))

/** 服务换监听地址要重启一下（一两秒）：等它回来，再取一次地址。 */
async function waitForRestart() {
  restarting.value = true
  await sleep(1500)
  for (let attempt = 0; attempt < 40; attempt++) {
    try {
      await queryClient.fetchQuery({ ...networkQuery(), staleTime: 0, retry: false })
      break
    } catch {
      await sleep(1000)
    }
  }
  restarting.value = false
}

const switchLan = useMutation({
  mutationFn: putNetwork,
  onSuccess: (result) => {
    queryClient.setQueryData(keys.network, result)
    if (result.restarting) void waitForRestart()
    else toast('已保存，重新启动 WeStudy 后生效')
  },
  onError: fail,
})
const lan = computed({
  get: () => network.data.value?.lan ?? false,
  set: (value) => switchLan.mutate(value),
})
/** 用 Docker 运行时，谁能访问由端口映射决定，这里只显示、不能改 */
const fixed = computed(() => network.data.value?.fixed ?? false)
const lanHint = computed(() =>
  fixed.value
    ? '这台服务器的访问范围是启动时定的（Docker 的端口映射），在这里改不了'
    : '打开后，同一个网络里的人可以用下面的地址打开 WeStudy',
)

// ---------- 邀请链接 ----------

const invites = useQuery(adminInvitesQuery())
const pending = computed(() => (invites.data.value ?? []).filter((invite) => invite.status === 'pending'))
/** 刚生成的那条链接（库里只存哈希，离开这一页就看不到了） */
const fresh = shallowRef<{ id: number; link: string } | null>(null)

/** 链接的开头：自己是用 localhost 打开的话，别人用不了这个地址，换成局域网里的地址。 */
function linkBase(): string {
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)
  const address = network.data.value?.lan ? network.data.value.addresses[0] : undefined
  return local && address ? address : window.location.origin
}

const create = useMutation({
  mutationFn: createInvite,
  onSuccess: (invite) => {
    fresh.value = { id: invite.id, link: `${linkBase()}/invite/${invite.token}` }
    return queryClient.invalidateQueries({ queryKey: keys.adminInvites })
  },
  onError: fail,
})
const revoke = useMutation({
  mutationFn: revokeInvite,
  onSuccess: (_, id) => {
    if (fresh.value?.id === id) fresh.value = null
    return queryClient.invalidateQueries({ queryKey: keys.adminInvites })
  },
  onError: fail,
})

async function copy() {
  if (!fresh.value) return
  try {
    await navigator.clipboard.writeText(fresh.value.link)
    toast('链接已复制')
  } catch {
    toast('复制不了，请手动选中链接复制')
  }
}

const localOnly = computed(() => network.data.value?.lan === false)

// ---------- 账号 ----------

const users = useQuery(adminUsersQuery())
const patch = useMutation({
  mutationFn: ({ id, body }: { id: number; body: Parameters<typeof patchUser>[1] }) => patchUser(id, body),
  onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.adminUsers }),
  onError: fail,
})

function userItems(user: UserRow): MenuItem[] {
  return [
    user.role === 'admin' ? { key: 'member', label: '改为普通成员' } : { key: 'admin', label: '设为管理员' },
    user.disabled
      ? { key: 'enable', label: '恢复账号' }
      : { key: 'disable', label: '停用账号', danger: true, disabled: user.id === session.user?.id },
  ]
}
function onUser(user: UserRow, key: string) {
  if (key === 'admin' || key === 'member') patch.mutate({ id: user.id, body: { role: key } })
  else patch.mutate({ id: user.id, body: { disabled: key === 'disable' } })
}
</script>

<template>
  <section class="set-group">
    <Toggle
      v-model="lan"
      label="允许局域网访问"
      :hint="lanHint"
      :disabled="fixed || switchLan.isPending.value || restarting"
    />
    <p v-if="restarting" class="set-note" role="status">正在重新启动服务</p>
    <ul v-else-if="network.data.value?.lan && network.data.value.addresses.length" class="addresses num">
      <li v-for="address in network.data.value.addresses" :key="address">{{ address }}</li>
    </ul>
  </section>

  <div class="set-rule" />

  <section class="set-group invites">
    <header class="row-head">
      <h2 class="set-h">邀请别人加入 WeStudy</h2>
      <Button :busy="create.isPending.value" @click="create.mutate()">生成邀请链接</Button>
    </header>
    <p v-if="localOnly" class="set-note warn">
      现在只有这台电脑能打开 WeStudy，打开上面的“允许局域网访问”后别人才能用
    </p>
    <div v-if="fresh" class="fresh">
      <input class="fresh-link num" :value="fresh.link" readonly aria-label="邀请链接" @focus="($event.target as HTMLInputElement).select()" />
      <Button variant="solid" @click="copy">复制</Button>
    </div>
    <p v-if="fresh" class="set-note">发给对方；链接 7 天内有效，只能用一次。离开这一页后就看不到这条链接了。</p>
    <ul v-if="pending.length" class="list">
      <li v-for="invite in pending" :key="invite.id">
        <span class="list-main num">{{ shortDate(invite.created_at) }} 生成，{{ shortDate(invite.expires_at) }} 到期</span>
        <span class="list-note">还没使用</span>
        <Button variant="text" @click="revoke.mutate(invite.id)">撤销</Button>
      </li>
    </ul>
  </section>

  <div class="set-rule" />

  <section class="set-group">
    <h2 class="set-h">账号</h2>
    <ul class="list">
      <li v-for="user in users.data.value ?? []" :key="user.id" :class="{ off: user.disabled }">
        <span class="list-main">
          {{ user.name }}<span class="user-email">{{ user.email }}</span>
        </span>
        <span class="list-note">{{ user.disabled ? '已停用' : user.role === 'admin' ? '管理员' : '成员' }}</span>
        <Menu :items="userItems(user)" :label="`${user.name}的更多操作`" @select="onUser(user, $event)" />
      </li>
    </ul>
  </section>
</template>

<style scoped>
.addresses {
  display: grid;
  gap: 2px;
  font-size: 15px;
  user-select: all;
}
.invites {
  margin-top: 24px;
}
.row-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.warn {
  color: var(--amber);
}
.fresh {
  display: flex;
  gap: 8px;
}
.fresh-link {
  flex: 1;
  min-width: 0;
  min-height: 40px;
  padding: 0 12px;
  border-radius: var(--r-ctl);
  border: 1px solid var(--line);
  background: var(--side);
  font-size: 14px;
}
.list li {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 52px;
  border-bottom: 1px solid var(--line);
}
.list li:last-child {
  border-bottom: 0;
}
.list-main {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.user-email {
  margin-left: 12px;
  font-size: 13px;
  color: var(--ink2);
}
.list-note {
  flex: none;
  font-size: 13px;
  color: var(--ink2);
}
.off .list-main {
  color: var(--ink3);
}
@media (max-width: 599px) {
  .row-head {
    flex-wrap: wrap;
  }
  .user-email {
    display: block;
    margin-left: 0;
  }
  .list-main {
    white-space: normal;
  }
}
</style>
