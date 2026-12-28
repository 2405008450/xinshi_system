<template>
  <section class="sandbox">
    <div class="intro">
      <strong>支付宝沙箱 · 电脑网站支付</strong>
      <el-tag type="warning">模拟资金，不计入财务</el-tag>
      <a href="https://open.alipay.com/develop/sandbox/account" rel="noreferrer" target="_blank">沙箱买家账号 ↗</a>
      <a href="https://open.alipay.com/develop/sandbox/tool" rel="noreferrer" target="_blank">沙箱客户端 ↗</a>
    </div>
    <el-alert v-if="message" :title="message" type="warning" :closable="false"/>
    <p v-if="missing.length">后端缺少 {{missing.join('、')}}。请勿在网页输入密钥。</p>
    <div class="workspace">
      <div>
        <AppForm :model="form" label-position="top">
          <el-form-item label="模拟收款金额（元）">
            <el-input-number v-model="form.amount" :precision="2" :min="0.01" :max="9999999.99" :controls="false" :disabled="busy"/>
            <el-button type="primary" :disabled="!ready || !form.amount" @click="generate">生成测试码</el-button>
          </el-form-item>
          <el-form-item label="沙箱订单号">
            <el-input v-model.trim="form.number" :disabled="busy" maxlength="38" placeholder="输入 XSPCSB 开头的测试单号" @input="reset" @keyup.enter="query"/>
          </el-form-item>
        </AppForm>
        <div class="actions">
          <el-button :disabled="!valid" @click="query">查询支付</el-button>
          <el-button :disabled="!valid" @click="checkRefund">查询退款</el-button>
          <el-button v-if="isSuperAdmin()" type="danger" plain :disabled="!canRefund" @click="refund">原路全额退款</el-button>
        </div>
        <div class="results" aria-live="polite">
          <p v-if="busy">正在请求支付宝沙箱…</p>
          <p v-if="error" role="alert">{{error}}</p>
          <template v-if="trade || result || requested">
            <dl>
              <dt>支付状态</dt><dd>{{state(trade)}}</dd>
              <dt>订单金额</dt><dd>{{money(trade?.cents)}}</dd>
              <dt>支付时间</dt><dd>{{date(trade?.paid)}}</dd>
              <dt>支付宝交易号</dt><dd>{{trade?.serial || '-'}}</dd>
              <dt>退款请求号</dt><dd>{{result?.request_id || requested || '-'}}</dd>
              <dt>退款状态</dt><dd>{{result ? state(result) : requested ? '需查询确认' : '-'}}</dd>
              <dt>已退金额</dt><dd>{{money(result?.cents)}}</dd>
              <dt>退款时间</dt><dd>{{date(result?.refunded_at || refundTime)}}</dd>
            </dl>
          </template>
          <p v-else>扫码并付款后查询支付结果。全额退款后原交易会关闭，退款状态以退款查询为准。</p>
        </div>
      </div>
      <aside>
        <strong>{{url ? money(codeAmount) : '定额收款码'}}</strong>
        <div v-if="url" ref="qrBox" class="qr-box">
          <iframe :src="url" title="支付宝沙箱二维码" width="256" height="256" scrolling="no"
                  :style="{transform:'scale('+qrScale+')'}" referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-forms"/>
        </div>
        <p v-else>{{trade?.status==='TRADE_CLOSED'?'原交易已关闭':trade?.status==='TRADE_SUCCESS'?'该订单已付款':'生成后在这里显示支付宝二维码'}}</p>
        <small>请用支付宝沙箱版扫码，正式版无法支付。</small>
        <a v-if="url && pageUrl" :href="pageUrl" target="_blank" rel="noopener noreferrer">打开同一订单的沙箱收银台 ↗</a>
      </aside>
    </div>
    <a href="https://open.alipay.com/api/detail?code=I1080300001000041203" target="_blank" rel="noreferrer">支付宝官方在线调试 ↗</a>
  </section>
</template>

<script setup>
import {ref,reactive,computed,onMounted,watch} from 'vue'
import {ElMessageBox} from 'element-plus'
import api from '@/api'
import {isSuperAdmin} from '@/utils/permission'
import {formatBusinessDateTime as date} from '@/utils/dateTime'

const base='/pay/sandbox/alipay/'
const form=reactive({number:'',amount:0.01})
const url=ref(''), pageUrl=ref(''), codeAmount=ref(), trade=ref(), result=ref(), requested=ref(''), refundTime=ref()
// 支付宝返回固定 256px 码图。窄屏按比例缩放整个窗口，避免压缩跨域页面的可视区域。
const qrBox=ref(null), qrScale=ref(1)
watch(qrBox,(box,_,onCleanup)=>{
  if(!box)return
  const observer=new ResizeObserver(([entry])=>{
    qrScale.value=Math.min(1,entry.contentRect.width/280)
  })
  observer.observe(box)
  onCleanup(()=>observer.disconnect())
})
const busy=ref(false), configured=ref(false), missing=ref([]), message=ref(''), error=ref('')
const ready=computed(()=>configured.value && !busy.value)
const valid=computed(()=>ready.value && /^XSPCSB(?:\d{13}|[a-f0-9]{32})$/.test(form.number))
const canRefund=computed(()=>valid.value && trade.value?.status==='TRADE_SUCCESS' && !requested.value && result.value?.status!=='REFUND_SUCCESS')
const labels={TRADE_SUCCESS:'已支付',TRADE_FINISHED:'交易结束',WAIT_BUYER_PAY:'待付款',TRADE_CLOSED:'交易关闭',REFUND_SUCCESS:'退款成功',NOT_FOUND:'暂未查到记录',UNCONFIRMED:'待确认'}
const state=r=>r ? (labels[r.status]||'待确认')+' · '+r.status : '-'
const money=n=>n==null?'-':'¥ '+(n/100).toFixed(2)
const post=(path,data={number:form.number})=>api.post(base+path,data,{timeout:20000,savedSync:false})
onMounted(async()=>{
  try{
    const config=await api.get(base+'config',{savedSync:false})
    missing.value=config.missing
    configured.value=!missing.value.length
    if(!configured.value)message.value='沙箱参数尚未配置。可先使用下方官方在线调试入口。'
  }catch{message.value='无法连接沙箱测试接口，请检查本地后端版本和财务权限。'}
})
function reset(){
  trade.value=result.value=refundTime.value=undefined
  error.value=url.value=pageUrl.value=requested.value=''
}
async function run(fn){
  if(!ready.value)return
  busy.value=true
  error.value=''
  try{await fn()}catch(e){if(e instanceof Error)error.value=e.message}
  finally{busy.value=false}
}
function generate(){
  run(async()=>{
    const data=await post('checkout',{cents:Math.round(form.amount*100)})
    if(!data.url.startsWith('https://openapi-sandbox.dl.alipaydev.com/gateway.do?')) throw Error('沙箱地址不符')
    reset()
    form.number=data.number
    codeAmount.value=data.cents
    url.value=data.url
    if(data.page_url?.startsWith('https://openapi-sandbox.dl.alipaydev.com/gateway.do?'))pageUrl.value=data.page_url
  })
}
async function refreshTrade(){
  trade.value=await post('query')
  if(['TRADE_SUCCESS','TRADE_CLOSED','TRADE_FINISHED'].includes(trade.value.status))url.value=''
}
function query(){if(valid.value)run(refreshTrade)}
async function refreshRefund(){
  result.value=await post('refund-query')
  if(result.value.status==='REFUND_SUCCESS'){
    url.value=''
    await refreshTrade()
  }
}
function checkRefund(){if(valid.value)run(refreshRefund)}
function refund(){
  if(!isSuperAdmin() || !canRefund.value)return
  run(async()=>{
    const cents=trade.value.cents
    await ElMessageBox.confirm(form.number+'，将 '+money(cents)+' 模拟资金退回原沙箱买家。','确认沙箱全额退款？',{type:'warning'})
    requested.value=form.number+'R01'
    result.value=undefined
    try{
      const receipt=await post('refund',{number:form.number,cents})
      refundTime.value=receipt.refunded_at
    }catch{
      error.value='退款响应未确认，请先查询退款，避免重复申请。'
      return
    }
    await refreshRefund()
  })
}
</script>

<style scoped>
.sandbox{max-width:960px;width:100%;margin:0 auto;font-size:14px;color:#334155;overflow-wrap:anywhere}
.intro,.actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0 20px}
.intro strong{font-size:17px;margin-right:auto}
a{color:var(--el-color-primary);text-decoration:none}
.workspace{display:grid;grid-template-columns:minmax(0,1fr) 310px;gap:28px;margin:20px 0}
aside,.results{padding:18px;border-radius:10px;background:#f5f8fc}
aside{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;text-align:center}
aside strong{font-size:20px}
.workspace aside{min-width:0;padding-inline:15px}
.qr-box{display:grid;place-items:center;grid-template:100% / 100%;width:min(280px,100%);aspect-ratio:1;background:white;overflow:hidden;flex:none}
.qr-box iframe{display:block;width:256px;height:256px;max-width:none;border:0;background:white}
dl{display:grid;grid-template-columns:96px minmax(0,1fr);gap:10px;margin:0}
dd{margin:0;font-variant-numeric:tabular-nums}
dt,small,p{color:#64748b}
[role=alert]{color:#b42318}
.el-input-number{margin-right:10px}
.actions .el-button{margin:0}
@media(max-width:740px){.workspace{grid-template-columns:minmax(0,1fr)}.workspace aside{padding:10px}}
</style>
