import test from 'node:test'
import assert from 'node:assert/strict'
import {recentGroupSessions,isActiveChatSession} from '../src/utils/chatSessionList.js'

test('私聊旁的近期群聊独立于私聊筛选，只保留群聊并按置顶及最新消息排序',()=>{
 const sessions=[
  {key:'direct:a',projectType:'direct',projectId:'a',pinned:true,unread:99},
  {key:'discussion:b',projectType:'discussion',projectId:'b',pinned:true,lastMessage:{createdAt:'2026-12-04T10:00:00+08:00'}},
  {key:'translation:c',projectType:'translation',projectId:'c',lastMessage:{createdAt:'2026-12-04T11:00:00+08:00'}},
  {key:'discussion:d',projectType:'discussion',projectId:'d',lastMessage:{createdAt:'2026-12-03T11:00:00+08:00'}},
 ]
 const rows=recentGroupSessions(sessions,'direct:a')
 assert.deepEqual(rows.map(row=>row.key),['discussion:b','translation:c','discussion:d'])
 assert.ok(rows.every(row=>!isActiveChatSession(row,'direct:a')))
 assert.ok(isActiveChatSession(rows[0],'discussion:b'))
 assert.ok(!isActiveChatSession(rows[1],'discussion:b'))
 assert.equal(sessions.length,4)
})
test('置顶、收藏、未读不代表选中，合并订单按实际活动子会话显示选中状态',()=>{
 assert.equal(isActiveChatSession({key:'a',pinned:true,starred:true,unread:3},'direct:b'),false)
 assert.equal(isActiveChatSession({key:'a',variants:[{key:'child'}]},'child'),true)
 assert.equal(isActiveChatSession({key:'a'},''),false)
})
