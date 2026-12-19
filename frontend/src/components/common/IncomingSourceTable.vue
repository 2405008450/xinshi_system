<template>
  <div class="source-table">
    <div class="source-toolbar" role="search" aria-label="原表还原">
      <strong>原表还原</strong>
      <div class="source-query">
        <el-input v-model="keyword" aria-label="搜索还原表格" placeholder="搜索户名、账号、金额、日期、备注"
          clearable :prefix-icon="Search" @input="schedule" @keydown.enter.prevent="onEnter" />
        <el-button @click="query">查询</el-button>
      </div>
    </div>
    <p v-if="table.elapsed_seconds">本次读取共耗时 {{table.elapsed_seconds}} 秒（含排队）</p>
    <p>{{table.layout==='pingan_web'?'按平安网页版交易时间合并上下两行':table.layout==='pingan_mobile'?'按钱袋图标和交易位置还原':table.layout==='grid'?'按表格线还原':'按文字位置推断行列'}}，请对照原图核对金额和日期。</p>
    <p v-if="applied" class="count" role="status">{{matches ? '匹配 '+matches+' 行，保留原表行号' : '未找到匹配行'}}<el-button link type="primary" @click="reset">显示全部</el-button></p>
    <div v-show="rows.length" ref="scroll" class="table-scroll" tabindex="0">
      <table aria-label="收款截图还原表格">
        <tbody>
          <tr v-for="{number,cells} in rows" :key="number"
            :aria-current="number===focusLine?'true':undefined"
            :class="{excluded:lineMap.get(number)?.excluded,'source-current':number===focusLine}">
            <td class="line-action">
              第 {{number}} 行
              <template v-if="lineMap.has(number)">
                <span v-if="lineMap.get(number).excluded">{{lineMap.get(number).reason}}</span>
                <span v-else-if="lineMap.get(number).target">已入账 {{lineMap.get(number).reason}}</span>
                <span v-else>{{lineMap.get(number).reason || '待核对'}}</span>
                <el-button v-if="canConfirm&&!lineMap.get(number).target" link :disabled="updating" type="primary"
                  @click="emit('toggle-line',lineMap.get(number))">{{lineMap.get(number).excluded?'恢复行':'剔除此行'}}</el-button>
              </template>
            </td>
            <td v-for="(cell,j) in cells" :key="j" :rowspan="cell.rowspan" :colspan="cell.colspan" :class="{'source-hit':cell.hit}">
              {{cell.text}}
              <details v-if="cell.ocr_original">
                <summary>户名已复读，查看初次识别</summary>
                {{cell.ocr_original}}
              </details>
              <div v-if="cell.ocr_candidates?.length" class="warning">请核实户名，复读结果为 {{cell.ocr_candidates.join('、')}}</div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Search } from '@element-plus/icons-vue'
import { searchSourceTable } from '@/utils/incomingSourceRow'

const props=defineProps({table:{type:Object,required:true},lineMap:{type:Map,required:true},focusLine:Number,canConfirm:Boolean,updating:Boolean})
const emit=defineEmits(['toggle-line'])
const keyword=ref(''), applied=ref(''), scroll=ref()
const rows=computed(()=>searchSourceTable(props.table,applied.value))
const matches=computed(()=>rows.value.filter(row=>!row.header).length)
let timer
function schedule(value){
  clearTimeout(timer)
  if(value.trim())timer=setTimeout(query,400)
  else query()
}
function onEnter(event){
  if(!event.isComposing)query()
}
function query(){
  clearTimeout(timer)
  applied.value=keyword.value.trim()
  nextTick(()=>{
    const panel=scroll.value
    if(!panel)return
    const current=!applied.value&&panel.querySelector('.source-current')
    panel.scrollTop=current ? current.offsetTop-Math.max(0,(panel.clientHeight-current.offsetHeight)/2) : 0
    const hit=panel.querySelector('.source-hit')
    panel.scrollLeft=hit ? Math.max(0,hit.offsetLeft+Math.min(hit.offsetWidth,panel.clientWidth)-panel.clientWidth) : 0
  })
}
function reset(){
  keyword.value=''
  query()
}
watch([()=>props.table,()=>props.focusLine],reset,{immediate:true})
onBeforeUnmount(()=>clearTimeout(timer))
</script>

<style scoped>
.source-table{min-width:0}
.source-toolbar,.source-query,.count{display:flex;align-items:center;gap:8px}
.source-toolbar{flex-wrap:wrap;justify-content:space-between;margin-bottom:4px}
.source-query{flex:1 1 290px;max-width:370px;min-width:0}
.source-query .el-input{flex:1;min-width:0}
p{color:var(--el-text-color-secondary);font-size:13px}
.count{margin:6px 0}
.table-scroll{position:relative;overflow:auto;max-height:65vh}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td{padding:9px 12px;white-space:pre;line-height:1.55;height:1.55em;border:1px solid var(--el-border-color)}
td details{padding:2px 0;border:0;font-size:12px}
summary{cursor:pointer;font-weight:600}
details[open]>summary{color:var(--el-color-primary)}
tr:hover,tr.excluded td{background:var(--el-fill-color-light)}
tr.excluded td{color:var(--el-text-color-secondary)}
tr.excluded td:not(.line-action){text-decoration:line-through}
tr.source-current td{background:var(--el-color-primary-light-9);box-shadow:inset 0 1px var(--el-color-primary-light-5),inset 0 -1px var(--el-color-primary-light-5)}
tr.source-current .line-action{border-left:4px solid var(--el-color-primary);color:var(--el-color-primary-dark-2);font-weight:600}
tr td.source-hit{background:var(--el-color-warning-light-8)}
.line-action{min-width:120px;max-width:200px;white-space:normal;overflow-wrap:anywhere}
.line-action span{display:block}
.warning{color:var(--el-color-warning-dark-2)}
</style>
