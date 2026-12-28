<template>
  <section class="pay-center">
    <header>
      <h2>支付中心</h2>
      <el-button v-if="write" @click="sandbox=!sandbox">{{sandbox?'返回收款订单':'支付宝沙箱'}}</el-button>
      <el-button v-if="!sandbox" :loading="loading" @click="load()">刷新</el-button>
      <el-button v-if="write && !sandbox" type="primary" :disabled="!list.ready" @click="open=!open">{{open?'收起表单':'发起收款'}}</el-button>
    </header>
    <AlipaySandbox v-if="write && visited" v-show="sandbox"/>
    <template v-if="!sandbox">
    <el-alert v-if="warning" :title="warning" type="warning" :closable="false" />
    <AppForm v-if="open" :model="form" label-position="top" class="create">
      <el-form-item label="收款来源">
        <el-select v-model="form.module" @change="resetProject">
          <el-option v-for="(label,key) in modules" :key="key" :value="key" :label="label"/>
        </el-select>
      </el-form-item>
      <el-form-item v-if="form.module!=='none'" label="关联项目" class="wide">
        <el-select v-model="form.project" filterable remote :remote-method="search" placeholder="输入订单号、项目或客户名称" @change="preview">
          <el-option v-for="p in options" :key="p.project_id" :value="p.project_id" :label="[p.order_no,p.client_name,p.project_name].join(' · ')" />
        </el-select>
      </el-form-item>
      <el-form-item v-if="target" label="剩余应收（元）"><ReadonlyField source="auto" :model-value="target.remaining" /></el-form-item>
      <el-form-item label="收款类型">
        <el-select v-model="form.stage" @change="amount=target?Number(target.remaining):undefined">
          <el-option v-for="key in stages" :key="key" :value="key" :label="labels[key]"/>
        </el-select>
      </el-form-item>
      <el-form-item label="本次收款（元）">
        <ReadonlyField v-if="target && form.stage!=='deposit'" source="auto" :model-value="target.remaining" />
        <el-input-number v-else v-model="amount" :precision="2" :min="0.01" :max="9999999.99" :controls="false" />
      </el-form-item>
      <el-form-item label="有效期（小时）"><el-input-number v-model="form.hours" :min="1" :max="168" :precision="0"/></el-form-item>
      <el-form-item label="内部备注" class="wide"><el-input v-model="form.note" maxlength="200" placeholder="仅供内部核对，不向客户展示"/></el-form-item>
      <el-form-item label=" ">
        <el-button type="primary" :loading="saving" :disabled="!valid" @click="create">生成收款单</el-button>
      </el-form-item>
    </AppForm>
    <div class="heading"><strong>收款订单 · {{list.total}}</strong><span>可用渠道　{{list.channels.join('、')||'暂无'}}</span></div>
    <el-table v-loading="loading" :data="list.items" row-key="number" height="100%" stripe>
      <el-table-column label="收款单号" prop="number" min-width="210" show-overflow-tooltip/>
      <el-table-column label="项目订单" min-width="150" show-overflow-tooltip><template #default="{row}">{{row.project||'独立收款'}}</template></el-table-column>
      <el-table-column label="类型" width="75"><template #default="{row}">{{labels[row.stage]}}</template></el-table-column>
      <el-table-column label="收款金额" align="right" width="140"><template #default="{row}"><b>{{yuan(row.cents)}}</b></template></el-table-column>
      <el-table-column label="状态" width="120"><template #default="{row}">
        <el-tag :type="colors[row.status]||'info'">{{labels[row.status]}}</el-tag>
      </template></el-table-column>
      <el-table-column label="创建时间" width="190"><template #default="{row}">{{date(row.created)}}</template></el-table-column>
      <el-table-column label="详情" fixed="right" width="98"><template #default="{row}">
        <el-popover trigger="click" placement="left" :width="760" title="收款单详情" @show="history(row)">
          <template #reference><el-button link type="primary">查看详情</el-button></template>
          <div class="detail" v-loading="pending===row.number">
            <el-descriptions :column="2" border size="small">
              <el-descriptions-item v-for="(value,key) in details(row)" :key="key" :label="key">{{value||'-'}}</el-descriptions-item>
            </el-descriptions>
            <p v-for="(e,i) in logs[row.number]" :key="i">{{date(e.created)}}　{{labels[e.kind]}}　{{yuan(e.cents)}}　{{e.serial||''}} {{e.note}}</p>
          </div>
        </el-popover>
      </template></el-table-column>
      <el-table-column label="操作" fixed="right" width="240"><template #default="{row}">
        <template v-if="row.link">
          <el-button type="primary" link @click="copy(row)">复制链接</el-button>
          <el-button type="primary" link @click="qr(row)">{{row.can_wechat?'收银台码':'下载二维码'}}</el-button>
        </template>
        <el-button v-if="write && row.can_wechat" type="primary" link :disabled="!!acting" @click="qr(row,true)">微信收款码</el-button>
        <el-button v-if="write && row.can_query_payment" type="primary" link :disabled="!!acting" @click="act(row,'payment-query')">查支付</el-button>
        <el-button v-if="write && row.status==='pending' && !row.channel" type="danger" link @click="act(row,'close')">关闭</el-button>
        <el-button v-if="write && row.status==='paid' && !row.settlement" link type="primary" @click="settle(row)">核对结算</el-button>
        <el-button v-if="write && row.can_query_refund" link type="primary" :loading="acting===row.number" @click="act(row,'refund-query')">查询退款</el-button>
        <el-button v-if="isSuperAdmin() && ['paid','refunding'].includes(row.status)" type="danger" link :disabled="!!acting" @click="act(row,'refund')">{{row.status==='paid'?'全额退款':'重试原退款'}}</el-button>
      </template></el-table-column>
    </el-table>
    <el-pagination layout="total, prev, pager, next" :page-size="20" :total="list.total" :current-page="page" @current-change="load"/>
    </template>
  </section>
</template>

<script setup>
import { computed, reactive, ref, onMounted, onUnmounted, watch } from 'vue'
import AlipaySandbox from './AlipaySandbox.vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '@/api'
import { hasPermission, isSuperAdmin } from '@/utils/permission'
import { formatBusinessDateTime as date } from '@/utils/dateTime'
import ReadonlyField from '@/components/common/ReadonlyField.vue'

const modules={none:'独立收款',translation:'笔译项目',interpretation:'口译项目',annotation:'标注项目',recruitment:'招聘项目'}
const labels={full:'全款',deposit:'定金',final:'尾款',pending:'待支付',expired:'已过期',closed:'已关闭',paid:'已收款',review:'待核实',refunding:'退款中',refunded:'已退款',created:'创建收款单',payment:'支付通知',refund:'退款成功',refund_requested:'发起退款',settled:'结算净额'}
Object.assign(labels,{checkout:'请求付款码',checkout_rejected:'渠道拒绝下单',refund_closed:'退款已关闭',refund_abnormal:'退款异常'})
const colors={pending:'warning',paid:'success',review:'danger',refunding:'warning',refund_closed:'danger',refund_abnormal:'danger'}
const write=computed(()=>hasPermission('finance:write'))
const sandbox=ref(false),visited=ref(false),acting=ref('')
watch(sandbox,value=>{if(value)visited.value=true;else load()})
const list=ref({channels:[],items:[],total:0}), page=ref(1), loading=ref(false), open=ref(false), saving=ref(false)
const warning=computed(()=>list.value.ready===false?'支付中心尚未初始化，暂不能出单':list.value.ready && !list.value.channels.length?'支付渠道未开通，收款单暂不能发给客户':list.value.ready && !list.value.public_ready?'尚未配置公开收银台地址':'')
const form=reactive({module:'none',stage:'full',hours:24,note:'',project:null})
const amount=ref(), options=ref([]), target=ref(null), logs=reactive({}), pending=ref('')
const stages=computed(()=>!target.value?['full']:Number(target.value.received)>0?['final']:['full','deposit'])
const valid=computed(()=>amount.value>0 && form.hours && (form.module==='none'||target.value) && (form.stage!=='deposit'||amount.value<Number(target.value.remaining)))
const yuan=n=>n==null?'':'¥ '+(n/100).toFixed(2)
const details=r=>({'收款单号':r.number,'客户':r.client,'有效期至':date(r.expires),'支付时间':date(r.paid),'渠道':r.channel,'交易号':r.serial,'结算批次':r.settlement,'手续费':yuan(r.fee),'结算净额':r.fee==null?'':yuan(r.cents-r.fee),'退款单号':r.refund})
const error=e=>{if(e?.code!=='ERR_CANCELED' && e instanceof Error) ElMessage.error(e.message)}
let seq=0, lookup=0, version=0, controller, timer
async function load(n=page.value){
  const id=++seq
  controller?.abort()
  controller=new AbortController()
  loading.value=true
  try{
    const result=await api.get('/pay/orders',{params:{page:n},signal:controller.signal,savedSync:false})
    if(id===seq){list.value=result;page.value=n}
  }catch(e){error(e)}finally{if(id===seq) loading.value=false}
}
function resetProject(){
  lookup++;version++;form.project=null;options.value=[];target.value=null;amount.value=undefined;form.stage='full'
}
async function search(keyword){
  const id=++lookup
  try{
    const result=await api.get('/translation-payments/transfer/projects',{params:{module:form.module,keyword}})
    if(id===lookup) options.value=result.items
  }catch(e){error(e)}
}
async function preview(){
  const id=++version
  target.value=null;amount.value=undefined
  try{
    const result=await api.get('/pay/project/'+form.module+'/'+form.project,{savedSync:false})
    if(id===version){target.value=result;form.stage=stages.value[0];amount.value=Number(result.remaining)}
  }catch(e){error(e)}
}
async function create(){
  if(!valid.value||saving.value)return
  saving.value=true
  try{
    await api.post('/pay/orders',{...form,module:form.module==='none'?null:form.module,cents:Math.round(amount.value*100)})
    resetProject();form.note='';open.value=false;ElMessage.success('收款单已生成');await load(1)
  }catch(e){error(e)}finally{saving.value=false}
}
async function history(r){
  pending.value=r.number;logs[r.number]=[]
  try{logs[r.number]=await api.get('/pay/orders/'+r.number+'/events',{savedSync:false})}
  catch(e){error(e)}finally{pending.value=''}
}
async function copy(r){
  try{await navigator.clipboard.writeText(r.link);ElMessage.success('付款链接已复制')}catch{ElMessage.error('复制失败，请检查剪贴板权限')}
}
async function qr(r,wechat=false){
  if(acting.value)return
  acting.value=r.number
  try{
    if(wechat)await ElMessageBox.confirm(r.number+'　'+yuan(r.cents)+'，将使用正式商户下单并锁定微信渠道。扫码付款会产生真实交易。','下载微信收款码？',{type:'warning'})
    const blob=wechat?await api.post('/pay/orders/'+r.number+'/wechat-qr',null,{responseType:'blob'}):await api.get('/pay/orders/'+r.number+'/qr',{responseType:'blob'})
    const a=document.createElement('a')
    a.href=URL.createObjectURL(blob);a.download=r.number+(wechat?'-wechat':'')+'.png';a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),5000)
  }catch(e){error(e)}finally{acting.value='';if(wechat)load()}
}
async function act(r,action){
  if(acting.value || (action==='refund' && !isSuperAdmin()))return
  acting.value=r.number
  try{
    if(!action.endsWith('-query'))await ElMessageBox.confirm(r.number+'　'+yuan(r.cents)+(r.refund?'　沿用退款单号 '+r.refund:''),action==='close'?'确认关闭收款单？':'确认原路全额退款？',{type:'warning'})
    const result=await api.post('/pay/orders/'+r.number+'/'+action)
    if(['refund_closed','refund_abnormal'].includes(result.status))ElMessage.warning(labels[result.status]+'，请核对渠道账单，原收款仍保留')
    else if(action==='payment-query')ElMessage.info('查单结果：'+(labels[result.status]||result.status))
    else if(action==='refund-query' && result.status!=='refunded')ElMessage.info('渠道尚未确认退款成功')
    else ElMessage.success(action==='close'?'收款单已关闭':result.status==='refunded'?'已确认原路退款成功':'退款请求已提交')
  }catch(e){error(e)}finally{acting.value='';load()}
}
async function settle(r){
  try{
    const batch=await ElMessageBox.prompt('请输入渠道账单结算批次号','核对结算',{inputPattern:/^(?=.{1,128}$).*\S/,inputErrorMessage:'请填写有效批次号'})
    const net=await ElMessageBox.prompt('客户支付 '+yuan(r.cents)+'，请输入实际到账金额（元）','核对结算',{inputPattern:/^\d{1,7}(\.\d{1,2})?$/,inputErrorMessage:'请填写有效金额'})
    const cents=Math.round(Number(net.value)*100),fee=r.cents-cents
    if(fee<0)return ElMessage.error('到账金额超过收款金额')
    await ElMessageBox.confirm('到账 '+yuan(cents)+'，手续费 '+yuan(fee),'确认登记本笔结算？')
    await api.post('/pay/orders/'+r.number+'/settle',{serial:batch.value,net:cents,fee})
    await load()
  }catch(e){error(e)}
}
onMounted(()=>{load();timer=setInterval(()=>{if(!document.hidden&&!loading.value&&list.value.items.some(r=>['pending','refunding'].includes(r.status)))load()},15000)})
onUnmounted(()=>{clearInterval(timer);controller?.abort()})
</script>

<style scoped>
.pay-center{height:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:16px;padding:20px;background:white;overflow:auto}
header,.heading{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
h2{font-size:20px;margin:0 auto 0 0}
.heading{justify-content:space-between;font-size:14px}.heading span{color:#64748b}
.create{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:4px 16px;background:#f6f9fc;padding:16px;border-radius:10px}
.create :deep(.el-input-number){width:100%}
.wide{grid-column:span 2}
.el-table{flex:1;min-height:260px}.el-pagination{align-self:flex-end}
.detail{max-height:560px;overflow:auto;overflow-wrap:anywhere}
@media(max-width:650px){.wide{grid-column:auto}.pay-center{padding:10px}}
</style>
