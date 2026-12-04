import test from 'node:test'
import assert from 'node:assert/strict'
import {recentGroupSessions,isActiveChatSession} from '../src/utils/chatSessionList.js'

test('私聊旁的近期群聊排除私聊及置顶群聊，其余按最新消息排序',()=>{
 const sessions=[
  {key:'direct:a',projectType:'direct',projectId:'a',pinned:true,unread:99},
  {key:'discussion:b',projectType:'discussion',projectId:'b',pinned:true,lastMessage:{createdAt:'2026-12-04T10:00:00+08:00'}},
  {key:'translation:c',projectType:'translation',projectId:'c',lastMessage:{createdAt:'2026-12-04T11:00:00+08:00'}},
  {key:'discussion:d',projectType:'discussion',projectId:'d',lastMessage:{createdAt:'2026-12-03T11:00:00+08:00'}},
 ]
 const rows=recentGroupSessions(sessions,'direct:a')
 assert.deepEqual(rows.map(row=>row.key),['translation:c','discussion:d'])
 assert.ok(rows.every(row=>!isActiveChatSession(row,'direct:a')))
 assert.ok(isActiveChatSession(rows[0],'translation:c'))
 assert.ok(!isActiveChatSession(rows[1],'translation:c'))
 assert.equal(sessions.length,4)
})

test('置顶后从近期隐藏，取消置顶后恢复；合并订单不带入已置顶的子会话',()=>{
 const parent={key:'annotation:p',projectType:'annotation',subtitle:'AP-261204-001',opened:true}
 const child={key:'annotation:c',projectType:'annotation',subtitle:'AP-261204-001.001',pinned:true,opened:true}
 const sessions=[parent,child]
 assert.deepEqual(recentGroupSessions(sessions,child.key)[0].variants.map(row=>row.key),[parent.key])
 parent.pinned=true
 assert.equal(recentGroupSessions(sessions,parent.key).length,0)
 child.pinned=false
 assert.deepEqual(recentGroupSessions(sessions,child.key)[0].variants.map(row=>row.key),[child.key])
})
test('置顶、收藏、未读不代表选中，合并订单按实际活动子会话显示选中状态',()=>{
 assert.equal(isActiveChatSession({key:'a',pinned:true,starred:true,unread:3},'direct:b'),false)
 assert.equal(isActiveChatSession({key:'a',variants:[{key:'child'}]},'child'),true)
 assert.equal(isActiveChatSession({key:'a'},''),false)
})
