<template><el-popover v-if="row.missing" title="金额待补明细" trigger="click" placement="left" :width="760" :popper-style="{maxWidth:'calc(100vw - 32px)'}" :persistent="false"><template #reference><el-button link type="warning">待补 {{row.missing}}</el-button></template><RevenueOrderTree :orders="row.missing_order_groups||row.missing_orders||[]" pending/></el-popover></template>
<script setup>
import RevenueOrderTree from './RevenueOrderTree.vue'
defineProps({row:{type:Object,required:true}})
</script>
