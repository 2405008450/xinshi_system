import test from 'node:test'
import assert from 'node:assert/strict'
import { statementExportParams } from '../src/utils/statementExportParams.js'
import { formatValidationErrors } from '../src/utils/errorMessages.js'

test('对账单导出忽略空选项，保留精度、印章和账单编号', () => {
  const source = { mode: '', settlement_scope: ' ', client_name_mode: null, sub_client_display: undefined,
    board_ids: ['a'], expected_stamp: false, total_decimals: 0 }
  assert.deepEqual(statementExportParams(source), { board_ids: ['a'], expected_stamp: false, total_decimals: 0 })
  assert.equal(source.mode, '')
})

test('显示方式和结算范围不串用，不以普通结算替换未知范围', () => {
  const options = { mode: 'all', settlement_scope: 'special', client_name_mode: 'hidden', sub_client_display: 'column' }
  assert.deepEqual(statementExportParams({ ...options, mode: ' ALL ', settlement_scope: 'special ' }), options)
  assert.throws(() => statementExportParams({ settlement_scope: 'wrong' }), /结算范围/)
})

test('文件下载校验错误指出具体选项', () => {
  for (const format of ['excel', 'pdf']) {
    const error = [{ loc: ['query', 'sub_client_display'], msg: '选项值无效', type: 'literal_error' }]
    assert.match(formatValidationErrors(error, '/translation-statement-workspaces/id/' + format), /子客户显示方式/)
  }
})
