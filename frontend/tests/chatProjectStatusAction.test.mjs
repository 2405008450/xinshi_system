import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
const source = readFileSync(new URL('../src/components/common/ProjectStatusSwitch.vue', import.meta.url), 'utf8')
const methods = source.slice(source.indexOf('async function persistStatus'), source.indexOf('</script>'))
function harness(kind, writable = true, fail = false) {
  const writes = [], emitted = [], errors = []
  const props = { projectType: kind, projectId: 'project-a' }, saving = { value: false }, statusNode = { value: { status: 'old' } }
  const write = api => async (...args) => { writes.push({ api, args }); if (fail) throw { detail: '没有修改权限' }; return { projectStatus: 'new' } }
  const change = runInNewContext(`${methods};changeStatus`, {
    props, saving, statusNode, normalizedStatus: { value: 'old' }, canSwitch: { value: writable },
    normalizeProjectStatus: (_kind, value) => value,
    updateInterpretationProjectStatus: write('interpretation'), updateAnnotationProjectStatus: write('annotation'),
    patchRecruitmentProjectStatus: write('recruitment'), updateProject: write('translation'),
    ElMessage: { success() {}, error: message => errors.push(message) }, emit: (...args) => emitted.push(args),
  })
  return { change, writes, emitted, errors, saving, statusNode }
}
test('四类项目使用各自已有状态接口，成功后才更新状态', async () => {
  for (const kind of ['annotation', 'translation', 'interpretation', 'recruitment']) {
    const h = harness(kind); await h.change('new')
    assert.equal(h.writes.length, 1); assert.equal(h.writes[0].api, kind)
    assert.equal(h.writes[0].args[0], 'project-a'); assert.equal(h.statusNode.value.status, 'new')
    assert.equal(h.emitted[0][1].projectType, kind); assert.equal(h.saving.value, false)
  }
})
test('只读、相同状态与保存失败都不能误改显示或触发成功事件', async () => {
  const readonly = harness('annotation', false); await readonly.change('new'); assert.equal(readonly.writes.length, 0)
  const unchanged = harness('translation'); await unchanged.change('old'); assert.equal(unchanged.writes.length, 0)
  const denied = harness('recruitment', true, true); await denied.change('new')
  assert.equal(denied.statusNode.value.status, 'old'); assert.equal(denied.emitted.length, 0)
  assert.deepEqual(denied.errors, ['没有修改权限']); assert.equal(denied.saving.value, false)
})
