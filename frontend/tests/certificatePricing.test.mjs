import test from 'node:test'
import assert from 'node:assert/strict'
import {applyCertificateRate,certificateQuote} from '../src/utils/certificatePricing.js'
import {calculateCustomerPrice} from '../src/utils/translationCustomerFinance.js'
import {ratePayload} from '../src/utils/customerTranslationRates.js'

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
