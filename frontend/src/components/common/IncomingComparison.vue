<template>
  <div ref="panel" class="comparison">
    <div class="comparison-heading">
      <strong :title="data.saved&&row?.display_update?updateTip:undefined" :style="data.saved&&row?.display_update?{color:'#00695c'}:undefined">{{row?.display_update?.payer||row?.assigned_client||row?.payer||'客户名待核实'}} · {{data.currency}} {{data.report.amount}} · {{transactionTime}} · {{data.saved?(row?.display_update?'新规则比对 · 原状态保留':'核对时保存的明细'):'当前台账查询结果'}}</strong>
      <IncomingOriginal v-if="row?.image" :row="row" with-results @viewing="$emit('viewing',$event)"/>
    </div>
    <IncomingCurrentMatch :row="row" :status="status" :data="data"/>
    <div class="comparison-heading candidate-counts">
      <el-button v-if="showConfirmed" size="small" plain @click.stop="showConfirmed=''">{{previewBefore?'返回前三推荐':'返回候选'}}</el-button>
      <template v-else>
        <el-tooltip content="包含与其他流水核对成功的候选项目。点击查看关联流水。" placement="top">
          <span tabindex="0"><el-button size="small" type="success" plain :disabled="!automatic.length"
            @click.stop="openReviewed('auto')">候选项目 · 系统已核对（{{automatic.length}}）</el-button></span>
        </el-tooltip>
        <el-button type="primary" :disabled="!manual.length" size="small" plain @click.stop="openReviewed('manual')">候选项目 · 人工已核对（{{manual.length}}）</el-button>
      </template>
    </div>
    <p v-if="data.comparison_day">已按识别日期排列候选。流水时分缺失，无法核实 5 分钟时差。</p>
    <p v-else-if="data.comparison_clock">流水日期缺失，仅比较时间点，需人工确认。</p>
    <p v-if="!data.saved">查询结果仅在当前窗口内复用，可能与原核对数量不同。未改写流水或付款记录。</p>
    <p v-if="data.restricted">仅显示当前权限范围内的项目和数量。</p>
    <p v-if="showConfirmed">{{showConfirmed==='auto'?'系统已成功核对':'人工已核对'}} · 以下项目仅供复核，不会重复入账。</p>
    <template v-else>
    <el-button v-if="data.saved && rankedComparison && !showProofs && active!=='projects'" link type="primary"
      @click.stop="emit('current')">按当前台账查询</el-button>
    <details v-if="showProofs" class="explanation">
      <summary>1225水单新增</summary>
      <p v-for="line in proofDec25.steps" :key="line">{{line}}</p>
    </details>
    <div v-if="rankedComparison" class="recommend-heading">
      <strong>{{preview?'前三推荐':'其他候选'}}</strong>
      <el-button size="small" :aria-expanded="showOthers" @click.stop="showOthers=!showOthers">
        {{showOthers?'返回前三推荐':'其他候选'}}
      </el-button>
    </div>
    <div v-if="preview&&!recommendations.length" class="empty">暂无推荐项目</div>
    <template v-if="!preview">
    <small v-if="rankedComparison">同一结算单元只在最先符合条件的选项卡中列出。</small>
    <nav v-for="group in tabGroups" :key="group.label" :aria-label="group.label" :class="{'proof-tabs':group.keys===proofTabs}">
      <strong v-if="group.keys===proofTabs" class="proof-label">水单</strong>
      <button v-for="key in group.keys" :key="key" type="button" :aria-pressed="active===key"
        :disabled="disabledTab(key)" :title="disabledTab(key)?'此账户未提供客户名':undefined"
        @click="active=key">
        {{group.keys===proofTabs?tabTitle(key).replace(/^水单：/,''):tabTitle(key)}} {{groups[key].length}}
      </button>
    </nav>
    <div class="comparison-search">
      <el-input v-model="keyword" clearable placeholder="搜索客户名、项目名称、订单号、来稿日期"
        @input="scheduleSearch" @keyup.enter.stop="search"/>
      <el-button @click.stop="search">查询</el-button>
    </div>
    <p v-if="withoutPayerName">此账户未提供客户名，灰色选项卡不可用。</p>
    <template v-if="rankedComparison">
      <div v-if="active==='proof_clock'">
        <p>定金、全款、进度款只比较金额数值，不换汇，不要求币种或客户名一致。分别比对水单时间和登记时间，任一组同日且相差不超过 5 分钟即可满足时间条件。缺日期可用登记的付款日期。</p>
        <p v-if="data.saved&&!data.proof_clock">旧记录未保存此项，请按当前台账查询。</p>
        <el-button v-if="data.saved" link type="primary" @click.stop="emit('current')">按当前台账查询</el-button>
        <nav>
          <button v-for="m in ['A','B']" :key="m" type="button" :aria-pressed="clockMode===m" @click="clockMode=m">
            {{m==='A'?'日期＋时间点':'仅时间点（缺日期）'}} {{groups.proof_clock.filter(i=>i.proof.mode===m).length}}
          </button>
        </nav>
        <p v-if="clockMode==='A'">跨日按实际相隔时长从短到长排列，需人工选择。同日三方同额、时差不超过 5 分钟且唯一符合时，2,000 元以内（含）的整百金额仅推荐（B），其他金额可自动核对。</p>
        <p v-else>仅缺少可用日期时比较钟点。三方同额、时差不超过 5 分钟且唯一符合时，2,000 元以内（含）的整百金额需人工选择（C），其他金额仅推荐（B）。</p>
        <p>账户不符、多笔命中、重复或冲突均不自动关联。</p>
      </div>
      <p v-else-if="active.startsWith('proof_')">
        {{active==='proof_direct'?'水单付款户名与流水对方户名相符，可代付。水单或登记时间须与流水同日相差不超过 5 分钟，排除 2,000 元以内（含）的整百金额、多笔命中和重复关联。':active==='proof_exact'?'水单或登记时间须与流水同日相差不超过 5 分钟，仍须排除 2,000 元以内（含）的整百金额、重复关联和多笔命中。':'请核实水单及收款账户，具体原因见各笔。'}}
        <el-button v-if="data.saved" link type="primary" @click.stop="emit('current')">按当前台账查询</el-button>
      </p>
      <p v-else-if="active==='near'">按金额差额从小到大排列。</p>
      <p v-else-if="active==='projects'">
        <template v-if="data.name_threshold">相似度 ≥ 50% 的近似名称仅供人工核对。按相似度从高到低排列，同分时待收金额更接近的优先。</template>
        <template v-else>此记录保存于匹配规则更新前。</template>
        <el-button v-if="data.saved" link type="primary" @click.stop="emit('current')">按当前台账查询</el-button>
      </p>
      <template v-else>
        <p v-if="active==='exact'">同额应收和付款登记合并展示，实际待收同额优先，再按支付方式和日期排列。</p>
        <p v-else-if="active==='combined'">只列客户名和金额符合、日期未符合或待核实的单元。支付方式一致优先，再按建单日期与交易日期的差距排列。</p>
        <p v-else>支付方式一致优先，再按 A 至 F 排列。{{active==='eligible'&&!withoutPayerName?'已排除客户名也符合的单元。':''}}</p>
        <details class="explanation">
          <summary>查看日期规则及同额结算单元的统计范围</summary>
          <p>A 为同额付款登记，B 为同额付款计划。单日相差不超过 5 个自然日，或交易日落在付款区间内。越靠近该日或区间中心越靠前。</p>
          <p>按建单日判断，C 为交易当天，D 为交易日前两个工作日内（不含当天），E 为交易后一个工作日内，F 为早于交易前第二个工作日的订单。工作日按周一至周五计算，区间内的周末也计入。晚于交易后首个工作日的订单不符合建单日期条件。</p>
          <p>应收、待收、项目计费、付款计划或人工登记任一项同币种同金额均可列入。实际待收同额指尚未收取的余额也等于进账金额。排序仅供人工参考。</p>
        </details>
        <p v-if="data.saved&&data.ranked.some(i=>!i.schedule_dates)">旧核对记录未保存付款计划日期，B 规则需再次核对后才能判断。</p>
        <button v-if="['exact','eligible'].includes(active)&&filterKind" type="button" @click="filterKind=''">当前筛选 · {{titles[filterKind]}}（清除筛选）</button>
      </template>
    </template>
    <details v-else-if="active==='payments'||active==='net'" :key="active" class="explanation">
      <summary>{{titles[active]}}与同额单元有什么区别？</summary>
      <p>同额单元按未结清的结算单元计数。应收、待收、项目计费或付款计划等任一金额与进账同币种、同金额，就计入一次。</p>
      <template v-if="active==='payments'">
        <p>同额付款登记按已人工登记的实付记录计数。实付币种和金额与进账一致就列出，已登记全款的项目也可能出现。核对状态按付款登记与流水的关联显示。还需核实客户、账户和付款日期。</p>
        <p>例如，进账 300 元，某项目应收 600 元，已登记实付 300 元，还待收 300 元。两边都会列出这笔业务，数量不能直接相加。</p>
      </template>
      <p v-else>实际待收同额只保留其中剩余待收金额与进账相同的单元。例如，合并单中一张订单计费 300 元，整组仍待收 800 元，进账 300 元时只计入同额单元。</p>
    </details>
    <p v-else>同额按应收、待收、项目计费、付款计划等依据统计。同一单元只计一次。交叉匹配要求同一个结算单元同时符合所选条件。</p>
    <p v-if="rankedComparison&&data.saved&&!data.report.rank_counts">已按当前日期规则对保存的明细重新分组。</p>
    <div v-if="active==='projects'">含已登记全款的项目</div>
    <div v-if="!groups[active].length" class="empty">{{applied?'没有符合搜索条件的记录':data.restricted?'当前权限范围内没有相应明细':'没有符合条件的记录'}}</div>
    </template>
    </template>
    <section v-for="section in (showConfirmed?confirmedSections:preview?recommendations:sections)" :key="section.kind">
      <button v-if="!preview&&clockTab && section.kind!=='match'" type="button" class="clock-toggle"
        :aria-expanded="opened.has(section.kind)" @click="toggleSection(section.kind)">
        {{opened.has(section.kind)?'▼':'▶'}} {{section.label}}（{{section.list.length}}）
      </button>
      <template v-if="preview||!clockTab||section.kind==='match'||opened.has(section.kind)">
      <strong v-if="!preview&&clockTab&&section.kind==='match'">{{section.label}}（{{section.list.length}}）</strong>
    <article v-for="(item,index) in section.entries" :key="[section.tab,item.key,item.payment_id,section.offset+index].join('-')">
      <div v-if="preview" class="recommend-source">{{tabTitle(section.tab)}}<template v-if="section.label"> · {{item.proof.mode==='A'?'日期＋时间点':'仅时间点'}} · {{section.label}}</template></div>
      <div class="unit-title">
        <b>{{section.offset+index+1}}. {{item.clientName}}<span class="primary-names">（主负责人：<template v-for="(name,i) in item.primary_names" :key="i"><template v-if="i">、</template><span
          :class="{'linked-primary':i<item.linked_primary_count}"
          :title="i<item.linked_primary_count?'关联本订单或结算单元的主负责人':undefined"
        >{{name}}</span></template>{{item.primary_names?.length?'':'未确定'}}）</span> · {{item.heading}}</b>
        <button v-if="item.grouped" class="group-number" type="button" :aria-expanded="expanded.has(item)"
          @click="toggle(item)">{{item.groupTitle}}</button>
        <template v-for="number in item.inline" :key="number">
          <span> · </span>
          <IncomingOrderNumber :number="number" :order="orderFor(item,number)" @expand="resolveOrder(item,number)" @price="openPrice(item,number)"/>
        </template>
      </div>
      <div v-if="item.grouped&&expanded.has(item)" class="orders">
        <div v-for="number in item.numbers" :key="number">
          <IncomingOrderNumber :number="number" :order="orderFor(item,number)" @expand="resolveOrder(item,number)" @price="openPrice(item,number)"/>
        </div>
      </div>
      <div v-if="section.tab==='projects'&&item.candidate_name" :class="(item.name_manual_only||item.name_basis?.includes('星号位置匹配'))?'warn':'ok'">
        {{item.candidate_name}} · {{candidateBasis(row,item)}}
        <strong v-if="item.name_manual_only||item.name_basis?.includes('星号位置匹配')"> · 仅供人工核对</strong>
      </div>
      <div v-else-if="!section.clock&&item.names.length" :class="item.manual_basis||item.short_name_match||item.payer_unverified||item.masked_match||item.contact_match?'warn':'ok'">
        候选客户名 {{item.names.join('、')}}
        <strong v-if="item.manual_basis||item.short_name_match||item.payer_unverified||item.masked_match||item.contact_match">
          <template v-if="item.payer_unverified"> · 户名待核实</template>
          <template v-if="item.manual_basis"> · {{item.manual_basis}}</template>
          <template v-if="item.contact_match"> · 联系人匹配</template>
          <template v-if="item.masked_match&&!item.contact_only"> · 星号位置匹配（{{item.short_name_match?'客户简称':'客户全称'}}）</template>
          <template v-else-if="item.short_name_match"> · 简称一致</template>
          <template v-if="item.manual_basis||item.short_name_match||item.payer_unverified||item.masked_match||item.contact_only"> · 仅供人工核对</template>
        </strong>
      </div>
      <div>账期 {{item.period||'—'}} · <span class="date-help" title="系统实际创建项目的时间">建单 {{item.created?formatBusinessDateTime(item.created):'—'}}</span></div>
      <div v-if="item.proof?.time_notice" class="warn">{{item.proof.time_notice}}</div>
      <div v-if="item.proof?.review_labels?.length" class="warn">水单提取结果待复核 · {{item.proof.review_labels.join('、')}}</div>
      <template v-if="section.clock">
        <strong v-if="!showConfirmed&&item.proof.recommended&&!row?.target" class="warn">系统已推荐，待人工确认（B）</strong>
        <div>水单 {{item.proof.image}} · 第 {{item.proof.number}} 笔 · {{item.proof.registered_used?'登记时间 ':''}}{{item.proof.day||'无日期'}}{{item.proof.manual&&!item.proof.registered_used?'（登记日期）':''}} {{item.proof.clock}} · {{item.proof.currency||'币种未识别'}} {{item.proof.amount}}</div>
        <div>与流水相差 {{proofGapLabel(item.proof.gap)}}{{item.proof.cross_day?'（跨日）':''}} · 登记金额差 {{item.proof.delta}}</div>
        <div v-if="item.proof.issues.length" class="warn">{{item.proof.issues.join(' · ')}}</div>
      </template>
      <template v-else-if="item.proof&&section.tab.startsWith('proof_')">
        <div v-if="item.proof.number">水单 {{item.proof.image}} · 第 {{item.proof.number}} 笔 · {{item.proof.name||'户名未识别'}} · {{item.proof.currency}} {{item.proof.amount}} · {{item.proof.at?formatBusinessDateTime(item.proof.at):item.proof.registered_used?'水单时间不完整':item.proof.day||'时间待核实'}}</div>
        <div v-if="item.proof.gap!=null">与流水相差 {{proofGapLabel(item.proof.gap)}}</div>
        <div v-else-if="item.reviewDateHint">{{item.reviewDateHint}}</div>
        <div v-if="item.proof.issues.length" class="warn">{{item.proof.issues.join(' · ')}}</div>
        <div v-else-if="item.proof.group==='proof_direct'" class="ok">水单与流水户名、金额、日期和时间符合</div>
        <div v-else class="ok">客户名、金额、日期和时间符合</div>
        <div v-if="item.proof.name_basis">户名依据 · {{ item.proof.name_basis }}</div>
      </template>
      <template v-if="item.date_status&&!item.registration_only">
        <div>{{item.method||'未填收款账户'}} · {{item.stage_label}} · {{item.currency||data.currency}} {{item.amount}}</div>
        <div>
          <span class="date-help" title="价格与付款窗口中填写的付款日期或付款区间">登记日期 {{item.start_date||'—'}}{{item.end_date&&item.start_date!==item.end_date?' 至 '+item.end_date:''}}</span>
          <template v-if="!section.clock"> · <span v-if="item.date_status==='same_day'" class="date-help" title="登记的付款日期与这笔流水的交易日期相同，仅比较日期，不比较具体时间">同日</span><template v-else>{{titles[item.date_status]}}</template></template>
        </div>
        <div v-if="item.date_hint">{{item.distance!=null?'A · ':''}}{{item.date_hint}}</div>
      </template>
      <template v-else-if="item.balances">
        <div v-for="balance in item.balances" :key="balance.currency">
          {{balance.currency}} · 应收 {{balance.amount??'—'}} · 已收 {{balance.received??'—'}} · 待收 {{balance.remaining??'—'}}
        </div>
      </template>
      <template v-else-if="!item.registration_only">
        <div>比对依据 {{item.basis}} · {{data.currency}} {{item.reference}} · 相差 {{item.gap}}</div>
        <div :class="item.net_exact?'ok':'warn'">实际待收 {{data.currency}} {{item.remaining}} · {{item.net_exact?'待收同额':'待收不同额'}}</div>
        <div v-if="!rankedComparison&&data.report.dates">截止 {{data.report.dates.cutoff}} · {{item.eligible==null?'日期待核实':item.eligible?'来单及建单日期符合':'来单或建单日期过晚'}}</div>
      </template>
      <template v-if="showConfirmed">
        <div v-for="(source,i) in item.review_links?.length?item.review_links:[null]" :key="i" class="review-source">
          <strong :class="source?.same?'ok':'warn'">{{reviewRelation(source)}}</strong>
          <span>{{source?.status||item.review_status}}</span>
          <template v-if="source?.image">
            <span>{{source.method}} · {{source.at?(source.date_only?source.at.slice(0,10):formatBusinessDateTime(source.at)):'交易时间待核实'}} · {{source.payer||'户名待核实'}} · {{source.currency}} {{source.amount}}</span>
            <IncomingOriginal :row="source" label="查看关联流水截图" with-results @viewing="$emit('viewing',$event)"/>
          </template>
        </div>
      </template>
      <div v-else-if="item.review_status&&!item.registrations" :class="reviewClass(item.review_status)">{{item.review_status}}</div>
      <template v-if="item.registrations">
        <div v-if="item.registration_only">比对依据 · 同额付款登记 {{data.currency}} {{item.amount}}</div>
        <div><strong>{{item.rule?'日期符合 '+item.rule:'日期未符合或待核实'}}</strong> · {{item.difference}}</div>
        <div v-if="!item.registrations.length">未找到同额付款登记，支付方式待核实</div>
        <div v-for="p in item.registrations" :key="p.payment_id">
          <span v-if="p.review_status" :class="reviewClass(p.review_status)">{{p.review_status}}</span>
          <span :class="p.method_same?'ok':'warn'">{{p.method_hint}}</span> · {{p.stage_label}} · {{p.distance!=null?'A · ':''}}{{p.date_hint}}
        </div>
        <div v-for="hint in item.plan_hints" :key="hint">{{hint}}</div>
      </template>
      <div v-if="onCandidate&&!showConfirmed&&!confirmedCandidate(item)" class="match-action">
        <el-button type="primary" size="small" @click.stop="confirmCandidate(item)">确认关联</el-button>
      </div>
    </article>
    <el-pagination v-if="!showConfirmed&&!preview&&section.list.length" :current-page="section.page" v-model:page-size="pageSize"
      :total="section.list.length" :page-sizes="[10,20,50]" :pager-count="5" :teleported="false"
      size="small" layout="total, sizes, prev, pager, next" @update:current-page="p=>setPage(section.kind,p)" @size-change="page=1"/>
      </template>
    </section>
    <el-pagination v-if="showConfirmed&&confirmed.length>10" v-model:current-page="confirmedPage"
      v-model:page-size="confirmedSize" :total="confirmed.length" :page-sizes="[10,20,50]"
      size="small" layout="total, sizes, prev, pager, next" @size-change="confirmedPage=1"/>
  </div>
</template>
<script setup>
import {updateTip,partialTransactionTime} from '@/utils/incomingOcr'
import {confirmedCandidate,confirmedComparisons,reviewRelation} from '@/utils/incomingComparisonGroups.js'
import {computed,ref,watch,reactive,onBeforeUnmount} from 'vue'
import {ElMessage} from 'element-plus'
import IncomingOrderNumber from './IncomingOrderNumber.vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
import IncomingCurrentMatch from './IncomingCurrentMatch.vue'
import IncomingOriginal from './IncomingOriginal.vue'
import {proofDec25} from '@/utils/paymentProofHelp'
import {topComparisonCandidates,candidateBasis,matchesComparison,rankedComparisonGroups,rankedComparisonTabs,comparisonTitles,disabledComparisonTab,clockSections,proofGapLabel,proofTabs,regularTabs,hasProofTabs,firstComparisonTab} from '@/utils/incomingComparisonGroups.js'
import {accountsWithoutPayerName} from '@/utils/incomingAccounts'
const emit=defineEmits(['viewing','price','current'])
const props=defineProps({data:{type:Object,required:true},row:Object,status:String,kind:{type:String,required:true},onCandidate:Function,loadOrders:Function})
const transactionTime=computed(()=>{
  const at=props.row?.at
  if(!at)return partialTransactionTime(props.row,props.data)||'交易时间待核实'
  if(props.row.date_only||at.length===10)return at.slice(0,10)+'（时间待核实）'
  const value=formatBusinessDateTime(at)
  return value==='-'?'交易时间待核实':value
})
const rankedComparison=computed(()=>Array.isArray(props.data.ranked))
const withoutPayerName=computed(()=>accountsWithoutPayerName.includes(props.row?.account))
const disabledTab=key=>disabledComparisonTab(props.row?.account,key)
const showOthers=ref(false)
const showConfirmed=ref(''),confirmedPage=ref(1),confirmedSize=ref(10)
const relatedToRow=item=>item.review_links?.some(link=>link.same===true)||
  (item.payment_id&&item.payment_id===props.row?.registered_link?.payment_id)
const reviewed=computed(()=>confirmedComparisons(props.data)
  .sort((a,b)=>Number(!!relatedToRow(b))-Number(!!relatedToRow(a))))
const automatic=computed(()=>reviewed.value.filter(i=>i.review_status==='系统已成功核对'))
const manual=computed(()=>reviewed.value.filter(i=>i.review_status!=='系统已成功核对'))
const confirmed=computed(()=>showConfirmed.value==='manual'?manual.value:automatic.value)
const previewBefore=computed(()=>rankedComparison.value&&!showOthers.value)
function openReviewed(kind){confirmedPage.value=1;showConfirmed.value=kind}
watch(()=>props.data,()=>{showConfirmed.value='';confirmedPage.value=1})
const confirmedSections=computed(()=>{
  const start=(confirmedPage.value-1)*confirmedSize.value
  return confirmed.value.slice(start,start+confirmedSize.value).map((item,i)=>({
    kind:'confirmed-'+(start+i),tab:item.proof?.group||'confirmed',clock:!!item.proof?.mode,
    offset:start+i,entries:[describe(item)]
  }))
})
const preview=computed(()=>!showConfirmed.value&&rankedComparison.value&&!showOthers.value)
const active=ref(props.kind),filterKind=ref('')
const showProofs=computed(()=>hasProofTabs(props.data))
watch([()=>props.kind,rankedComparison,withoutPayerName,showProofs],([kind,enabled])=>{
  if(kind==='proof_time')kind=props.data.proof_clock?.length?'proof_clock':'proof_review'
  if(enabled&&!showProofs.value&&proofTabs.includes(kind))kind=firstComparisonTab(props.data,props.row?.account)
  if(disabledTab(kind))kind='eligible'
  filterKind.value=enabled&&!rankedComparisonTabs.includes(kind)?kind:''
  active.value=filterKind.value?'exact':kind
},{immediate:true})
function tabTitle(key){
  return (rankedComparison.value&&comparisonTitles[key])||titles[key]
}
function reviewClass(status){
  if(status.includes('存疑'))return 'review-doubt'
  return status.includes('待')?'warn':'ok'
}
const titles={exact:'同额单元',net:'实际待收同额',payments:'同额付款登记',near:'近似金额',projects:'客户名候选项目',project_dates:'来单及建单日期符合',
  combined:'客户名＋金额',combined_date:'客户名＋金额＋日期',eligible:'金额＋项目日期符合',late:'项目日期过晚',missing_unit:'项目日期待核实',
  payment_dates:'同日或区间内',same_day:'同日',in_range:'付款区间内',within_five:'相差 1 至 5 天',overdue:'相差超过 5 天',
  outside_range:'付款区间外',missing:'登记日期待核实',unknown:'交易日期待核实'}
const keyword=ref(''),applied=ref(''),extraOrders=ref(null)
let timer,searchSeq=0
function scheduleSearch(value){
  clearTimeout(timer)
  searchSeq++
  if(!value)return search()
  timer=setTimeout(search,400)
}
async function search(){
  clearTimeout(timer)
  const seq=++searchSeq
  const value=keyword.value.trim()
  if(value&&props.data.saved&&props.loadOrders&&!extraOrders.value){
    const incomplete=['exact','near','projects','payments','proof_clock'].some(key=>props.data[key]?.some(item=>
      [item.orderNo,...(item.orders||[])].some(n=>n&&!props.data.order_details?.[item.module]?.[item.client]?.[n]?.date)))
    if(incomplete){
      try{
        const orders=await props.loadOrders()
        if(seq!==searchSeq)return
        extraOrders.value=orders
      }catch{
        if(seq!==searchSeq)return
        ElMessage.warning('部分旧订单资料未加载，仅搜索已保存的字段')
      }
    }
  }
  applied.value=value
  page.value=1
  if(panel.value)panel.value.scrollTop=0
}
onBeforeUnmount(()=>{clearTimeout(timer);searchSeq++})
const groups=computed(()=>{
  const result=allGroups.value
  if(!applied.value)return result
  const orders=extraOrders.value||props.data.order_details
  return Object.fromEntries(Object.entries(result).map(([key,list])=>
    [key,list.filter(item=>matchesComparison(item,orders,applied.value))]))
})
const rankedGroups=computed(()=>rankedComparisonGroups(props.data,props.row?.at||props.data.comparison_day,props.row?.account))
const recommendations=computed(()=>topComparisonCandidates(rankedGroups.value,props.row?.account)
  .map(({tab,item,label},offset)=>({
    kind:tab+'-'+offset,tab,clock:tab==='proof_clock',label,offset,entries:[describe(item)]
  })))
const allGroups=computed(()=>{
  if(rankedComparison.value){
    const result={...rankedGroups.value}
    const kind=filterKind.value
    if(kind)for(const tab of ['exact','eligible'])result[tab]=result[tab].filter(i=>{
      if(kind==='net')return i.net_exact
      if(kind==='project_dates')return i.eligible===true
      if(kind==='late')return i.eligible===false
      if(kind==='missing_unit')return i.eligible==null&&!i.registration_only
      return i.registrations.some(p=>kind==='payments'||(kind==='payment_dates'
        ?['same_day','in_range'].includes(p.date_status):p.date_status===kind))
    })
    return result
  }
  const [payments,near,projects,visible]=['payments','near','projects','exact'].map(key=>
    (props.data[key]||[]).filter(i=>!confirmedCandidate(i)))
  const net=visible.filter(i=>i.net_exact)
  const exact=net.concat(visible.filter(i=>!i.net_exact))
  const combined=exact.filter(i=>i.names.length)
  const result={exact,payments,near,projects,combined,combined_date:combined.filter(i=>i.eligible),
    net,eligible:exact.filter(i=>i.eligible),late:exact.filter(i=>i.eligible===false),
    missing_unit:exact.filter(i=>i.eligible==null),payment_dates:payments.filter(i=>['same_day','in_range'].includes(i.date_status))}
  for(const key of ['within_five','overdue','outside_range','missing'])result[key]=payments.filter(i=>i.date_status===key)
  return result
})
watch(filterKind,kind=>{
  if(kind&&!allGroups.value.exact.length&&allGroups.value.eligible.length)active.value='eligible'
},{immediate:true})
const tabs=computed(()=>rankedComparison.value?regularTabs:[...new Set([
  ...(props.data.report.dates?['combined_date','combined','eligible']:['combined']),
  'exact','net','payments','near','projects',props.kind])])
const tabGroups=computed(()=>[
  ...(showProofs.value?[{label:'水单核对',keys:proofTabs}]:[]),
  {label:'项目与付款登记',keys:tabs.value}
])
const page=ref(1)
const panel=ref(null)
const pageSize=ref(10)
watch([page,pageSize,active,preview,showConfirmed,confirmedPage,confirmedSize],()=>{if(panel.value)panel.value.scrollTop=0},{flush:'post'})
watch([active,filterKind,()=>props.data],()=>page.value=1)
const expanded=reactive(new Set())
function toggle(item){if(!expanded.delete(item))expanded.add(item)}
function orderFor(item,number){
  return (extraOrders.value||props.data.order_details)?.[item.module]?.[item.client]?.[number]||
    (!item.grouped&&number===item.orderNo?{name:item.projectName}:null)
}
async function resolveOrder(item,number,price=false){
  const order=orderFor(item,number)
  if((price?order?.id:order?.name)||!props.data.saved||!props.loadOrders)return order
  try{
    extraOrders.value=await props.loadOrders()
    return orderFor(item,number)
  }catch(e){
    if(!price)ElMessage.warning('订单资料加载失败，请刷新后重试')
  }
}
async function openPrice(item,number){
  const order=await resolveOrder(item,number,true)
  if(!order?.id)return ElMessage.warning('未找到该订单的价格资料，请刷新后重试')
  emit('price',{id:order.id,module:item.module,order_no:number})
}
function confirmCandidate(item){
  props.onCandidate({...item,orderFor:number=>orderFor(item,number),
    resolveOrder:number=>resolveOrder(item,number),openPrice:number=>openPrice(item,number)})
}
function describe(item){
  // 历史明细的标题由项目类型、结算名称和代表订单号拼成。
  const label=item.label||''
  const number=item.orderNo
  const suffix=' · '+number
  const title=number&&label.endsWith(suffix)?label.slice(0,-suffix.length):label
  const numbers=[...new Set([...(item.orders||[]),number].filter(Boolean))]
  const [type,...rest]=title.split(' · ')
  const grouped=/^(多单合并|对账单|特殊结算)/.test(rest[0]||title)||numbers.length>1
  const heading=grouped||numbers.length?type:label
  const groupTitle=rest.join(' · ')||'订单明细'
  return {...item,heading,groupTitle,grouped,numbers,inline:grouped?[]:numbers}
}
const rows=computed(()=>{
  const list=groups.value[active.value].map(describe)
  const singles=new Map()
  const scope=item=>JSON.stringify([item.client,item.module])
  for(const item of list){
    if(item.grouped||!item.client||!item.module)continue
    const key=scope(item)
    if(!singles.has(key))singles.set(key,new Set())
    for(const n of item.numbers)singles.get(key).add(n)
  }
  for(const item of list){
    if(item.grouped&&item.groupTitle.startsWith('多单合并'))
      item.inline=[...(singles.get(scope(item))||[])].filter(n=>!item.numbers.includes(n))
  }
  return list
})
watch([rows,page,pageSize],()=>expanded.clear())
const clockTab=computed(()=>!showConfirmed.value&&active.value==='proof_clock')
const clockMode=ref('A'),opened=reactive(new Set()),pages=ref({})
watch([active,()=>props.data,applied],()=>{
  opened.clear()
  const hits=groups.value.proof_clock||[]
  clockMode.value=hits.find(i=>i.proof.recommended)?.proof.mode||(hits.length&&!hits.some(i=>i.proof.mode==='A')?'B':'A')
},{immediate:true})
watch([clockMode,active,()=>props.data,applied],()=>{pages.value={};opened.clear()})
watch(pageSize,()=>{pages.value={}})
function toggleSection(kind){if(!opened.delete(kind))opened.add(kind)}
function setPage(kind,p){if(clockTab.value)pages.value[kind]=p;else page.value=p}
const sections=computed(()=>{
  const sets=clockTab.value?clockSections(rows.value,clockMode.value):[{kind:active.value,list:rows.value}]
  return sets.map(section=>{
    const current=clockTab.value?pages.value[section.kind]||1:page.value
    const offset=(current-1)*pageSize.value
    return {...section,tab:active.value,clock:clockTab.value,page:current,offset,entries:section.list.slice(offset,offset+pageSize.value)}
  })
})
</script>
<style scoped>
.review-source{display:flex;align-items:center;gap:6px 12px;flex-wrap:wrap;margin-top:6px}
.recommend-heading{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:10px 0}
.recommend-source{color:#245688;font-size:13px;margin-bottom:3px}
.date-help{cursor:help}
.comparison{height:100%;overflow:auto;overflow-wrap:anywhere;line-height:1.6}
.clock-toggle{display:block;width:100%;text-align:left;background:#f1f5f9;color:#26384f;border:0;padding:9px 12px;margin:6px 0;cursor:pointer;font-weight:600}
.comparison-search{display:flex;align-items:center;gap:8px;margin:8px 0}
.candidate-counts{margin-bottom:10px}
.comparison-heading strong{overflow-wrap:anywhere}
.comparison-heading{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.comparison-heading>.el-button{margin-right:auto}
.proof-tabs{padding-bottom:10px;border-bottom:1px solid var(--el-border-color-lighter)}
.proof-label{align-self:center;margin-right:2px;white-space:nowrap}
nav{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
summary{cursor:pointer;color:var(--el-color-primary)}
.unit-title{font-weight:600}
.linked-primary{color:#00695c;background:#e5f6f2;border-radius:3px;padding:1px 3px}
.group-number{border:0;background:none;font:inherit;color:inherit;cursor:pointer;padding:0}
.group-number::before{content:' · ▸ '}
.group-number[aria-expanded=true]::before{content:' · ▾ '}
.group-number:hover{text-decoration:underline}
.orders,.explanation{margin-bottom:8px}
.orders{padding-left:1.2em}
.explanation p{margin:6px 0}
.match-action{text-align:right}
.el-pagination{position:sticky;bottom:0;flex-wrap:wrap;gap:4px;background:var(--el-bg-color);padding:8px 0}
nav button{cursor:pointer;border:1px solid var(--el-border-color);background:white;color:inherit;padding:5px 8px;border-radius:4px}
nav button[aria-pressed=true]{background:var(--el-color-primary);color:white}
nav button:disabled{cursor:not-allowed;background:#f1f5f9;color:#64748b;border-color:#e2e8f0}
.match-action .el-button{color:#fff;background:#334155;border-color:#334155}
.match-action .el-button:hover,.match-action .el-button:focus-visible{background:#1e3a5f;border-color:#1e3a5f}
.match-action .el-button:active{background:#0f172a;border-color:#0f172a}
article,.empty{padding:10px 0;border-top:1px solid var(--el-border-color-lighter)}
.review-doubt{color:var(--el-color-danger)}.ok{color:var(--el-color-success)}.warn{color:var(--el-color-warning)}
</style>
