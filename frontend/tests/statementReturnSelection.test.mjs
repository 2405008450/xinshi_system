import test from 'node:test'
import assert from 'node:assert/strict'
import {statementReturnIds,resolveStatementReturn} from '../src/utils/statementReturnSelection.js'

test('historical selection returns all active boards and deduplicates versions',()=>{
  assert.deepEqual(statementReturnIds([
    {status:'active',active_board_ids:['oct','nov']},
    {status:'active',active_board_ids:['nov','dec']},
    {status:'void',active_board_ids:['old']},
  ],true),['oct','nov','dec'])
})
test('return revalidates every selected board and rejects stale selection',()=>{
  const boards=[{id:'oct',status:'active'},{id:'nov',status:'active'},{id:'old',status:'void'}]
  assert.deepEqual(resolveStatementReturn(boards,['nov','oct','nov']).map(x=>x.id),['nov','oct'])
  assert.deepEqual(resolveStatementReturn(boards,['oct','old']),[])
  assert.deepEqual(resolveStatementReturn(boards,['missing']),[])
  assert.deepEqual(resolveStatementReturn(boards,[]),[])
  assert.deepEqual(statementReturnIds(boards),['oct','nov'])
})
