<template>
  <section class="dispatch-fields" ref="root">
    <el-form-item label="薪资模式">
      <el-radio-group v-model="plan.mode" @change="plan.quantity=undefined">
        <el-radio v-for="(label,key) in modes" :key="key" :value="key">{{label}}</el-radio>
      </el-radio-group>
    </el-form-item>
    <div class="salary-grid">
      <el-form-item :label="modes[plan.mode]"><el-input-number v-model="plan.rate" :min="0" :precision="2" :controls="false" :placeholder="'填写'+modes[plan.mode]"/></el-form-item>
      <el-form-item v-if="plan.mode!=='monthly'" :label="plan.mode==='weekly'?'工作周数':'工作天数'">
        <el-input-number v-model="plan.quantity" :min="0" :max="plan.mode==='weekly'?6:31" :precision="4" :controls="false"/>
      </el-form-item>
      <el-form-item label="基本月薪"><ReadonlyField :model-value="salaryText(amount.base)" source="auto"/></el-form-item>
    </div>
    <el-checkbox :model-value="!!ot" @change="on=>plan.overtime=on?newOvertime('rates'):null">有加班费</el-checkbox>
    <section v-if="ot" class="overtime">
      <el-radio-group :model-value="ot.mode" @change="mode=>plan.overtime=newOvertime(mode)">
        <el-radio value="rates">独立组合单价</el-radio>
        <el-radio value="multiplier">基准单价的倍数</el-radio>
        <el-radio value="total">直接填写加班费</el-radio>
      </el-radio-group>
      <template v-if="ot.mode==='rates'">
        <div v-for="(line,i) in ot.lines" :key="i" class="salary-grid" data-dialog-field-search-group :data-dialog-field-search-group-title="'加班组合 '+(i+1)">
          <el-form-item label="加班时薪"><el-input-number v-model="line.rate" :min="0" :controls="false" :precision="6" @change="line.adjusted=undefined"/></el-form-item>
          <el-form-item label="工作量（小时）"><el-input-number v-model="line.quantity" :min="0" :max="744" :precision="4" :controls="false" @change="line.adjusted=undefined"/></el-form-item>
          <el-form-item label="小计"><ReadonlyField :model-value="salaryText(product(line.rate,line.quantity))" source="auto"/></el-form-item>
          <el-form-item label="调整后价格"><el-input-number v-model="line.adjusted" :min="0" :controls="false" :precision="2" placeholder="留空沿用小计"/></el-form-item>
          <el-button v-if="ot.lines.length>1" link type="danger" @click="ot.lines.splice(i,1)">移除组合 {{i+1}}</el-button>
        </div>
        <el-button :disabled="ot.lines.length>=100" @click="ot.lines.push({})">添加组合单价</el-button>
      </template>
      <div v-else-if="ot.mode==='multiplier'" class="salary-grid">
        <el-form-item label="基准单价"><el-input-number v-model="ot.base" :min="0" :precision="6" :controls="false"/></el-form-item>
        <el-form-item label="计价单位"><el-select v-model="ot.unit"><el-option v-for="unit in ['小时','天','半天','周','月','次']" :key="unit" :value="unit"/></el-select></el-form-item>
        <el-form-item label="倍数"><el-input-number v-model="ot.multiplier" :precision="4" :min="0.0001" :max="100" :controls="false"/></el-form-item>
        <el-form-item :label="'加班工作量（'+ot.unit+'）'"><el-input-number v-model="ot.quantity" :min="0" :max="744" :precision="4" :controls="false"/></el-form-item>
      </div>
      <el-form-item label="加班费">
        <el-input-number v-if="ot.mode==='total'" v-model="ot.total" :min="0" :precision="2" :controls="false"/>
        <ReadonlyField v-else :model-value="salaryText(amount.overtime)" source="auto"/>
      </el-form-item>
    </section>
    <strong>月薪合计（含加班费）　{{currency}} {{salaryText(amount.total)}}</strong>
  </section>
</template>
<script setup>
import {computed,ref} from 'vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import {breakdown,product,salaryText} from '@/utils/dispatchSalary'
defineProps({currency:String})
const plan=defineModel({type:Object,required:true})
const root=ref()
defineExpose({root})
const modes={monthly:'固定月薪',weekly:'固定周薪',daily:'固定日薪'}
const amount=computed(()=>breakdown(plan.value))
const ot=computed(()=>plan.value.overtime)
function newOvertime(mode){
  if(mode==='rates')return {mode,lines:[{}]}
  if(mode==='multiplier')return {mode,unit:'小时',multiplier:1,quantity:1}
  return {mode}
}
</script>
<style scoped>
.dispatch-fields{min-width:0;padding:12px 0}
.salary-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(175px,100%),1fr));gap:0 12px}
.salary-grid :deep(.el-form-item){min-width:0;margin-right:0}
.el-input-number,.el-select{width:100%}
.overtime{padding:12px;border:1px solid var(--el-border-color);border-radius:8px;margin:8px 0}
.overtime .salary-grid{margin-top:12px}
strong{display:block;margin:10px 0;color:var(--el-color-primary)}
</style>
