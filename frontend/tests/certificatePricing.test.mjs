import test from 'node:test'
import assert from 'node:assert/strict'
import {applyCertificateRate,certificateQuote,fillCertificatePrice,newCertificatePrices,missingCertificateQuantity,showCertificateField} from '../src/utils/certificatePricing.js'
import {calculateCustomerPrice} from '../src/utils/translationCustomerFinance.js'
import {ratePayload} from '../src/utils/customerTranslationRates.js'

import {certificateDirection} from '../src/utils/translationCertificate.js'

test('凯琛中译英方向统一显示并共用证件价，其他方向和客户保留原值',()=>{
  for (const languagePair of ['中→英','中译英','中-英','中文（简体）——美国英语','中文（繁体）→英语（英国）','简中->美英','zh-CN→en-US']) {
    assert.equal(certificateDirection(languagePair,true),'中文（简体）→英语（美国）')
    assert.equal(certificateDirection(languagePair,false),languagePair)
    assert.equal(certificateQuote(order(bank),{languagePair}).choices.length,2)
  }
  assert.equal(certificateDirection('中文→英语；中文→日语；中→英',true),'中文（简体）→英语（美国）；中文→日语')
  assert.equal(certificateDirection('英语→中文',true),'英语→中文')
})
const directions=['英语（美国）','日语','韩语'].map(to=>'中文（简体）→'+to)
const other='其余各类证明文件'
const bank='银行流水'
const items=[
  {category:other,metric:'company_pages',unitSize:1,amount:'25'},
  {category:other,metric:'company_characters_no_spaces',unitSize:1000,amount:'125'},
  {category:bank,variant:'柜台打印版',metric:'company_pages',unitSize:1,amount:'35'},
  {category:bank,variant:'下载版',metric:'company_pages',unitSize:1,amount:'25'},
  {category:'出生证',metric:'company_documents',unitSize:1,amount:'20'},
]
const order=(category,count)=>({projectSubtypes:['翻译'],certificateCategory:category,certificateRates:{items,directions},
  wordCountMatrix:{company:{charactersNoSpaces:count,pages:2,documents:1,words:1},customer:{charactersNoSpaces:1234}}})
for (const languagePair of directions) test(languagePair,()=>{
  const row={languagePair,referenceId:'old',taxPrices:{unitPriceExclTax:1}}
  assert.equal(certificateQuote(order(other),row).choices.length,0)
  applyCertificateRate(row,certificateQuote(order(other,200),row).choices[0])
  assert.equal(row.metric,'company_pages')
  assert.equal(calculateCustomerPrice(row.amount,2,row.unitSize),'50.00')
  applyCertificateRate(row,certificateQuote(order(other,201),row).choices[0])
  assert.equal(calculateCustomerPrice(row.amount,201,row.unitSize),'25.13')
  assert.equal(ratePayload(row).tax_prices.unit_price_incl_tax,125)
  assert.equal(ratePayload(row).tax_prices.unit_price_excl_tax,null)
  assert.equal(row.referenceId,null)
  const versions=certificateQuote(order(bank),row).choices
  assert.deepEqual(versions.map(v=>v.variant),['柜台打印版','下载版'])
  assert.equal(row.amount,125)
  applyCertificateRate(row,versions[1])
  assert.equal(row.amount,25)
  assert.equal(row.unitSize,1)
  assert.equal(certificateQuote(order('出生证明'),row).choices[0].metric,'company_documents')
  assert.equal(certificateQuote(order(bank),undefined),null)
  assert.equal(certificateQuote(order(bank),{languagePair,projectSubtype:'校对'}),null)
  assert.equal(certificateQuote(order(bank),{languagePair:'英语→中文'}),null)
  assert.equal(certificateQuote({...order(bank),certificateRates:null},row),null)
})

const bankOrder=(variant)=>({...order(bank), languagePair:directions[0], certificate:{category:bank,variant}})

test('成绩单只有一份、没有我司页数时先带入含税页价，汇总母单不显示文件类型',()=>{
  const source={...order('成绩单'),clientShortName:'凯琛留学教育',projectName:'成绩单.pdf',languagePair:directions[0],
    wordCountMatrix:{company:{documents:1},customer:{pages:5}},
    certificateRates:{directions,items:[{category:'成绩单',metric:'company_pages',unitSize:1,amount:'65'}]}}
  const [price]=newCertificatePrices(source)
  assert.equal(price.taxPrices.unitPriceInclTax,65)
  assert.equal(price.metric,'company_pages')
  assert.equal(missingCertificateQuantity(source,price),'请补录我司页数')
  assert.equal(showCertificateField(source),true)
  const parent={...source,projectName:'申请材料',children:[source]}
  assert.equal(showCertificateField(parent),false)
  assert.equal(showCertificateField({...source,certificateApplicable:false}),false)
  assert.deepEqual(newCertificatePrices(parent),[])
  source.wordCountMatrix.company.pages=3
  assert.equal(missingCertificateQuantity(source,price),'')
})

test('银行流水空版本不得定价，选版后按含税页价重算，清空版本后恢复待选状态',()=>{
  const [price] = newCertificatePrices(bankOrder())
  assert.equal(price.amount,undefined)
  for (const [variant,amount] of [['下载版',25],['柜台打印版',35],[null,undefined]]) {
    assert.ok(fillCertificatePrice(bankOrder(variant),price))
    assert.equal(price.taxPrices.unitPriceInclTax,amount)
    assert.equal(price.taxPrices.unitPriceExclTax,undefined)
    assert.equal(price.metric,'company_pages')
    assert.equal(price.amount,amount)
  }
})

test('NAATI盖章和银行流水同向分别计价，非匹配口径和人工单价不覆盖',()=>{
  const source=bankOrder('柜台打印版')
  source.certificateRates={directions,items:[...items,{category:'',projectSubtype:'NAATI盖章',metric:'company_pages',unitSize:1,currency:'CNY',amount:'25'}]}
  source.projectSubtypes=['翻译','NAATI盖章']
  assert.deepEqual(newCertificatePrices(source).map(p=>[p.projectSubtype,p.amount]),[['翻译',35],['NAATI盖章',25]])
  for(const extra of [{currency:'USD'},{metric:'company_documents'},{projectSubtype:'NAATI翻译'},
    {metric:'company_pages',unitSize:2},{languagePair:'英语→中文'},{amount:0},{taxPrices:{unitPriceInclTax:19}},{manualReference:true}]){
    const price = {projectSubtype:'翻译',languagePair:'中-英',...extra}
    const before={...price}
    assert.equal(fillCertificatePrice(source,price),false)
    assert.deepEqual(price,before)
  }
  const [price]=newCertificatePrices(source)
  price.currency='USD'
  assert.equal(fillCertificatePrice(source,price),false)
  assert.equal(price.amount,undefined)
})
