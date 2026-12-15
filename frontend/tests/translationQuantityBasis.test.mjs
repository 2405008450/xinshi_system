import test from 'node:test'
import assert from 'node:assert/strict'
import {resolveRateQuantity,quantityBasisOptions,calculateOrderPriceTree,calculateTaxOrderPriceTree} from '../src/utils/translationQuantityBasis.js'
test('自动计价按统计来源及指标顺序选取已填项，包含零值',()=>{
  assert.equal(resolveRateQuantity({customer:{pages:0}},'customer_auto').quantity,0)
  assert.equal(resolveRateQuantity({customer:{foreignWords:123}},'customer_auto').quantity,123)
  assert.equal(resolveRateQuantity({customer:{words:20,charactersNoSpaces:50}},'customer_auto').quantity,20)
  assert.deepEqual(resolveRateQuantity({customer:{documents:2},company:{words:30}},'customer_auto'),{quantity:2,metric:'documents',dimension:'customer'})
  assert.deepEqual(resolveRateQuantity({company:{words:10,cjkCharsKoreanWords:20}},'customer_auto'),{quantity:10,metric:'words',dimension:'company'})
  assert.equal(resolveRateQuantity({customer:{words:20,charactersNoSpaces:50}},'customer_auto:words').quantity,20)
  assert.equal(quantityBasisOptions.length,7)
})
test('我司口径独立读取，不误用客户统计',()=>{
  assert.equal(resolveRateQuantity({company:{words:15},customer:{words:100}},'company_words').quantity,15)
  assert.equal(resolveRateQuantity({company:{foreignWords:12},customer:{foreignWords:99}},'company_foreign_words').quantity,12)
  for(const [metric,count] of [['documents',3],['pages',8]]){
    const matrix={company:{[metric]:count},customer:{[metric]:999}}
    const result=calculateOrderPriceTree({wordCountMatrix:matrix,prices:[{metric:'company_'+metric,amount:2,currency:'CNY',unitSize:1}]})
    assert.equal(result.totals.CNY,(2*count).toFixed(2))
    assert.equal(result.incomplete,false)
  }
})
test('父级草稿计算下级总价，保留独立修改价且不重复计数',()=>{
  const price=amount=>({languagePair:'英语→简中',amount,currency:'CNY',metric:'customer_auto',unitSize:1})
  const node={languagePair:'英语→简中',wordCountMatrix:{customer:{words:999}},prices:[price(.2)],children:[{languagePair:'英语→简中',wordCountMatrix:{customer:{words:100}},prices:[price(.1)]},{languagePair:'英语→简中',wordCountMatrix:{customer:{words:20}},prices:[price(.5)]}]}
  assert.deepEqual(calculateOrderPriceTree(node,[price(.1)]),{totals:{CNY:'30.00'},incomplete:false})
  node.children[0].wordCountMatrix.customer.charactersNoSpaces=50
  assert.deepEqual(calculateOrderPriceTree(node,[price(.1)]),{totals:{CNY:'30.00'},incomplete:false})
})

test('自动口径按字数类、份数、页数、分钟、小时顺序匹配，零值不回退',()=>{
  const priorities=['words','characters_no_spaces','cjk_chars_korean_words','foreign_words','documents','pages','minutes','hours']
  const customer=Object.fromEntries(priorities.map((key,index)=>[key,index+1]))
  for(const key of priorities){
    assert.equal(resolveRateQuantity({customer},'customer_auto').metric,key)
    delete customer[key]
  }
  assert.equal(resolveRateQuantity({customer:{words:0,documents:9,pages:8}},'customer_auto').quantity,0)
})

test('相同方向和口径按项目子类型分别匹配下级原价',()=>{
  const price=(projectSubtype,amount)=>({projectSubtype,amount,languagePair:'中-英',currency:'CNY',metric:'company_pages'})
  const original=[price('翻译',65),price('NAATI盖章',25)]
  const child={prices:original,wordCountMatrix:{company:{pages:2}}}
  const order={prices:[price('翻译',70),price('NAATI盖章',30)],children:[child]}
  assert.deepEqual(calculateOrderPriceTree(order,original),{totals:{CNY:'200.00'},incomplete:false})
  child.prices=[price('校对',25)]
  assert.deepEqual(calculateOrderPriceTree(order,original),{totals:{CNY:'50.00'},incomplete:false})
})

test('凯琛按各子单含税价合计证件翻译和 NAATI 盖章，不从母单带入专价',()=>{
  const price=(projectSubtype,amount)=>({projectSubtype,languagePair:'中-英',currency:'CNY',metric:'company_pages',
    unitSize:1,taxPrices:{unitPriceInclTax:amount}})
  const original=[price('翻译',65),price('NAATI盖章',25)]
  const child={prices:original,wordCountMatrix:{company:{pages:2},customer:{pages:999}}}
  const order={clientShortName:'凯琛留学教育',certificateRates:{directions:['中文（简体）→英语（美国）'],items:[...original]},
    prices:[price('翻译',70),price('NAATI盖章',30)],children:[child]}
  const preview=()=>calculateTaxOrderPriceTree(order,original).incl
  assert.deepEqual(preview(),{totals:{CNY:'180.00'},incomplete:false})
  child.prices=[price('NAATI盖章',25)]
  assert.deepEqual(preview(),{totals:{CNY:'50.00'},incomplete:false})
  child.prices=[]
  assert.deepEqual(preview(),{totals:{},incomplete:true})
  order.prices.push(price('校对',10))
  assert.deepEqual(preview(),{totals:{CNY:'20.00'},incomplete:false})
  child.prices=[price('校对',8)]
  original.push(price('校对',8))
  assert.deepEqual(preview(),{totals:{CNY:'16.00'},incomplete:false})
})
