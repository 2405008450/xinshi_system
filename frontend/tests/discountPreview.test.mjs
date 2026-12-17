import test from 'node:test'
import assert from 'node:assert/strict'
import {discountPreview,orderDiscountPreview} from '../src/utils/discountPreview.js'
import {discountLines,financeSummary} from '../src/utils/interpretationCustomerFinance.js'

test('折扣以分四舍五入，零、缺失和未打折分别显示',()=>{
  assert.equal(discountPreview('10.05',90),'折后金额 CNY 9.05')
  assert.equal(discountPreview(1005n,90,'USD'),'折后金额 USD 9.05')
  assert.equal(discountPreview(0,50),'折后金额 CNY 0.00')
  assert.equal(discountPreview(undefined,50),'折后金额待计算')
  assert.equal(discountPreview(100,null),'')
})
test('笔译固定、工作量和子订单汇总按各自税价显示，手工金额不覆盖折后值',()=>{
  const order={pricingMode:'fixed',adjustedTotal:100,adjustedTotalInclTax:106,discountExcl:90,discountIncl:80,totalAdjustmentExcl:55}
  assert.equal(orderDiscountPreview(order,'incl'),'折后金额 CNY 84.80')
  assert.equal(orderDiscountPreview(order,'excl'),'折后金额 CNY 90.00')
  for(const pricingMode of ['metric','aggregate']){
    assert.equal(orderDiscountPreview({...order,pricingMode,totalAdjustment:{currency:'USD'}},'excl',{USD:'30',CNY:'15'}),'折后金额 USD 27.00')
  }
})
test('口译、标注、招聘明细及历史在手工调整后仍保留折后金额',()=>{
  const data={rates:[{direction:'示例',currency:'CNY',quantity:2,unit:'人',tax_prices:{unit_price_excl_tax:100,unit_price_incl_tax:106}}],settlement:{tax_basis:'incl_tax'},settlement_adjustments:[{currency:'CNY',incl_discount:90,incl_amount:0}]}
  for(const module of ['interpretation','annotation','recruitment']){
    assert.deepEqual(discountLines(data,module,'excl'),[])
    assert.match(discountLines(data,module,'incl')[0],/90% · 折后金额 CNY 190.80 · 调整后金额 CNY 0/)
    assert.match(financeSummary(data,module),/折后金额 CNY 190.80/)
  }
})

test('母单以子单结算合计打折，附加费用分别四舍五入',()=>{
  const order={priceAggregate:true,discountBases:{exclTax:{CNY:'80.01'}},discountExcl:50,additionalFees:{layout:{amount:0.01,quantity_mode:'manual',quantity_override:1}}}
  assert.equal(orderDiscountPreview(order,'excl',{CNY:'100.02'}),'折后金额 CNY 40.02')
})
