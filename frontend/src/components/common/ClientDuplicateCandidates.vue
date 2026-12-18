<template>
  <ul class="duplicate-candidates">
    <li v-for="row in items" :key="row.id">
      <div class="identity">
        <div>
          <strong>{{ row.client_short_name || row.client_name }}</strong>
          <span class="code">{{ row.client_code }}</span>
        </div>
        <div v-if="row.client_name !== row.client_short_name">{{ row.client_name }}</div>
        <div v-if="row.contact_names?.length" class="contacts">联系人　{{ row.contact_names.join('、') }}</div>
        <div class="match-reasons">{{ row.reasons.join(' · ') }}</div>
      </div>
      <el-button link type="primary" @click="$emit('select', row)">
        {{ reuse ? '选用此客户' : '打开已有档案' }}
      </el-button>
    </li>
  </ul>
</template>

<script setup>
defineProps({ items: { type: Array, required: true }, reuse: Boolean })
defineEmits(['select'])
</script>

<style scoped>
.duplicate-candidates { list-style:none; padding:0; margin:0; color:var(--el-text-color-regular); font-size:14px; line-height:1.6 }
li { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:8px 0; border-top:1px solid var(--el-border-color-lighter) }
.identity { min-width:0; overflow-wrap:anywhere }
.code, .contacts { color:var(--el-text-color-secondary); font-size:13px }
.code { display:inline-block; margin-left:8px }
.match-reasons { color:var(--el-color-warning-dark-2); font-size:13px }
@media (max-width:520px) {
  li { flex-direction:column; align-items:flex-start; gap:4px }
}
</style>
