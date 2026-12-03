import test from 'node:test'
import assert from 'node:assert/strict'
import {meetingPeople,initialMeetingAllocations,meetingPersonMinutes,meetingAllocationError,meetingAllocationPayload} from '../src/utils/meetingAllocations.js'
const meeting={organizer_id:'owner',organizer_name:'召开人',participants:[{user_id:'a',name:'人员甲'},{user_id:'b',name:'人员乙'}],agendas:[{content:'全体议程',same_people:true,user_ids:['a','b']},{content:'专项议程',same_people:false,user_ids:['a']}]}
test('召开人不在受邀名单时仍加入实际参与名单，各议程保留不同人员',()=>{
 const ids=meetingPeople(meeting).map(p=>p.user_id),rows=initialMeetingAllocations(meeting,ids,61)
 assert.ok(ids.includes('owner'));assert.deepEqual(rows.map(row=>row.minutes),[31,30]);assert.deepEqual(rows[1].user_ids,['a','owner'])
 assert.equal(meetingPersonMinutes(rows,'owner'),61);assert.equal(meetingPersonMinutes(rows,'b'),31)
 assert.equal(meetingAllocationError(rows,ids,61),'')
})
test('每项议程可统一分钟数，也可单独调整人员分钟数并准确合计',()=>{
 const ids=['a','b','owner'],rows=initialMeetingAllocations(meeting,ids,60);rows[0].minutes=20;rows[0].user_minutes.a=15;rows[1].minutes=25
 assert.equal(meetingPersonMinutes(rows,'a'),40);assert.equal(meetingPersonMinutes(rows,'b'),20);assert.equal(meetingPersonMinutes(rows,'owner'),45)
 assert.equal(meetingAllocationPayload(rows)[0].user_minutes.a,15)
 rows[0].user_minutes={};assert.equal(meetingPersonMinutes(rows,'a'),45)
})
test('不允许超出会议时长、缺少召开人工时或分配名单外人员',()=>{
 const ids=['a','b','owner'],rows=initialMeetingAllocations(meeting,ids,60);rows[0].user_minutes.a=100
 assert.match(meetingAllocationError(rows,ids,60),/不能超过/);rows[0].user_minutes={};rows.forEach(row=>row.user_ids=row.user_ids.filter(id=>id!=='owner'))
 assert.match(meetingAllocationError(rows,ids,60),/召开人/);rows[0].user_ids.push('foreign');assert.match(meetingAllocationError(rows,ids,60),/名单/)
})
