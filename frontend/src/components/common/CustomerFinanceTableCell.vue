<template>
  <div class="finance-sheet-cell" :class="{'is-saving':state.saving,'has-error':cellError}" :title="state.error||''">
    <div v-if="field==='unitPrice' && showCertificateField(row)" class="price-certificate">
      <span>文件类型二级</span>
      <OrderCertificateField :row="row" :disabled="!billingEditable || state.saving" @retry="emit('retry-certificate', $event)" />
    </div>
    <AdditionalFeesPopover v-if="row.priceAggregate&&field==='unitPrice'" :row="row" :disabled="!billingEditable" :prepare="prepare" @saved="emit('saved',$event)"/>
    <el-popover v-if="row.priceAggregate&&field==='unitPrice'&&row.prices?.length" v-model:visible="aggregateVisible"
      title="子订单汇总单价" trigger="click" placement="bottom-end" :width="420" :persistent="false" popper-class="finance-price-settings-popper">
      <template #reference><el-button link type="primary" aria-label="查看子订单汇总单价">子订单汇总 · {{row.prices.length}} 项</el-button></template>
      <div v-if="aggregateVisible" class="aggregate-price-details">
        <CustomerAggregatePrices :client-id="row.clientId" :prices="row.prices" compact :can-edit="!readonly" @edit-order="openAggregateSource" />
      </div>
    </el-popover>
    <small v-else-if="row.priceAggregate&&field==='unitPrice'">子订单单价待填写</small>
    <select v-else-if="field==='pricingMode'" :value="pricingMode" :disabled="readonly||state.saving||pricingModeSwitching" aria-label="计价方式" :title="row.fixedPricingFrom ? `随上级订单 ${row.fixedPricingFrom} 固定收费` : undefined" @change="changeTablePricingMode"><option v-if="hasChildren" value="aggregate">子订单汇总</option><option v-else value="metric">工作量</option><option v-if="!isSplitSummary(row)" value="fixed">固定收费</option></select>
    <template v-else-if="field==='billingMonth'"><ProjectBillingPeriods :value="row"/><el-button v-if="billingEditable" link type="primary" :disabled="state.saving" :loading="billingLoading" :aria-label="`${row.orderNo} 调整账单月份与账期`" @click.stop="emit('billing-period')">调整账期</el-button></template>
    <template v-else-if="field==='unitPrice'">
      <AdditionalFeesPopover v-if="pricingMode==='fixed'" :row="row" module="translation" :disabled="!billingEditable" :prepare="prepare" @saved="emit('saved',$event)"/><select v-if="pricingMode==='fixed'" v-model="draft.currency" :disabled="readonly" aria-label="固定收费货币" @change="commit('currency')"><option v-for="currency in currencies" :key="currency">{{currency}}</option></select>
      <template v-else>
        <div v-for="(price,index) in draft.prices" :key="index" class="sheet-price" :style="price.needsPriceReview?{outline:'1px solid var(--el-color-danger)'}:null">
          <small v-if="price.languagePair && row.languagePair && !row.languagePair.split('；').includes(price.languagePair)" style="color:var(--el-color-danger)">单价方向与订单不一致</small>
          <div class="sheet-price-heading"><small v-if="price.languagePair">{{certificateDirection(price.languagePair,isCertificateClient(row))||'请选择方向'}}</small><button type="button" :aria-label="`减少单价 ${index+1}`" title="移除此单价" @click="removePrice(index)">－</button></div>
          <small v-if="price.certificateAuto">{{price.amount == null ? '请选择流水版本' : '自动匹配 · 含税 '+formatFinanceUnitPrice(price.amount)+' 元/'+certificateUnit(price)}}</small>
          <small v-if="showCertificateField(row) && price.amount != null && missingCertificateQuantity(row,price)" class="missing-certificate-quantity">{{ missingCertificateQuantity(row,price) }}，暂不计算总价</small>
          <div v-if="price.needsPriceReview" role="alert" style="color:var(--el-color-danger)">未找到唯一参考价，请核实或改价
            <button type="button" v-if="!readonly && price.amount!=null" @click="confirmOrderRate(price);commit('prices')">核实并沿用原价</button>
          </div>
          <CustomerRateStatus v-else :price="price" :references="row.priceReferences" :matrix="row.wordCountMatrix"
            :disabled="readonly||state.saving" @choose="priceActions?.adopt($event,price,index)" />
          <small v-if="price.referenceId"><button type="button" @click="useManualPrice(price,$event)">改用人工单价</button></small>
          <label class="sheet-settings-field"><span>项目子类型</span><DeferredFinanceSelect v-model="price.projectSubtype" :defer-editor="deferEditor" :display-label="price.projectSubtype" clearable :disabled="readonly" aria-label="单价项目子类型" @change="priceChanged(price)"><el-option v-for="kind in (row.projectSubtypes?.length?row.projectSubtypes:TRANSLATION_SERVICE_CONTENT_OPTIONS)" :key="kind" :label="kind" :value="kind"/></DeferredFinanceSelect></label>
          <div v-if="deferEditor && !editingUnits" class="sheet-price-tax-fields">
            <button type="button" class="sheet-edit-preview" :aria-label="`编辑不含税单价 ${index+1}`" @click="activateUnits($event,0)">未税 {{unitInput(price.taxPrices?.unitPriceExclTax,index+'-excl') || '待填写'}}</button>
            <button type="button" class="sheet-edit-preview" :aria-label="`编辑含税单价 ${index+1}`" @click="activateUnits($event,1)">含税 {{unitInput(price.taxPrices?.unitPriceInclTax,index+'-incl') || '待填写'}}</button>
          </div>
          <div v-else class="sheet-price-tax-fields">
            <label>未税<input :value="unitInput(price.taxPrices?.unitPriceExclTax,index+'-excl')" @focus="editingNumber=index+'-excl'" type="number" min="0" step="0.0001" :aria-label="`不含税单价 ${index+1}`" @input="setPrice(price,'unitPriceExclTax',$event.target.value)" @blur="commitNumber($event,'prices')" @keydown.enter.prevent="$event.target.blur()" /></label>
            <label>含税<input :value="unitInput(price.taxPrices?.unitPriceInclTax,index+'-incl')" @focus="editingNumber=index+'-incl'" type="number" min="0" step="0.0001" :aria-label="`含税单价 ${index+1}`" @input="setPrice(price,'unitPriceInclTax',$event.target.value)" @blur="commitNumber($event,'prices')" @keydown.enter.prevent="$event.target.blur()" /></label>
          </div>
          <el-popover v-model:visible="price._config" :title="`单价 ${index+1} 设置`" trigger="click" placement="left-start" :width="420" :persistent="false" popper-class="finance-price-settings-popper">
            <template #reference><button type="button" class="sheet-config-toggle" :aria-label="`单价设置 ${index+1}`">{{`${price.currency}/${Number(price.unitSize||1)} · 设置`}}</button></template>
            <div v-if="price._config" class="sheet-price-config">
              <label class="sheet-settings-field"><span>语种方向</span><LanguagePairSelect :certificate-client="isCertificateClient(row)" :model-value="price.languagePair" single :show-hint="false" :dropdown-width="360" placeholder="搜索并选择语种方向" @update:model-value="setDirection(price,$event)" /></label>
              <label class="sheet-settings-field"><span>单价对应数量</span><el-input-number v-model="price.unitSize" :min="0.0001" :controls="false" @change="priceChanged(price)" /></label>
              <label class="sheet-settings-field"><span>货币</span><el-select v-model="price.currency" aria-label="单价货币" @change="priceChanged(price)"><el-option v-for="currency in currencies" :key="currency" :value="currency" /></el-select></label>
              <label class="sheet-settings-field"><span>统计口径</span><CustomerQuantityBasisSelect v-model="price.metric" :matrix="row.wordCountMatrix" @update:model-value="priceChanged(price)" /></label>
              <CollapsibleHint><small class="sheet-settings-help">选择后自动保存，与编辑收费窗口同步。</small></CollapsibleHint>
            </div>
          </el-popover>
        </div>
        <button type="button" class="sheet-config-toggle" @click="addPrice">＋单价</button>
        <template v-if="!draft.prices.length">
          <CustomerRateStatus v-for="price in expectedOrderPrices([],row.languagePair)" :key="price.languagePair"
            :price="price" :references="row.priceReferences" :matrix="row.wordCountMatrix" :disabled="readonly||state.saving"
            @choose="priceActions?.adopt($event,price)" />
        </template>
        <FinanceTablePriceActions ref="priceActions" :row="row" :prepare="prepare" @saved="emit('saved',$event)" />
        <AdditionalFeesPopover :row="row" module="translation" :disabled="!billingEditable" :prepare="prepare" @saved="emit('saved',$event)"/>
      </template>
    </template>
    <template v-else-if="['totalPrice','totalInclTax','adjustedTotal'].includes(field)">

      <span v-if="deferEditor" class="sheet-calculated">{{calculationText}}</span>
      <ReadonlyField v-else :model-value="calculationText" source="auto" />
      <details class="sheet-disclosure">
        <summary>折扣</summary>
        <ReadonlyField v-if="readonly" :model-value="draft[discountKey]==null?'—':draft[discountKey]+'%'" source="auto" />
        <OrderDiscountField v-else v-model="draft[discountKey]" :label="amountLabel+'折扣'" @commit="commit(discountKey)" />
        <small v-if="draft[discountKey]!=null">{{discountText}}</small>
      </details>
      <component :is="pricingMode==='fixed'?'div':'details'" v-if="!row.priceAggregate && !row.fixedPricingFrom" class="sheet-disclosure">
        <small v-if="pricingMode==='fixed'">登记金额</small>
        <summary v-else>调整后金额</summary>
        <ReadonlyField v-if="readonly" :model-value="effectiveText" source="auto" />
        <span v-else-if="multipleCurrencies" class="sheet-calculated">{{effectiveText}}</span>
        <input v-else :value="totalInput(amountKey)" @focus="editingNumber=amountKey" type="number" min="0" step="0.01" :aria-label="amountLabel+'调整后金额'" :placeholder="draft.pricingMode==='fixed'?'填写固定收费':calculationText" @input="draft[amountKey]=$event.target.value===''?null:Number($event.target.value)" @blur="commitNumber($event,amountKey)" @keydown.enter.prevent="$event.target.blur()" />
        <small v-if="!readonly">{{draft.currency||row.currency||'CNY'}}</small>
      </component>
      <details v-if="usesOrderAdjustment" class="sheet-disclosure">
        <summary>调整后金额 · {{row.totalAdjustment?.currency||draft.currency}}</summary>
        <ReadonlyField v-if="readonly" :model-value="effectiveText" source="auto" />
        <input v-else :value="totalInput(adjustmentKey)" @focus="editingNumber=adjustmentKey" type="number" min="0" step="0.01" :aria-label="amountLabel+'调整后金额'" :placeholder="adjustmentPlaceholder" @input="draft[adjustmentKey]=$event.target.value===''?null:Number($event.target.value)" @blur="commitNumber($event,adjustmentKey)" @keydown.enter.prevent="$event.target.blur()" />
      </details>
      <small v-if="usesOrderAdjustment && !readonly && aggregateAdjustment && (draft[adjustmentKey]==null || Object.keys(effectiveTotals).length>1)">当前结算金额 {{effectiveText}}</small>
      <small v-if="!usesOrderAdjustment && !readonly && (discountedAmount!=null || draft[amountKey]!=null)">结算金额 {{effectiveText}}</small>
      <small v-if="!row.priceAggregate&&pricingMode!=='fixed'&&amountValue==null&&!projectQuantityChoices(row.wordCountMatrix).length" class="sheet-quantity-warning">客户统计和我司统计均未填写，请先登记数量和单位。</small>
    </template>
    <div v-else-if="field==='explanation'" class="sheet-notes">
      <DeferredFinanceSelect v-model="noteKind" :defer-editor="deferEditor" :display-label="noteKind==='internal'?'内部说明':'客户说明'" :disabled="notesBusy" size="small" style="width:130px;max-width:100%" aria-label="说明类型"><el-option label="内部说明" value="internal" /><el-option label="客户说明" value="customer" /></DeferredFinanceSelect>
      <template v-for="(caption, key) in { explanation: '内部说明', customerExplanation: '客户说明' }" :key="key">
        <div v-if="key===(noteKind==='internal'?'explanation':'customerExplanation')">
          <button v-if="deferEditor && !readonly && !editingNotes[key]" type="button" class="sheet-edit-preview"
            :aria-label="'编辑'+caption" @click="activateNote($event,key)">{{screenshotEditorText(draft[key]) || '填写'+caption}}</button>
          <ScreenshotText v-else-if="readonly && screenshotIds(draft[key]).length" :text="draft[key]" />
          <ReadonlyField v-else-if="readonly" :model-value="draft[key] || '—'" source="auto" />
          <el-input v-else v-model="draft[key]" type="textarea" collapse-screenshot-hint :rows="2" maxlength="5000" :aria-label="caption"
            @change="commitNotes(key)" @uploading-change="value => setNotesUploading(key, value)" />
        </div>
      </template>
    </div>
    <small v-if="cellError" class="sheet-save-error">未保存</small>
  </div>
</template>

<script setup>
import {rematchOrderRate,confirmOrderRate,fillCustomerReferencePrice} from '../../utils/customerRateMatching.js'
import {orderDiscountPreview} from '@/utils/discountPreview'
import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import {financeFormatter} from '@/utils/financeAmountDisplay'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,defineAsyncComponent,nextTick,ref} from 'vue'
import CustomerRateStatus from './CustomerRateStatus.vue'
import {expectedOrderPrices} from '@/utils/customerRateMatching'
const priceActions=ref(null)
import DeferredFinanceSelect from './DeferredFinanceSelect.vue'
import {TRANSLATION_SERVICE_CONTENT_OPTIONS} from '@/utils/translationServiceContent'
import {useFinanceNoteSelection} from '@/utils/financeNotePreferences'
const notesBusy=ref(false)
import {ElMessageBox} from 'element-plus'
import {requestPricingModeSwitch} from '@/utils/pricingModeSwitch'
import {aggregatesOrderPrices,isSplitSummary,pricingAmounts} from '@/utils/financePageSplit'
import {fillCertificatePrice, certificateUnit, missingCertificateQuantity, showCertificateField} from '@/utils/certificatePricing'
import OrderCertificateField from './OrderCertificateField.vue'
import { certificateDirection, isCertificateClient } from '@/utils/translationCertificate'
const LanguagePairSelect=defineAsyncComponent(()=>import('@/components/LanguagePairSelect.vue'))
const CustomerQuantityBasisSelect=defineAsyncComponent(()=>import('./CustomerQuantityBasisSelect.vue'))
import { screenshotEditorText, screenshotIds } from '@/utils/screenshotReferences'
const ScreenshotText=defineAsyncComponent(()=>import('./ScreenshotText.vue'))
import ReadonlyField from './ReadonlyField.vue'
import AdditionalFeesPopover from './AdditionalFeesPopover.vue'
import FinanceTablePriceActions from './FinanceTablePriceActions.vue'
import CustomerAggregatePrices from './CustomerAggregatePrices.vue'
import {sameFinanceField} from '@/utils/financeTableDraft'
import {newOrderRate,changeOrderRateDirection} from '@/utils/customerTranslationRates'
import {taxUnitAmount} from '@/utils/taxPrices'
import {calculateTaxOrderPriceTree,projectQuantityChoices} from '@/utils/translationQuantityBasis'
const {formatFinanceAmount,formatFinanceUnitPrice}=financeFormatter(()=>props.row)
const props=defineProps({field:String,row:{type:Object,required:true},state:{type:Object,required:true},prepare:Function,readonly:Boolean,billingEditable:Boolean,billingLoading:Boolean,deferEditor:Boolean})
// 每个单元格只在首次操作时创建对应编辑器。后续保留已激活控件，避免失焦保存和截图上传中断。
const editingUnits=ref(false)
const editingNotes=ref({})
async function activateNote(event,key){
  const container=event.currentTarget.parentElement
  editingNotes.value[key]=true
  await nextTick()
  container.querySelector('textarea')?.focus()
}
async function activateUnits(event,position){
  const container=event.currentTarget.closest('.sheet-price')
  editingUnits.value=true
  await nextTick()
  container?.querySelectorAll('.sheet-price-tax-fields input')[position]?.focus()
}
const noteKind=useFinanceNoteSelection('translation',()=>props.row.id||props.row.orderNo)
const emit=defineEmits(['commit','saved','edit-order','billing-period','retry-certificate'])
const aggregateVisible=ref(false)
function openAggregateSource(id){aggregateVisible.value=false;emit('edit-order',id)}
const draft=computed(()=>props.state.draft)
const hasChildren=computed(()=>aggregatesOrderPrices(props.row))
const pricingMode=computed(()=>props.row.fixedPricingFrom?'fixed':draft.value.pricingMode)
const currencies=['CNY','USD','HKD','EUR','GBP','JPY']
const amountKey=computed(()=>props.field==='totalInclTax'?'adjustedTotalInclTax':'adjustedTotal')
const adjustmentKey=computed(()=>props.field==='totalInclTax'?'totalAdjustmentIncl':'totalAdjustmentExcl')
const discountKey=computed(()=>props.field==='totalInclTax'?'discountIncl':'discountExcl')
const discountText=computed(()=>{
  const incl=props.field==='totalInclTax'
  const totals=props.row.priceAggregate?props.row[incl?'calculatedTotalsInclTax':'calculatedTotalsExclTax']:amounts.value
  return orderDiscountPreview({...props.row,...draft.value},incl?'incl':'excl',totals)
})
const discountedAmount=computed(()=>props.row.discountedTotals?.[props.field==='totalInclTax'?'inclTax':'exclTax'])
const usesOrderAdjustment=computed(()=>props.row.priceAggregate||pricingMode.value==='fixed')
const adjustmentPlaceholder=computed(()=>props.row.priceAggregate?'采用下级汇总':props.row.fixedPricingFrom?'选填':'采用登记金额')
const logicalField=computed(()=>({unitPrice:'prices',totalPrice:'adjustedTotal',totalInclTax:'adjustedTotalInclTax',adjustedTotal:'adjustedTotal'}[props.field]||props.field))
const cellError=computed(()=>{
  if(!props.state.error)return false
  const fields=[logicalField.value]
  if(['totalPrice','totalInclTax','adjustedTotal'].includes(props.field))fields.push(discountKey.value,adjustmentKey.value)
  if(props.field==='explanation')fields.push('customerExplanation')
  return fields.some(field=>!sameFinanceField(field,draft.value[field],props.state.base[field]))
})
const amountLabel=computed(()=>({totalPrice:'不含税总价',totalInclTax:'含税总价',adjustedTotal:'调整后总价'}[props.field]))
const calculated=computed(()=>calculateTaxOrderPriceTree({...props.row,...draft.value},props.row.prices||[]))
const amounts=computed(()=>calculated.value[props.field==='totalInclTax'?'incl':'excl'].totals)
const multipleCurrencies=computed(()=>draft.value.pricingMode!=='fixed'&&new Set(draft.value.prices.map(price=>price.currency)).size>1)
const amountValue=computed(()=>draft.value[amountKey.value]??(draft.value.pricingMode==='fixed'?null:amounts.value[draft.value.prices[0]?.currency||draft.value.currency]))
const formatAmounts=(values,empty='待填写')=>Object.entries(values||{}).map(([currency,value])=>`${currency} ${formatFinanceAmount(value,'translation')}`).join('\n')||empty
const effectiveTotals=computed(()=>pricingAmounts(props.row)[props.field==='totalInclTax'?'totalsInclTax':'totalsExclTax']||{})
const calculationText=computed(()=>{
  if(props.row.priceAggregate){
    const key=props.field==='totalInclTax'?'calculatedTotalsInclTax':'calculatedTotalsExclTax'
    return formatAmounts(props.row[key],'待计算')
  }
  return pricingMode.value==='fixed'?'按登记金额':formatAmounts(amounts.value,'待计算')
})
const aggregateAdjustment = computed(() => {
  const values = pricingAmounts(props.row)[props.field === 'totalInclTax' ? 'adjustedTotalsInclTax' : 'adjustedTotalsExclTax']
  return values && Object.keys(values).length ? formatAmounts(values) : ''
})
const effectiveText=computed(()=>formatAmounts(effectiveTotals.value))
const pricingModeSwitching=ref(false)
async function changeTablePricingMode(event){const next=event.target.value;event.target.value=draft.value.pricingMode;if(pricingModeSwitching.value||props.state.saving)return;pricingModeSwitching.value=true;try{if(await requestPricingModeSwitch(draft.value,next,{apply:false,hasChildren:hasChildren.value,confirm:message=>ElMessageBox.confirm(message,'切换计价方式',{type:'warning',confirmButtonText:'继续并清除',cancelButtonText:'取消',closeOnClickModal:false})})){draft.value.pricingMode=next;commit('pricingMode')}}finally{pricingModeSwitching.value=false}}
function commit(field){if(field==='prices'&&draft.value.prices.some(p=>p.needsPriceReview))return;emit('commit',field)}
const notesUploading = new Set()
function setNotesUploading(field, value) {
  notesBusy.value=value
  if (value) notesUploading.add(field)
  else {
    notesUploading.delete(field)
    commitNotes(field)
  }
}
function commitNotes(field) {
  if (!notesUploading.has(field)) commit(field)
}

// 只格式化失焦时的显示值。聚焦后显示原值，保存仍使用 draft 中的输入精度。
const editingNumber=ref('')
const unitInput=(value,key)=>editingNumber.value===key?value??'':formatFinanceUnitPrice(value,'translation','')
const totalInput=key=>editingNumber.value===key?draft.value[key]??'':formatFinanceAmount(draft.value[key],'translation',2,'')
function commitNumber(event,field){
  if(!event.target.validity.valid){props.state.error='请输入有效的非负金额';return}
  editingNumber.value=''
  props.state.error=''
  commit(field)
}
function setPrice(price,key,value){
  confirmOrderRate(price)
  price.certificateAuto=false
  price.manualReference=true
  price.taxPrices={...price.taxPrices,[key]:value===''?null:Number(value)}
  price.amount=taxUnitAmount(price.taxPrices,null)
  if(price.amount!=null || price.id){price.referenceId=null;price.referenceRevision=null}
}
function useManualPrice(price,event){
  activateUnits(event,0)
  price.referenceId=null
  price.referenceRevision=null
  commit('prices')
}
async function setDirection(price,value){
  const affected=await changeOrderRateDirection(props.row,draft.value.prices,price,value,
    message=>ElMessageBox.confirm(message,'确认同步翻译方向',{type:'warning',confirmButtonText:'确认同步',cancelButtonText:'取消',closeOnClickModal:false}))
  for(const item of affected)rematchPrice(item)
  if(affected.length)commit('prices')
}
function priceChanged(price){
  rematchPrice(price)
  commit('prices')
}
function rematchPrice(price){
  if(fillCertificatePrice(props.row, price))price.needsPriceReview=false
  else rematchOrderRate(price,props.row.priceReferences,props.row.wordCountMatrix,props.row.projectSubtypes)
}
function addPrice(){
  editingUnits.value=true
  const price=newOrderRate(props.row,draft.value.prices)
  const direction=price.languagePair
  price._config=!direction
  if(direction&&!fillCertificatePrice(props.row, price))fillCustomerReferencePrice(price,props.row.priceReferences||[],props.row.wordCountMatrix)
  draft.value.prices.push(price)
  if(direction)commit('prices')
}
function removePrice(index){draft.value.prices.splice(index,1);commit('prices')}
</script>

<style scoped>
.sheet-price-tax-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px;
}
.aggregate-price-details{max-height:min(440px,calc(100vh - 160px));overflow-y:auto;overscroll-behavior:contain}
.sheet-disclosure>summary{font-size:12px;cursor:pointer}.sheet-disclosure[open]>summary{margin-bottom:4px}
.price-certificate{margin-bottom:8px;font-size:12px}
.sheet-price .missing-certificate-quantity{color:var(--el-color-danger)}
.price-certificate :deep(.certificate-field){min-width:0}
.sheet-notes{display:grid;gap:8px}.sheet-notes summary{cursor:pointer}.sheet-notes details[open]>summary{margin-bottom:4px}.finance-sheet-cell{min-width:0}.finance-sheet-cell input,.finance-sheet-cell select,.finance-sheet-cell textarea{box-sizing:border-box;width:100%;min-width:0;border:1px solid transparent;border-radius:3px;background:#fff;color:var(--el-text-color-regular);font:inherit;padding:3px;outline:none;line-height:1.45}.finance-sheet-cell select{font-size:12px;padding:3px 0}.finance-sheet-cell input:hover,.finance-sheet-cell select:hover,.finance-sheet-cell textarea:hover{border-color:var(--el-border-color)}.finance-sheet-cell input:focus,.finance-sheet-cell select:focus,.finance-sheet-cell textarea:focus{border-color:var(--el-color-primary)}.finance-sheet-cell input::-webkit-inner-spin-button{appearance:none}.finance-sheet-cell textarea{resize:vertical;min-height:28px}.finance-sheet-cell small{display:block;font-size:11px;color:var(--el-text-color-secondary);overflow-wrap:anywhere}.sheet-price-heading{display:flex;align-items:center;gap:2px}.sheet-price-heading small{flex:1;min-width:0}.sheet-price-heading button{color:var(--el-color-danger);font-weight:700}.finance-sheet-cell :deep(.readonly-field){font-size:12px;min-width:0;padding:3px}.finance-sheet-cell :deep(.el-input__wrapper){padding:0 4px}.finance-sheet-cell :deep(.el-input__inner){font-size:12px}.finance-sheet-cell :deep(.readonly-field__icon){font-size:10px}.sheet-price+ .sheet-price{border-top:1px solid var(--el-border-color-lighter);margin-top:5px;padding-top:5px}.sheet-price label{display:flex;align-items:center;gap:2px;font-size:11px;white-space:nowrap}.sheet-price label input{flex:1;text-align:right}.finance-sheet-cell button:not(.finance-select-preview, .sheet-edit-preview){border:0;background:transparent;color:var(--el-color-primary);padding:2px 0;font:inherit;font-size:11px;cursor:pointer}.sheet-price-config{display:grid;gap:14px}.sheet-settings-heading{display:flex;align-items:center;justify-content:space-between}.sheet-settings-field{display:grid;gap:6px;font-size:13px}.sheet-settings-field .el-select{width:100%}.sheet-settings-help{color:var(--el-text-color-secondary);font-size:12px}.sheet-calculated{background:#f1f5f9;white-space:pre-wrap}.finance-sheet-cell .sheet-save-error{color:var(--el-color-danger)}.has-error{outline:1px solid var(--el-color-danger)}
.sheet-edit-preview {
  box-sizing:border-box;
  width:100%;
  min-width:0;
  min-height:24px;
  padding:3px;
  border:1px solid var(--el-border-color-lighter);
  border-radius:3px;
  background:#fff;
  color:var(--el-text-color-regular);
  font:inherit;
  font-size:11px;
  cursor:pointer;
  text-align:left;
  overflow-wrap:anywhere;
}
.sheet-edit-preview:hover,.sheet-edit-preview:focus-visible{border-color:var(--el-color-primary)}
.sheet-notes .sheet-edit-preview{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;font-size:12px;white-space:pre-wrap}
.finance-sheet-cell span.sheet-calculated{display:block;padding:3px 5px;overflow-wrap:anywhere}
</style>

<style>
.finance-price-settings-popper{max-width:calc(100vw - 32px);box-sizing:border-box}.finance-price-settings-popper .language-pair-select__row>.el-select-v2{flex:1;min-width:0}
</style>
