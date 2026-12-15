import test from 'node:test'
import assert from 'node:assert/strict'
import {syncStatementCertificates} from '../src/utils/statementCertificates.js'

test('凯琛对账单同步订单分类，保留手工编辑和单价', () => {
  const rows = [
    {task_id:'a',file_type_secondary:'身份证',remarks:'手工备注',subtotal:'36'},
    {task_id:'b',file_type_secondary:'发票'},
    {task_id:'a',certificate_categories:{a:'身份证',b:'发票'},file_type_secondary:'身份证、发票'},
  ]
  const statement = {student_statement:true,rows}
  syncStatementCertificates(statement,{id:'a',certificateCategory:'成绩单'})
  assert.deepEqual(rows[0],{task_id:'a',file_type_secondary:'成绩单',remarks:'手工备注',subtotal:'36'})
  assert.equal(rows[1].file_type_secondary,'发票')
  assert.equal(rows[2].file_type_secondary,'成绩单、发票')
  syncStatementCertificates(statement,{id:'a',certificate:null})
  assert.equal(rows[0].file_type_secondary,'')
  assert.equal(rows[2].file_type_secondary,'发票')
  syncStatementCertificates({rows},{id:'b',certificateCategory:'身份证'})
  assert.equal(rows[1].file_type_secondary,'发票')
})
