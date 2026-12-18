<template><el-popover title="订单明细" trigger="click" placement="left" :width="760" :popper-style="{maxWidth:'calc(100vw - 32px)'}"><template #reference><el-button link type="primary">{{label}}</el-button></template><strong>{{title||'订单项目明细'}}</strong><StatisticsTable :rows="orders" :columns="columns" :height="400"/></el-popover></template>
<script setup>
import {statisticsMoneyText,statisticsTaxBases,statisticsTaxLabel,statisticsOrderAmounts} from '@/utils/statisticsMoney'
import {computed} from 'vue'
import StatisticsTable from './StatisticsTable.vue'
const props=defineProps({module:String,clientId:[String,Number],showMoney:{type:Boolean,default:true},taxBasis:{type:String,default:'both'},orders:{type:Array,default:()=>[]},label:{type:[String,Number],default:'查看订单'},title:String})
const basicColumns=[{key:'order_no',label:'订单号',width:150},{key:'project_name',label:'项目名称',width:230},{key:'order_date',label:'订单日期',width:125}]
const columns=computed(()=>[...basicColumns,...(props.showMoney?statisticsTaxBases(props.taxBasis).flatMap(basis=>[
 {key:'amounts_'+basis,label:statisticsTaxLabel(basis)+'项目金额',width:180,format:row=>Object.entries(statisticsOrderAmounts(row,basis)).map(([code,amount])=>code+' '+statisticsMoneyText(amount,row.client_id||props.clientId,row.module||props.module,'total',false)).join('；')||'金额未登记'},
 {key:'amount_complete_'+basis,label:statisticsTaxLabel(basis)+'计价完整性',width:160,format:row=>(row['amount_complete_'+basis]??(basis==='excl_tax'?row.amount_complete:false))?'金额完整':'待补充'}
]):[])])
</script>
