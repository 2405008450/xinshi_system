<template>
    <div ref="body" v-loading="loading">
      <el-alert v-if="error" type="error" :title="error" :closable="false"/>
      <p>四类项目共用，按收款账户长期保存。拖入截图后自动保存并按原表还原，确认后归入历史记录。</p>
      <AppForm :model="accounts" label-position="top" data-auto-draft="off">
        <el-tabs v-model="group">
          <el-tab-pane v-for="(items,title) in config.groups" :key="title" :label="title" :name="title">
            <section v-if="title==='公司账户'"><strong>进账汇总</strong>
              <IncomingReview v-bind="shared" :keys="Object.keys(items)" v-on="events"/>
            </section>
            <details v-for="a in Object.keys(items).map(k=>accounts[k])" :key="a.key" data-dialog-field-search-group>
              <summary data-dialog-field-search-group-title>{{ a.name }}</summary>
              <section>
              <header><strong>进账截图</strong>
                <el-button link type="primary" @click="history(a,0)">{{ a.history ? '收起记录' : '确认记录' }}</el-button>
              </header>
              <el-form-item :label="'信实收款截图及备注 · '+a.name">
                <ScreenshotInput v-model="a.content" allow-screenshots images-only type="textarea" :rows="2" :maxlength="20000"
                  :readonly="!config.can_write || a.busy" placeholder="拖入或粘贴截图，可填写备注"
                  @uploading-change="v=>uploading(a,v)" />
              </el-form-item>
              <div v-for="(id,i) in screenshotIds(a.content)" :key="id">
                截图 {{ i+1 }}
                <el-button v-if="isTable(a.results[id]) || (a.results[id] && !a.busy)" type="primary" link @click="preview(a.key,a,id)">{{ isTable(a.results[id]) ? completed(a.results[id]) : '还原原表' }}</el-button>
                <span v-else-if="a.busy || a.uploading" role="status" class="ocr-status">{{ draftProgress(a,id) }}</span>
                <el-button v-else-if="config.can_write" link @click="save(a,true)">重新读取</el-button>
              </div>
              <el-alert v-if="a.error" type="warning" :title="a.error" :closable="false"/>
              <footer>
                <span>确认人及确认时间将在行政人员确认后记录</span>
                <el-button v-if="config.can_write" :disabled="a.busy || a.uploading || a.saved===a.content" @click="save(a)">保存备注</el-button>
                <el-button v-if="config.can_confirm" type="primary" :disabled="a.busy || a.uploading || !screenshotIds(a.content).length" @click="confirm(a)">确认收款</el-button>
              </footer>
              <div v-if="a.history" class="history">
                <p v-if="!a.history.length">暂无确认记录</p>
                <article v-for="r in a.history" :key="r.id">
                  确认人 {{ r.confirmed_name }} · 确认时间 {{ formatBusinessDateTime(r.confirmed_at) }}
                  <ScreenshotText :text="r.content"/>
                  <template v-for="(id,i) in screenshotIds(r.content)" :key="id">
                    <el-button type="primary" link @click="preview(a.key,r,id)">截图 {{i+1}} · {{ isTable(r.results[id]) ? completed(r.results[id]) : '还原原表' }}</el-button>
                  </template>
                </article>
                <el-button v-if="a.more" link @click="history(a,a.history.length)">加载更多</el-button>
              </div>
              </section>
              <section>
                <strong>进账核对</strong>
                <IncomingReview v-bind="shared" :keys="[a.key]" v-on="events"/>
                <template v-if="!['gz_gf','sh_gf','sz_pa_mobile'].includes(a.key)">
                  <p>本账户请人工核对。点击截图查看原图和识别结果。</p>
                  <el-button v-for="(id,i) in screenshotIds(a.content)" :key="id" :disabled="!isTable(a.results[id])" link type="primary" @click="preview(a.key,a,id)">核对截图 {{i+1}}</el-button>
                </template>
              </section>
            </details>
          </el-tab-pane>
          <el-tab-pane label="核对汇总" name="summary" lazy>
            <IncomingReview v-if="group==='summary'" v-bind="shared" :keys="Object.keys(accounts)" v-on="events" summary/>
          </el-tab-pane>
        </el-tabs>
      </AppForm>
    <DraggableFormDialog v-model="view" title="进账截图与原表还原" append-to-body width="min(1280px, calc(100vw - 32px))" top="5vh" class="receipt-book" @closed="release">
      <div class="comparison">
        <div><strong>信实收款截图</strong><img :src="url" alt="信实收款截图"/></div>
        <div class="result">
          <strong>原表还原</strong>
          <p v-if="reading" role="status">{{progressLabel(previewId)}}</p>
          <el-alert v-else-if="failure" :title="failure" type="warning" :closable="false"/>
          <template v-else-if="table">
            <p v-if="table.elapsed_seconds">本次读取共耗时 {{table.elapsed_seconds}} 秒（含排队）</p>
            <p>{{table.layout==='pingan_mobile'?'按钱袋图标和交易位置还原':table.layout==='grid'?'按表格线还原':'按文字位置推断行列'}}，请对照原图核对金额和日期。</p>
            <div class="table-scroll" tabindex="0">
              <table aria-label="收款截图还原表格">
                <tbody>
                  <tr v-for="(row,i) in table.rows" :key="i" :class="{excluded:lineMap.get(i+1)?.excluded}">
                    <td class="line-action">
                      第 {{i+1}} 行
                      <template v-if="lineMap.has(i+1)">
                        <span v-if="lineMap.get(i+1).excluded">{{lineMap.get(i+1).reason}}</span>
                        <span v-else-if="lineMap.get(i+1).target">已入账</span>
                        <el-button v-if="config.can_confirm&&!lineMap.get(i+1).target" link :disabled="updating" type="primary" @click="toggleLine(lineMap.get(i+1))">{{lineMap.get(i+1).excluded?'恢复行':'剔除此行'}}</el-button>
                      </template>
                    </td>
                    <td v-for="(cell,j) in row" :key="j" :rowspan="cell.rowspan" :colspan="cell.colspan">{{cell.text}}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>
        </div>
      </div>
    </DraggableFormDialog>
    </div>
</template>
<script setup>
import IncomingReview from './IncomingReview.vue'
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import {acknowledgeUnsavedModel} from '@/utils/windowUnsavedState'
import {screenshotIds} from '@/utils/screenshotReferences'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import ScreenshotInput from './ScreenshotInput.vue'
import ScreenshotText from './ScreenshotText.vue'

const change=ref(0),emit=defineEmits(['saved','statement'])
const entries=ref([])
const shared=computed(()=>({entries:entries.value,accounts:accounts.value,admin:config.value.can_confirm,revision:change.value}))
const events={preview:showSource,statement:r=>emit('statement',r),refresh:loadEntries,saved:()=>{change.value++;emit('saved');void loadEntries()}}
let seq=0
async function loadEntries(){
  const id=++seq
  try{
    const list=await api.get(base+'/gz_gf/incoming')
    if(id===seq)entries.value=list
  }catch(e){if(id===seq)error.value=getLocalizedErrorMessage(e,'核对记录读取失败')}
}
onMounted(open)
defineExpose({close})
const base='/finance-payment-screenshots'
const visible=ref(false), loading=ref(false), error=ref(''), config=ref({}), group=ref(''), accounts=ref({}), body=ref()
const view=ref(false),url=ref(''),table=ref(null),reading=ref(false),failure=ref('')
function blank(){return {content:'',saved:'',results:{},id:null,revision:0,error:'',busy:false,uploading:false}}
async function open(){
  visible.value=true

  loading.value=true
  failed.value={}
  error.value=''
  config.value={}
  accounts.value={}
  try{
    const data=await api.get(base)
    for(const items of Object.values(data.groups))for(const [key,name] of Object.entries(items)){
      const record=data.drafts[key]
      accounts.value[key]={key,name,...blank(),...record,saved:record?.content||''}
    }
    group.value=Object.keys(data.groups)[0]
    config.value=data
    await loadEntries()
  }catch(e){error.value=getLocalizedErrorMessage(e,'进账截图加载失败')}
  finally{loading.value=false}
}
async function close(done){
  const entries=Object.values(accounts.value)
  if(loading.value || entries.some(a=>a.uploading||a.busy))return ElMessage.info('请等待上传、保存或读取完成')
  if(entries.some(a=>a.saved!==a.content)){
    try{await ElMessageBox.confirm('有未保存的修改，确定放弃并关闭？')}catch{return}
  }
  done()
}
function uploading(a,v){
  a.uploading=v
  if(!v && a.saved!==a.content)void save(a,true)
}
async function save(a,read=false){
  if(a.busy)return false
  a.busy=true
  a.error=''
  try{
    const {key,id,content,revision}=a
    if(a.saved!==content){
      const result=await api.put(base+'/'+key,{id,content,revision})
      Object.assign(a,result,{saved:result.content})
    }
    if(read)for(const image of screenshotIds(content)){
      if(isTable(a.results[image]))continue
      try{a.results=await restore(key,a,image);events.saved()}
      catch(e){a.error=getLocalizedErrorMessage(e,'截图已保存，读取失败，可重新读取');failed.value[image]=true}
    }
    return true
  }catch(e){a.error=getLocalizedErrorMessage(e,'进账截图保存失败');return false}
  finally{
    a.busy=false
    if(Object.values(accounts.value).every(item=>item.saved===item.content))acknowledgeUnsavedModel(accounts.value)
  }
}
async function confirm(a){
  if(!await save(a))return
  a.busy=true
  try{
    const row=await api.post([base,a.key,a.id,'confirm'].join('/'),null,{params:{revision:a.revision}})
    Object.assign(a,blank(),{history:[row,...(a.history||[])],more:true})
    ElMessage.success('已确认并归档')
  }catch(e){a.error=getLocalizedErrorMessage(e,'确认失败')}
  finally{
    a.busy=false
    if(Object.values(accounts.value).every(item=>item.saved===item.content))acknowledgeUnsavedModel(accounts.value)
  }
}
async function history(a,skip){
  if(a.history&&!skip){a.history=null;return}
  try{
    const rows=await api.get(base+'/'+a.key,{params:{skip}})
    a.history=[...new Map([...(a.history||[]),...rows].map(row=>[row.id,row])).values()]
    a.more=rows.length===10
  }catch(e){a.error=getLocalizedErrorMessage(e,'读取历史失败')}
}
const isTable=value=>Array.isArray(value?.rows)
const progress=ref({}),failed=ref({}),previewId=ref('')
const stages={queued:'等待识别',loading:'正在加载模型',recognizing:'正在识别',restoring:'正在还原表格'}
function completed(result){
  return '已读取完成'+(result.elapsed_seconds?' · 共耗时 '+result.elapsed_seconds+' 秒':'')+' · 查看原表'
}
function progressLabel(id,localAhead=0){
  const state=progress.value[id]
  if(!state)return '正在提交识别任务…'
  const elapsed=Math.floor((performance.now()-state.started)/1000)
  if(!state.phase)return '等待识别 · 已用 '+elapsed+' 秒'
  const ahead=state.ahead+localAhead
  const remaining=Math.ceil(state.remaining+localAhead*state.estimate-(performance.now()-state.updated)/1000)
  const stage=ahead?'等待识别（前面还有 '+ahead+' 张）':stages[state.phase]
  return stage+' · '+(remaining>0?'预计剩余 '+remaining+' 秒':'已用 '+elapsed+' 秒，仍在处理')
}
function draftProgress(account,id){
  if(account.uploading)return '正在上传…'
  if(failed.value[id])return '读取失败'
  if(progress.value[id])return progressLabel(id)
  const pending=screenshotIds(account.content).filter(key=>!isTable(account.results[key])&&!failed.value[key])
  const ahead=pending.indexOf(id)
  if(ahead<=0)return '正在保存截图…'
  return progress.value[pending[0]]?.phase ? progressLabel(pending[0],ahead) : '等待识别（前面还有 '+ahead+' 张）'
}
async function restore(key,row,id,signal){
  const path=[base,key,row.id,'ocr',id].join('/')
  const controller=new AbortController()
  delete failed.value[id]
  const started=performance.now()
  progress.value[id]={started}
  let timer
  async function check(){
    try{
      const state=await api.get(path,{signal:controller.signal,timeout:3500,savedSyncReplay:true,retry:false})
      if(!controller.signal.aborted && stages[state.phase]){
        progress.value[id]={...state,started,updated:performance.now()}
      }
    }catch{/* 进度查询失败时仍等待识别结果。 */}
    if(!controller.signal.aborted){
      if(!progress.value[id]?.phase)progress.value[id]={started}
      timer=setTimeout(check,progress.value[id]?.phase==='recognizing'?500:1000)
    }
  }
  timer=setTimeout(check,350)
  try{
    return await api.post(path,null,{params:{revision:row.revision},timeout:180000,signal})
  }finally{
    controller.abort()
    clearTimeout(timer)
    delete progress.value[id]
  }
}
let request
function release(){
  request?.abort()
  if(url.value)URL.revokeObjectURL(url.value)
  url.value=''
  table.value=null
}
onBeforeUnmount(release)
const sourceId=ref(''),updating=ref(false)
const lineMap=computed(()=>new Map(entries.value.filter(r=>r.receipt===sourceId.value&&r.image===previewId.value).map(r=>[r.line,r])))
async function toggleLine(r){
  updating.value=true
  try{
    await api.post([base,r.account,r.receipt,'incoming',r.image,r.line].join('/'),{version:r.reviewed_at||'',action:r.excluded?'restore':'exclude'})
    await loadEntries()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'更新核对行失败'))}
  finally{updating.value=false}
}
async function showSource(row){
  try{
    const data=await api.get(base+'/'+row.account+'/'+row.receipt+'/source/'+row.image)
    await preview(row.account,{id:row.receipt,results:{[row.image]:data}},row.image)
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'无法读取原图'))}
}
async function preview(key,r,id){
  release()
  sourceId.value=r.id
  previewId.value=id
  request=new AbortController()
  const {signal}=request
  failure.value=''
  try{
    const blob=await api.get('/editor-screenshots/'+id,{responseType:'blob',screenshotIds:[id],timeout:60000,signal})
    if(!visible.value||signal.aborted)return
    url.value=URL.createObjectURL(blob)
    view.value=true
    reading.value=!isTable(r.results[id])
    if(reading.value){
      const result=await restore(key,r,id,signal)
      if(signal.aborted)return
      r.results=result
      await loadEntries()
    }
    if(!isTable(r.results[id]))throw Error('未返回表格')
    table.value=r.results[id]
  }catch(e){
    if(signal.aborted)return
    if(view.value)failure.value=getLocalizedErrorMessage(e,'原表还原失败，请关闭后重试')
    else ElMessage.error('截图加载失败，请重试')
  }finally{if(!signal.aborted)reading.value=false}
}
</script>
<style scoped>
.table-scroll tr.excluded td{background:var(--el-fill-color-light);color:var(--el-text-color-secondary)}
.table-scroll tr.excluded td:not(.line-action){text-decoration:line-through}
.line-action{min-width:100px}
details{border-bottom:1px solid var(--el-border-color-light);padding:12px 0}
summary{cursor:pointer;font-weight:600}
details[open]>summary{color:var(--el-color-primary)}

:global(.el-dialog.receipt-book){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.receipt-book>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}
:global(.receipt-book>.el-dialog__footer),:global(.receipt-book>.el-dialog__header){flex:none}
.ocr-status{font-size:13px;color:var(--el-color-primary);font-variant-numeric:tabular-nums}
section{padding:16px;border:1px solid var(--el-border-color-light);border-radius:8px;margin-bottom:16px}
header,footer{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
strong,footer span{margin-right:auto}
header{margin-bottom:10px}footer,p{color:var(--el-text-color-secondary);font-size:13px}
.history,article,footer{margin-top:10px}article{border-top:1px solid var(--el-border-color-light);padding:10px 0}
.comparison{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}
img{display:block;width:100%;margin-top:12px}
.result{min-width:0}
.table-scroll{overflow:auto;max-height:65vh}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td{padding:9px 12px;white-space:pre;line-height:1.55;height:1.55em;border:1px solid var(--el-border-color)}
tr:hover{background:var(--el-fill-color-light)}
@media(max-width:650px){.comparison{grid-template-columns:1fr}}
</style>
