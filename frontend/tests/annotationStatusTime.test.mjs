import test from 'node:test'
import assert from 'node:assert/strict'
import { needsStatusTimeConfirmation, statusTimeOnSelect, statusTimePayload } from '../src/utils/annotationStatusTime.js'
import { groupAnnotationProgressRows } from '../src/utils/annotationProgress.js'

const baseline = { projectStatus: 'project_in_progress', statusEffectiveOn: '2026-12-09T15:31:32.120345+08:00' }
const target = 'trial_partially_passed'

test('回切状态采用香港当前时间，撤销切换不丢失原时间精度', () => {
  const time = statusTimeOnSelect(target, baseline, new Date('2026-12-21T07:46:45Z'))
  assert.equal(time, '2026-12-21 15:46:45')
  assert.equal(statusTimePayload({ projectStatus: target, statusEffectiveOn: time }, baseline), '2026-12-21T15:46:45+08:00')
  const original = statusTimeOnSelect(baseline.projectStatus, baseline)
  assert.equal(statusTimePayload({ ...baseline, statusEffectiveOn: original }, baseline), baseline.statusEffectiveOn)
  assert.equal(needsStatusTimeConfirmation(baseline, target, time), false)
  assert.equal(needsStatusTimeConfirmation(baseline, target, original), true)
  assert.equal(needsStatusTimeConfirmation(baseline, baseline.projectStatus, original), false)
  assert.equal(needsStatusTimeConfirmation(baseline, target, '2026-10-21 18:18:24'), true)
})

test('重复状态同一生效时间，保留空备注回切节点和早期进度归属', () => {
  const first = { id:'first', entryKind:'status', toStatus:target, effectiveOn:'2026-10-21', changedAt:'2026-10-21' }
  const groups = groupAnnotationProgressRows([
    first,
    { ...first, id:'return', fromStatus:baseline.projectStatus, changedAt:'2026-12-21' },
    { id:'note', entryKind:'progress', toStatus:target, effectiveOn:'2026-11-11', changedAt:'2026-11-11', changeNote:'已交付' },
  ], target)
  assert.equal(groups[0].isCurrent, true)
  assert.equal(groups[0].id, 'return')
  assert.equal(groups[0].children.length, 0)
  assert.equal(groups[1].children[0].id, 'note')
})
