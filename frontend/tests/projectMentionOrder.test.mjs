import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import * as screenshots from '../src/utils/screenshotReferences.js'
import { departmentFromId, hasSelectedMention, isIndividualMention, mentionSelection } from '../src/utils/chatMentionInput.js'
import { projectMentionOrder, projectManagerRecipients } from '../src/utils/projectMentionOrder.js'

const users = [{ id: '__all__', all: true }, { id: 'ordinary', name: '普通成员' },
  { id: 'client', name: '客户经理' }, { id: 'pm1', name: '项目经理甲' },
  { id: 'outside', name: '未参与人员', outside: true }, { id: 'pm2', name: '项目经理乙', outside: true }]
const project = { clientManagerId: 'client', roleAssignments: [
  { roleCode: 'project_manager', assigneeId: 'pm1' },
  { role_code: 'project_manager', assignee_id: 'pm2' },
] }

test('点击项目经理标题一次插入多名经理，保留原文和已有提及，按个人 ID 发送', async () => {
  const source = readFileSync(new URL('../src/components/chat/ChatConversation.vue', import.meta.url), 'utf8')
  const handlers = source.slice(source.indexOf('function selectProjectManagers()'), source.indexOf('function selectedMentionPeople()'))
  const projectManagers = { value: [{id:'a',name:'甲'}, {id:'b',name:'乙'}, {id:'c',name:'丙'}] }
  const mentionIds = { value: ['a'] }, content = { value: '@甲 @ 请确认' }
  const textarea = { selectionStart: 4, setSelectionRange(start) { this.selectionStart = start } }
  const select = runInNewContext(handlers + ';selectProjectManagers', {
    ...screenshots, departmentPicker:{pending:new Map()}, departmentFromId, projectManagers, mentionIds, content, hasSelectedMention, isIndividualMention,
    input: { value: { textarea, focus() {} } }, mentionTrigger: 3, closeMention() {}, nextTick() {},
  })
  await select()
  assert.equal(content.value.trim().replace(/ +/g, ' '), '@甲 @乙 @丙 请确认')
  assert.equal(textarea.selectionStart, 9)
  assert.deepEqual(mentionSelection(Array.from(mentionIds.value,id=>({id}))).mentionedUserIds, ['a','b','c'])
})

test('标注项目的全部项目经理最前、客户经理其次，保留所有人和其他候选的稳定顺序', () => {
  const ordered = projectMentionOrder(users, project)
  assert.deepEqual(ordered.map(user => user.id), ['pm1', 'client', '__all__', 'ordinary', 'outside', 'pm2'])
  assert.deepEqual(ordered.slice(0, 3).map(user => user.mentionSection), ['项目经理', '客户经理', '群组提醒'])
  assert.equal(ordered.at(-1).outside, true)
  assert.equal(users[0].id, '__all__')
})

test('兼任两类经理只出现一次，不能把不在可提及名单的人员加入候选', () => {
  const detail = { ...project, clientManagerId: 'pm1', roleAssignments: [...project.roleAssignments, { roleCode: 'project_manager', assigneeId: 'not-eligible' }] }
  const ordered = projectMentionOrder([...users, users[3]], detail)
  assert.equal(ordered.filter(user => user.id === 'pm1').length, 1)
  assert.equal(ordered.some(user => user.id === 'not-eligible'), false)
  assert.equal(ordered[0].mentionSection, '项目经理')
})

test('未加载项目及其他模块维持原列表；旧单项目经理字段可兼容，明确清空经理时不回填', () => {
  assert.equal(projectMentionOrder(users, null), users)
  assert.equal(projectMentionOrder(users, { projectManagerId: 'pm1' })[0].id, 'pm1')
  assert.equal(projectMentionOrder(users, { projectManagerId: 'pm1', roleAssignments: [] })[0].id, '__all__')
})

test('搜索后的候选仍按经理顺序排列，没有匹配经理时照常展示其余人员', () => {
  assert.deepEqual(projectMentionOrder(users.filter(user => user.name?.includes('经理')), project).map(user => user.id), ['pm1', 'client', 'pm2'])
  assert.deepEqual(projectMentionOrder(users.filter(user => user.id === 'ordinary'), project).map(user => user.id), ['ordinary'])
})

test('一键提及本项目多名项目经理，排除本人、群外人员和仅担任客户经理的成员', () => {
  const members = [...users, users[3], { id: 'pm3', name: '丙' }, { id: 'self' }]
  const detail = { ...project, roleAssignments: [...project.roleAssignments,
    ...['pm3', 'self', 'absent'].map(assigneeId => ({ roleCode: 'project_manager', assigneeId }))] }
  assert.deepEqual(projectManagerRecipients(members, detail, 'self').map(row => row.id), ['pm1', 'pm3'])
})
