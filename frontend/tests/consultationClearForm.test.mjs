import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const source=readFileSync(new URL('../src/views/client/Consultations.vue',import.meta.url),'utf8')
function setup(){
 const form={id:null,consultation_code:'NC-DEMO',client_short_name:'旧客户',remarks:'旧备注',project_intake:{locations:['旧地点']}}
 let confirm,cleared=0
 const code=source.slice(source.indexOf('async function clearConsultationForm()'),source.indexOf('const fillFormByRow'))
 const context={form,formSubmitting:{value:false},dialogVisible:{value:true},availableSubClients:{value:[1]},personnelAssignmentExpanded:{value:true},
  ElMessageBox:{confirm:()=>new Promise(resolve=>{confirm=resolve})},pauseDraft(){},clearDraft(){cleared++},resetForm(){Object.assign(form,{id:null,consultation_code:'',client_short_name:'',remarks:'',project_intake:{locations:[]}})},clearFieldSearch(){},startFreshDraft(){}}
 const api=runInNewContext(`let editorSessionId=1,subClientRequestId=1,contactEditRevision=0;${code};({clearConsultationForm,changeSession(){editorSessionId++}})`,context)
 return {...context,api,confirm:()=>confirm(),cleared:()=>cleared}
}
test('新增咨询清空填写内容与草稿，保留自动编号',async()=>{
 const h=setup(),pending=h.api.clearConsultationForm();h.confirm();await pending
 assert.equal(h.form.client_short_name,'');assert.equal(h.form.remarks,'')
 assert.equal(h.form.project_intake.locations.length,0);assert.equal(h.form.consultation_code,'NC-DEMO')
 assert.equal(h.availableSubClients.value.length,0);assert.equal(h.cleared(),1)
})
test('清空确认期间切换了编辑会话，旧确认不能清空新表单',async()=>{
 const h=setup(),pending=h.api.clearConsultationForm();h.api.changeSession();h.confirm();await pending
 assert.equal(h.form.client_short_name,'旧客户');assert.equal(h.cleared(),0)
})
