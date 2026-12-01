import test from 'node:test'
import assert from 'node:assert/strict'
import {mergeReportDrafts} from '../src/utils/workReportDraftSync.js'
const row=(key,content=key)=>({progress_content:content,display_metadata:{_feedback_key:key}})
const draft=items=>({report_date:'2026-12-01',items,unfinished_tasks:[],supplemental_note:''})
test('项目弹窗追加任务，保留主页面尚未同步的修改，并可重复接收而不重复追加',()=>{
 const base=draft([row('old')]),current=draft([row('old','主页面修改'),row('local')]),incoming=draft([row('old'),row('project')])
 const merged=mergeReportDrafts(base,current,incoming)
 assert.deepEqual(merged.items,[row('old','主页面修改'),row('local'),row('project')])
 assert.deepEqual(mergeReportDrafts(incoming,merged,incoming),merged)
 assert.equal(base.items.length,1)
})
test('未修改的行接受另一窗口修改与删除，当前窗口删除的行不会复活',()=>{
 const base=draft([row('a'),row('b'),row('c')]),current=draft([row('a'),row('b')]),incoming=draft([row('a','新值'),row('c'),row('d')])
 assert.deepEqual(mergeReportDrafts(base,current,incoming).items,[row('a','新值'),row('d')])
})
test('补充说明和未完成任务同步，独立编辑内容保留，其他日期不串入',()=>{
 const base=draft([]),current={...draft([]),supplemental_note:'本人修改'},incoming={...draft([]),supplemental_note:'远端说明',unfinished_tasks:[row('todo')]}
 const merged=mergeReportDrafts(base,current,incoming)
 assert.equal(merged.supplemental_note,'本人修改');assert.deepEqual(merged.unfinished_tasks,[row('todo')])
 assert.deepEqual(mergeReportDrafts(base,current,{...incoming,report_date:'2026-11-30'}),current)
})
test('草稿版本元数据不混入表单，避免每次自动保存都重建编辑器',()=>{
 const original=draft([row('a')])
 assert.deepEqual(mergeReportDrafts(original,original,{...original,_savedAt:123,_baseRevision:2}),original)
})
