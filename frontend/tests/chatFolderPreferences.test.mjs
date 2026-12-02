import test from 'node:test'
import assert from 'node:assert/strict'
import {folderDateStamp,projectDateFolders,normalizeFolderDays,projectFolderModules} from '../src/utils/chatFolderPreferences.js'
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
