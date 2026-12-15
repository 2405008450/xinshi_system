import {test} from 'node:test'
import assert from 'node:assert/strict'
import {countFileBatches, workloadTotals, recallOrders} from '../src/utils/translationFileCounts.js'

test('目录重算累加所有成功文件，页数不完整时保留旧页数，失败不覆盖',()=>{
  const files=[{status:'counted',name:'a.pdf',words:2,pages:1,characters_no_spaces:5},
    {status:'counted',name:'nested/a.pdf',words:3,characters_no_spaces:6,certificate:{documents:2}}]
  assert.deepEqual(workloadTotals(files,'full'),{words:5,characters_no_spaces:11,documents:3})
  assert.deepEqual(workloadTotals(files,'pages_only'),{documents:3})
  assert.throws(()=>workloadTotals([]))
  assert.throws(()=>workloadTotals([...files,{status:'failed'}]))
  assert.deepEqual([...countFileBatches(Array(101).fill({size:1}))].map(batch=>batch.length),[50,50,1])
})

test('目录展开按订单层级去重，不修改原编号和名称',()=>{
  const folder={subOrderNo:'T.001',folderInfo:{}}
  const file={subOrderNo:'T.001.001',subProjectName:'x.pdf'}
  const second={subOrderNo:'T.002',subProjectName:'x.pdf'}
  const all=[folder,file,second]
  const before=structuredClone(all)
  assert.deepEqual(recallOrders(all,[folder,file]),[file])
  assert.deepEqual(recallOrders(all,all),[file,second])
  assert.deepEqual(all,before)
})
