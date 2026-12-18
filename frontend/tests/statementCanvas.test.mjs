import assert from 'node:assert/strict'
import test from 'node:test'
import { canvasBoards, freeStatementPosition, relativeStatementPoint, statementFrameKey } from '../src/utils/statementCanvas.js'

test('同一版本同一单据只展示一次，不同历史版本和当前单能单独移动', () => {
  const live = { id:'b1', active_history_id:'v3', status:'active' }
  const old = { id:'b1', versionId:'v1', displayKey:'v1:b1', status:'void' }
  const second = { ...old, versionId:'v2', displayKey:'v2:b1' }
  const current = { ...old, versionId:'v3', displayKey:'v3:b1', status:'active' }
  const history = [old, second, current, { ...old }]
  const all = canvasBoards([live], history)
  assert.deepEqual(all, [live, old, second])
  assert.equal(new Set(all.map(statementFrameKey)).size, 3)
  assert.deepEqual(canvasBoards([], history), [old, second, current])
  assert.deepEqual(canvasBoards([{id:'b1',status:'active'}], [current]), [{id:'b1',status:'active'}])
  assert.equal(history.length, 4)
})

test('已有单据拉宽后再移入一张，避让已占区域，空间不足时另起一行', () => {
  const size = {width:960,height:720}
  const occupied = [{x:0,y:0,width:1200,height:810}]
  const second = freeStatementPosition(occupied, size, 2940)
  assert.deepEqual(second, {x:1220,y:0})
  occupied.push({...size, ...second})
  assert.deepEqual(freeStatementPosition(occupied,size,2940), {x:1220,y:740})
  const third = freeStatementPosition(occupied, size, 2940, {x:0,y:0})
  assert.notDeepEqual(third, {x:0,y:0})
  assert.deepEqual(freeStatementPosition(occupied,size,2940,{x:10,y:1010}),{x:10,y:1010})
})

test('系统缩放和画布缩放同时生效，滚动后拖动位置仍按画布坐标计算', () => {
  const canvas = {
    offsetWidth:2000, offsetHeight:1000,
    getBoundingClientRect:()=>({left:-80,top:100,width:1200,height:600}),
  }
  assert.deepEqual(relativeStatementPoint({clientX:280,clientY:220},canvas),{x:600,y:200})
})
