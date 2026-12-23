<template>
  <div v-if="pending.size" class="department-selection" @mousedown.prevent>
    <span :title="[...pending.values()].map(row=>row.full_name).join('、')">已选 {{ pending.size }} 个部门</span>
    <button type="button" @click="pending.clear()">清空</button>
    <button type="button" class="confirm" @click="$emit('confirm')">确认 @</button>
  </div>
</template>
<script setup>
defineProps({ pending: { type: Map, required: true } })
defineEmits(['confirm'])
</script>
<style scoped>
.department-selection{position:sticky;top:0;z-index:2;display:flex;align-items:center;flex-wrap:wrap;gap:4px;background:#fff;padding:4px 0;border-bottom:1px solid #e2e8f0;font-size:12px;color:#334155}
.department-selection span{margin-right:auto}
.department-selection button{width:auto;padding:4px 7px;border:0;border-radius:5px;background:#f1f5f9;cursor:pointer;font:inherit;color:inherit}
.department-selection button.confirm{background:#334155;color:white}
</style>
