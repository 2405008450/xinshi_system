<template>
  <button type="button" class="order-number" :aria-expanded="open"
    title="点击查看项目名称，右键打开价格与付款" @click.stop="open=!open;if(open)$emit('expand')"
    @contextmenu.prevent.stop="$emit('price')">{{number}}</button>
  <span v-if="open" class="project-name">（{{order?.name||'未记录项目名称'}}）</span>
</template>

<script setup>
import {ref} from 'vue'
defineProps({number:String,order:Object})
defineEmits(['price','expand'])
const open=ref(false)
</script>

<style scoped>
.order-number{color:#244c77;background:none;border:0;padding:0;font:inherit;cursor:pointer}
.order-number:hover,.order-number[aria-expanded=true]{text-decoration:underline;text-underline-offset:3px}
.project-name{font-weight:400;overflow-wrap:anywhere}
</style>
