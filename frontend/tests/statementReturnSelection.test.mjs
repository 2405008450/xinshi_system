import test from 'node:test'
import assert from 'node:assert/strict'
import {statementReturnIds,resolveStatementReturn,generatedStatementIds,appendHistoricalStatements,refreshHistoricalStatementStatuses} from '../src/utils/statementReturnSelection.js'

test('historical display preserves void status, keeps multiple versions and does not mutate snapshots',()=>{
  const version={id:'v1',revision:1,documents:[{id:'same-board',status:'void',statement:{rows:[{quantity:'10'}]}}]}
  const first=appendHistoricalStatements([],version)
  assert.equal(first[0].status,'void')
  assert.equal(appendHistoricalStatements(first,version).length,1)
  const both=appendHistoricalStatements(first,{...version,id:'v2',revision:2})
  assert.equal(both.length,2)
  first[0].statement.rows[0].quantity='99'
  assert.equal(version.documents[0].statement.rows[0].quantity,'10')
  const active={...first[0],status:'active'}
  assert.equal(refreshHistoricalStatementStatuses([active],[{id:'same-board',status:'void'}])[0].status,'void')
  assert.equal(refreshHistoricalStatementStatuses([active],[{id:'same-board',status:'active',active_history_id:'v2'}])[0].status,'void')
})

test('generation selects exact new active documents instead of old focused or historical versions',()=>{
  const documents=[{id:'old',status:'void'},{id:'other',status:'active'},{id:'new',status:'active'}]
  assert.deepEqual(generatedStatementIds({documents,generated_board_ids:['new']},['old'],'old'),['new'])
  assert.deepEqual(generatedStatementIds({documents,generated_board_ids:['old','missing','new','new']}),['new'])
  assert.deepEqual(generatedStatementIds({documents},['old','other']),['new'])
  assert.deepEqual(generatedStatementIds({documents,generated_board_ids:['other']},['other'],'other'),['other'])
})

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
