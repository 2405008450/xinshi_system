import test from 'node:test'
import assert from 'node:assert/strict'
import {appendUnfinishedTasks,normalizeUnfinishedTask} from '../src/utils/unfinishedReportTasks.js'
import {normalizeReportDraft,mergeReportDrafts} from '../src/utils/workReportDraftSync.js'
import {readReportSettings,writeReportSettings} from '../src/utils/workReportSettings.js'
const task=(key,text='核对资料')=>({key,source_type:'manual',task_name:'项目甲',progress_content:text,display_metadata:{report_types:['非项目工作'],estimated_duration:'10-30分钟',client_name:'客户甲'}})
test('未完成任务独立追加，保留今日内容和预计时间，重复复制不重复',()=>{
 const today=[task('today','今日已填')],source=[task('yesterday')]
 const copy=appendUnfinishedTasks(today,source,'2026-12-14','2026-12-13')
 assert.equal(copy.count,1);assert.equal(copy.rows[0],today[0]);assert.equal(copy.rows[1].display_metadata.estimated_duration,'10-30分钟')
 assert.equal(appendUnfinishedTasks(copy.rows,source,'2026-12-14','2026-12-13').count,0)
 assert.deepEqual(source,[task('yesterday')])
})
test('第二天、第三天连续延续保留编辑，稳定标识跨服务端序列化',()=>{
 const day2=appendUnfinishedTasks([], [task('original')],'2026-12-14','2026-12-13').rows
 day2[0].progress_content='第二天修改后的任务'
 const persisted=JSON.parse(JSON.stringify(day2));delete persisted[0].key
 const restored=normalizeUnfinishedTask(persisted[0]);assert.equal(restored.key,day2[0].key)
 const day3=appendUnfinishedTasks([], [restored],'2026-12-15','2026-12-14').rows
 assert.equal(day3[0].progress_content,'第二天修改后的任务');assert.notEqual(day3[0].key,day2[0].key)
 assert.equal(appendUnfinishedTasks(day3,day2,'2026-12-15','2026-12-14').count,0)
})
test('同日并发延续相同来源合并一条；删除和延续标记跨窗口保留',()=>{
 const base=normalizeReportDraft({report_date:'2026-12-14'})
 const rows=appendUnfinishedTasks([], [task('old')],base.report_date,'2026-12-13').rows
 const copy={...base,unfinished_tasks:rows,unfinished_carryover_applied:true}
 assert.equal(mergeReportDrafts(base,copy,copy).unfinished_tasks.length,1)
 const removed={...copy,unfinished_tasks:[]}
 const merged=mergeReportDrafts(copy,copy,removed)
 assert.equal(merged.unfinished_tasks.length,0);assert.equal(merged.unfinished_carryover_applied,true)
 assert.equal(normalizeReportDraft(merged).unfinished_carryover_applied,true)
})
test('模式默认每日自动延续，按账号隔离并容错损坏存储',()=>{
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)}
 assert.equal(readReportSettings(storage,'a').unfinishedMode,'automatic')
 assert.deepEqual(readReportSettings(storage,'a').expandedRegions,[])
 writeReportSettings(storage,'a',{expandedRegions:['idle','invalid','leave','idle']})
 writeReportSettings(storage,'a',{unfinishedMode:'copy'})
 assert.deepEqual(readReportSettings(storage,'a').expandedRegions,['idle','leave'])
 assert.deepEqual(readReportSettings(storage,'b').expandedRegions,[])
 writeReportSettings(storage,'a',{expandedRegions:[]})
 assert.equal(readReportSettings(storage,'a').unfinishedMode,'copy');assert.equal(readReportSettings(storage,'b').unfinishedMode,'automatic')
 storage.setItem('work-report-settings:a','{');assert.equal(readReportSettings(storage,'a').unfinishedMode,'automatic')
})
