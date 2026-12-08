<template><div class="finance-manager-roles"><div v-for="line in lines" :key="line">{{line}}</div><span v-if="!lines.length">未设置</span></div></template>
<script setup>
import {computed} from 'vue'
import {financeManagerRoleLines} from '@/utils/financeManagerRoles'
const props=defineProps({row:{type:Object,required:true}})
const lines=computed(()=>financeManagerRoleLines(props.row))
</script>
<style scoped>.finance-manager-roles{white-space:normal;overflow-wrap:anywhere;line-height:1.6}.finance-manager-roles>div+div{margin-top:4px}</style>
