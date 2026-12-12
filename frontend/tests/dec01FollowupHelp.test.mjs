import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {consultationClearHelp,followupSections,followupHelpFor} from '../src/utils/dec01FollowupHelp.js'
import {projectConsultationHelp} from '../src/utils/projectConsultationHelp.js'

test('补卡、调班、灵活请假加班、导出、咨询和修改记录都有对应图文帮助',()=>{
 assert.equal(followupSections.length,6)
 assert.equal(new Set(followupSections.map(s=>s.id)).size,6)
 assert.equal(followupHelpFor('/hr-management/attendance').length,4)
 assert.deepEqual(followupHelpFor('/consultations').map(section=>section.id),[consultationClearHelp.id,projectConsultationHelp.id])
 assert.equal(followupHelpFor('/change-history').length,1)
 const images=new Set(followupSections.flatMap(s=>s.images.map(image=>image.src)))
 assert.ok(images.size>=15)
 for(const path of images){const bytes=readFileSync(new URL('../public'+path,import.meta.url));assert.ok(bytes.length>1000,path);assert.equal(bytes.subarray(1,4).toString(),'PNG',path)}
})
