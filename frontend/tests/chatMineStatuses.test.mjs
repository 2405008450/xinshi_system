import test from 'node:test'
import assert from 'node:assert/strict'
import { mineStatusParams, normalizeMineStatuses } from '../src/utils/chatMineStatuses.js'

test('各类项目独立多选，清空一类不会限制该类项目', () => {
  const selected = { translation: ['confirmed', 'paused'], annotation: ['trial_passed'], recruitment: [] }
  assert.deepEqual(mineStatusParams(selected), {
    translation_statuses: 'confirmed,paused', annotation_statuses: 'trial_passed',
  })
  assert.deepEqual(mineStatusParams({ ...selected, translation: [] }), { annotation_statuses: 'trial_passed' })
})

test('忽略旧配置和无效状态，临时筛选不改变个人默认值', () => {
  const saved = normalizeMineStatuses({ interpretation: ['ended','ended','bad'], translation: 'bad', invalid: ['paused'] })
  const temporary = normalizeMineStatuses(saved)
  temporary.interpretation.length = 0
  assert.deepEqual(mineStatusParams(temporary), {})
  assert.deepEqual(mineStatusParams(saved), { interpretation_statuses: 'ended' })
  assert.deepEqual(mineStatusParams(null), {})
})
