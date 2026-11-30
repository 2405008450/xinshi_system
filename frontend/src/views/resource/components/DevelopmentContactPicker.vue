<template><div class="development-contact-picker"><el-select v-model="selected" multiple collapse-tags collapse-tags-tooltip placeholder="选择要填写的联系方式"><el-option v-for="(label,key) in labels" :key="key" :value="key" :label="label"/></el-select><el-input v-for="key in selected" :key="key" v-model="row[key]" :placeholder="labels[key]" :aria-label="labels[key]" maxlength="100"/><small>取消勾选只隐藏输入，不清空已有内容。</small></div></template>
<script setup>
import {ref,watch} from 'vue'
const props=defineProps({row:{type:Object,required:true}}),labels={phone:'资源手机',whatsapp:'资源 WhatsApp 号',wechat:'资源微信号',xiaohongshu:'资源小红书号'},selected=ref(Object.keys(labels).filter(key=>props.row[key]))
if(!selected.value.length)selected.value=['phone']
watch(()=>props.row,row=>{selected.value=Object.keys(labels).filter(key=>row[key]);if(!selected.value.length)selected.value=['phone']})
</script>
<style scoped>.development-contact-picker{display:flex;flex-direction:column;gap:6px;min-width:220px}.development-contact-picker small{color:#64748b;font-size:11px;white-space:normal}</style>
