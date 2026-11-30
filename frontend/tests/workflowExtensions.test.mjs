import test from 'node:test'
import assert from 'node:assert/strict'
import {filterAndSortRows} from '../src/utils/mainTableTransforms.js'
import {buildMessageMenu} from '../src/utils/chatMessageMenu.js'
const value=(row,key)=>row[key]
test('表格筛选按关键词AND与多字段AND，特殊符号作为普通文本',()=>{
 const rows=[{id:1,name:'BB-AA 100%',state:'已完成'},{id:2,name:'AA',state:'已完成'},{id:3,name:'BB AA 100%',state:'处理中'}]
 assert.deepEqual(filterAndSortRows(rows,[{field:'name',value:'aa bb %'},{field:'state',value:'已完成'}],'','',value).map(x=>x.id),[1])
 assert.equal(rows.length,3)
})
test('表格数字自然排序支持升降序且不修改原数据',()=>{
 const rows=[{n:'DT-10'},{n:'DT-2'},{n:'DT-1'}]
 assert.deepEqual(filterAndSortRows(rows,[],'n','ascending',value).map(x=>x.n),['DT-1','DT-2','DT-10'])
 assert.deepEqual(filterAndSortRows(rows,[],'n','descending',value).map(x=>x.n),['DT-10','DT-2','DT-1'])
 assert.equal(rows[0].n,'DT-10')
})
test('消息任务进度紧跟收到，撤回与非文本消息不提供入口',()=>{
 const handlers={acknowledge:()=>{},'task-progress':()=>{}}
 assert.deepEqual(buildMessageMenu({content:'待处理',senderUserId:'other'},{handlers,currentUserId:'me'}).map(x=>x.id),['acknowledge','task-progress'])
 assert.deepEqual(buildMessageMenu({content:'',senderUserId:'me'},{handlers,currentUserId:'me'}),[])
 assert.deepEqual(buildMessageMenu({content:'撤回',recalledAt:'now'},{handlers}),[])
})
