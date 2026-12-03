import test from 'node:test'
import assert from 'node:assert/strict'
import {workReportSubmission} from '../src/utils/workReportSubmission.js'

test('草稿、首次提交及再次提交准确区分，草稿自动保存不计提交',()=>{
 assert.equal(workReportSubmission({status:'draft',submission_count:2}).label,'草稿')
 assert.equal(workReportSubmission({status:'finalized',submission_count:1}).label,'已提交一次')
 assert.equal(workReportSubmission({status:'finalized',submission_count:2}).label,'已提交两次')
 assert.equal(workReportSubmission({status:'draft'}).entries.length,0)
})

test('两次提交时间按UTC+8展示，缺失时间不伪造，旧接口仍可回显',()=>{
 const data=workReportSubmission({status:'finalized',submission_count:2,submission_times:['2026-12-02T10:30:00Z','2026-12-02T19:45:00+08:00']})
 assert.match(data.entries[0],/18:30:00/);assert.match(data.entries[1],/19:45:00/)
 assert.match(workReportSubmission({status:'finalized',amendment_used:true,finalized_at:'2026-12-02T19:45:00+08:00'}).entries[0],/时间未记录/)
 assert.match(workReportSubmission({status:'finalized',submission_times:[],finalized_at:'2026-12-02T18:30:00+08:00'}).entries[0],/18:30:00/)
})
