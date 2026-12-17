import test from 'node:test'
import assert from 'node:assert/strict'
import {automaticAccounts, receiptDetails, reviewVersion} from '../src/utils/incomingAccounts.js'

test('全部收款方式均可参与核对', () => {
  assert.equal(automaticAccounts.length,13)
  assert.equal(new Set(automaticAccounts).size,13)
})

test('只显示实际提取字段，保留英文空格，隐藏空标签及重复账号', () => {
  const row = {
    counterparty:'123456',
    transaction_fields:[
      {label:'对方账户', value:'123 456'},
      {label:'账户名',value:'West Bay'},
      {label:'摘要',value:'—'},
      {label:'交易渠道',value:' '},
    ],
    transaction_remark_items:[{label:'附言',value:'结算尾款'}],
  }
  assert.deepEqual(receiptDetails(row),[
    {label:'对方账户',value:'123 456'},
    {label:'账户名',value:'West Bay'},
    {label:'附言',value:'结算尾款'},
  ])
  assert.deepEqual(receiptDetails({}),[])
})

test('旧提取记录的账户与备注可查询，订正与核对使用最新版本',()=>{
  const row={transaction_accounts:'对方户名：演示客户',transaction_remark:'第二期',
    edited_at:'2026-12-18T00:01:00+08:00',reviewed_at:'2026-12-17T20:00:00+08:00'}
  assert.deepEqual(receiptDetails(row),[{label:'对方户名',value:'演示客户'},{label:'备注',value:'第二期'}])
  assert.equal(reviewVersion(row),row.edited_at)
  assert.equal(reviewVersion({...row,edited_at:null}),row.reviewed_at)
})
