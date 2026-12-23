import test from 'node:test'
import assert from 'node:assert/strict'
import {mentionAudience} from '../src/utils/mentionAudience.js'
import {departmentMention, hasSelectedMention, mentionSelection} from '../src/utils/chatMentionInput.js'
import {discussionMessagePayload} from '../src/utils/discussionMessagePayload.js'
import {captureRecallDraft, combineRecallDraft} from '../src/utils/recallDrafts.js'
import {undisplayedMentions} from '../src/utils/chatMentions.js'

test('部门候选仅统计当前会话成员，兼任部门可单选，展开群外人员不扩大名单',()=>{
  const members=[
    {id:'self',name:'我',mentionDepartments:['本人部门']},
    {id:'a',name:'甲',mentionDepartments:['客户部','IT部']},
    {id:'b',name:'乙',mentionDepartments:['客户部']},
    {id:'a',name:'甲',mentionDepartments:['客户部']},
  ]
  const outside=[{id:'c',name:'丙',mentionDepartments:['客户部','资源部']}]
  const options=query=>mentionAudience(members,outside,{query,expanded:true,currentUserId:'self'}).filter(row=>row.departmentGroup)
  assert.deepEqual(Object.fromEntries(options('').map(row=>[row.full_name,row.count])),{'客户部':2,'IT部':1})
  assert.equal(options('部 it')[0].count,1)
  assert.equal(options('资源').length,0)
})

test('部门、个人可混选，删除部门标记会取消对应提醒，讨论请求不传展开人员',()=>{
  const list=[departmentMention('客户部'),departmentMention('IT部'),{id:'a',name:'甲'}]
  const selection=mentionSelection([...list,list[0]])
  assert.deepEqual(selection.mentionDepartments,['客户部','IT部'])
  const content='@部门【客户部】 @甲 确认一下'
  const selected=list.filter(person=>hasSelectedMention(content,person.name))
  const data=discussionMessagePayload({content,...mentionSelection(selected)})
  assert.deepEqual(data.mentionDepartments,['客户部'])
  assert.deepEqual(data.mentionedUserIds,['a'])
  assert.equal(data.mentionAll,false)
  assert.equal(discussionMessagePayload({content}).mentionDepartments,undefined)
})

test('撤回再编辑保留部门标记，不将原部门成员变成单独邀请',()=>{
  const message={id:'m',senderUserId:'self',content:'@部门【客户部】 @甲 请确认',
    metadata:{mentionDepartments:['客户部'],explicitMentionIds:['a']},
    mentions:[{mentionedUserId:'a',mentionedUserName:'甲'},{mentionedUserId:'b',mentionedUserName:'乙'}]}
  assert.deepEqual(undisplayedMentions(message,'b'),[])
  const restored=combineRecallDraft({},captureRecallDraft(message,'self'))
  assert.deepEqual(restored.mentionIds,['a',departmentMention('客户部').id])
})

test('部门初始折叠，展开可选，搜索直接显示，清空或重新打开后折叠', async () => {
  const { ref } = await import('vue')
  const { useDepartmentMentions } = await import('../src/composables/useDepartmentMentions.js')
  const rows = ref([{id:'all'},departmentMention('IT部'),{id:'a'}])
  const query = ref(''), open = ref(true), cursor = ref(1)
  const menu = useDepartmentMentions(rows, open, query, cursor)
  assert.equal(menu.toggleIndex.value, 1)
  assert.deepEqual(menu.visible.value.map(row => row.id), ['all','a'])
  menu.toggle()
  assert.equal(menu.visible.value[1].departmentGroup, true)
  assert.equal(cursor.value, 0)
  open.value = false
  open.value = true
  assert.equal(menu.visible.value.length, 2)
  query.value = 'IT'
  assert.equal(menu.visible.value.length, 3)
  query.value = ''
  assert.equal(menu.visible.value.length, 2)
})

test('同一次 @ 多选、取消勾选、确认和关闭，不把其他候选带入本次提醒', async () => {
  const { ref } = await import('vue')
  const { useDepartmentPicker } = await import('../src/composables/useDepartmentMentions.js')
  const open = ref(true), inserted = []
  const picker = useDepartmentPicker(open, rows => inserted.push(mentionSelection(rows)))
  const a = departmentMention('客户部'), b = departmentMention('IT部')
  picker.select(a)
  picker.select(b)
  picker.select({...a})
  assert.equal(picker.pending.size, 1)
  picker.select(a)
  assert.equal(inserted.length, 0)
  picker.confirm({id:'__all__',all:true})
  assert.deepEqual(inserted[0].mentionDepartments, ['IT部','客户部'])
  assert.equal(inserted[0].mentionAll, false)
  open.value = false
  open.value = true
  assert.equal(picker.pending.size, 0)
  picker.select(a)
  picker.select({id:'individual'})
  assert.deepEqual(inserted[1].mentionDepartments, ['客户部'])
  assert.deepEqual(inserted[1].mentionedUserIds, ['individual'])
})
