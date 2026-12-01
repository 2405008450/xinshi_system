import test from 'node:test'
import assert from 'node:assert/strict'
import {clockCorrectionPayload} from '../src/utils/clockCorrectionPayload.js'

test('待审批选项以申请ID关联，不作为正式上班记录；普通选项仍发真实记录ID',()=>{
 const form={id:'draft',record_id:'correction:request-1',segment:0,kind:'out',requested_at:'2026-11-04T22:11:00',next_start:'2026-11-05T10:00:00'}
 const result=clockCorrectionPayload(form,{pending_correction:true,correction_id:'request-1',segment:1})
 assert.equal(result.record_id,null)
 assert.equal(result.check_in_correction_id,'request-1')
 assert.equal(result.segment,1)
 assert.equal(result.requested_at,'2026-11-04T22:11:00+08:00')
 assert.equal(result.next_start,'2026-11-05T10:00:00+08:00')
 assert.equal(form.record_id,'correction:request-1')
 const real=clockCorrectionPayload({...form,record_id:'real-clock'},{id:'real-clock',segment:0})
 assert.equal(real.record_id,'real-clock');assert.equal(real.check_in_correction_id,null)
 assert.ok(!('id' in real))
})
