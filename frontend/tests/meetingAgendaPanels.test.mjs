import test from 'node:test'
import assert from 'node:assert/strict'
import {defaultMeetingAgendaPanels,participatesInMeetingAgenda} from '../src/utils/meetingAgendaPanels.js'
const meeting={participants:[{user_id:'a'},{user_id:'b'}],agendas:[{content:'第一项',same_people:false,user_ids:['a']},{content:'第二项',same_people:false,user_ids:['b']}]}
test('召开人及一般查看默认只展开第一项',()=>{
 assert.deepEqual(defaultMeetingAgendaPanels({...meeting,is_organizer:true},'b'),['0'])
 assert.deepEqual(defaultMeetingAgendaPanels(meeting,''),['0'])
})
test('参会人从通知或列表进入都只展开本人参与的议程，不强行展开第一项',()=>{
 assert.deepEqual(defaultMeetingAgendaPanels({...meeting,my_response:'pending'},'b'),['1'])
 assert.deepEqual(defaultMeetingAgendaPanels({...meeting,my_response:'attending'},'a'),['0'])
 assert.deepEqual(defaultMeetingAgendaPanels({...meeting,my_response:'attending'},'other'),[])
})
test('同参会人员的议程对本人展开，多项参与全部展开，空议程保持空',()=>{
 const all={...meeting,my_response:'pending',agendas:[...meeting.agendas,{same_people:true,user_ids:[]}]}
 assert.equal(participatesInMeetingAgenda(all,all.agendas[2],'b'),true)
 assert.deepEqual(defaultMeetingAgendaPanels(all,'b'),['1','2'])
 assert.deepEqual(defaultMeetingAgendaPanels({agendas:[]},'b'),[])
})
