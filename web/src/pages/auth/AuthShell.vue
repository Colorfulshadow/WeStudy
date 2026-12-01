<script setup lang="ts">
// 登录和接受邀请共用的版式：居中一张表单。
defineProps<{ title: string }>()
</script>

<template>
  <main class="auth">
    <div class="auth-card">
      <p class="auth-brand">WeStudy</p>
      <h1 class="auth-title">{{ title }}</h1>
      <slot />
    </div>
  </main>
</template>

<style scoped>
.auth {
  min-height: 100dvh;
  display: grid;
  place-items: center;
  padding: calc(24px + var(--top)) 20px calc(24px + var(--bottom));
}
.auth-card {
  width: min(360px, 100%);
}
.auth-brand {
  font-size: 17px;
  font-weight: 700;
  color: var(--ink2);
}
.auth-title {
  margin: 4px 0 24px;
  font-size: 28px;
  line-height: 36px;
}
.auth-card :deep(form) {
  display: grid;
  gap: 16px;
}
.auth-card :deep(.auth-error) {
  font-size: 14px;
  color: var(--red);
}
.auth-card :deep(.auth-note) {
  font-size: 15px;
  color: var(--ink2);
}
</style>
