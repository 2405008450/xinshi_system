<template>
 <DraggableFormDialog v-model="visible" title="复制任务重复检查" width="min(1080px, calc(100vw - 32px))" top="5vh" append-to-body class="copy-conflict-dialog" :close-on-click-modal="false" @closed="cancel">
  <CollapsibleHint><p>以下任务与今日已填写内容相同：编号类按类型及编号匹配，其他任务按完整多级类型匹配。请逐组选择处理方式；取消将不追加本次复制内容。</p></CollapsibleHint>
  <section v-for="(group,index) in groups" :key="group.id" class="copy-conflict-group">
   <h4>第{{index+1}}组 · {{types(group.items[0].row)}}</h4>
   <el-table :data="group.items" border><el-table-column width="55"><template #default="{row}"><el-checkbox :model-value="rowChecked(group,row)" :disabled="!canSelectRows(group)" :aria-label="`处理第${index+1}组${row.key}`" @update:model-value="value=>toggle(group,row.key,value)" /></template></el-table-column><el-table-column label="来源" width="100"><template #default="{row}">{{row.copied?'被复制报告':'今日已有'}}</template></el-table-column><el-table-column label="编号／项目" min-width="190"><template #default="{row}">{{row.row.display_metadata?.order_no||row.row.display_metadata?.technical_task_no||'-'}} · {{row.row.task_name||'-'}}</template></el-table-column><el-table-column label="具体任务" min-width="230"><template #default="{row}"><ScreenshotText :text="row.row.progress_content||'-'" /></template></el-table-column><el-table-column label="工作量／耗时" width="170"><template #default="{row}">{{row.row.display_metadata?.quantity??'-'}} {{row.row.display_metadata?.quantity_unit||''}}／{{durationLabel(row.row.duration_minutes)}}</template></el-table-column></el-table>
   <el-radio-group v-model="group.action" :aria-label="`第${index+1}组处理方式`"><el-radio value="skip_copied">仅保留今日已有（不复制旧任务）</el-radio><el-radio value="merge" :disabled="!!restriction(group)">合并</el-radio><el-radio value="child">归为下级</el-radio><el-radio value="ignore">忽略，分别保留</el-radio></el-radio-group>
   <el-alert v-if="group.action==='merge'&&restriction(group)" :title="restriction(group)" type="warning" :closable="false" />
   <p v-if="group.action==='skip_copied'">保留今日已填写的任务，跳过本组来自被复制报告的重复旧任务。</p>
   <p v-else-if="group.action==='merge'">所选任务的工作量、耗时相加；不同具体任务和成果叠加，相同文字保留一次。下方主任务的编号、项目及客户等身份信息保留，请核对。</p>
   <p v-else-if="group.action==='child'">将所选的其他任务归到下方主任务下级，各行工作量和耗时分别保留，项目身份及类型按主任务继承。</p>
   <p v-else>保留独立任务，不合并、不改变上下级关系，仍会追加所复制的任务。</p>
   <el-select v-if="canSelectRows(group)" v-model="group.parent" placeholder="选择保留的主任务" :aria-label="`第${index+1}组主任务`"><el-option v-for="item in group.items.filter(row=>group.keys.includes(row.key))" :key="item.key" :value="item.key" :label="`${item.copied?'被复制报告':'今日已有'} · ${item.row.task_name||item.row.progress_content||'任务'}`" /></el-select>
  </section>
  <el-alert v-if="error" :title="error" type="error" :closable="false" />
  <template #footer><el-button @click="cancel">取消本次复制</el-button><el-button type="primary" @click="confirm">按所选方式复制</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {ref} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import {durationLabel,rowTypes} from '@/utils/workReportForm'
import {findCopyConflicts,mergeRestriction,resolveCopyConflicts} from '@/utils/reportCopyConflicts'
const visible=ref(false),groups=ref([]),error=ref('');let pending,input
const types=row=>rowTypes(row).map(value=>value.replaceAll('::',' / ')).join('、')
const canSelectRows=group=>group.action==='merge'||group.action==='child'
function rowChecked(group,row){
 if(group.action==='skip_copied')return !row.copied
 if(group.action==='ignore')return true
 return group.keys.includes(row.key)
}
function restriction(group){return mergeRestriction(group.items.filter(item=>group.keys.includes(item.key)).map(item=>item.row))}
function toggle(group,key,value){if(!canSelectRows(group))return;group.keys=value?[...group.keys,key]:group.keys.filter(item=>item!==key);if(!group.keys.includes(group.parent))group.parent=group.keys[0];if(restriction(group)&&group.action==='merge')group.action='skip_copied'}
function review(rows,keys){const found=findCopyConflicts(rows,keys);if(!found.length)return Promise.resolve(rows);input=rows;groups.value=found.map(group=>({...group,keys:group.items.map(item=>item.key),copiedKeys:group.items.filter(item=>item.copied).map(item=>item.key),parent:group.items.find(item=>!item.copied)?.key,action:'skip_copied'}));error.value='';visible.value=true;return new Promise(resolve=>{pending=resolve})}
function cancel(){visible.value=false;pending?.(null);pending=null}
function confirm(){try{const rows=resolveCopyConflicts(input,groups.value);visible.value=false;pending?.(rows);pending=null}catch(e){error.value=e.message}}
defineExpose({review})
</script>
<style>.copy-conflict-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.copy-conflict-dialog .el-dialog__body{flex:1;min-height:0;overflow:auto}.copy-conflict-dialog .el-dialog__header,.copy-conflict-dialog .el-dialog__footer{flex:none}.copy-conflict-dialog .el-dialog__footer{border-top:1px solid #dbe3ed}.copy-conflict-group{padding:12px 0;border-top:1px solid #dbe3ed}.copy-conflict-group .el-select{width:min(620px,100%)}.copy-conflict-group p{font-size:13px;color:#64748b}</style>
