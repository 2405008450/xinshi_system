<template>
  <div class="chat-unread-divider" role="separator" aria-label="以下为未读消息">以下为未读消息</div>
</template>

<style scoped>
.chat-unread-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 12px 8px;
  color: var(--el-color-primary);
  font-size: 12px;
  line-height: 20px;
}
.chat-unread-divider::before, .chat-unread-divider::after {
  content: "";
  flex: 1;
  border-top: 1px solid var(--el-color-primary-light-5);
}
</style>
