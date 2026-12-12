import assert from 'node:assert/strict'
import test from 'node:test'
import { buildMessageMenu, clampMessageMenu } from '../src/utils/chatMessageMenu.js'
import { parseTopicNavigation, topicNavigationKey } from '../src/composables/useChatTopicNavigation.js'
const handlers = Object.fromEntries(['copy','reply','favorite','acknowledge','progress','select','recall'].map(key=>[key,()=>{}]))

test('新增技术开发任务仅在调用方授权的普通文字消息显示',()=>{
  const row={content:'需要开发接口',messageType:'user'}
  assert.equal(buildMessageMenu(row,{handlers}).some(item=>item.id==='development-task'),false)
  const allowed={...handlers,'development-task':()=>{}}
  assert.equal(buildMessageMenu(row,{handlers:allowed}).find(item=>item.id==='development-task').label,'新增技术开发任务')
  for(const extra of [{content:''},{recalledAt:'2026-10-30'},{messageType:'system'}])
    assert.equal(buildMessageMenu({...row,...extra},{handlers:allowed}).some(item=>item.id==='development-task'),false)
})
test('添加到子任务仅对授权的普通文字消息开放',()=>{
  const handlers={'development-subtask':()=>{}}
  assert.equal(buildMessageMenu({content:'需求'},{handlers}).find(x=>x.id==='development-subtask').label,'添加到子任务')
  for(const row of [{content:'需求'},{content:''},{content:'需求',messageType:'system'},{content:'需求',recalledAt:'已撤回'}]){
    assert.equal(buildMessageMenu(row).some(x=>x.id==='development-subtask'),false)
    if(row.content!=='需求'||row.messageType||row.recalledAt)assert.equal(buildMessageMenu(row,{handlers}).some(x=>x.id==='development-subtask'),false)
  }
})

test('消息菜单按照消息状态和权限限制操作',()=>{
  const row={content:'正文',messageType:'user',senderUserId:'other',canClassify:true,canRecall:true}
  assert.deepEqual(buildMessageMenu(row,{handlers,currentUserId:'me',canCollect:true,canProgress:true}).map(x=>x.id),['copy','reply','favorite','acknowledge','collect','progress','select'])
  assert.equal(buildMessageMenu(row,{canCollect:true}).find(x=>x.id==='collect').label,'分类保存和通知')
  assert.deepEqual(buildMessageMenu({...row,recalledAt:'已撤回'},{handlers}),[])
  assert.deepEqual(buildMessageMenu({...row,messageType:'handover'},{handlers,canCollect:true}).map(x=>x.id),['copy','favorite'])
  assert.deepEqual(buildMessageMenu({...row,canClassify:false,canRecall:false,senderUserId:'me'},{handlers,currentUserId:'me'}).map(x=>x.id),['copy','reply','favorite'])
  assert.equal(buildMessageMenu(row,{handlers:{...handlers,canAcknowledge:()=>false}}).some(x=>x.id==='acknowledge'),false)
  assert.equal(buildMessageMenu({...row,content:''},{handlers,canCollect:true,canProgress:true}).some(x=>['collect','progress','select'].includes(x.id)),false)
})
test('选中文字、收藏及自己的撤回文案',()=>{
 const items=buildMessageMenu({content:'文字',senderUserId:'me',isFavorited:true,canRecall:true},{handlers,currentUserId:'me',excerpt:'选中',canProgress:true})
 assert.equal(items.find(x=>x.id==='copy').label,'复制选中内容')
 assert.equal(items.find(x=>x.id==='favorite').label,'取消消息收藏')
 assert.equal(items.find(x=>x.id==='progress').label,'添加选中内容为进度')
 assert.equal(items.find(x=>x.id==='recall').label,'撤回')
})
test('菜单在视口边缘向内移动，保留边距',()=>{
 assert.deepEqual(clampMessageMenu({x:388,y:840},{width:218,height:310},{width:390,height:844}),{left:164,top:526})
 assert.deepEqual(clampMessageMenu({x:-5,y:-10},{width:218,height:310},{width:390,height:844}),{left:8,top:8})
})
test('主题折叠配置按账号隔离、验证并清理损坏数据',()=>{
 assert.notEqual(topicNavigationKey('a'),topicNavigationKey('b'))
 assert.deepEqual(parseTopicNavigation({collapsed:false,expanded:[]}),{collapsed:false,expanded:[]})
 assert.deepEqual(parseTopicNavigation({collapsed:true,expanded:['root','root',null,2]}),{collapsed:true,expanded:['root']})
 assert.throws(()=>parseTopicNavigation({collapsed:'yes',expanded:[]}))
 assert.throws(()=>parseTopicNavigation({collapsed:false,expanded:{}}))
})
