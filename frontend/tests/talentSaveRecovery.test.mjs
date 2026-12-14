import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import { talentChangesSaved } from '../src/utils/talentEditDraft.js'

const source = readFileSync(new URL('../src/views/resource/TalentPool.vue', import.meta.url), 'utf8')
const handler = source.slice(source.indexOf('async function submit('), source.indexOf('async function showLinkedTalent('))

function editor(error, latest, readFails = false) {
  let writes = 0, reads = 0
  const messages = []
  const form = { id: 'talent-1', remarks: '我的修改', wechatAccounts: [], wechatAccountsOriginal: [] }
  const ctx = {
    form, saving: { value: false }, continuingSave: {}, canContinueCreate: {},
    editBaseline: { values: { remarks: '原内容' } }, editConflictRef: {},
    editConflicts: { value: [] }, filledNameCount: { value: 1 },
    formRef: { value: { validate: async () => true } }, hasCapability: () => false,
    savePayload: async () => { writes++; throw error },
    talentClient: { value: { detail: async () => { reads++; if (readFails) throw Error('离线'); return latest } } },
    copySavedValue: value => structuredClone(value), editableValues: value => ({ remarks: value.remarks }),
    fromDetail: value => value, talentChangesSaved,
    sameWechatAccounts: (a, b) => JSON.stringify(a) === JSON.stringify(b), normalizeWechatAccounts: value => value || [],
    setEditBaseline: () => {}, applyEditChanges: () => {}, nextTick: async () => {},
    queuedAttachments: {}, detailCache: {}, flushQueuedAttachments: async () => {},
    displayTalentName: () => '测试', preferredFormName: {}, keepBatchInfo: {},
    clearDraft: () => {}, editorVisible: { value: true }, fetchData: async () => {},
    ElMessage: Object.fromEntries(['success', 'warning', 'info', 'error'].map(kind => [kind, message => messages.push({ kind, message })])),
  }
  vm.createContext(ctx)
  vm.runInContext(handler, ctx)
  return { ctx, messages, run: () => ctx.submit(), counts: () => ({ writes, reads }) }
}

test('超时后读取确认保存成功，继续完成保存流程且不重复写入', async () => {
  const edit = editor({ code: 'ECONNABORTED' }, { id: 'talent-1', remarks: '我的修改' })
  await edit.run()
  assert.deepEqual(edit.counts(), { writes: 1, reads: 1 })
  assert.equal(edit.ctx.editorVisible.value, false)
  assert.equal(edit.messages.at(-1).kind, 'success')
  assert.equal(edit.ctx.saving.value, false)
})

test('超时后未确认落库或核对失败，保留窗口和输入，不重发写请求', async () => {
  for (const readFails of [false, true]) {
    const edit = editor({ code: 'ETIMEDOUT' }, { id: 'talent-1', remarks: '原内容' }, readFails)
    await edit.run()
    assert.deepEqual(edit.counts(), { writes: 1, reads: 1 })
    assert.equal(edit.ctx.editorVisible.value, true)
    assert.equal(edit.ctx.form.remarks, '我的修改')
    assert.equal(edit.messages.at(-1).kind, 'warning')
  }
})

test('版本冲突实际是上一次已保存时直接确认成功，否则仍提示核对', async () => {
  for (const remarks of ['我的修改', '他人修改']) {
    const edit = editor({ rawDetail: { code: 'talent_version_conflict' }, response: { status: 409 } }, { id: 'talent-1', remarks })
    await edit.run()
    assert.equal(edit.ctx.editorVisible.value, remarks !== '我的修改')
    assert.equal(edit.messages.at(-1).kind, remarks === '我的修改' ? 'success' : 'info')
    assert.equal(edit.counts().writes, 1)
  }
})
