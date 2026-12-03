import test from 'node:test'
import assert from 'node:assert/strict'
import {computed,ref} from 'vue'
import {directUnreadCount} from '../src/utils/chatSessionList.js'

test('私聊按消息条数合计，排除群聊、提及和手工未读，不重复统计同一会话的小窗',()=>{
 assert.equal(directUnreadCount([
  {projectType:'direct',projectId:'a',unread:3},
  {kind:'direct',projectId:'a',key:'duplicate:a',unread:3},
  {kind:'direct',projectId:'b',unread:2},
  {projectType:'discussion',projectId:'c',unread:20},
  {projectType:'direct',projectId:'d',unread:0,mentionUnread:5,manualUnread:true},
  {projectType:'direct',projectId:'e',unread:-1},
  {projectType:'direct',projectId:'f',unread:Infinity},
 ]),5)
})
test('新消息到达后累计，已读后减为零；不依赖当前标签、关键词及分页',()=>{
 const sessions=ref([{kind:'direct',projectId:'a',unread:0}])
 const total=computed(()=>directUnreadCount(sessions.value))
 assert.equal(total.value,0)
 sessions.value[0].unread=1;assert.equal(total.value,1)
 sessions.value.push({kind:'direct',projectId:'b',unread:'101'});assert.equal(total.value,102)
 sessions.value[0].unread=0;assert.equal(total.value,101)
 sessions.value[1].unread=0;assert.equal(total.value,0)
})
