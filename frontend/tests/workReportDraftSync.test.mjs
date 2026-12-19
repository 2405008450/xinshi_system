import test from 'node:test'
import assert from 'node:assert/strict'
import {idleDeclarationText} from '../src/utils/workReportIdle.js'
test('旧草稿保留休息分钟数，仅沿用当前版本的声明确认',()=>{
 const draft={idle_minutes:40,idle_declaration_confirmed:true,idle_declaration_text:'旧声明'}
 assert.equal(normalizeReportDraft(draft).idle_minutes,40)
 assert.equal(normalizeReportDraft(draft).idle_declaration_confirmed,false)
 assert.equal(normalizeReportDraft({...draft,idle_declaration_text:idleDeclarationText}).idle_declaration_confirmed,true)
})
import {draftContentEqual,mergeReportDrafts,normalizeReportDraft,reconcileReportDrafts} from '../src/utils/workReportDraftSync.js'
test('多窗口独立新增工作时间请假按时段key合并，清空时段仍保留有请假选择以继续校验',()=>{
 const base={report_date:'2026-12-12',items:[],work_time_leave:{enabled:false,entries:[]}}
 const entry=key=>({key,start:key==='a'?'10:00':'14:00',end:key==='a'?'11:00':'15:00',reason:'办理事务'})
 const local={...base,work_time_leave:{enabled:true,entries:[entry('a')]}}
 const remote={...base,work_time_leave:{enabled:true,entries:[entry('b')]}}
 assert.deepEqual(mergeReportDrafts(base,local,remote).work_time_leave.entries,[entry('a'),entry('b')])
 assert.deepEqual(reconcileReportDrafts(base,local,remote).draft.work_time_leave.entries,[entry('a'),entry('b')])
 assert.equal(normalizeReportDraft(local).work_time_leave.enabled,true)
 const empty={...local,work_time_leave:{enabled:true,entries:[]}}
 assert.equal(mergeReportDrafts(local,empty,local).work_time_leave.enabled,true)
})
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
test('云端CAS冲突恢复：独立新增任务及单边修改合并，无需人工取舍',()=>{
 const base=draft([row('a')]),local=draft([row('a','本机修改'),row('mine')]),remote=draft([row('a'),row('remote')])
 const result=reconcileReportDrafts(base,local,remote)
 assert.deepEqual(result.conflicts,[])
 assert.deepEqual(result.draft.items,[row('a','本机修改'),row('mine'),row('remote')])
})
test('同一项不同修改或删除对修改需要核对，仅冲突项采用所选版本',()=>{
 const base=draft([row('a'),row('b')]),local=draft([row('a','本机修改'),row('mine')]),remote=draft([row('a','云端修改'),row('b','云端修改b'),row('remote')])
 assert.equal(reconcileReportDrafts(base,local,remote).conflicts.length,2)
 assert.deepEqual(reconcileReportDrafts(base,local,remote).draft.items,[row('a','本机修改'),row('mine'),row('remote')])
 assert.deepEqual(reconcileReportDrafts(base,local,remote,'remote').draft.items,[row('a','云端修改'),row('mine'),row('b','云端修改b'),row('remote')])
 assert.throws(()=>reconcileReportDrafts(base,local,{...remote,report_date:'2026-11-30'}),/日期不一致/)
})

test('资源开拓的草稿行补上数据库ID后仍是同一行，合并不重复并保留手填',()=>{
 const resource={source_type:'system_event',source_id:'day-owner',duration_minutes:20,display_metadata:{source:'resource_development'}}
 const fresh={...resource,id:'database-id',duration_minutes:80}
 const base=draft([resource]),local=draft([resource,row('manual')]),remote=draft([fresh])
 const result=reconcileReportDrafts(base,local,remote)
 assert.deepEqual(result.conflicts,[])
 assert.deepEqual(result.draft.items,[fresh,row('manual')])
 assert.deepEqual(mergeReportDrafts(base,local,remote).items,[fresh,row('manual')])
})

test('资源开拓的系统汇总行在旧草稿缺失时不会被三方合并误删',()=>{
 const resource={source_type:'system_event',source_id:'day-owner',duration_minutes:60,display_metadata:{source:'resource_development'}}
 const manualBefore={...row('manual','手动任务'),duration_minutes:30}
 const manualAfter={...row('manual','手动任务'),duration_minutes:45}
 const base=draft([manualBefore,resource])
 const current=draft([manualAfter,resource])
 const staleLocal=draft([manualBefore])
 assert.deepEqual(mergeReportDrafts(base,current,staleLocal).items,[manualAfter,resource])
})

test('JSONB键顺序重排与元数据差异不触发假冲突或重复重建',()=>{
 const base={dinner:null,report_date:'2026-12-03',amending:false,items:[{progress_content:'排版',display_metadata:{quantity:'1',_feedback_key:'k1',report_types:['笔译项目']}}],unfinished_tasks:[],supplemental_note:'',idle_minutes:60,idle_declaration_confirmed:true}
 const reordered={report_date:'2026-12-03',idle_declaration_confirmed:true,idle_minutes:60,supplemental_note:'',unfinished_tasks:[],items:[{display_metadata:{_feedback_key:'k1',report_types:['笔译项目'],quantity:'1'},progress_content:'排版'}],amending:false,dinner:null,_savedAt:999,_baseRevision:12}
 assert.equal(draftContentEqual(base,reordered),true)
 const reconciled=reconcileReportDrafts(base,base,reordered)
 assert.deepEqual(reconciled.conflicts,[])
 assert.equal(draftContentEqual(normalizeReportDraft(reconciled.draft,'2026-12-03'),normalizeReportDraft(base,'2026-12-03')),true)
})
