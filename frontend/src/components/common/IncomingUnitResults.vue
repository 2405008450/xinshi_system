<template>
  <section class="unit-results">
    <div class="tools">
      <strong>查询到 {{ units.length }} 个结算单元</strong>
      <span>已选 {{ checked.length }} 个项目</span>
      <el-select v-if="checked.length>1" v-model="current" aria-label="选择填写项目" filterable style="width:300px">
        <el-option v-for="p in checked" :key="keyOf(p)" :value="keyOf(p)" :label="[p.label,p.name].join(' ')"/>
      </el-select>
      <el-button type="primary" :disabled="!selected" @click="emit('price',selected)">打开价格与付款</el-button>
      <el-button v-if="checked.length" link @click="ids=[]">清空勾选</el-button>
    </div>
    <el-table :data="visible" row-key="key" max-height="400" empty-text="没有找到符合条件的项目或结算单元">
      <el-table-column label="客户 / 项目类型" min-width="160">
        <template #default="{row}">{{ row.clientShortName || row.clientName }}<br/>{{ modules[row.module] }}
          <div v-if="row.clientShortName&&row.clientShortName!==row.clientName">{{row.clientName}}</div>
        </template>
      </el-table-column>
      <el-table-column label="结算单元 / 账期" min-width="210">
        <template #default="{row}">
          <el-checkbox :model-value="allChecked(row)" :indeterminate="!allChecked(row)&&row.projects.some(isChecked)"
            :aria-label="'勾选结算单元 '+row.label" :disabled="!row.projects.length" @change="setChecked(row.projects,$event)"/>
          <el-button link type="primary" @click="emit('statement',row)">{{row.label}}</el-button>
          <div>{{row.period}} · {{row.full?'已付全款':row.paid?'已登记付款':'未登记付款'}}</div>
          <IncomingMissingProjects :projects="row.missing_projects"/>
        </template>
      </el-table-column>
      <el-table-column label="订单号 / 项目名称" min-width="235">
        <template #default="{row}">
          <div class="projects">
            <el-checkbox v-for="p in row.projects" :key="keyOf(p)" :model-value="isChecked(p)"
              @change="setChecked([p],$event)">{{p.label}} {{p.name}}</el-checkbox>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="金额" min-width="232">
        <template #default="{row}">
          <template v-if="row.matchedAmounts.length">
            <div>{{format(row,row.matchedAmounts[0])}}</div>
            <details v-if="row.matchedAmounts.length>1">
              <summary>其他金额（{{row.matchedAmounts.length-1}}）</summary>
              <div v-for="(item,i) in row.matchedAmounts.slice(1)" :key="i">{{format(row,item)}}</div>
            </details>
          </template>
        </template>
      </el-table-column>
      <el-table-column v-if="allowMatch" label="操作" fixed="right" width="100">
        <template #default="{row}">
          <el-button link type="primary" :disabled="row.full" @click="emit('match',row)">选择匹配</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="units.length>10" v-model:current-page="page" :total="units.length" :page-sizes="[10,20,50]" v-model:page-size="pageSize" @size-change="page=1" layout="sizes,total,prev,pager,next"/>
  </section>
</template>

<script setup>
import IncomingMissingProjects from './IncomingMissingProjects.vue'
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
import {formatFinanceGap} from '@/utils/financeGap'
import { computed, ref, watch } from 'vue'
const props=defineProps({units:{type:Array,required:true},modules:Object,allowMatch:Boolean})
const emit=defineEmits(['price','statement','match'])
const ids=ref([]), current=ref(''), page=ref(1),pageSize=ref(20)
const visible=computed(()=>props.units.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
const keyOf=p=>p.module+':'+p.id
const format=(row,item)=>[item.label,item.currency,
  /差额|差价|[－−]/.test(item.label) ? formatFinanceGap(item.value,row.module,row)
    : formatFinanceAmount(item.value,row.module,2,'-','total',row)].join(' ')
const projects=computed(()=>new Map(props.units.flatMap(u=>u.projects.map(p=>[keyOf(p),p]))))
const checked=computed(()=>ids.value.map(id=>projects.value.get(id)).filter(Boolean))
const selected=computed(()=>checked.value.find(p=>keyOf(p)===current.value)||checked.value[0])
const isChecked=p=>ids.value.includes(keyOf(p))
const allChecked=row=>row.projects.length>0&&row.projects.every(isChecked)
function setChecked(items,on){
  const keys=new Set(items.map(keyOf))
  ids.value=ids.value.filter(id=>!keys.has(id))
  if(on)ids.value.push(...keys)
}
watch(selected,p=>{current.value=p?keyOf(p):''})
watch(()=>props.units,()=>{page.value=Math.min(page.value,Math.ceil(props.units.length/20)||1)})
</script>

<style scoped>
.tools { display:flex; align-items:center; flex-wrap:wrap; gap:12px; margin:12px 0; }
.projects { max-height:156px; overflow-y:auto; }
.projects :deep(.el-checkbox) { display:flex; height:auto; padding:4px 0; margin:0; }
.projects :deep(.el-checkbox__label), .unit-results :deep(.el-button span) { white-space:normal; overflow-wrap:anywhere; text-align:left; }
summary { cursor:pointer; }
</style>
