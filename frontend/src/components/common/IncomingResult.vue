<template>
  <details v-bind="$attrs" class="incoming-result" @toggle.self="expanded=$event.target.open">
          <summary>
            <span class="status-line">
              <b :class="{warning:manualStates.includes(status)||row.recheck_conflict}">{{status}}</b>
              <span v-if="reviewActions[status]" class="review-action">{{reviewActions[status]}}</span>
              <IncomingComparisonLink v-if="row.receipt && row.image && !row.archived_override && (row.target || row.amount_comparison || row.comparison_ref || onCandidate)" shortcut :item="manualEntry"/>
            </span>
            <span v-if="row.display_update" :title="updateTip" style="color:#00695c;font-weight:600">新规则比对 · 原状态保留</span>
            <span class="payer-result">{{incomingPayerSummary(row)}}</span>
            <span v-for="notice in row.match_details?.filter(line=>line?.startsWith?.('时间可能存在差异'))" :key="notice" class="warning">{{notice}}</span>
            <span v-if="reviewStateKeys(row,status,kind).has(registrationState)" class="registration-result">
              {{registrationState}} · {{row.registered_link?'已关联原付款，未重复入账':row.reason}}
            </span>
          </summary>
        <IncomingBreakdown :row="row" :interactive="expanded">
          <template #query><slot name="query"/></template>
        </IncomingBreakdown>
        <details v-if="assignmentHints[kind]" :key="kind"><summary>{{kind}} · 说明</summary>{{assignmentHints[kind]}}</details>
        <slot name="delivery"/>
        <div v-if="row.target?.possible_deposit_refund" class="warning">
          <el-tag type="danger" size="small">可能需退定金</el-tag>
          已收定金 {{currency(row)}} {{displayMoney(row.target,row.target.deposit_amount)}}，本次已收全款
        </div>
        <slot name="extractions"/>
        <details v-if="row.target || row.registered_link || row.duplicate_payment || row.reviewer || row.match_note || (summary && row.removed_target)" class="match-details">
          <summary><strong>关联与匹配明细</strong></summary>
          <div v-if="summary&&row.removed_target&&!row.target">原匹配 · {{row.removed_target.clientName}} {{row.removed_target.label}} {{stageLabel(row)}}</div>
          <DispatchCycle v-if="row.target?.dispatch_cycle" :cycle="row.target.dispatch_cycle"/>
          <div v-if="row.target">{{row.target.clientName}} · {{row.target.label}} · {{row.target.period}} · {{stageLabel(row)}}</div>
          <div v-if="row.target?.match_basis">{{basisText(row.target)}}</div>
          <IncomingMissingProjects :projects="row.target?.missing_projects"/>
          <div v-if="row.duplicate_payment">原匹配 · {{row.duplicate_payment.label}} · {{row.duplicate_payment.period}} · {{stageLabel(row.duplicate_payment)}}</div>
          <div v-if="row.registered_link">已关联原付款 {{row.registered_link.currency}} {{displayMoney(row,row.registered_link.amount)}} · {{paymentDate(row.registered_link)}}</div>
          <div v-if="row.registered_link?.conversion">{{conversionText(row.registered_link,row)}}</div>
          <div v-if="row.reviewer">{{actionLabel(row)}} · {{row.reviewer}} · {{formatBusinessDateTime(row.reviewed_at)}}</div>
          <div v-else-if="row.target">{{manualStates.includes(status)?status:'系统自动核对'}}</div>
          <div v-if="row.match_note" class="match-note">匹配说明：{{row.match_note}}</div>
        </details>
        <div v-if="row.target&&row.duplicate_detected_at" class="warning">重复流水，已保留原付款 · {{formatBusinessDateTime(row.duplicate_detected_at)}}</div>
        <slot name="candidates"/>
        <details v-if="row.history?.length"><summary>核对历史</summary>
          <div v-for="(r,i) in row.history" :key="i">
            {{(r.target||r.removed_target)?.label}} {{(r.target||r.removed_target)?.period}} {{r.target||r.removed_target?stageLabel(r):''}} {{r.amount?currency(r)+' '+r.amount:''}} {{actionLabel(r)}} {{r.reviewer}} {{r.difference_reason}} {{r.reviewed_at||r.processed_at?formatBusinessDateTime(r.reviewed_at||r.processed_at):''}}
            <IncomingBreakdown :row="{...r,account:r.account||row.account}"/>

            <span v-if="r.match_note" class="match-note">匹配说明：{{r.match_note}}</span>
            <span v-if="r.target?.possible_deposit_refund" class="warning">{{refundMessage(r.target)}}</span>
            <IncomingPartyDetails :row="r"/>
            <span v-if="r.registered_link?.conversion">{{r.registered_link.currency}} {{displayMoney(r,r.registered_link.amount)}} · {{conversionText(r.registered_link,r)}}</span>
          </div>
        </details>
        <slot/>
  </details>
  <IncomingComparisonWindow v-if="entry" :entry="entry"/>
  <!-- 标题上的人工核对入口在明细折叠时也能打开，价格窗口不能随明细延迟挂载。 -->
  <component v-if="price" :is="price.component" :key="price.key" :ref="price.bindEditor"
    v-bind="price.options"/>
</template>
<script setup>
import {updateTip} from '@/utils/incomingOcr'
import {incomingPayerSummary} from '@/utils/incomingMatchDetails'
import {reviewActions,manualStates,registrationState,reviewStateKeys,assignmentHints} from '@/utils/incomingReviewKinds'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {useIncomingComparison} from './useIncomingComparison'
import IncomingComparisonWindow from './IncomingComparisonWindow.vue'
import IncomingComparisonLink from './IncomingComparisonLink.vue'
import IncomingBreakdown from './IncomingBreakdown.vue'
import IncomingMissingProjects from './IncomingMissingProjects.vue'
import IncomingPartyDetails from './IncomingPartyDetails.vue'
import DispatchCycle from './DispatchCycle.vue'
import {ref} from 'vue'
import {actionLabel,basisText,conversionText,currency,displayMoney,paymentDate,refundMessage,stageLabel} from '@/utils/incomingResultText'
defineOptions({inheritAttrs:false})
const expanded=ref(false)
const props=defineProps({row:{type:Object,required:true},kind:String,status:String,summary:Boolean,onCandidate:Function})
const manualEntry={text:'人工进账核对',detail:'combined_date'}
const {price,entry}=useIncomingComparison(props)
</script>
<style scoped>
.review-action{font-weight:400;font-size:13px;color:var(--el-text-color-regular)}
.incoming-result:not([open])>summary>.status-line{white-space:normal;overflow:visible}
.status-line{display:flex;align-items:center;flex-wrap:wrap;gap:4px 8px}
.incoming-result>summary{display:grid;grid-template-columns:.85em minmax(0,1fr);gap:0 .25em;align-items:baseline}
.incoming-result>summary::before{content:'▶';font-size:.8em}
.incoming-result[open]>summary::before{content:'▼'}
.incoming-result>summary>*{grid-column:2;min-width:0}
.incoming-result:not([open])>summary>*{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.incoming-result .payer-result,.registration-result{font-size:13px;font-weight:400;color:var(--el-text-color-regular)}
.incoming-result .match-step{display:block;overflow-wrap:anywhere}
.incoming-result[open]>summary{margin-bottom:4px}
.incoming-result[open]>summary>.payer-result{display:none}
.match-note{display:block;white-space:pre-wrap;overflow-wrap:anywhere}
.match-details{margin-block:6px;overflow-wrap:anywhere}
.warning{color:var(--el-color-danger)}
summary{cursor:pointer}
</style>
