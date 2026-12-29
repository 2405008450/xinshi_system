import test from 'node:test'
import assert from 'node:assert/strict'
import {ledgerGroups,ledgerShortLabel,toggleLedgerColumns} from '../src/utils/ledgerColumnLayout.js'
import {financeProcessColumns} from '../src/utils/financeProcessTable.js'
import {financeAuditColumns} from '../src/utils/financeAuditRows.js'

test('流程批量折叠只覆盖状态列，保留已单独折叠的项目名称',()=>{
  const groups=ledgerGroups('process',financeProcessColumns)
  const keys=groups.flatMap(g=>g.keys)
  assert.deepEqual(keys,financeProcessColumns.slice(4).map(c=>c.key))
  const initial=new Set(['price','project_name'])
  const folded=toggleLedgerColumns(initial,keys)
  assert.equal(folded.size,10)
  assert.deepEqual(toggleLedgerColumns(folded,keys),new Set(['project_name']))
  assert.equal(initial.size,2)
  assert.equal(ledgerShortLabel({key:'workload',label:'人数填写'}),'人数')
})

test('查账与追账按当前已选字段分组，隐藏的列不参与折叠',()=>{
  const columns=[...financeAuditColumns.filter(c=>['amount','customer','invoice','notes'].includes(c.key)),{key:'followupCount'}]
  assert.deepEqual(ledgerGroups('audit',columns).map(g=>g.keys),[['amount'],['notes','invoice']])
  assert.deepEqual(ledgerGroups('collection',columns).map(g=>g.keys),[['amount'],['notes','followupCount']])
  assert.deepEqual(ledgerGroups('process',[]),[])
})
