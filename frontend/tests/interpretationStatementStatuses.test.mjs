import test from 'node:test'
import assert from 'node:assert/strict'
import {defaultInterpretationStatementStatuses,matchesInterpretationStatementStatus} from '../src/utils/interpretationStatementStatuses.js'
test('default statement scope contains the five execution and settled states by default',()=>{
  const selected=defaultInterpretationStatementStatuses()
  assert.deepEqual(selected,['deal_pending_execution','in_progress','partially_cancelled','ended','settled'])
  for(const project_status of selected)assert.equal(matchesInterpretationStatementStatus({project_status},selected),true)
  for(const project_status of ['initial_follow_up','cancelled',''])assert.equal(matchesInterpretationStatementStatus({project_status},selected),false)
  assert.equal(matchesInterpretationStatementStatus({project_status:'已结束'},selected),true)
  assert.equal(matchesInterpretationStatementStatus({project_status:'已结款'},selected),true)
  selected.pop();assert.equal(defaultInterpretationStatementStatuses().includes('settled'),true)
})
test('manual selection and clearing override the default rather than silently retaining it',()=>{
  assert.equal(matchesInterpretationStatementStatus({project_status:'settled'},['settled']),true)
  assert.equal(matchesInterpretationStatementStatus({project_status:'ended'},['settled']),false)
  assert.equal(matchesInterpretationStatementStatus({project_status:'settled'},[]),true)
})
