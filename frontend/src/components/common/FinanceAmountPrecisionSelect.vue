<template><el-select v-model="digits" :aria-label="label" style="width:110px"><el-option v-for="value in 7" :key="value-1" :value="value-1" :label="`${value-1}位`" /></el-select></template>
<script setup>
import {computed} from 'vue'
import {financeAmountDigits,readFinanceAmountSettings,saveFinanceAmountSettings} from '@/utils/financeAmountDisplay'
const props=defineProps({module:{type:String,default:'translation'},label:{type:String,default:'金额小数位数'}})
const emit=defineEmits(['change'])
const digits=computed({get:()=>financeAmountDigits(props.module),set:value=>{saveFinanceAmountSettings({...readFinanceAmountSettings(),[props.module]:value});emit('change',value)}})
</script>
