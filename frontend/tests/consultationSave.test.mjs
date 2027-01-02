import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {materializeFormSections} from '../src/utils/lazyFormSections.js'

const source = readFileSync(new URL('../src/views/client/Consultations.vue', import.meta.url), 'utf8')
const submit = source.slice(source.indexOf('const handleSubmit = async'), source.indexOf('const confirmationMailDraft ='))
function setup(overrides={}) {
  const messages = [], confirmations = []
  const context = {
    pendingLinkProject: {value: null},
    form: {id: 'c1', consultation_type: 'translation', status: 'success', project_intake: {}},
    formRef: {value: {validate: async () => true}},
    consultationEditorRef:{value:null},materializeFormSections,
    formSubmitting: {value: false}, translationOrdersRef: {value: {prepareSubmit: () => true}},
    nextTick: async () => {}, CONFIRMED_CONSULTATION_STATUS: 'success',
    isDevelopmentConsultationType: () => false, isTranslationConsultationType: () => true, isSupportedProjectType: () => true,
    consultationTranslationReady: () => '',
    detailCache: {c1: {status: 'success'}}, tableData: {value: []},
    pendingLinkProject: {value: null},
    buildPayload: () => ({consultation_type: 'translation', status: 'success'}),
    openConfirmationDialog: async options => confirmations.push(options),
    ElMessage: {warning: message => messages.push(message), error: message => messages.push(message)},
    ...overrides,
  }
  return {...context, messages, confirmations, save: runInNewContext(`${submit};handleSubmit`, context)}
}

test('已确认但尚未建项的编辑咨询，保存打开建项窗口并携带当前内容', async () => {
  const h = setup()
  await h.save()
  assert.equal(h.confirmations.length, 1)
  assert.equal(h.confirmations[0].mode, 'update')
  assert.equal(h.confirmations[0].consultationId, 'c1')
  assert.equal(h.confirmations[0].consultationPayload.status, 'success')
  assert.equal(h.formSubmitting.value, false)
})

test('临时订单准备异常有反馈，恢复按钮后可以再次保存', async () => {
  const h = setup()
  h.translationOrdersRef.value.prepareSubmit = () => {throw new Error('统计准备失败')}
  await h.save()
  assert.deepEqual(h.messages, ['统计准备失败'])
  assert.equal(h.formSubmitting.value, false)
  assert.equal(h.confirmations.length, 0)
  h.translationOrdersRef.value.prepareSubmit = () => true
  await h.save()
  assert.equal(h.confirmations.length, 1)
})

test('临时订单拒绝提交时显示原因并保留当前输入', async () => {
  const h = setup()
  h.translationOrdersRef.value.prepareSubmit = () => false
  await h.save()
  assert.match(h.messages[0], /临时订单尚未准备完成/)
  assert.equal(h.form.id, 'c1')
  assert.equal(h.formSubmitting.value, false)
})

test('保存准备期间重复点击只打开一个建项窗口', async () => {
  const h = setup()
  await Promise.all([h.save(), h.save()])
  assert.equal(h.confirmations.length, 1)
})
test('异步订单编辑器尚未准备好时不跳过检查，也不提前进入建项',async()=>{
  let ready,checked=0
  const preparation=new Promise(resolve=>{ready=resolve})
  const h=setup({materializeFormSections:()=>preparation,translationOrdersRef:{value:{prepareSubmit:()=>{checked++;return true}}}})
  const saving=h.save()
  assert.equal(checked,0);assert.equal(h.confirmations.length,0);assert.equal(h.formSubmitting.value,true)
  ready();await saving
  assert.equal(checked,1);assert.equal(h.confirmations.length,1)
})
