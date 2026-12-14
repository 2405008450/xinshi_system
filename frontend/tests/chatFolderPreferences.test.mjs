import test from 'node:test'
import assert from 'node:assert/strict'
import {hiddenGroupScope,folderDateStamp,projectDateFolders,projectMonthFolders,projectMonthFolderId,normalizeFolderDays,projectFolderModules} from '../src/utils/chatFolderPreferences.js'
const folder=name=>({id:name,name})
test('日期识别排除会话、非日期与无效日历日期',()=>{
 assert.equal(folderDateStamp(folder('261202')),Date.UTC(2026,11,2))
 assert.equal(folderDateStamp(folder('2026-12-02')),Date.UTC(2026,11,2))
 for(const name of ['项目状态','260230','261332','261200'])assert.equal(folderDateStamp(folder(name)),null)
 assert.equal(folderDateStamp({...folder('261202'),isConversation:true}),null)
})
test('UTC+8午夜切换，默认三天含今天，较早目录倒序收起且不丢失',()=>{
 const rows=['261128','261202','261129','261130','261201','项目状态'].map(folder)
 const result=projectDateFolders(rows,undefined,Date.parse('2026-12-01T16:00:00Z'))
 assert.deepEqual(result.recent.map(r=>r.name),['261202','261201','261130'])
 assert.deepEqual(result.older.map(r=>r.name),['261129','261128'])
 assert.deepEqual(result.other.map(r=>r.name),['项目状态'])
 assert.equal(Object.values(result).flat().length,rows.length)
 const before=projectDateFolders(rows,3,Date.parse('2026-12-01T15:59:59Z'))
 assert.ok(before.recent.some(r=>r.name==='261129'))
})
test('7/30天按日历边界划分，仅四类项目启用',()=>{
 const rows=['261202','261126','261125','261103','261102'].map(folder),now=Date.parse('2026-12-02T08:00:00+08:00')
 assert.deepEqual(projectDateFolders(rows,7,now).recent.map(r=>r.name),['261202','261126'])
 assert.deepEqual(projectDateFolders(rows,30,now).recent.map(r=>r.name),['261202','261126','261125','261103'])
 assert.equal(normalizeFolderDays('7'),3)
 assert.equal(normalizeFolderDays(999),3)
 assert.deepEqual(projectFolderModules,['translation','annotation','interpretation','recruitment'])
})

test('最新两个月可见，旧月份折叠；每月独立展示最新三个日期，不受当前日期影响',()=>{
 const rows=['261202','261201','261130','261128','261127','261126','261111','261031','261030','260930','项目状态'].map(folder)
 const result=projectMonthFolders(rows)
 assert.deepEqual(result.recent.map(month=>month.name),['2612','2611'])
 assert.deepEqual(result.older.map(month=>month.name),['2610','2609'])
 assert.deepEqual(result.recent[1].recent.map(row=>row.name),['261130','261128','261127'])
 assert.deepEqual(result.recent[1].older.map(row=>row.name),['261126','261111'])
 assert.deepEqual(result.other.map(row=>row.name),['项目状态'])
 assert.equal(result.months.flatMap(month=>month.dates).length+result.other.length,rows.length)
 assert.deepEqual(projectMonthFolders(rows,7).months.find(month=>month.name==='2611').older,[])
})

test('跨年月份倒序、同日目录不拆开、会话和非法日期保持原入口',()=>{
 const rows=['270102','261231','261230','261229','261228'].map(folder)
 rows.push({...folder('261229'),id:'same-date'},folder('261332'),{...folder('261228'),id:'conversation',isConversation:true})
 const result=projectMonthFolders(rows,3)
 assert.deepEqual(result.months.map(month=>month.name),['2701','2612'])
 assert.equal(result.months[1].recent.length,4)
 assert.deepEqual(result.months[1].older.map(row=>row.name),['261228'])
 assert.equal(result.other.length,2)
 assert.notEqual(projectMonthFolderId('translation','202612'),projectMonthFolderId('annotation','202612'))
 assert.deepEqual(projectMonthFolders([],30).months,[])
})

test('隐藏根分组覆盖下级目录、项目来源、关联分类和自定义群聊，私聊不参与', () => {
  const root = 'dcb1f917-6000-4000-8000-000000000002'
  const child = 'dcb1f917-6000-4000-8000-000000000123'
  const nodes = [{ id: root, ruleKey: 'annotation' }, { id: 'date:123', parentKey: root },
    { id: child, parentKey: 'date:123' }, { id: 'other', ruleKey: 'translation' }]
  const scope = hiddenGroupScope(nodes, [root, 'personal:root'], ['discussion:b', 'direct:c'])
  assert.deepEqual(scope.params, { hiddenFolders: [root, child], hiddenSessions: ['discussion:b'] })
  assert.equal(scope.hides({ projectType:'annotation' }),true)
  assert.equal(scope.hides({ projectType:'translation', categoryIds:[child] }),true)
  assert.equal(scope.hides({ projectType:'discussion', projectModule:'annotation' }),true)
  assert.equal(scope.hides({ projectType:'discussion', projectId:child }),true)
  assert.equal(scope.hides({ projectType:'discussion', key:'discussion:b' }),true)
  assert.equal(scope.hides({ projectType:'direct', key:'direct:c', categoryIds:[child] }),false)
  assert.equal(scope.hides({ projectType:'translation' }),false)
  const off = hiddenGroupScope(nodes, [], ['discussion:b'])
  assert.equal(off.params,null)
  assert.equal(off.hides({ projectType:'annotation' }),false)
})
