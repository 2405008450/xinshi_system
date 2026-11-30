import test from 'node:test'
import assert from 'node:assert/strict'
import {interpreterPricingForm,interpreterPricingPayload} from '../src/utils/interpreterPricing.js'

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
