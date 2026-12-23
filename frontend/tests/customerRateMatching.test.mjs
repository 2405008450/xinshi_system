import test from 'node:test'
import assert from 'node:assert/strict'
import {priceMatch,replaceMatchedReference,customerRateStatus,preferredCustomerRates} from '../src/utils/customerRateMatching.js'
const price={languagePair:'中→英',metric:'company_words',currency:'CNY',unitSize:1}
const reference={...price,metric:'customer_auto:words'}
test('单价状态按实际统计口径与含税、未税金额区分，已关联不误报多选',()=>{
 const ref={...reference,id:'a',amount:'0.12'}
 const draft={...reference,metric:'customer_auto'}
 const status=(change,refs=[ref])=>customerRateStatus({...draft,...change},refs,{customer:{words:120}})
 assert.equal(status({},[]).kind,'missing')
 assert.equal(status({amount:0},[]).kind,'manual')
 assert.equal(status({amount:0.12}).kind,'manual')
 assert.equal(status({amount:0.09}).kind,'different')
 assert.equal(status({amount:0.12,taxPrices:{unitPriceInclTax:0.12}}).kind,'different')
 assert.equal(status({},[ref,{...ref,id:'b'}]).kind,'multiple')
 assert.equal(status({referenceId:'a',autoReference:true,amount:.12},[ref,{...ref,id:'b'}]).label,'已自动采用客户参考价')
 assert.equal(status({},preferredCustomerRates([ref],[{...ref,id:'b'}])).clientOnly,false)
 assert.equal(status({},[{...ref,metric:'company_words'}]).kind,'missing')
})
test('来源可不同，但实际单位、方向、币种及计价数量必须全匹配',()=>{
 assert.equal(priceMatch(reference,price,{}).matched,true)
 for(const change of [{metric:'customer_auto:pages'},{currency:'USD'},{unitSize:1000},{languagePair:'英→中'},{metric:'customer_auto'}])assert.equal(priceMatch({...reference,...change},price,{}).matched,false)
 assert.equal(priceMatch(reference,{...price,metric:'customer_auto'},{customer:{words:20}}).matched,true)
 assert.equal(priceMatch(reference,{...price,metric:'customer_auto'},{company:{pages:3}}).matched,false)
 assert.equal(replaceMatchedReference([price],reference,{}),0)
 assert.throws(()=>replaceMatchedReference([price],{...reference,unitSize:1000},{}))
})
