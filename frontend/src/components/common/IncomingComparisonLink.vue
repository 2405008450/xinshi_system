<template>
  <button type="button" :class="shortcut?'manual-check':'detail-link'"
    @click.stop.prevent="openComparison(item.detail,shortcut)">{{item.text}}</button>
</template>

<script setup>
import {inject} from 'vue'
import {comparisonContext} from './useIncomingComparison'
defineProps({item:{type:Object,required:true},shortcut:Boolean})
const {openComparison}=inject(comparisonContext)
</script>

<style scoped>
.detail-link { font:inherit;color:inherit;border:0;background:none;text-align:left;padding:0;cursor:pointer;text-decoration:underline;text-underline-offset:3px;white-space:normal }
.manual-check{font:inherit;font-size:13px;font-weight:500;color:var(--el-color-primary);background:var(--el-color-primary-light-9);border:1px solid var(--el-color-primary-light-7);border-radius:4px;padding:2px 6px;cursor:pointer;white-space:nowrap}
.manual-check:hover{background:var(--el-color-primary-light-8)}
</style>
