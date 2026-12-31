import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const source = readFileSync(new URL('../src/views/client/Consultations.vue', import.meta.url), 'utf8')
const handler = source.slice(source.indexOf('const handleConfirmConsultation ='), source.indexOf('const resetConfirmationDraft ='))
function setup() {
  const requests = [], messages = []
  const state = {
    confirmationFormRef: {value: {validate: async () => true, applyServerErrors: async () => {}}},
    confirmationSubmitting: {value: false}, confirmationSubmitAction: {value: ''}, confirmationSubmitError: {value: ''},
    confirmationRecoveredProject: {value: null}, form: {consultation_code: 'EQ-261202-001'},
    confirmationNumbering: {ensure: async () => true, headers: () => ({}), error: {value: ''}},
    confirmationManagerContactPreviewTimer: null, confirmationIsTranslation: {value: true}, confirmationIsDevelopment: {value: false},
    refreshConfirmationMailPreview: async () => true,
    confirmationPreview: {order_no: 'TP-261202-001', project_type: 'translation', project_name: '项目', can_send: false},
    confirmationMailDraft: {clear() {}, pause() {}, move() {}}, confirmationMailKey: () => '', projectMailDraftKey: () => '',
    confirmationForm: {projectName: '项目', serviceContent: '翻译', languagePair: '中文→英语', inlineImages: [], toUserIds: [], ccUserIds: []},
    confirmationContext: {mode: 'update', consultationId: 'c1', consultationPayload: {status: 'success'}},
    confirmationChatKey: {value: 'request-key'}, confirmationChatAudience: {value: []},
    buildConfirmationProjectIntake: () => ({service_content: '翻译', language_pair: '中文→英语'}),
    consultationApi: {updateConfirmedConsultation: async (...args) => {requests.push(args); return {project_type: 'translation', project_id: 'p1', chat: {room_id: 'r1'}}}},
    detailCache: {}, clearDraft: () => {}, dialogVisible: {value: true}, confirmationDialogVisible: {value: true},
    statusUpdatingId: {value: null}, confirmationTypeLabel: {value: '笔译项目'},
    routeToProjectBoard: async () => true,
    ElMessage: {error: text => messages.push(text), success: text => messages.push(text), warning: text => messages.push(text)},
  }
  return {...state, requests, messages, submit: runInNewContext(`${handler};handleConfirmConsultation`, state)}
}

test('只发送会话不要求客户联系人联系方式、邮件收件人和邮件正文', async () => {
  const h = setup()
  await h.submit(false, true)
  assert.equal(h.requests.length, 1)
  assert.equal(h.requests[0][2].send_project_chat, true)
  assert.equal(h.requests[0][2].chat_request_key, 'request-key')
  assert.equal(h.requests[0][2].email_body, null)
  assert.equal(h.dialogVisible.value, false)
  assert.equal(h.confirmationDialogVisible.value, false)
  assert.equal(h.confirmationSubmitting.value, false)
})

test('必填校验失败明确显示具体字段，恢复按钮且不发送请求', async () => {
  const h = setup()
  h.confirmationFormRef.value.validate = async () => {throw {languagePair: [{message: '请选择翻译方向'}]}}
  await h.submit(false, true)
  assert.equal(h.confirmationSubmitError.value, '请选择翻译方向')
  assert.equal(h.requests.length, 0)
  assert.equal(h.confirmationSubmitting.value, false)
})

test('编号未确认时保留表单并明确显示阻断原因', async () => {
  const h = setup()
  h.confirmationNumbering.ensure = async () => false
  await h.submit(false, true)
  assert.match(h.confirmationSubmitError.value, /订单号尚未确认/)
  assert.equal(h.confirmationDialogVisible.value, true)
  assert.equal(h.confirmationSubmitting.value, false)
})

test('校验等待期间重复点击只提交一次', async () => {
  const h = setup()
  await Promise.all([h.submit(false, true), h.submit(false, true)])
  assert.equal(h.requests.length, 1)
})

test('发送超时后只读核对已建项目，阻止再次建项且不误报会话成功', async () => {
  const h = setup()
  let writes = 0, reads = 0
  h.consultationApi.updateConfirmedConsultation = async () => {writes++; throw {code: 'ECONNABORTED'}}
  h.consultationApi.findSavedConfirmation = async () => {reads++; return {translation_project_id: 'p1', project_intake: {translation_draft: {conversion: {order_no: 'TP-261202-001'}}}}}
  await h.submit(false, true)
  assert.equal(writes, 1)
  assert.equal(reads, 1)
  assert.equal(h.confirmationRecoveredProject.value.id, 'p1')
  assert.match(h.confirmationSubmitError.value, /已生成.*发送结果尚未确认/)
  assert.equal(h.confirmationDialogVisible.value, true)
  await h.submit(false, true)
  assert.equal(writes, 1)
})

test('结果核对本身失败时保留不确定状态，不自动重试写请求', async () => {
  const h = setup()
  let writes = 0
  h.consultationApi.updateConfirmedConsultation = async () => {writes++; throw {code: 'ERR_NETWORK'}}
  h.consultationApi.findSavedConfirmation = async () => {throw new Error('网络中断')}
  await h.submit(false, true)
  assert.equal(writes, 1)
  assert.match(h.confirmationSubmitError.value, /提交结果尚未确认/)
  assert.equal(h.confirmationSubmitting.value, false)
})
