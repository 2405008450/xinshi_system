<template><div v-if="lines.length" class="finance-window-managers" @mousedown.stop><span v-for="item in lines" :key="item.label" :title="item.names.join('、')">{{item.label}}：{{item.names.length?item.names.slice(0,3).join('、')+(item.names.length>3?'…':''):'未设置'}}</span></div></template>
<script setup>
import {computed} from 'vue'
import {financeManagerRoles} from '@/utils/financeManagerRoles'
const props=defineProps({rows:{type:Array,default:()=>[]},hideOwner:Boolean})
const lines=computed(()=>{const owners=new Set(),registrars=new Set();function collect(rows){for(const row of rows||[]){const roles=financeManagerRoles(row);for(const name of roles.owners)owners.add(name);for(const name of roles.registrars)registrars.add(name);collect(row.children)}}collect(props.rows);return [...(props.hideOwner?[]:[{label:'客户主负责人',names:[...owners]}]),...(registrars.size?[{label:'项目登记经理',names:[...registrars]}]:[])]})
</script>
<style scoped>.finance-window-managers{display:flex;gap:4px 16px;flex-wrap:wrap;align-items:center;font-size:13px;font-weight:400;line-height:1.7;min-width:0}.finance-window-managers span{white-space:normal;overflow-wrap:anywhere}</style>
