import {serviceFeePayload} from '../src/utils/additionalServiceFees.js'
import {usesSubClientDocumentSettings} from '../src/utils/documentRequirements.js'
import {preferredCustomerRates} from '../src/utils/customerRateMatching.js'
import {copySavedValue} from '../src/utils/savedDataMerge.js'
import {financeSaveError} from '../src/utils/financeSaveError.js'
import {isSplitSource} from '../src/utils/financePageSplit.js'
import {totalAdjustmentDraft,totalAdjustmentPatchKeys} from '../src/utils/financeTableDraft.js'
import {paymentDetailsForm,paymentDetailsPayload,paymentDetailsSignature} from '../src/utils/paymentDetails.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import {computed,ref} from 'vue'
import {clearFinanceForm,isClearedFinanceForm} from '../src/utils/clearFinanceForm.js'
import {hasFixedFeeAmount} from '../src/utils/billingTaxMode.js'
import {paymentConfirmationForm,paymentConfirmationPayload} from '../src/utils/paymentConfirmation.js'
const source=readFileSync(new URL('../src/views/project/translation/CustomerFinance.vue',import.meta.url),'utf8')
const paymentWriters=source.slice(source.indexOf('function paymentConfirmationInput('),source.indexOf('function editorSignature()'))
const ruleStart=source.indexOf('validator:(_rule,_value,callback)=>callback(!editor.fixedPricingFrom')
const rule=source.slice(ruleStart+'validator:'.length,source.indexOf(",trigger:'change'",ruleStart))
function validate(order){let error;const ctx={editor:order,isClearedFinanceForm,hasFixedFeeAmount};vm.createContext(ctx);vm.runInContext(`(${rule})`,ctx)(null,null,value=>{error=value});return error}

test('仅编辑计划不会重写原有实收，编辑收款信息时仍保存实收',()=>{
  const original=paymentConfirmationForm({revision:4,payment_plan_version:'abc',is_paid:true,payment_option:'full',full_payment_amount:'80.00',payment_plan:null})
  const ctx={paymentConfirmationPayload,paymentDetailsDirty:ref(false),originalPaymentConfirmation:ref(JSON.stringify(original))}
  vm.runInNewContext(paymentWriters,ctx)
  const plan={mode:'once',currency:'CNY',total:'80.00',items:[{stage:'full',amount:'80.00',timing:'pending'}]}
  const edited={...original,paymentPlan:plan}
  assert.deepEqual({...ctx.paymentWritePayload(edited)},{revision:4,payment_plan_version:'abc',payment_plan:plan})
  assert.equal(ctx.paymentWritePayload({...edited,proofs:'更新凭证'}).proofs,'更新凭证')
  ctx.paymentDetailsDirty.value=true
  assert.equal(ctx.paymentWritePayload(edited).full_payment_amount,80)
})

test('固定收费清空后，打开关联付款但不操作，返回可保存空数据',async()=>{
  const editor=ref(clearFinanceForm({id:'root',rootId:'root',pricingMode:'fixed',adjustedTotal:330,paymentConfirmation:{revision:5,isPaid:false}}))
  assert.equal(editor.value.pricingMode,'fixed');assert.equal(validate(editor.value),undefined)
  const calls=[],errors=[]
  const ctx={serviceFeePayload,reviewRoot:ref(null),financeSaveError,usesSubClientDocumentSettings,totalAdjustmentDraft,totalAdjustmentPatchKeys,computed,paymentDetailsDirty:ref(false),paymentDetailsForm,paymentDetailsSignature,paymentDetailsPayload,originalPaymentDetails:ref('[]'),editor,isClearedFinanceForm,hasFixedFeeAmount,paymentConfirmationForm,paymentConfirmationPayload,
    isSplitSource,linkedPaymentVisible:ref(false),saving:ref(false),canWrite:true,formRef:ref({validate:async()=>!validate(editor.value)}),localTarget:ref(null),
    documentPayload:()=>({}),treeVersion:'v1',libraryVersion:'r1',billingTaxChoices:()=>[],effectiveBillingTaxMode:()=>null,paymentConfirmationDirty:ref(true),
    updateLibrary:ref(false),saveError:ref(''),updateProjectFormFinance:async()=>{},applyDocumentDraft:()=>{},syncSavedFinanceRows:()=>{},
    reviewApplicable:ref(false),savedDocumentReview:ref(null),selectedCustomerDocuments:ref([]),
    changedPaymentMethod:()=>undefined,documentRequirementsChanged:ref(false),documentParent:ref(null),props:{},
    offerPriceSync:()=>{},showSettlementModeNotice:async()=>{},notifyCustomerFinanceHistory:()=>{},notifyStatementCustomerSync:()=>{},window:{dispatchEvent:()=>{}},CustomEvent:class{},
    saveCustomerFinanceProject:async(id,payload)=>{calls.push(payload);return {item:{paymentConfirmation:{revision:6,isPaid:false}}}},
    editorSignature:()=>'',original:ref(''),pricingModeOnlySignature:ref(null),originalPaymentConfirmation:ref(''),notifyPaymentChanged:()=>{},financePaymentSource:'test',editorVisible:ref(true),
    ElMessage:{warning:value=>errors.push(value),success:()=>{}},emit:()=>{},load:async()=>{},getLocalizedErrorMessage:e=>e.message}
  vm.createContext(ctx)
  vm.runInContext(paymentWriters,ctx)
  vm.runInContext(source.slice(source.indexOf('function findFinanceOrder('),source.indexOf('function updateOrderNavigation(')),ctx)
  vm.runInContext(source.match(/const paymentMethodSignatureIndex=\d+/)[0]+';'+source.slice(source.indexOf('function changedPaymentMethod('),source.indexOf('\n}',source.indexOf('function changedPaymentMethod('))+2),ctx)
  vm.runInContext(source.slice(source.indexOf('async function openLinkedPayment()'),source.indexOf('function onPaymentSaved(')),ctx)
  ctx.syncPreviewPending=ref(false)
  vm.runInContext(source.slice(source.indexOf('async function save(){'),source.indexOf('watch(()=>[editor.value.pricingMode')),ctx)
  await ctx.openLinkedPayment();ctx.linkedPaymentVisible.value=false
  let refreshing=false
  ctx.load=()=>{refreshing=true;return new Promise(()=>{})}
  await Promise.all([ctx.save(),ctx.save()])
  assert.ok(refreshing)
  assert.equal(ctx.saving.value,false)
  assert.deepEqual(errors,[]);assert.equal(ctx.saveError.value,'')
  assert.equal(calls.length,1);assert.equal(calls[0].clear_finance,true)
  assert.equal(calls[0].pricing_mode,'fixed');assert.equal(calls[0].prices,null)
  assert.equal(calls[0].adjusted_total,null);assert.equal(calls[0].payment_confirmation.is_paid,false)
  // 上一单后台刷新仍未返回，下一单只点一次。
  let reads=0
  Object.assign(ctx,{preferredCustomerRates,copySavedValue,tableEditing:{flush:async()=>true},
    editorSequence:0,sequence:0,disposed:false,clearTimeout,setTimeout,AbortController,timer:null,controller:null,
    nextTick:async()=>{},clearFieldSearch:()=>{},loadDocumentReview:()=>{},documentDraft:()=>({}),
    orderStatementMonth:()=>null,getCustomerFinanceProject:async id=>{
      reads++
      return {version:'v2',item:{id,rootId:id,prices:[],children:[],paymentConfirmation:{}}}
    }})
  for(const name of ['editorLoading','loading','financeModule','paymentContextId','localPaymentParent',
    'linkedQuotationVisible','projectFormTarget','originalPrices','referencePrices','orderNavigation','invoiceReview'])ctx[name]=ref(false)
  vm.runInContext(source.slice(source.indexOf('function updateOrderNavigation('),source.indexOf('async function navigateOrder('))+
    source.slice(source.indexOf('async function openEditor(row,'),source.indexOf('async function rebaseEditorAfterLibrary('))+
    source.slice(source.indexOf('async function openAggregateOrder('),source.indexOf('async function openMotherSettlement(')),ctx)
  assert.equal(await ctx.openAggregateOrder('next','next'),true)
  assert.equal(ctx.editor.value.id,'next')
  assert.equal(reads,1)
})

test('保存超时、已提交回读失败和业务校验失败分别提示',()=>{
  assert.match(financeSaveError({code:'ECONNABORTED'}),/无法确认保存结果/)
  assert.match(financeSaveError({response:{status:504}}),/避免重复提交/)
  assert.equal(financeSaveError({rawDetail:{code:'finance_saved_refresh_failed',message:'已保存'}}),'已保存')
  assert.equal(financeSaveError({response:{status:422}},'价格无效'),'价格无效')
})

test('正常固定收费仍须金额；清空后重新填写零金额恢复正常保存路径',()=>{
  assert.match(validate({pricingMode:'fixed'})?.message||'',/请填写/)
  const order=clearFinanceForm({pricingMode:'fixed'})
  assert.equal(isClearedFinanceForm(order),true)
  order.adjustedTotal=0
  assert.equal(isClearedFinanceForm(order),false);assert.equal(validate(order),undefined)
})
