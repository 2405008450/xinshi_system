import test from 'node:test'
import assert from 'node:assert/strict'
import { discussionMessagePayload, pendingDiscussionNames, resolveDiscussionNames } from '../src/utils/discussionMessagePayload.js'

test('连续提及保留已选人，补齐粘贴的群成员并在重试时保留两个 ID', () => {
  const users = [{id:'a',name:'张三'}, {id:'b',name:'李四'}]
  const content = '@张三 @李四'
  assert.deepEqual(pendingDiscussionNames(content), ['张三','李四'])
  assert.deepEqual(pendingDiscussionNames(content, users), [])
  const names = pendingDiscussionNames(content, users.slice(0,1))
  assert.deepEqual(names, ['李四'])
  const {people} = resolveDiscussionNames(names, users, 'me')
  const payload = discussionMessagePayload({content,mentionedUserIds:['a',...people.map(p=>p.id)]})
  assert.deepEqual(discussionMessagePayload(payload).mentionedUserIds,['a','b'])
})

test('排除邮箱、重复项、同名、自己、群外和群组，不能用短名匹配长名', () => {
  const names = pendingDiscussionNames('a@b.cn ＠张三，@张三@李四 @自己 @全名 @所有人 @所有项目经理+客户经理 @部门【财务】', [{name:'全'}])
  assert.deepEqual(names,['张三','李四','自己','全名','所有人','所有项目经理+客户经理','部门【财务】'])
  const users = [{id:'a',name:'张三'},{id:'b',name:'张三'},{id:'c',name:'李四',outside:true},{id:'me',name:'自己'}]
  assert.deepEqual(resolveDiscussionNames(names,users,'me'),{people:[],unresolved:names})
})

test('主动取消补充提醒后重试也应保留纯文本选择', () => {
  const payload = discussionMessagePayload({content:'@张三',skipInlineMentions:true})
  assert.equal(discussionMessagePayload(payload).skipInlineMentions,true)
})

test('普通讨论消息不提交本地候选人员状态', () => {
  assert.deepEqual(discussionMessagePayload({content:'测试',clientMessageId:'retry-id',selectedUsers:[]}), {
    content:'测试',clientMessageId:'retry-id',replyToId:null,mentionedUserIds:[],mentionAll:false,
  })
})
test('@人员、@所有人和引用保留业务字段；旧失败草稿重试保持幂等编号并移除多余字段', () => {
  const oldDraft = {content:'@所有人 请查看',clientMessageId:'same-id',replyToId:'123',mentionedUserIds:['member'],mentionAll:true,selectedUsers:[{id:'__all__',name:'所有人'}]}
  const payload = discussionMessagePayload(oldDraft)
  assert.deepEqual(payload,{content:oldDraft.content,clientMessageId:'same-id',replyToId:'123',mentionedUserIds:['member'],mentionAll:true})
  assert.deepEqual(discussionMessagePayload(payload),payload)
  assert.equal(oldDraft.selectedUsers.length,1)
})
