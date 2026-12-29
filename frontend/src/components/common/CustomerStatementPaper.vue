<template>
  <article class="statement-paper" data-native-table-scroll>
    <div v-if="statement.settlement_mode_notices?.length" class="statement-settlement-mode-notice" role="alert"><strong>结算模式已变更：本对账单未相应调整，需要重新生成对账单。</strong><p v-for="(notice,index) in statement.settlement_mode_notices" :key="index">{{notice.message}}</p></div>
    <el-alert v-if="statement.private_settings_available===false" class="statement-ui statement-material-notice" type="warning" :closable="false" title="当前版本未加载正式印章及账户资料" description="该版本可能由本地环境生成。请从正式OA核对当前对账单后导出；历史快照保留生成时的内容。" />
    <img v-if="statement.logo_image" :src="statement.logo_image" alt="公司Logo" class="statement-logo" />
    <h2><StatementEditableCell v-if="editable" v-model="statement.company" label="公司抬头" /><template v-else>{{statement.company}}</template></h2><h3><StatementEditableCell v-if="editable" v-model="statement.title" label="对账单标题" /><template v-else>{{statementTitle(statement)}}</template></h3>
    <div class="statement-meta" :class="{'statement-meta--editable':editable}">
      <div class="statement-meta-customer">
        <span v-if="statement.client_name_mode!=='hidden'">客户：<StatementEditableCell v-if="editable" v-model="statement.client_name" label="客户名称" /><template v-else>{{statement.client_name}}</template></span>
        <span v-if="statement.sub_client_name">子客户：{{statement.sub_client_name}}</span>
      </div>
      <div class="statement-meta-billing">
        <span v-if="statement.statement_number&&columnVisible('statement_number')">对账单编号：{{statement.statement_number}}</span>
        <span v-if="columnVisible('billing_month')||columnVisible('tax_label')"><template v-if="columnVisible('billing_month')">账单月份：<StatementEditableCell v-if="editable" :model-value="statementMonthLabel(statement)" label="账单月份显示文案" @update:model-value="statement.month=$event" /><template v-else>{{statementMonthLabel(statement)}}</template></template><template v-if="columnVisible('tax_label')">　<select v-if="editable" v-model="statement.tax_included" aria-label="金额口径标签"><option :value="false">不含税</option><option :value="true">含税</option></select><template v-else>{{statementTaxLabel(statement)}}</template></template></span>
      </div>
    </div>
    <template v-if="!columnVisible('project_name')">
      <FinancePageSplitHint v-for="(row,index) in statement.rows" :key="index" :row="row" with-order-no />
    </template>
    <div class="statement-table-wrap"><table class="statement-table">
      <colgroup><col v-if="interactive" style="width:48px" /><col v-if="hasOrigin" :style="{width:columnWidth(24)}" /><col v-if="hasCustomerOrder" :style="{width:columnWidth(24)}" /><col v-for="(weight,key) in visibleColumnWeights" :key="key" :style="{width:columnWidth(weight)}" /></colgroup>
      <thead><tr><th v-if="interactive" class="statement-ui">选择</th><th v-if="hasOrigin">原客户</th><th v-if="hasCustomerOrder">客户单号</th><th v-show="columnVisible('sequence')">序号</th><th v-show="columnVisible('received_date')" class="statement-date">{{dateHeading}}</th><th v-if="statement.student_statement">学生姓名</th><th v-show="columnVisible('project_name')">{{statement.module==='recruitment'?'职位名称':'项目名称'}}</th><th v-if="statement.student_statement">文件类型</th><th v-show="columnVisible('language_pair')">{{{interpretation:'口译方向',annotation:'收费类型',recruitment:'职位／服务费类型', development:'服务内容'}[statement.module]||'翻译方向'}}</th><th v-show="columnVisible('workload')">{{workloadHeading}}</th><th v-if="showUnitPrice" v-show="columnVisible('unit_price')">单价</th><th v-show="columnVisible('subtotal')">{{showUnitPrice?'小计':'固定价格'}}</th><th v-if="showSubClient">子客户名称</th><th v-show="columnVisible('remarks')">备注</th></tr></thead>
      <tbody>
        <template v-for="(row,index) in displayRows" :key="row._row_id||row.line_id">
        <tr v-if="row.price_summary" class="statement-price-summary" @click.stop @dblclick.stop>
          <td v-if="interactive" class="statement-ui"></td>
          <td v-if="summaryColumns.before" class="statement-price-label" :colspan="summaryColumns.before">{{row.price_label}}</td>
          <td class="statement-price-value"><span v-if="!summaryColumns.before">{{row.price_label}}　</span>{{summaryAmount(row)}}</td>
          <td v-if="summaryColumns.after" :colspan="summaryColumns.after"></td>
        </tr>
        <tr v-else :draggable="interactive&&canWrite" :class="{'statement-reference':row.counted_in_total===false&&!row.price_detail}" @dragstart="startTaskDrag($event,row)" @dblclick="interactive&&canEdit&&emit('edit',row)">
          <td v-if="interactive" class="statement-ui"><button v-if="canWrite" type="button" class="statement-task-handle" :aria-label="`拖动项目 ${row.order_no}`" title="拖到另一份对账单" @pointerdown.prevent.stop="emit('task-pointer',$event,row.task_ids)">⠿</button><el-checkbox :model-value="row.task_ids.every(id=>selected.includes(id))" :disabled="!canWrite" :aria-label="`选择项目 ${row.order_no}`" @change="emit('select',row.task_ids,$event)" /></td>
          <td v-if="hasOrigin">{{row.origin_client_name||statement.client_name}}</td>
          <template v-if="editable&&!row.direction_parent_summary&&!row.ordinary_parent_reference">
            <td v-if="hasCustomerOrder"><StatementEditableCell v-model="row.customer_order_no" :label="`${row.order_no} 客户单号`" /></td>
            <td v-show="columnVisible('sequence')" class="statement-row-number">{{rowNumbers[index]}}</td>
            <td v-show="columnVisible('received_date')" v-if="sharedCellSpans[index]" :rowspan="sharedCellSpans[index]"><StatementEditableCell v-model="row.received_date" :label="`${row.order_no} ${dateHeading}`" type="date" /><el-form-item :prop="`rows.${index}.received_date_reason`" :label="dateHeading+'调整事由'" label-position="top" class="statement-date-adjustment" :rules="dateReasonRules(row)"><PlainInput v-model="row.received_date_reason" type="textarea" :aria-label="`${row.order_no} ${dateHeading}调整事由`" :rows="2" maxlength="500" placeholder="调整日期时必填，并显示在对账单中" /></el-form-item></td>
            <td v-if="statement.student_statement && studentSpans[index]" :rowspan="studentSpans[index]">{{row.student_name}}</td>
            <td v-show="columnVisible('project_name')" v-if="sharedCellSpans[index]" :rowspan="sharedCellSpans[index]">
              <StatementEditableCell v-if="!row.direction_detail" v-model="row.project_name" :label="`${row.order_no} ${statement.module==='recruitment'?'职位名称':'项目名称'}`" multiline />
              <FinancePageSplitHint :row="row" with-order-no />
            </td>
            <td v-if="statement.student_statement && sharedCellSpans[index]" :rowspan="sharedCellSpans[index]">{{row.file_type_secondary}}</td>
            <td v-show="columnVisible('language_pair')"><StatementEditableCell v-model="row.language_pair" :label="`${row.order_no} 翻译方向`" /></td>
            <td v-show="columnVisible('workload')" v-if="sharedCellSpans[index]" :rowspan="sharedCellSpans[index]"><template v-if="!row.direction_detail"><StatementEditableCell v-if="showQuantity&&!isFixedStatementRow(row)" v-model="row.quantity" :label="`${row.order_no} ${statement.module==='recruitment'?'人数':'工作量'}`" />
              <select v-if="statement.student_statement && showQuantity && row.workload_unit != null && !isFixedStatementRow(row)" :value="row.workload_unit" @change="changeStatementWorkloadUnit(row,$event.target.value)" :aria-label="row.order_no+' 工作量单位'">
                <option v-for="unit in ['页','份','字数']" :key="unit">{{unit}}</option>
              </select>
              <StatementEditableCell v-if="showBasis" v-model="row.basis" :label="`${row.order_no} ${statement.module==='recruitment'?'人数':'工作量'}及计价方式`" multiline /></template></td>
            <td v-if="showUnitPrice" v-show="columnVisible('unit_price')"><template v-if="row.parent_rates?.length">{{parentRateText(row)}}</template><template v-else-if="!isFixedStatementRow(row)"><StatementEditableCell v-model="row.currency" :label="`${row.order_no} 货币`" /><StatementEditableCell v-model="row.unit_price" :digits="displayDigits('unit_price',statement.module||'translation')" :label="`${row.order_no} 单价`" /><span class="statement-unit-size">每 <StatementEditableCell v-model="row.unit_size" :label="`${row.order_no} 计价数量`" /> 计价</span><StatementEditableCell v-if="columnVisible('tax_label')" v-model="row.unit_label" :label="`${row.order_no} 单价口径文案`" /></template></td>
            <td v-show="columnVisible('subtotal')"><template v-if="isFixedStatementRow(row)"><StatementEditableCell v-model="row.currency" :label="`${row.order_no} 货币`" /><StatementEditableCell v-if="mixedTax" v-model="row.unit_label" :label="`${row.order_no} 金额口径`" /></template><StatementEditableCell v-model="row.subtotal" :digits="displayDigits('subtotal',statement.module||'translation')" :label="`${row.order_no} ${isFixedStatementRow(row)?'固定价格':'小计'}`" /></td>
            <td v-if="showSubClient">{{row.sub_client_name||''}}</td><td v-show="columnVisible('remarks')"><span v-if="row.counted_in_total===false&&!row.price_detail">汇总参考，不重复计入合计。</span><StatementEditableCell v-model="row.remarks" :label="`${row.order_no} 备注`" multiline /></td>
          </template>
          <template v-else>
            <td v-if="hasCustomerOrder">{{row.customer_order_no||''}}</td>
            <td v-show="columnVisible('sequence')" class="statement-row-number">{{rowNumbers[index]}}</td>
            <td v-show="columnVisible('received_date')" v-if="dateSpans[index]" :rowspan="dateSpans[index]" class="statement-date">{{row.received_date||'-'}}<small v-if="row.received_date_reason" class="statement-date-reason">调整事由：{{row.received_date_reason}}</small></td>
            <td v-if="statement.student_statement && studentSpans[index]" :rowspan="studentSpans[index]">{{row.student_name}}</td>
            <td v-show="columnVisible('project_name')" v-if="sharedCellSpans[index]" :rowspan="sharedCellSpans[index]">
              <button v-if="interactive&&canOpenOrder&&row.project_name" type="button" class="statement-order-link" :title="`编辑订单 ${row.order_no}`" @click.stop="emit('open-order',row)">{{row.project_name}}</button><template v-else>{{row.project_name}}</template>
              <FinancePageSplitHint :row="row" with-order-no />
            </td>
            <td v-if="statement.student_statement && sharedCellSpans[index]" :rowspan="sharedCellSpans[index]">{{row.file_type_secondary}}</td>
            <td v-show="columnVisible('language_pair')" :class="{'student-direction':statement.student_statement}">
              <span v-if="row.parent_rates?.length" style="white-space:pre-line">{{row.language_pair}}</span>
              <div v-else-if="statement.student_statement"><span :style="directionStyle(row.language_pair)">{{directionText(row.language_pair)}}</span></div>
              <template v-else>{{row.language_pair}}</template>
            </td>
            <td v-show="columnVisible('workload')" v-if="sharedCellSpans[index]" :rowspan="sharedCellSpans[index]"><template v-if="showQuantity&&row.quantity!=null">{{statement.student_statement && row.workload_unit==='字数' ? '字数：'+row.quantity : row.quantity+(statement.student_statement ? row.workload_unit || '' : '')}}<br v-if="showBasis" /></template><template v-if="showBasis">{{statementBasis(row.basis)}}</template></td>
            <td v-if="showUnitPrice" v-show="columnVisible('unit_price')">
              <span v-if="row.parent_rates?.length" style="white-space:pre-line">{{parentRateText(row)}}</span>
              <template v-else-if="!isFixedStatementRow(row)&&!row.direction_parent_summary&&!row.ordinary_parent_reference">
                {{row.unit_price==null?'-':`${currencyPrefix(row)}${formatFinanceUnitPrice(row.unit_price,statement.module||'translation')}`}}
                <small v-if="row.direction_detail&&row.unit_price!=null&&Number(row.unit_size)!==1">（每{{Number(row.unit_size)}}计价）</small>
                <small v-if="mixedTax">（{{row.unit_label}}）</small>
              </template>
            </td>
            <td v-show="columnVisible('subtotal')">
              <template v-if="!row.direction_parent_summary||!row.price_detail">
                {{row.ordinary_parent_reference?'—':row.subtotal==null?'待补':`${currencyPrefix(row)}${formatFinanceSubtotal(row.subtotal,statement.module||'translation')}`}}
                <small v-if="mixedTax && isFixedStatementRow(row) && row.unit_label && row.subtotal!=null">（{{row.unit_label}}）</small>
                <div v-if="row.direction_count">{{row.direction_count}} 个方向合计</div>
                <div v-if="row.direction_parent_summary">不计入合计</div>
              </template>
            </td>
            <td v-if="showSubClient">{{row.sub_client_name||''}}</td><td v-show="columnVisible('remarks')"><span v-if="row.counted_in_total===false&&!row.price_detail&&!row.direction_parent_summary">汇总参考，不重复计入合计。</span><el-input v-if="canEditNotes&&interactive" type="textarea" :model-value="noteDrafts[row._row_id]??row.remarks??''" :aria-label="`${row.order_no} 客户说明`" :rows="2" maxlength="5000" @pointerdown.stop @dragstart.prevent.stop @update:model-value="value=>noteDrafts[row._row_id]=value" @change="value=>{if(value!==(row.remarks||''))emit('customer-note',row,value)}" /><template v-else>{{row.remarks}}</template></td>
          </template>
        </tr>
        </template>
        <tr v-if="!statement.rows.length"><td :colspan="Math.max(1,Object.keys(visibleColumnWeights).length+Number(interactive)+Number(hasOrigin)+Number(hasCustomerOrder))">暂无项目，可从另一份对账单拖入</td></tr>
      </tbody>
      <tfoot><tr><td class="statement-total-footer" :colspan="Math.max(1,Object.keys(visibleColumnWeights).length+Number(interactive)+Number(hasOrigin)+Number(hasCustomerOrder))"><div class="statement-footer-grid"><div class="statement-total-label"><div class="statement-total-summary"><span v-if="columnVisible('issue_date')" class="statement-issue-date">账单日期：<StatementEditableCell v-if="editable" v-model="statement.issue_date" label="账单日期" type="date" /><template v-else>{{statement.issue_date||'—'}}</template></span><span>{{statement.pending.length?'合计（已登记金额）':'合计'}}</span></div></div><div class="statement-grand-total"><div v-for="(amount,currency) in displayTotals" :key="currency">{{currency}} {{formatFinanceAmount(amount,statement.module||'translation')}}</div></div></div></td></tr></tfoot>
    </table><img v-if="statement.rows.length && statement.stamp_image" class="statement-stamp" :src="statement.stamp_image" alt="对账单印章" /></div>
    <StatementCollectionAccount :statement="statement" :editable="editable" :materials-editable="materialsEditable" :can-choose="canChoosePaymentAccount" @select="(value,option)=>emit('collection-account',value,option)" />
    <p v-if="statement.pending.length" class="statement-incomplete">待补资料：{{statement.pending.join('；')}}</p>
  </article>
</template>
<script setup>
import FinancePageSplitHint from './FinancePageSplitHint.vue'
import {formatAmountDecimals,financeAmountDigits} from '@/utils/financeAmountDisplay'
import {computed,reactive,watch} from 'vue'
import {ElInput as PlainInput} from 'element-plus'
import {changeStatementWorkloadUnit,statementMonthLabel,statementColumnWeights,statementBasis,statementTitle,statementTaxLabel,isFixedStatementRow} from '@/utils/statementFormatting'
import StatementEditableCell from './StatementEditableCell.vue'
import StatementCollectionAccount from './StatementCollectionAccount.vue'
function displayDigits(kind,module){
  return financeAmountDigits(module,kind,props.clientId||props.statement.client_id)
}
const formatFinanceAmount=(value,module)=>formatAmountDecimals(value,displayDigits('total',module))
const formatFinanceUnitPrice=(value,module)=>formatAmountDecimals(value,displayDigits('unit_price',module))
const formatFinanceSubtotal=(value,module)=>formatAmountDecimals(value,displayDigits('subtotal',module))
const showSubClient=computed(()=>props.statement.sub_client_display==='column')
const showQuantity=computed(()=>!['basis','hidden'].includes(props.statement.workload_display))
const showBasis=computed(()=>!['quantity','hidden'].includes(props.statement.workload_display))
const dateHeading=computed(()=>({interpretation:'订单日期',annotation:'需求日期',recruitment:'需求日期', development:'需求日期'}[props.statement.module]||'来稿日期'))
const workloadHeading=computed(()=>props.statement.module==='recruitment'?'入职人数／计价方式':({quantity:'工作量',basis:'计价方式',hidden:'工作量'}[props.statement.workload_display]||'工作量（计价方式）'))
const dateReasonRules=row=>[{required:Boolean((row.received_date||'')!==(row._original_received_date??row.received_date??'')||row._original_received_date_reason),validator:(_rule,value,callback)=>callback(((row.received_date||'')!==(row._original_received_date??row.received_date??'')||row._original_received_date_reason)&&!String(value||'').trim()?new Error('请填写'+dateHeading.value+'调整事由'):undefined),trigger:'blur'}]
const hasCustomerOrder=computed(()=>props.statement.rows.some(row=>String(row.customer_order_no||'').trim()))
const hasOrigin=computed(()=>props.statement.rows.some(row=>row.origin_client_id||row.origin_client_name))
const showUnitPrice=computed(()=>!props.statement.rows.length||props.statement.rows.some(row=>!row.price_summary&&!isFixedStatementRow(row)))
const columnVisible=key=>!(props.statement.hidden_columns||[]).includes(key)
const displayRows=computed(()=>{
  const showBreakdown=columnVisible('subtotal')
  // 价格说明只展示折扣及折后金额，表尾合计沿用最终收费。
  return props.statement.rows.filter(row=>!row.price_summary||(showBreakdown&&['discount','discounted'].includes(row.price_summary)))
})
const mixedTax=computed(()=>columnVisible('tax_label')&&statementTaxLabel(props.statement).includes('按项目'))
const currencyPrefix=row=>props.statement.student_statement && row.currency==='CNY' ? '' : row.currency+' '
function parentRateText(row){
  if(!columnVisible('parent_unit_price'))return '-'
  return row.parent_rates.map((rate,index)=>{
    const prefix=row.parent_rates.length>1 ? (index+1)+'. ' : ''
    if(rate.unit_price==null)return prefix+'-'
    const size=Number(rate.unit_size||1)
    const unit=size===1?'':'（每'+size+'计价）'
    const tax=mixedTax.value&&rate.unit_label?'（'+rate.unit_label+'）':''
    return prefix+currencyPrefix(rate)+formatFinanceUnitPrice(rate.unit_price,props.statement.module||'translation')+unit+tax
  }).join('\n')
}
function summaryAmount(row){
  if(row.subtotal==null)return '待补'
  const amount=formatFinanceSubtotal(row.subtotal,props.statement.module||'translation')
  const [integer,fraction]=amount.split('.')
  return currencyPrefix(row)+integer.replace(/\B(?=(\d{3})+(?!\d))/g,',')+(fraction?'.'+fraction:'')
}
const rowNumbers=computed(()=>{
  let sequence=0
  return displayRows.value.map(row=>row.price_summary?null:++sequence)
})
const directionText=value=>String(value||'').replace(/[\r\n]+/g,' ')
const directionStyle=value=>({
  fontSize:'min(12px, '+(90/Math.max(1,Math.ceil([...directionText(value)].length/2)))+'cqi)'
})
const directionWeight=computed(()=>props.statement.rows.reduce((width,row)=>{
  const length=[...directionText(row.language_pair)].reduce((sum,c)=>sum+(c.charCodeAt(0)>127?2:1),0)
  return Math.max(width,Math.min(46,length+3))
},20))
const visibleColumnWeights=computed(()=>Object.fromEntries(Object.entries({sequence:8,...statementColumnWeights}).flatMap(([key,value])=>
  key==='project_name' && props.statement.student_statement
    ? [['student_name',16],[key,value],['file_type_secondary',22]]
    : key==='remarks'&&showSubClient.value?[['sub_client',24],[key,value]]:[[key,value]])
  .filter(([key])=>(key!=='unit_price'||showUnitPrice.value)&&columnVisible(key))
  .map(([key,width])=>[key,!props.statement.student_statement ? width :
    key==='language_pair' ? directionWeight.value :
    ['unit_price','subtotal','remarks'].includes(key) ? width*2/3 : width])))
const columnWidth=weight=>`${weight/(Object.values(visibleColumnWeights.value).reduce((a,b)=>a+b,0)+(hasOrigin.value?24:0)+(hasCustomerOrder.value?24:0))*100}%`
const summaryColumns=computed(()=>{
  const columns=Object.keys(visibleColumnWeights.value)
  const index=columns.indexOf('subtotal')
  return {before:index+Number(hasOrigin.value)+Number(hasCustomerOrder.value),after:columns.length-index-1}
})
const props=defineProps({clientId:String,statement:{type:Object,required:true},interactive:Boolean,canChoosePaymentAccount:Boolean,materialsEditable:{type:Boolean,default:true},canOpenOrder:{type:Boolean,default:true},editable:Boolean,canWrite:Boolean,canEdit:Boolean,canEditNotes:Boolean,selected:{type:Array,default:()=>[]}})
const noteDrafts=reactive({})
watch(()=>props.statement,()=>{for(const key of Object.keys(noteDrafts))delete noteDrafts[key]})
const sharedCellSpans=computed(()=>{
  const rows=displayRows.value
  const spans=rows.map(()=>1)
  let start=-1
  rows.forEach((row,index)=>{
    if(row.price_summary){start=-1;return}
    const parent=rows[start]
    if(row.direction_parent_summary&&(!parent||row.root_id!==parent.root_id||row.order_no!==parent.order_no)){start=index;return}
    const parentNo=row.direction_parent_summary?row.order_no:row.direction_parent_no
    if(parent&&(row.direction_detail||row.direction_parent_summary)&&row.root_id===parent.root_id&&parentNo===parent.order_no){
      spans[start]++
      spans[index]=0
    }else start=-1
  })
  return spans
})
function repeatedSpans(key){
  const spans=[]
  let start=0
  displayRows.value.forEach((row,index)=>{
    const value=row[key]?.trim()
    const previous=displayRows.value[start]
    if(index && !row.price_summary && !previous.price_summary && value && value===previous[key]?.trim() &&
       (key!=='received_date'||(row.received_date_reason||'')===(previous.received_date_reason||''))){
      spans[start]++
      spans.push(0)
    }else{
      start=index
      spans.push(1)
    }
  })
  return spans
}
const dateSpans=computed(()=>props.statement.student_statement ? repeatedSpans('received_date') : sharedCellSpans.value)
const studentSpans=computed(()=>repeatedSpans('student_name'))
const displayTotals=computed(()=>{
  if(!props.editable)return props.statement.totals
  const totals={}
  for(const row of props.statement.rows){
    if(row.counted_in_total===false||row.subtotal==null||row.subtotal==='')continue
    const match=String(row.subtotal).match(/^(-?)(\d{1,14})(?:\.(\d{0,2}))?$/)
    if(!match)continue
    const cents=(BigInt(match[2])*100n+BigInt((match[3]||'').padEnd(2,'0')))*(match[1]?-1n:1n)
    totals[row.currency]=(totals[row.currency]||0n)+cents
  }
  return Object.fromEntries(Object.entries(totals).map(([currency,value])=>{const abs=value<0n?-value:value;return [currency,`${value<0n?'-':''}${abs/100n}.${String(abs%100n).padStart(2,'0')}`]}))
})
const emit=defineEmits(['collection-account','edit','select','task-drag','task-pointer','open-order','customer-note'])
function startTaskDrag(event,row){if(!props.interactive||!props.canWrite){event.preventDefault();return}event.stopPropagation();event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('application/x-statement-tasks',JSON.stringify(row.task_ids));emit('task-drag',row.task_ids)}
</script>
<style scoped>.statement-material-notice{margin-bottom:14px;text-align:left}@media print{.statement-material-notice{display:none!important}}.student-direction>div{container-type:inline-size}
.student-direction span{display:block;word-break:break-all;line-break:anywhere;white-space:normal}
</style>
<style scoped>
.statement-paper{position:relative;padding:20px;background:white;color:#222;font-family:'Microsoft YaHei',sans-serif;min-width:760px}.statement-paper h2,.statement-paper h3{text-align:center;margin:0 0 12px}.statement-meta{display:flex;justify-content:space-between;gap:12px;margin:16px 0;white-space:pre-wrap}.statement-table-wrap{position:relative}.statement-table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:12px}.statement-table th,.statement-table td{border:1px solid #888;padding:8px 6px;text-align:center;white-space:pre-wrap;overflow-wrap:anywhere;max-width:260px}.statement-table tfoot{font-weight:bold}.statement-table .statement-total-label{text-align:right;padding-right:20px;border-left:0;border-bottom:0}.statement-total-summary{display:flex;justify-content:space-between;align-items:center;gap:12px}.statement-issue-date{font-size:11px;font-weight:400;color:#64748b;text-align:left}.statement-issue-date :deep(.statement-editable-cell){width:auto}.statement-table .statement-date{white-space:nowrap;overflow-wrap:normal}.statement-paper h2{font-size:20px}.statement-paper h3{font-size:22px}.statement-stamp{position:absolute;pointer-events:none;width:120px;height:120px;object-fit:contain;left:45%;bottom:-16px;opacity:.85;mix-blend-mode:multiply}.statement-account{margin-top:30px}.statement-account p{margin:6px 0}.statement-incomplete{font-size:12px;color:#a54a21}.statement-reference{background:#f5f7fa}.statement-ui{min-width:48px}tr[draggable=true]{cursor:grab}.statement-ui{cursor:default}.statement-task-handle{border:0;background:transparent;cursor:grab;touch-action:none;padding:4px;font-size:18px}.statement-task-handle:active{cursor:grabbing}
.statement-meta-customer{display:grid;gap:5px;min-width:0;overflow-wrap:anywhere}.statement-meta--editable .statement-meta-customer{flex:1}.statement-meta--editable .statement-meta-customer>span{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.statement-meta--editable :deep(.statement-editable-cell){flex:1;min-width:100px}.statement-unit-size{display:flex;align-items:center;gap:3px;white-space:nowrap}.statement-unit-size :deep(.statement-editable-cell){flex:1;min-width:0}.statement-account :deep(.statement-editable-cell){max-width:600px}.statement-meta--editable select{background:white;border:1px solid #cbd5e1;padding:4px}
.statement-order-link{border:0;padding:0;background:transparent;font:inherit;color:var(--el-color-primary);cursor:pointer;text-align:inherit}.statement-order-link:hover{text-decoration:underline}
.statement-meta{align-items:flex-end}.statement-meta-billing{display:grid;justify-items:end;gap:5px;text-align:right}.statement-meta--editable .statement-meta-billing>span{display:flex;align-items:center;gap:6px}.statement-table td[rowspan]{vertical-align:middle}
.statement-table .statement-price-summary td{padding-block:6px;border-block-color:#d9dfe6;border-inline-color:transparent}
.statement-table .statement-price-summary td:first-child{border-left-color:#888}
.statement-table .statement-price-summary td:last-child{border-right-color:#888}
.statement-table .statement-price-label{text-align:right;padding-right:22px}
.statement-table .statement-price-value{text-align:right;font-variant-numeric:tabular-nums}
.statement-logo{position:absolute;top:20px;right:20px;max-width:128px;width:auto;max-height:54px;object-fit:contain}.statement-paper:has(.statement-logo) h2{padding-inline:140px;overflow-wrap:anywhere}
.student-direction>div{container-type:inline-size}
.student-direction span{display:block;word-break:break-all;line-break:anywhere;white-space:normal}
</style>

<style scoped>.statement-date-reason{display:block;white-space:normal;overflow-wrap:anywhere;font-size:11px;line-height:1.5;margin-top:4px}.statement-date :deep(.el-form-item){margin-bottom:0}.student-direction>div{container-type:inline-size}
.student-direction span{display:block;word-break:break-all;line-break:anywhere;white-space:normal}
</style>

<style scoped>.statement-date-adjustment{display:block;margin:6px 0 0}.statement-date-adjustment :deep(.el-form-item__label){height:auto;line-height:1.4;white-space:normal;text-align:left;padding:0;margin:0 0 4px}.statement-date-adjustment :deep(.el-form-item__content){display:block;margin-left:0!important}.statement-date-adjustment :deep(textarea){font-size:12px;line-height:1.5}.student-direction>div{container-type:inline-size}
.student-direction span{display:block;word-break:break-all;line-break:anywhere;white-space:normal}
</style>

<style scoped>.statement-table .statement-total-footer{padding:0;border:0}.statement-footer-grid{display:grid;grid-template-columns:minmax(0,7fr) minmax(0,3fr)}.statement-total-label{padding:8px}.statement-grand-total{padding:8px;border:1px solid #888;border-top:0;display:grid;align-content:center;overflow-wrap:anywhere}.student-direction>div{container-type:inline-size}
.student-direction span{display:block;word-break:break-all;line-break:anywhere;white-space:normal}
</style>

<style scoped>.statement-settlement-mode-notice{color:#dc2626;border:1px solid #dc2626;padding:10px 12px;margin:0 0 14px;white-space:normal;font-size:13px;line-height:1.6}.statement-settlement-mode-notice p{margin:4px 0;color:inherit}.student-direction>div{container-type:inline-size}
.student-direction span{display:block;word-break:break-all;line-break:anywhere;white-space:normal}
</style>
