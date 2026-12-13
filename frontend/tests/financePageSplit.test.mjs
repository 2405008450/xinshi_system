import test from 'node:test'
import assert from 'node:assert/strict'
import {aggregatesOrderPrices, financeSplitNotice, pricingAmounts} from '../src/utils/financePageSplit.js'
import {buildFinanceAuditRows} from '../src/utils/financeAuditRows.js'
import {calculateTaxOrderPriceTree} from '../src/utils/translationQuantityBasis.js'
import {paymentDraftTotals, settlementDraftTotals} from '../src/utils/paymentDraftTotals.js'
import {collectMatchTotals, isMatchableOrder, paymentMatchOrders} from '../src/utils/paymentOrderMatching.js'
import {financeParentOrderRows,indexFinanceClientOrders} from '../src/utils/financeClientOrderPagination.js'

function splitFile() {
  const rate = amount => ({currency:'CNY',metric:'company_pages',unitSize:1,
    taxPrices:{unitPriceExclTax:amount,unitPriceInclTax:amount*1.1}})
  const child = {id:'child',rootId:'source',pageSplit:{role:'child',label:'拆页子单'},prices:[rate(20)],
    wordCountMatrix:{company:{pages:2}},billingTaxMode:'excl_tax',billingTotals:{CNY:'40'},
    totalsExclTax:{CNY:'40'},totalsInclTax:{CNY:'44'}}
  return {id:'source',rootId:'source',pageSplit:{role:'source',label:'已拆页'},prices:[rate(10)],
    wordCountMatrix:{company:{pages:3}},billingTaxMode:'excl_tax',children:[child],
    pageSplitOwn:{billingTotals:{CNY:'30'}},billingTotals:{CNY:'70'}}
}

test('原单按剩余量单独计价，上一级才合计原单与拆页子单',()=>{
  const source=splitFile()
  const parent={pageSplit:{role:'summary'},children:[source],prices:[]}
  assert.equal(aggregatesOrderPrices(source),false)
  assert.equal(aggregatesOrderPrices(parent),true)
  assert.equal(aggregatesOrderPrices({children:[{}]}),true)
  assert.equal(pricingAmounts(source).billingTotals.CNY,'30')
  assert.equal(calculateTaxOrderPriceTree(source).excl.totals.CNY,'30.00')
  assert.equal(calculateTaxOrderPriceTree(source).incl.totals.CNY,'33.00')
  assert.equal(calculateTaxOrderPriceTree(parent).excl.totals.CNY,'70.00')
  assert.equal(calculateTaxOrderPriceTree(parent).incl.totals.CNY,'77.00')
  // 当原单和拆页子单原来单价相同时，修改原单价格不应改变子单单价。
  const before=source.children[0].prices
  assert.equal(calculateTaxOrderPriceTree(source,before).excl.totals.CNY,'30.00')
  source.children[0].prices=[]
  assert.equal(calculateTaxOrderPriceTree(parent).excl.incomplete,true)
  assert.equal(calculateTaxOrderPriceTree(source).excl.incomplete,false)
})

test('原单即母订单时，付款与开票按草稿加拆页子单，原单金额保持独立',()=>{
  const source=splitFile()
  source.totalAdjustmentExcl='27.80'
  const totals=calculateTaxOrderPriceTree(source)
  const amount=(items,key='billing:CNY')=>items.find(item=>item.key===key).amount
  assert.equal(amount(paymentDraftTotals(source,totals)),'27.80')
  assert.equal(amount(settlementDraftTotals(source,totals)),'67.80')
  assert.equal(amount(settlementDraftTotals(source,totals),'incl:CNY'),'77.00')
  assert.equal(source.billingTotals.CNY,'70')
  source.rootId='parent'
  assert.equal(amount(settlementDraftTotals(source,totals)),'27.80')
})

test('发票和收款结算保留拆页标识，跨项目显示受影响项目数',()=>{
  const page_split={role:'summary',label:'含拆页项目'}
  const unit={id:'unit',ledger_kind:'statement',audit_projects:[{id:'first',page_split},{id:'second'}]}
  const [row]=buildFinanceAuditRows([unit])
  assert.equal(financeSplitNotice(row.projects[0]).label,page_split.label)
  assert.match(financeSplitNotice(row).label,/1 个项目/)
  assert.equal(financeSplitNotice(row.projects[1]),null)
  assert.equal(financeSplitNotice({unit:{page_split}}).label,page_split.label)
})

test('付款匹配原单或拆页子单可分别选择和合选，选更高层级时不能重复累计',()=>{
  const source=splitFile()
  const rows=paymentMatchOrders(source)
  assert.equal(rows[0].id,'source')
  assert.equal(isMatchableOrder(source,'CNY'),true)
  assert.deepEqual(collectMatchTotals(rows,new Set(['source'])),{CNY:'30.00'})
  assert.deepEqual(collectMatchTotals(rows,new Set(['child'])),{CNY:'40.00'})
  assert.deepEqual(collectMatchTotals(rows,new Set(['source','child'])),{CNY:'70.00'})
  const parent={id:'parent',billingTotals:{CNY:'70.00'},children:rows}
  assert.deepEqual(collectMatchTotals([parent],new Set(['parent','source','child'])),{CNY:'70.00'})
})

test('按客户或按母单折叠时，保留原单及拆页子单，普通项目仍能折叠',()=>{
  const roots=[{id:'summary',pageSplit:{role:'summary'},children:[splitFile()]},
    {id:'normal',children:[{id:'normal-file'}]}]
  const [split,normal]=financeParentOrderRows(roots)
  assert.equal(split.children[0].children[0].id,'child')
  assert.equal(normal.children.length,0)
  assert.equal(indexFinanceClientOrders(roots,()=>false).total,4)
})
