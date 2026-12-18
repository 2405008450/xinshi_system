<template>
  <component :is="inline?'section':DraggableFormDialog" v-bind="inline?{}:dialogProps"
    @update:model-value="emit('update:modelValue',$event)">
    <div v-loading="loading">
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <template v-if="selected">
        <el-button v-if="inline" @click="selected=null">返回版本列表</el-button>
        <p>第 {{selected.revision}} 版 · {{formatBusinessDateTime(selected.created_at)}}</p>
        <p v-if="picking&&selected.documents.length>1">此版本有 {{selected.documents.length}} 份对账单，请选择要展示的一份。</p>
        <el-empty v-if="!selected.documents.length" description="当前结算范围没有可展示的对账单" />
        <section v-for="board in selected.documents" :key="board.id" class="generation-version-paper">
          <h4 class="generation-version-heading">{{board.name}}
            <span v-if="!inline&&board.statement.statement_number">{{board.statement.statement_number}}</span>
            <el-tag v-if="inline||picking" :type="board.status==='active'?'success':'danger'">{{board.status==='active'?'有效':'废除'}}</el-tag>
            <el-select v-else :model-value="board.status||'void'" :aria-label="`历史账单状态：${board.name}`" :disabled="!canWrite||loading" style="width:100px" @change="status=>changeStatus(board,status)"><el-option value="active" label="有效" /><el-option value="void" label="废除" /></el-select>
            <template v-if="!inline">
              <span v-if="boardDisplayed(selectedId,board)" class="history-displayed">正在主展示区展示</span>
              <el-button v-else link type="primary" :disabled="loading" @click="showBoard(selected,board.id)">在主展示区展示</el-button>
            </template>
          </h4>
          <el-button v-if="!inline&&!picking&&board.status==='active'" type="primary" @click="returnCurrent(board.id)">返回当前对账单</el-button>
          <CustomerStatementPaper v-if="!picking" :client-id="clientId" :statement="present(board.statement)" />
        </section>
      </template>
      <template v-else>
        <el-table ref="returnTable" :data="items" row-key="id" border empty-text="暂无历史版本" @selection-change="rows=>returnRows=rows">
          <el-table-column v-if="!inline" type="selection" width="48" reserve-selection :selectable="row=>statementReturnIds([row],true).length>0" />
          <el-table-column prop="revision" label="版本" width="75" />
          <el-table-column label="记录时间" width="175">
            <template #default="{row}">{{formatBusinessDateTime(row.created_at)}}</template>
          </el-table-column>
          <el-table-column prop="actor_name" label="操作人" width="95" />
          <el-table-column label="状态" width="75"><template #default="{row}"><el-tag :type="row.status==='active'?'success':'danger'">{{row.status==='active'?'有效':'废除'}}</el-tag></template></el-table-column>
          <el-table-column prop="action" label="归档原因" min-width="140" />
          <el-table-column label="账单月份" width="165">
            <template #default="{row}">{{row.months.join('、')}}<span v-if="row.period_number"> · 第{{row.period_number}}期</span></template>
          </el-table-column>
          <el-table-column label="订单组合" min-width="260" show-overflow-tooltip>
            <template #default="{row}">{{row.orders.join('、')}}</template>
          </el-table-column>
          <el-table-column v-if="inline" label="操作" width="95" fixed="right">
            <template #default="{row}"><el-button link type="primary" @click="openVersion(row.id)">查看</el-button></template>
          </el-table-column>
          <el-table-column v-else label="操作" width="420" fixed="right">
            <template #default="{row}">
              <el-button link type="primary" @click="openVersion(row.id)">查看 / 调整</el-button>
              <el-button v-if="row.status==='active'&&row.active_board_ids?.length" link type="primary" @click="returnCurrent(row.active_board_ids)">返回当前对账单</el-button>
              <span v-if="isDisplayed(row)" class="history-displayed">正在主展示区展示</span>
              <el-button v-else link type="primary" :disabled="loading" @click="openVersion(row.id,true)">在主展示区展示</el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-pagination v-model:current-page="page" v-model:page-size="listPageSize" :page-sizes="[10, 20, 50]" :total="total" layout="sizes, total, prev, pager, next" @current-change="load"  @size-change="page=1;load()"/>
      </template>
    </div>
    <template v-if="!inline" #footer>
      <el-button v-if="selected" @click="selected=null;load()">返回版本列表</el-button>
      <el-button v-if="!selected" type="primary" :disabled="loading||!returnIds.length" @click="returnCurrent(returnIds)">返回所选对账单（{{returnIds.length}}）</el-button>
      <el-button @click="emit('update:modelValue',false)">关闭</el-button>
    </template>
  </component>
</template>

<script setup>
const listPageSize = ref(20)
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import CustomerStatementPaper from './CustomerStatementPaper.vue'
import {getStatementHistoricalVersions,getStatementHistoricalVersion,previewStatementVersionStatus,changeStatementWorkspace} from '@/api/customerStatements'
import {ElMessageBox,ElMessage} from 'element-plus'
import {statementReturnIds,historicalStatementDisplayed,selectHistoricalStatement} from '@/utils/statementReturnSelection'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {statementPresentation} from '@/utils/statementPresentation'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'

const props=defineProps({inline:Boolean,displayOptions:Object,modelValue:Boolean,clientId:String,settlementScope:String,revision:Number,mode:String,canWrite:Boolean,displayedHistoryKeys:{type:Array,default:()=>[]},displayedBoardIds:{type:Array,default:()=>[]}})
const dialogProps=computed(()=>({modelValue:props.modelValue,title:'对账单历史版本',appendToBody:true,
  width:'min(1140px, calc(100vw - 32px))',top:'5vh',class:'statement-generation-versions'}))
function present(statement){
  const options=props.displayOptions
  if(!options)return statement
  return {...statementPresentation(statement,options.clientNameMode,options.subClientDisplay),
    hidden_columns:options.hiddenColumns}
}
const emit=defineEmits(['update:modelValue','changed','return-current','show-history'])
const items=ref([]),page=ref(1),total=ref(0),selected=ref(null),loading=ref(false),error=ref('')
const returnTable=ref(),returnRows=ref([])
const returnIds=computed(()=>statementReturnIds(returnRows.value,true))
const selectedId=ref(''),picking=ref(false),versionBoardIds=ref(new Map())
function returnCurrent(ids){emit('return-current',Array.isArray(ids)?ids:[ids])}
function boardDisplayed(versionId,board){
  return historicalStatementDisplayed(versionId,board,props.displayedHistoryKeys,props.displayedBoardIds)
}
function isDisplayed(row){
  // 列表只含有效单据的 ID，不能据此屏蔽同一版本中已归档的其他对账单。
  const ids=versionBoardIds.value.get(row.id)
  return ids?.length&&ids.every(id=>boardDisplayed(row.id,{id,status:row.active_board_ids?.includes(id)?'active':'void'}))
}
function showBoard(version,boardId){
  const single=selectHistoricalStatement(version,boardId)
  if(!single||boardDisplayed(selectedId.value,single.documents[0]))return false
  emit('show-history',{...single,id:selectedId.value})
  return true
}
async function changeStatus(board,status){
  if(!props.canWrite||loading.value)return
  loading.value=true;error.value=''
  try{
    const data={version_id:selectedId.value,board_id:board.id,status}
    const preview=await previewStatementVersionStatus(props.clientId,data,props.settlementScope)
    if(status==='void'||preview.conflicts?.length||preview.will_replace_current){
      const names=(preview.conflicts||[]).map(item=>item.name).join('、')
      try{await ElMessageBox.confirm(status==='void'?`废除“${board.name}”这个历史版本？`:`同月份 / 同账期已存在有效对账单${names?`：${names}`:''}。确认后这些账单将废除并进入历史版本，启用当前版本。`,'确认历史版本状态调整',{type:'warning',confirmButtonText:'确认调整并记录',cancelButtonText:'取消',closeOnClickModal:false})}catch{return}
    }
    const result=await changeStatementWorkspace(props.clientId,{revision:props.revision,action:'set_historical_status',data:{...data,expected_plan:preview.plan},confirmed:true},props.mode||'children',props.settlementScope)
    emit('changed',result)
    const id=selectedId.value
    selected.value=await getStatementHistoricalVersion(props.clientId,id,props.settlementScope)
    ElMessage.success('历史版本状态已调整并记录')
  }catch(e){error.value=getLocalizedErrorMessage(e,'历史版本状态调整失败')}finally{loading.value=false}
}
let controller
async function request(fetch,apply){
  controller?.abort()
  const current=controller=new AbortController()
  loading.value=true
  error.value=''
  try{
    const result=await fetch({signal:current.signal})
    if(!current.signal.aborted)apply(result)
  }catch(e){
    if(!current.signal.aborted)error.value=getLocalizedErrorMessage(e,'对账单历史版本加载失败')
  }finally{
    if(!current.signal.aborted)loading.value=false
  }
}
function load(){
  return request(config=>getStatementHistoricalVersions(props.clientId,{
    settlement_scope:props.settlementScope,skip:(page.value-1)*listPageSize.value,limit:listPageSize.value,
  },config),data=>{items.value=data.items;total.value=data.total})
}
function openVersion(id,choose=false){
  selectedId.value=id
  return request(config=>getStatementHistoricalVersion(props.clientId,id,props.settlementScope,config),data=>{
    versionBoardIds.value.set(id,data.documents.map(board=>board.id))
    if(choose&&showBoard(data))return
    picking.value=choose
    selected.value=data
  })
}
watch(()=>[props.clientId,props.settlementScope],()=>versionBoardIds.value.clear())
watch(()=>[props.modelValue,props.clientId,props.settlementScope],([visible,clientId])=>{
  controller?.abort()
  if(!visible||!clientId)return
  returnTable.value?.clearSelection();returnRows.value=[]
  selected.value=null
  items.value=[]
  page.value=1
  total.value=0
  void load()
},{immediate:true})
onBeforeUnmount(()=>controller?.abort())
</script>

<style scoped>
.generation-version-paper{overflow-x:auto}
.generation-version-heading{display:flex;align-items:center;flex-wrap:wrap;gap:12px}
.history-displayed{color:var(--el-color-primary);margin-left:12px}
.el-pagination{margin-top:12px}
:global(.statement-generation-versions){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.statement-generation-versions>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}
:global(.statement-generation-versions>.el-dialog__header),:global(.statement-generation-versions>.el-dialog__footer){flex:none}
</style>
