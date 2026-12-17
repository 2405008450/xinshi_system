<template>
  <div class="bank">
    <p v-if="keys.length===1">{{automatic.includes(keys[0])?'按对方户名、交易时间及人民币收入自动核对，同额多单请人工复核。':'本账户仅人工匹配。'}}排除 2026 年 9、10 月来单。</p>
    <div class="toolbar">
      <el-input v-model="search" clearable placeholder="户名、订单、金额、账期、核对人" @keyup.enter="query"/>
      <el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" start-placeholder="交易开始日期" end-placeholder="交易结束日期"/>
      <el-select v-model="state" clearable placeholder="全部核对状态">
        <el-option v-for="s in states" :key="s" :value="s" :label="s"/>
      </el-select>
      <el-button @click="query">查询</el-button><el-button @click="reset">重置</el-button>
      <el-popover title="进账条件" trigger="click" placement="bottom-end" :width="360" v-model:visible="advanced">
        <template #reference><el-button>高级筛选（{{[bank,kind,stage].filter(Boolean).length}}）</el-button></template>
        <el-select v-if="keys.length>1" v-model="bank" clearable placeholder="收款账户"><el-option v-for="k in keys" :key="k" :label="accounts[k]?.name" :value="k"/></el-select>
        <el-select v-model="kind" clearable placeholder="已匹配项目类型"><el-option v-for="(v,k) in modules" :key="k" :label="v" :value="k"/></el-select>
        <el-select v-model="stage" clearable placeholder="付款阶段"><el-option v-for="(v,k) in stages" :key="k" :label="v" :value="k"/></el-select>
        <el-button @click="bank=kind=stage=''">清空高级条件</el-button><el-button @click="advanced=false">关闭</el-button>
      </el-popover>
      <el-button link @click="emit('refresh');load()">刷新</el-button>
    </div>
    <p>进账 {{rows.filter(r=>r.amount).length}} 笔 · CNY {{sum(rows,'amount')}}
      <el-button v-for="s in states" :key="s" link :type="s===state?'primary':''" @click="state=state===s?'':s">{{s}} {{scope.filter(r=>category(r)===s).length}}</el-button>
    </p>
    <el-alert v-if="error" :title="error" type="error" :closable="false"/>
    <el-table :data="rows.slice((page-1)*pageSize,page*pageSize)" empty-text="暂无进账记录" max-height="420">
      <el-table-column label="账户 / 交易时间" min-width="184"><template #default="{row}">
        {{accounts[row.account]?.name}}<br/>{{row.date_only?row.at.slice(0,10):row.at?formatBusinessDateTime(row.at):'日期待核对'}}
        <el-button link type="primary" @click="emit('preview',row)">原表{{row.line>0?' · '+row.line+' 行':''}}</el-button>
      </template></el-table-column>
      <el-table-column label="对方户名 / 收入（CNY）" min-width="175"><template #default="{row}">{{row.payer}}<div v-if="row.counterparty">对方账号 {{row.counterparty}}</div><br/>{{row.amount}}</template></el-table-column>
      <el-table-column label="结算单元 / 核对结果" min-width="244"><template #default="{row}">
        <b>{{category(row)}}</b>
        <div v-if="row.target">{{row.target.clientName}} · {{row.target.label}} · {{row.target.period}} · {{stages[row.stage||'full']}}</div>
        <div v-if="row.reviewer">{{row.resolution}} · {{row.reviewer}} · {{formatBusinessDateTime(row.reviewed_at)}}</div>
        <div v-else-if="row.target">系统自动核对</div>
        <div class="warning">{{row.reason||row.difference_reason}}</div>
        <details v-if="row.history?.length"><summary>核对历史</summary>
          <p v-for="(r,i) in row.history" :key="i">{{r.target?.label}} {{r.target?.period}} {{r.amount}} {{r.resolution||r.reason||'系统核对'}} {{r.reviewer}} {{r.difference_reason}} {{r.reviewed_at||r.processed_at?formatBusinessDateTime(r.reviewed_at||r.processed_at):''}}</p>
        </details>
      </template></el-table-column>
      <el-table-column v-if="admin" label="行政部核对" min-width="205"><template #default="{row}">
        <el-button v-if="!row.target" link :disabled="busy" @click="save(row,row.excluded?'restore':'exclude')">{{row.excluded?'恢复行':'剔除此行'}}</el-button>
        <template v-if="!row.excluded">
        <el-button link type="primary" :disabled="busy" @click="start(row)">{{row.target?'查看及调整':'人工匹配'}}</el-button>
        <el-button v-if="row.target&&row.reason" link :disabled="busy" type="primary" @click="save(row,'review')">确认核对</el-button>
        <el-button v-if="!row.target&&automatic.includes(row.account)&&row.fingerprint&&!row.manual_input" link :disabled="busy" @click="save(row,'retry')">再次核对</el-button>
        <el-button v-if="row.target" link type="danger" :disabled="busy" @click="save(row,'cancel')">取消核对</el-button>
        <el-button v-if="row.line||row.target" link :disabled="busy" @click="start({...row,line:nextLine(row),target:null,fingerprint:null,payer:'',reviewed_at:''})">同图新增流水</el-button></template>
      </template></el-table-column>
    </el-table>
    <el-pagination v-if="rows.length" v-model:current-page="page" :page-sizes="[10,20,50]" v-model:page-size="pageSize" @size-change="page=1" :total="rows.length" layout="sizes,total,prev,pager,next"/>
    <section v-if="active" v-loading="busy">
      <div class="toolbar">
        <strong>人工匹配 · {{accounts[active.account]?.name}}</strong>
        <el-button link @click="emit('preview',active)">查看原图</el-button>
        <template v-if="!active.fingerprint">
          <el-input v-model="draft.payer" placeholder="客户全称"/>
          <el-date-picker v-model="draft.at" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" placeholder="交易时间"/>
          <el-input v-model="draft.amount" placeholder="收入金额（CNY）"/>
        </template>
        <b v-else>{{active.payer}} · {{active.amount}} 元</b>
        <el-input v-if="active.fingerprint" v-model="draft.match_name" placeholder="匹配客户全称（默认对方户名）" clearable/>
        <el-button v-for="name in active.suggestions" :key="name" link type="primary" @click="draft.match_name=name">{{name}}</el-button>
        <el-button @click="lookup">查询结算单元</el-button><el-button @click="active=null">关闭匹配</el-button>
      </div>
      <div v-if="options">
        <div class="toolbar">
          <el-radio-group v-model="sort"><el-radio-button value="gap">金额最接近</el-radio-button><el-radio-button value="date">日期最接近</el-radio-button><el-radio-button value="ref">参考金额最接近</el-radio-button></el-radio-group>
          <el-input v-model="filter" clearable placeholder="项目、订单号、账期"/>
        </div>
        <p>未登记付款优先。参考金额仅供比对，按本笔实际进账登记。</p>
        <el-table :data="sorted" max-height="380" empty-text="未找到交易前可匹配的人民币结算单元">
          <el-table-column label="账期 / 来单日期 / 对账单" min-width="198"><template #default="{row}">
            {{row.period}} · {{row.date}}<br/><el-button link type="primary" @click="emit('statement',row)">{{row.label}}</el-button>
          </template></el-table-column>
          <el-table-column label="应收 / 实收 / 待收（CNY）" min-width="195"><template #default="{row}">
            {{row.amount}} / {{row.received}} / {{row.remaining}}<br/>{{row.paid?'已有付款':'未登记'}} · 与待收相差 {{row.gap}}
          </template></el-table-column>
          <el-table-column label="参考金额（按差距排序）" min-width="228"><template #default="{row}">
            <details v-if="row.references.length"><summary>{{row.references[0].label}} {{row.references[0].amount}} · 差 {{row.references[0].gap}}</summary>
              <div v-for="(v,i) in row.references.slice(1)" :key="i">{{v.label}} {{v.amount}} · 差 {{v.gap}}</div>
            </details>
          </template></el-table-column>
          <el-table-column label="操作" width="90"><template #default="{row}"><el-button link type="primary" @click="choose(row)">选择</el-button></template></el-table-column>
        </el-table>
        <div v-if="selected" class="toolbar">
          <strong>{{selected.label}} · {{selected.period}}</strong>
          <el-select v-model="draft.stage"><el-option v-for="(v,k) in stages" :key="k" :label="v" :value="k" :disabled="selected.paid&&['full','deposit'].includes(k)"/></el-select>
          <el-input v-if="needsReason" v-model="draft.difference_reason" maxlength="1000" placeholder="付款差额原因（必填）"/>
          <el-button type="primary" :disabled="busy||needsReason&&!draft.difference_reason.trim()" @click="save(active,'manual')">确认登记</el-button>
        </div>
      </div>
    </section>
    <IncomingOutstanding v-if="summary" :revision="revision" ref="outstanding" @statement="emit('statement',$event)"/>
  </div>
</template>
<script setup>
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import {ElMessageBox} from 'element-plus'
import api from '@/api'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {matchesSearchFields} from '@/utils/searchMatching'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import IncomingOutstanding from './IncomingOutstanding.vue'
const props=defineProps({admin:Boolean,revision:Number,entries:Array,accounts:Object,keys:Array,summary:Boolean})
const emit=defineEmits(['saved','preview','statement','refresh'])
const automatic=['gz_gf','sh_gf','sz_pa_mobile']
const modules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘'}
const stages={deposit:'定金',mid:'进度款',final:'尾款',full:'全款'}
const states=['已核对','需人工核对','未匹配客户','未匹配结算单元','待录入','已取消','已剔除']
const category=r=>r.excluded?states[6]:r.target?(r.reason?states[1]:states[0]):r.resolution==='已取消核对'?states[5]:!r.fingerprint?states[4]:r.matched_client||r.reason?.includes('结算')?states[3]:states[2]
const sum=(rows,key)=>(rows.reduce((a,r)=>a+Math.round(Number(r[key]||0)*100),0)/100).toFixed(2)
const search=ref(''),keyword=ref(''),state=ref(''),bank=ref(''),kind=ref(''),stage=ref(''),advanced=ref(false),dates=ref(null),page=ref(1),pageSize=ref(20)
const busy=ref(false),error=ref(''),active=ref(null),options=ref(null),selected=ref(null),draft=ref({}),sort=ref('gap'),filter=ref(''),outstanding=ref()
const scope=computed(()=>props.entries.filter(r=>props.keys.includes(r.account)&&(!bank.value||r.account===bank.value)
 &&(!dates.value?.length||r.at&&r.at.slice(0,10)>=dates.value[0]&&r.at.slice(0,10)<=dates.value[1])
 &&(!kind.value||kind.value===r.target?.module)&&(!stage.value||r.target&&stage.value===(r.stage||'full'))
 &&matchesSearchFields([r.payer,r.amount,r.target?.period,r.target?.label,r.target?.clientName,r.reviewer,r.reason,r.serial,r.counterparty],keyword.value)))
const rows=computed(()=>scope.value.filter(r=>state.value?category(r)===state.value:!r.excluded))
watch(rows,()=>{page.value=1;active.value=null})
let timer
function query(){clearTimeout(timer);keyword.value=search.value;page.value=1}
watch(search,v=>{clearTimeout(timer);if(!v)query();else timer=setTimeout(query,400)})
onBeforeUnmount(()=>clearTimeout(timer))
function reset(){bank.value=kind.value=stage.value=state.value=search.value='';dates.value=null;query()}
function load(){outstanding.value?.load()}
function nextLine(r){return Math.min(0,...props.entries.filter(x=>x.image===r.image).map(x=>x.line||0))-1}
const sorted=computed(()=> (options.value||[]).filter(r=>matchesSearchFields([r.label,r.period,r.projectName,r.date],filter.value))
 .sort((a,b)=>Number(a.paid)-Number(b.paid)||(sort.value==='date'?b.date.localeCompare(a.date):sort.value==='ref'?Number(a.references[0]?.gap??Infinity)-Number(b.references[0]?.gap??Infinity):a.gap-b.gap)))
const needsReason=computed(()=>['full','final'].includes(draft.value.stage)&&Number(selected.value?.gap)>0)
const url=r=>['/finance-payment-screenshots',r.account,r.receipt,'incoming',r.image,r.line].join('/')
function start(r){
 active.value=r;options.value=selected.value=null;filter.value=error.value=''
 draft.value={version:r.reviewed_at||'',difference_reason:'',...(!r.fingerprint?{payer:r.payer||'',amount:'',at:''}:{})}
 if(r.fingerprint){
   draft.value.match_name=r.match_name||''
   void lookup()
 }
}
watch(()=>[draft.value.payer,draft.value.amount,draft.value.at,draft.value.match_name],()=>{options.value=selected.value=null})
async function lookup(){
 const r=active.value
 error.value='';busy.value=true;options.value=selected.value=null
 try{
   const request=JSON.stringify(draft.value)
   const data=await api.post(url(r),{...draft.value,action:'options'},{timeout:120000})
   if(active.value===r&&request===JSON.stringify(draft.value))options.value=data
 }catch(e){error.value=getLocalizedErrorMessage(e,'匹配失败')}
 finally{busy.value=false}
}
function choose(r){
 selected.value=r
 draft.value.stage=Number(r.gap)===0?(r.paid?'final':'full'):(r.paid?'mid':'deposit')
 draft.value.difference_reason=''
}
async function save(row,action){
 const manual=action==='manual'
 const data=manual?{...draft.value,signature:selected.value.signature,choice:selected.value.key}:{version:row.reviewed_at||'',choice:action==='review'?row.target.key:null}
 const text=manual?(selected.value.clientName||'')+' · '+selected.value.label+' · '+stages[data.stage]:{exclude:'剔除本行，原图仍保留',restore:'恢复本行到待核对列表',cancel:'撤销这笔进账登记',retry:'按该收款账户的规则重新核对',review:row.target?.label}[action]
 try{await ElMessageBox.confirm([row.payer||data.payer||'原表第 '+row.line+' 行',row.amount||data.amount?'CNY '+(row.amount||data.amount):'',text].join(' · '),'确认核对结果')}catch{return}
 busy.value=true;error.value=''
 try{await api.post(url(row),{...data,action},{timeout:120000});active.value=null;emit('saved')}
 catch(e){error.value=getLocalizedErrorMessage(e,'核对失败，请刷新后重试')}
 finally{busy.value=false}
}
</script>
<style scoped>
.bank{margin:12px 0}
.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:12px 0}
.toolbar>.el-input{width:256px}.toolbar>.el-select{width:184px}
.toolbar>:deep(.el-date-editor){max-width:350px}
.warning{color:var(--el-color-danger)}
section{padding:12px;border:1px solid var(--el-border-color);margin-top:10px}
summary{cursor:pointer}
</style>
