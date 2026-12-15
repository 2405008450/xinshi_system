<template>
  <section class="local-preview">
    <header>{{ error || '正在同步…' }} · 本机记录，可能有更新
      <el-button v-if="error" link @click="$emit('retry')">重试</el-button>
    </header>
    <div ref="list">
      <article v-for="row in rows" :key="row.id">
        <small>{{ row.senderName }}　{{ formatBusinessDateTime(row.createdAt) }}</small>
        <p>{{ row.content || '[附件或卡片]' }}</p>
      </article>
    </div>
  </section>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { formatBusinessDateTime } from '@/utils/dateTime'
defineProps({ rows: Array, error: String })
defineEmits(['retry'])
const list = ref()
onMounted(() => { list.value.scrollTop = list.value.scrollHeight })
</script>
<style scoped>
.local-preview { display:flex; flex:1; flex-direction:column; min-height:0; padding:12px; overflow-wrap:anywhere }
header,small { color:var(--chat-text-muted,#64748b); font-size:12px }
header { text-align:center; padding-bottom:8px }
.local-preview>div { min-height:0; overflow:auto }
p { white-space:pre-wrap; margin:4px 0 12px }
</style>
