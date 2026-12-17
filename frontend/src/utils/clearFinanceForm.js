import {clearPaymentSelection} from './paymentConfirmation.js'

export function hasIncomingPayment(order){
  return !!(order.paymentConfirmation?.incomingMatched||order.paymentDraft?.some(row=>row.incoming_matched))
}

export function clearFinanceForm(order,createRate){
  return {...order,
    clearedAll:true,
    totalAdjustmentExcl:null,totalAdjustmentIncl:null,discountExcl:null,discountIncl:null,
    ...(order.priceAggregate?{}:{pricingMode:order.pricingMode||'metric',currency:'CNY',prices:[],adjustedTotal:undefined,adjustedTotalInclTax:undefined,billingTaxMode:null,effectiveBillingTaxMode:null,totalsExclTax:{},totalsInclTax:{},billingTotals:{}}),
    explanation:'',customerExplanation:'',quotationRequired:false,statementRequired:false,statementRequiredDirty:true,statementSync:null,statementCustomerSync:null,syncCustomerDocuments:[],
    documentNotes:{quotation:'',statement:'',invoice:''},documentNotesDirty:true,
    ...(hasIncomingPayment(order)?{}:{
      paymentDraft:[],
      paymentConfirmation:{...clearPaymentSelection(order.paymentConfirmation),fullPaymentCurrency:'CNY'}
    })
  }
}
export function isClearedFinanceForm(order){
  const filled=value=>value!=null&&value!==''
  return !!order.clearedAll&&!(order.prices||[]).some(row=>filled(row.taxPrices?.unitPriceExclTax)||filled(row.taxPrices?.unitPriceInclTax)||filled(row.amount))&&![order.adjustedTotal,order.adjustedTotalInclTax,order.totalAdjustmentExcl,order.totalAdjustmentIncl,order.discountExcl,order.discountIncl].some(filled)
}
