<template>
  <component :is="choice?'div':'details'" class="periods">
    <summary v-if="!choice">同{{ label }}其他月份 · 同语种订单</summary>
    <div v-if="sourceYear" class="ranges">
      <el-button v-if="!choice" :disabled="disabled" @click="emit('preview','previous_month',[])">同步同{{ label }}上月同语种订单（{{ previous }}）</el-button>
      <section v-for="group in visibleGroups" :key="group.period">
        <strong>{{ group.title }}</strong>
        <div v-if="group.period==='past_years'" class="year">
          <el-input-number v-model="pastYear" :min="1" :max="year-1" :precision="0" size="small" aria-label="往年年份" />
          <el-button size="small" :disabled="!pastYear || pastYear>=year || !!history[pastYear]" @click="addYear">添加年份</el-button>
        </div>
        <div v-for="(months,y) in group.years" :key="y">
          <div class="year">
            <b>{{ y }} 年</b>
            <button type="button" @click="group.years[y]=months.length===12?[]:allMonths()">{{ months.length===12?'清空':'全选' }}</button>
            <button v-if="group.period==='past_years'" type="button" @click="delete history[y]">移除</button>
          </div>
          <div class="months">
            <label v-for="n in 12" :key="n"><input v-model="group.years[y]" type="checkbox" :value="n" />{{ n }}月</label>
          </div>
        </div>
        <el-button v-if="!choice" :disabled="disabled || !group.months.length" @click="emit('preview',group.period,group.months)">
          同步同{{ label }}{{ group.title }}同语种订单（{{ group.months.length }} 个月）
        </el-button>
      </section>
      <small><template v-if="!customerMode">上月按本订单账单月份计算。</template>今年和往年按香港时间计算。确认同步后保留目标订单原账期。</small>
    </div>
    <span v-else>请先确认本订单的账单月份。</span>
  </component>
</template>
<script setup>
import { computed, ref } from 'vue'
const props=defineProps({month:String,label:String,disabled:Boolean,choice:String,customerMode:Boolean})
const emit=defineEmits(['preview'])
// 父组件按来源订单和账单月份重新创建选择器。
const [sourceYear,month]=(props.month||'').split('-').map(Number)
const previous=month===1 ? (sourceYear-1)+'-12' : sourceYear+'-'+String(month-1).padStart(2,'0')
const year=Number(new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Hong_Kong',year:'numeric'}).format(new Date()))
const allMonths=()=>Array.from({length:12},(_,i)=>i+1)
const current=ref({[year]:allMonths()})
const history=ref({})
const pastYear=ref(year-1)
function addYear(){
  history.value[pastYear.value]=[]
  while(pastYear.value>1 && history.value[pastYear.value])pastYear.value--
}
function group(period,title,years){
  const months=Object.entries(years).flatMap(([y,values])=>values.map(n=>y.padStart(4,'0')+'-'+String(n).padStart(2,'0'))).sort()
  return {period,title,years,months}
}
const groups=computed(()=>[group('current_year','今年',current.value),group('past_years','往年',history.value)])
const visibleGroups=computed(()=>groups.value.filter(g=>!props.choice||g.period===props.choice))
defineExpose({months:computed(()=>visibleGroups.value[0]?.months||[])})
</script>
<style scoped>
.periods{flex:1 0 100%;min-width:0;line-height:1.55;color:var(--el-text-color-regular)}
summary,button,label{cursor:pointer}
summary,button{color:var(--el-color-primary)}
button{border:0;background:none;font:inherit;padding:0}
.ranges{max-height:min(410px,48vh);overflow:auto;padding:8px;background:var(--el-fill-color-light);border-radius:6px}
section{margin:10px 0;border-top:1px solid var(--el-border-color);padding-top:8px}
.year{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:6px}
.months{display:grid;grid-template-columns:repeat(auto-fit,minmax(56px,1fr));gap:4px;margin:6px 0 10px}
label{display:flex;align-items:center;white-space:nowrap}
small{display:block}
</style>
