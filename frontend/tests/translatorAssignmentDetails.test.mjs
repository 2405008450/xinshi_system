import test from 'node:test'
import assert from 'node:assert/strict'

import {
  buildTranslatorAssignmentDetailUpdates,
  getAssignedTranslatorSummary,
  normalizeTranslatorAssignmentDetails,
  toDateTimeInputValue,
  toNullablePrice,
} from '../src/utils/translatorAssignmentDetails.js'

test('母单按译员编号统计人数，同一人六笔派稿逐笔保留，同名不同人分别计数', () => {
  const assignedTranslators = Array.from({ length: 6 }, (_, index) => ({
    translatorId: 't1', translatorName: '测试甲', arrangementId: 'a' + index,
  }))
  assert.deepEqual(getAssignedTranslatorSummary({ assignedTranslators }), { primary: '测试甲', extraCount: 0 })
  assert.equal(normalizeTranslatorAssignmentDetails(assignedTranslators).length, 6)
  assignedTranslators.push({ translator_id: 't2', translator_name: '测试甲' })
  assert.deepEqual(getAssignedTranslatorSummary({ assignedTranslators }), { primary: '测试甲', extraCount: 1 })
  assert.deepEqual(getAssignedTranslatorSummary({ translatorName: '旧姓名' }), { primary: '旧姓名', extraCount: 0 })
  assert.deepEqual(getAssignedTranslatorSummary({}), { primary: '-', extraCount: 0 })
})

test('译员价格兼容 Decimal 字符串、零值和空值', () => {
  assert.equal(toNullablePrice('0.1234'), 0.1234)
  assert.equal(toNullablePrice(0), 0)
  assert.equal(toNullablePrice(null), null)
  assert.equal(toNullablePrice(''), null)
  assert.equal(toNullablePrice('invalid'), null)
})

test('回稿时间兼容接口 ISO 格式并转换为日期控件格式', () => {
  assert.equal(toDateTimeInputValue('2026-09-04T09:08:07'), '2026-09-04 09:08:07')
  assert.equal(toDateTimeInputValue('2026-09-04 09:08'), '2026-09-04 09:08:00')
  assert.equal(toDateTimeInputValue('2026-09-03T17:08:07Z'), '2026-09-04 01:08:07')
  assert.equal(toDateTimeInputValue('2026-09-04T01:08:07+08:00'), '2026-09-04 01:08:07')
  assert.equal(toDateTimeInputValue(null), '')
})

test('派稿译员数据同时兼容驼峰和下划线字段', () => {
  const normalized = normalizeTranslatorAssignmentDetails([
    {
      arrangementId: 'arrangement-1',
      translatorName: '陈彦嘉',
      translatorReturnTime: '2026-09-04T09:00:00',
      translatorUnitPrice: '0.1234',
      translatorTotalPrice: '100.00',
    },
    {
      arrangement_id: 'arrangement-2',
      translator_name: '测试译员',
      translator_unit_price: 0,
      translator_total_price: null,
    },
  ])

  assert.equal(normalized[0].translatorUnitPrice, 0.1234)
  assert.equal(normalized[0].translatorTotalPrice, 100)
  assert.equal(normalized[1].translatorUnitPrice, 0)
  assert.equal(normalized[1].translatorTotalPrice, null)
})

test('保存载荷保留零值、清空价格并整理完成情况', () => {
  const updates = buildTranslatorAssignmentDetailUpdates([{
    arrangementId: 'arrangement-1',
    returnTime: '2026-09-04 09:00:00',
    completionRemarks: '  已完成  ',
    translatorUnitPrice: 0,
    translatorTotalPrice: '',
  }])

  assert.deepEqual(updates, [{
    arrangementId: 'arrangement-1',
    translatorReturnTime: '2026-09-04 09:00:00',
    completionRemarks: '已完成',
    translatorUnitPrice: 0,
    translatorTotalPrice: null,
  }])
})
