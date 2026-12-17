<template>
  <div v-if="items.length" class="incoming-notices">
    <strong>{{ title }}（{{ items.length }}）</strong>
    <div v-for="(item,index) in expanded ? items : items.slice(0,2)" :key="item.key || item.name || index">
      <slot :item="item">{{ item }}</slot>
    </div>
    <el-button v-if="items.length>2" link type="primary" :aria-expanded="expanded" @click="expanded=!expanded">
      {{ expanded ? '收起' : '展开其余 '+(items.length-2)+' 条' }}
    </el-button>
  </div>
</template>
<script setup>
import { ref } from 'vue'
defineProps({ title:String, items:{type:Array,required:true} })
const expanded=ref(false)
</script>
<style scoped>
.incoming-notices{margin:8px 0;overflow-wrap:anywhere}
.incoming-notices strong{color:var(--el-color-danger)}
</style>
