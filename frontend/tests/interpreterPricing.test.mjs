import test from 'node:test'
import assert from 'node:assert/strict'
import {interpreterPricingForm,interpreterPricingPayload,interpreterPricingTotals,interpreterAssignmentsTotals} from '../src/utils/interpreterPricing.js'

test('译员单价与加班费在接口驼峰和表单格式之间往返，不丢失倍数和税口径',()=>{
 const source={rates:[{direction:'中文 ↔ 英语',amount:'800',currency:'CNY',unit:'天',quantity:'1',hours:'8',includesLunch:true,taxPrices:{unitPriceExclTax:'800',unitPriceInclTax:'848'}}],hasOvertime:true,overtime:{pricingMode:'multiplier',amount:'0',currency:'CNY',baseRateIndex:0,multiplier:'1.5',quantity:'0.25',rates:[]}}
 const form=interpreterPricingForm(source)
 assert.equal(form.overtime.pricing_mode,'multiplier');assert.equal(form.rates[0].includes_lunch,true)
 const payload=interpreterPricingPayload(form)
 assert.equal(payload.hasOvertime,true);assert.equal(payload.overtime.base_rate_index,0)
 assert.equal(String(payload.overtime.multiplier),'1.5');assert.equal(payload.rates[0].tax_prices.unit_price_incl_tax,848)
})

test('取消加班费不保留旧设置；空白占位单价不会作为有效单价提交',()=>{
 const form=interpreterPricingForm({rates:[],hasOvertime:false,overtime:{amount:'100',currency:'CNY'}})
 form.rates.push({direction:'中文 ↔ 英语',currency:'CNY',unit:'天',quantity:1})
 const payload=interpreterPricingPayload(form)
 assert.deepEqual(payload.rates,[]);assert.equal(payload.hasOvertime,false);assert.equal(payload.overtime,null)
})

const rate=(direction,excl,incl,quantity=1,currency='CNY')=>({direction,currency,unit:'小时',quantity,taxPrices:{unitPriceExclTax:excl,unitPriceInclTax:incl}})

test('同一译员多个组合合计后叠加直接加班费，税口径分别统计',()=>{
 const item={rates:[rate('中文 ↔ 英语',800,848,2),rate('中文 ↔ 日语',400,424)],hasOvertime:true,overtime:{pricing_mode:'total',currency:'CNY',taxPrices:{totalExclTax:200,totalInclTax:212}}}
 assert.deepEqual(interpreterPricingTotals(item),{excl_tax:{CNY:'2200.00'},incl_tax:{CNY:'2332.00'}})
 item.hasOvertime=false
 assert.deepEqual(interpreterPricingTotals(item),{excl_tax:{CNY:'2000.00'},incl_tax:{CNY:'2120.00'}})
})

test('译员总费用沿用组合及总体调整，再叠加独立组合或倍数加班费',()=>{
 const item={rates:[{...rate('中文 ↔ 英语',100,106,2),group_adjustments:[{currency:'CNY',excl_discount:50,incl_discount:50}],combined_adjustments:[{currency:'CNY',excl_amount:90,incl_amount:95}]}],hasOvertime:true,overtime:{pricing_mode:'multiplier',base_rate_index:0,multiplier:1.5,quantity:2}}
 assert.deepEqual(interpreterPricingTotals(item),{excl_tax:{CNY:'390.00'},incl_tax:{CNY:'413.00'}})
 item.overtime={pricing_mode:'rates',rates:[rate('中文 ↔ 英语',10,12,2)]}
 assert.deepEqual(interpreterPricingTotals(item),{excl_tax:{CNY:'110.00'},incl_tax:{CNY:'119.00'}})
})

test('不同币种及不同译员互不混算，未填写口径不当作零，真实零金额保留',()=>{
 const first={rates:[rate('中文 ↔ 英语',100,undefined,1),rate('中文 ↔ 日语',0,0,1,'USD')]}
 assert.deepEqual(interpreterPricingTotals(first),{excl_tax:{CNY:'100.00',USD:'0.00'},incl_tax:{USD:'0.00'}})
 assert.deepEqual(interpreterPricingTotals({rates:[rate('中文 ↔ 英语',200,212)]}),{excl_tax:{CNY:'200.00'},incl_tax:{CNY:'212.00'}})
 assert.deepEqual(interpreterPricingTotals(),{excl_tax:{},incl_tax:{}})
})

test('每行金额按分舍入，再汇总译员总费用',()=>{
 assert.equal(interpreterPricingTotals({rates:[rate('中文 ↔ 英语',0.335,undefined),rate('中文 ↔ 英语',0.335,undefined)]}).excl_tax.CNY,'0.68')
})

test('全部译员合计只加各自小计，加班费不重复累加；删除译员后同步扣除',()=>{
 const first={rates:[rate('中文 ↔ 英语',100,106,2)],hasOvertime:true,overtime:{pricing_mode:'total',currency:'CNY',taxPrices:{totalExclTax:30,totalInclTax:31.8}}}
 const second={rates:[rate('中文 ↔ 日语',50,53)],hasOvertime:true,overtime:{pricing_mode:'multiplier',base_rate_index:0,multiplier:2,quantity:1}}
 const items=[first,second]
 assert.deepEqual(interpreterAssignmentsTotals(items),{excl_tax:{CNY:'380.00'},incl_tax:{CNY:'402.80'}})
 items.pop()
 assert.deepEqual(interpreterAssignmentsTotals(items),interpreterPricingTotals(first))
 first.hasOvertime=false
 assert.deepEqual(interpreterAssignmentsTotals(items),{excl_tax:{CNY:'200.00'},incl_tax:{CNY:'212.00'}})
})

test('全部译员合计按币种和口径隔离，空白与零金额区分，按分累加',()=>{
 const items=[{rates:[rate('中英',0.1,undefined),rate('中日',5,6,1,'USD')]},{rates:[rate('中英',0.2,undefined),rate('中日',0,0,1,'USD')]}]
 assert.deepEqual(interpreterAssignmentsTotals(items),{excl_tax:{CNY:'0.30',USD:'5.00'},incl_tax:{USD:'6.00'}})
 assert.deepEqual(interpreterAssignmentsTotals([]),{excl_tax:{},incl_tax:{}})
})
