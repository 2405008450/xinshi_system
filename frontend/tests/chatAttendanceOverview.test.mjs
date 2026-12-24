import test from 'node:test'
import assert from 'node:assert/strict'
import {filterWeeklyShifts,groupWeeklyPage,sortWeekendShifts,groupWeekendShifts} from '../src/utils/chatAttendanceOverview.js'

test('周末日间和夜间分别按部门分组，同部门按日期排列，空分区不显示',()=>{
 const rows=[
  {name:'甲',department:'客户部',day:'2026-12-20',shift:'周末夜间值班（单独）'},
  {name:'乙',department:'客户部',day:'2026-12-20'},
  {name:'丙',department:'IT部',day:'2026-12-19',night_duty:true},
  {name:'丁',department:'客户部',day:'2026-12-19'},
  {name:'戊',day:'2026-12-19'}
 ]
 assert.deepEqual(groupWeekendShifts(rows),[
  {night:false,departments:[{department:'客户部',records:[rows[3],rows[1]]},{department:'未分配部门',records:[rows[4]]}]},
  {night:true,departments:[{department:'IT部',records:[rows[2]]},{department:'客户部',records:[rows[0]]}]}
 ])
 assert.deepEqual(groupWeekendShifts([rows[0]]).map(section=>section.night),[true])
 assert.deepEqual(groupWeekendShifts([]),[])
})

test('本周班次在每个部门内先按早早、早、晚、晚晚排序，再按姓名排序，分页不打乱顺序',()=>{
 const rows=['IT部','HR部'].flatMap(department=>
  ['晚晚班','晚班（客户部居家）','晚班','早班','早早班（固定）','早早班','灵活班次'].map((shift,i)=>({
   department,shift,name:String.fromCharCode(65+i),
  }))
 )
 const sorted=filterWeeklyShifts(rows)
 const pages=[...groupWeeklyPage(sorted,1,10),...groupWeeklyPage(sorted,2,10)]
 assert.deepEqual(pages.map(group=>group.department),['HR部','IT部','IT部'])
 for(const department of ['HR部','IT部']){
  const records=pages.filter(group=>group.department===department).flatMap(group=>group.records)
  assert.deepEqual(records.map(row=>row.shift),['早早班（固定）','早早班','早班','晚班（客户部居家）','晚班','晚晚班','灵活班次'])
 }
 assert.deepEqual(filterWeeklyShifts(rows,{department:'HR部',shift:'晚'}).map(row=>row.name),['B','C','A'])
})

test('按班次查看先排班次，再按部门和姓名排序，跨页保留班次标题',()=>{
 const rows=[
  ['晚晚班','HR部','A'],['早班','IT部','A'],['灵活班次','IT部','B'],
  ['早早班（固定）','项目部','C'],['晚班','IT部','C'],['早班','HR部','B'],
  ['早班（居家）','HR部','A'],['灵活班次','HR部','Z']
 ].map(([shift,department,name])=>({shift,department,name}))
 const sorted=filterWeeklyShifts(rows,{},'shift')
 const groups=groupWeeklyPage(sorted,1,10,'shift')
 assert.deepEqual(groups.map(g=>g.shift),['早早班','早班','晚班','晚晚班','灵活班次'])
 assert.deepEqual(groups[1].records.map(r=>r.department+r.name),['HR部A','HR部B','IT部A'])
 assert.equal(groups[1].records[0].shift,'早班（居家）')
 assert.deepEqual(groups[4].records.map(r=>r.department),['HR部','IT部'])
 const pages=[1,2,3].map(page=>groupWeeklyPage(sorted,page,3,'shift'))
 assert.equal(pages[1][0].shift,'早班')
 assert.deepEqual(pages.flat().flatMap(g=>g.records),sorted)
 assert.deepEqual(filterWeeklyShifts(rows,{department:'HR部',shift:'早班'},'shift').map(r=>r.name),['A','B'])
})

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

test('同一人员相同班次合并连续日期，非连续日期不伪装为整段排班',()=>{
 const row=day=>({user_id:'one',name:'李同学',department:'HR部',day,shift:'早班',periods:['09:00–12:00','13:30–18:30']})
 const rows=['2026-11-30','2026-12-01','2026-12-02','2026-12-03','2026-12-04'].map(row)
 const result=filterWeeklyShifts([...rows,rows[0]])
 assert.equal(result.length,1)
 assert.equal(result[0].dateLabel,'2026-11-30 至 2026-12-04')
 assert.equal(result[0].dates.length,5)
 assert.equal(filterWeeklyShifts([row('2026-12-01'),row('2026-12-03')])[0].dateLabel,'2026-12-01、2026-12-03')
 assert.equal(rows[0].dates,undefined)
})

test('同名不同人员、不同班次或不同时段均不合并',()=>{
 const row={user_id:'one',name:'同名',department:'HR部',day:'2026-12-01',shift:'早班',periods:['09:00–18:30']}
 const result=filterWeeklyShifts([row,{...row,user_id:'two'},{...row,shift:'晚班'},{...row,periods:['10:00–19:30']},{...row,department:'客户部'}])
 assert.equal(result.length,5)
 assert.deepEqual(filterWeeklyShifts([row])[0].dates,['2026-12-01'])
})

test('部门与人员班次取交集，合并后总数和分页一致，清空部门恢复全部',()=>{
 const rows=Array.from({length:12},(_,i)=>Array.from({length:5},(_,day)=>({user_id:String(i),name:`AA${i}`,department:i<6?'HR部':'客户部',day:`2026-12-0${day+1}`,shift:'早班',periods:['09:00–18:30']}))).flat()
 const filtered=filterWeeklyShifts(rows,{department:'HR部',name:'aa',shift:'早 班'})
 assert.equal(filtered.length,6)
 assert.ok(filtered.every(row=>row.department==='HR部'&&row.dates.length===5))
 const all=filterWeeklyShifts(rows,{department:''})
 assert.equal(all.length,12)
 assert.equal(groupWeeklyPage(all,1,10).flatMap(group=>group.records).length,10)
 assert.equal(groupWeeklyPage(all,2,10).flatMap(group=>group.records).length,2)
 assert.equal(filterWeeklyShifts(rows,{department:'无此部门'}).length,0)
})
