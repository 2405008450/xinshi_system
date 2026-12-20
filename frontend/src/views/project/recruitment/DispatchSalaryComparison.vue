<template>
  <DraggableFormDialog v-model="visible" :title="fixedAmount?'固定金额与人选薪资对比':'客户与人选薪资对比'" width="min(820px, calc(100vw - 32px))" top="5vh" append-to-body class="dispatch-compare">
    <div class="compare-pickers">
      <el-select v-if="!initialId" v-model="index" aria-label="客户薪资明细">
        <el-option v-for="(rate,i) in rates" :key="i" :value="i" :label="'客户收费明细 '+(i+1)+' · '+rate.currency"/>
      </el-select>
      <el-select v-model="id" aria-label="人选薪资" placeholder="选择人选">
        <el-option v-for="person in people" :key="person.id" :value="person.id" :label="person.name"/>
      </el-select>
    </div>
    <p v-if="fixedAmount">客户固定金额按{{basisLabel}}比较，人选月薪包含加班费。固定金额不另加加班费。</p>
    <p v-else>按每人每月比较。客户侧使用当前填写值，人选侧使用已保存月薪。</p>
    <el-empty v-if="!people.length" description="暂无人选，请先在招聘项目登记人选"/>
    <template v-else>
      <el-table :data="lines" border>
        <el-table-column prop="name" label="费用" width="120"/>
        <el-table-column prop="client" :label="(fixedAmount?'固定金额':'客户薪资')+' · '+rate.currency" min-width="145"/>
        <el-table-column prop="person" :label="person.name+' · '+person.currency" min-width="145"/>
        <el-table-column prop="diff" label="差额（客户 − 人选）" min-width="160"/>
      </el-table>
      <p v-if="rate.currency!==person.currency">币种不同，未换算差额。</p>
    </template>
    <template #footer><el-button @click="visible=false">关闭</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {ref,computed} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import {breakdown,salaryText,dispatchFixedAmount} from '@/utils/dispatchSalary'
const visible=defineModel(Boolean)
const props=defineProps({rates:Array,people:Array,initialId:String,fixedAmount:Boolean,basis:String})
const index=ref(0),id=ref(props.initialId||props.people[0]?.id)
const rate=computed(()=>(props.initialId?props.rates.find(r=>r.salary_candidate_ids?.includes(id.value)):props.rates[index.value])||{})
const person=computed(()=>props.people.find(p=>p.id===id.value)||props.people[0]||{})
const basisLabel=computed(()=>({incl_tax:'含税单价',excl_tax:'不含税单价',legacy:'原单价（税口径未确认）'}[props.basis]))
const lines=computed(()=>{
  const fixed=dispatchFixedAmount(rate.value,props.basis)
  const client=props.fixedAmount?{total:fixed}:breakdown(rate.value.dispatch_salary)
  const candidate=person.value.dispatch_salary?breakdown(person.value.dispatch_salary):{base:person.value.monthly_salary,overtime:0,total:person.value.monthly_salary}
  return Object.entries({base:'基本月薪',overtime:'加班费',total:props.fixedAmount?'合计':'月薪合计'}).map(([key,name])=>{
    const a=client[key],b=candidate[key]
    return {name,client:props.fixedAmount&&key!=='total'?'—':salaryText(a),person:salaryText(b),diff:rate.value.currency===person.value.currency&&a!=null&&b!=null?salaryText((Math.round(a*100)-Math.round(b*100))/100):'—'}
  })
})
</script>
<style scoped>
.compare-pickers{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr));gap:12px}
:global(.dispatch-compare){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.dispatch-compare>.el-dialog__body){min-height:0;overflow:auto}
</style>
