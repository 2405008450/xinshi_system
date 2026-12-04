<template>
  <el-alert v-if="savedAt || writtenAt" type="info" :closable="false" show-icon class="mail-draft-alert">
    <template #title>{{ savedAt ? "已恢复邮件草稿" : syncStatus?.state==='synced' ? "邮件草稿已同步到数据库" : "邮件草稿本机备份，等待同步" }} · {{ formatBusinessDateTimeMinute(writtenAt || savedAt) }}<span v-if="syncStatus?.error"> · {{syncStatus.error}}</span></template>
    <el-button type="primary" link :disabled="disabled" @click="$emit('reset')">恢复系统默认内容</el-button>
  </el-alert>
</template>

<script setup>
import { formatBusinessDateTimeMinute } from '@/utils/dateTime'
defineProps({ savedAt: { type: String, default: '' }, writtenAt: String, disabled: Boolean, syncStatus:Object })
defineEmits(['reset'])
</script>

<style scoped>
.mail-draft-alert { margin-bottom: 12px; }
</style>
