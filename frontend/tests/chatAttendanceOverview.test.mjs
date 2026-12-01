import test from 'node:test'
import assert from 'node:assert/strict'
import {filterWeeklyShifts,groupWeeklyPage,sortWeekendShifts} from '../src/utils/chatAttendanceOverview.js'

test('排班筛选同时匹配人员和班次，先按部门排序再全局分页',()=>{
 const rows=Array.from({length:53},(_,i)=>({user_id:String(i),department:i%2?'项目部':'IT部',day:'2026-12-01',name:`AA ${i} BB`,shift:i%3?'早早班':'晚班',periods:[]}))
 const filtered=filterWeeklyShifts(rows,{name:'bb aa',shift:'早 班'})
 assert.equal(filtered.length,35)
 assert.ok(filtered.every(row=>row.shift==='早早班'))
 for(const size of [10,20,50]){
  const pages=Array.from({length:Math.ceil(filtered.length/size)},(_,i)=>groupWeeklyPage(filtered,i+1,size).flatMap(g=>g.records)).flat()
  assert.deepEqual(pages,filtered);assert.equal(new Set(pages.map(row=>row.user_id)).size,35)
 }
 assert.equal(filterWeeklyShifts(rows,{name:'%'}).length,0)
 assert.equal(filterWeeklyShifts(rows,{name:'_'}).length,0)
 assert.equal(filterWeeklyShifts(rows).length,53)
})

test('周末夜间值班统一置后，普通值班和夜班内部各按部门排列',()=>{
 const row=(name,department,night_duty=false)=>({name,department,night_duty,day:'2026-12-05',shift:night_duty?'周末夜间值班':'周末值班'})
 const result=sortWeekendShifts([row('夜1','IT部',true),row('日2','项目部'),row('日1','IT部'),row('夜2','项目部',true)])
 assert.deepEqual(result.map(r=>r.name),['日1','日2','夜1','夜2'])
 assert.equal(sortWeekendShifts([row('夜','IT部',true),row('日','项目部')])[1].name,'夜')
})
