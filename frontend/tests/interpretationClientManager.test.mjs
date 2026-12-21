import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import { computed, reactive, ref, watch } from 'vue'
import { parse } from '@vue/compiler-sfc'

test('口译主表仅提交客户经理账号、原因和版本，不提交客户档案姓名和联系人', async () => {
  const requests = []
  const ctx = {
    Object,
    api: { patch: async (url, body) => {
      requests.push({ url, body })
      return { client_manager_id: body.client_manager_id, current_client_manager: '公司员工' }
    } },
    invalidateOptionCache() {},
  }
  const source = readFileSync(new URL('../src/api/interpretationProjects.js', import.meta.url), 'utf8')
    .replace(/^import .*$/gm, '').replace(/^export /gm, '')
  vm.runInNewContext(source + '\nglobalThis.update = updateInterpretationClientManager', ctx)
  const version = '2026-01-01T09:30:00.123456+08:00'
  const result = await ctx.update('project', {
    clientManagerId: 'account', clientManagerChangeReason: '交接', expectedUpdatedAt: version,
    contactName: '实际联系人', currentClientManager: '旧姓名', managerContact: '旧联系方式',
  })
  assert.equal(requests.length, 1)
  assert.equal(requests[0].url, '/projects/interpretation/project/client-manager')
  assert.deepEqual({ ...requests[0].body }, {
    client_manager_id: 'account', client_manager_change_reason: '交接', expected_updated_at: version,
  })
  assert.equal(result.clientManagerId, 'account')
  assert.equal(result.currentClientManager, '公司员工')
})

test('调整客户经理后搜索其他名字，已选账号保留新姓名且清空后不回显上一任', () => {
  const props = reactive({ modelValue: 'a', baselineId: 'a', baselineName: '员工甲' })
  const ctx = {
    computed, ref, watch, defineProps: () => props, defineEmits: () => () => {},
    onMounted() {}, onBeforeUnmount() {}, localStorage: { getItem: () => null },
  }
  const source = readFileSync(new URL('../src/components/common/ProjectClientManagerField.vue', import.meta.url), 'utf8')
  const script = parse(source).descriptor.scriptSetup.content.replace(/^import .*$/gm, '')
  vm.runInNewContext(script + '\nglobalThis.field = {users, choices}', ctx)
  const { users, choices } = ctx.field
  assert.equal(choices.value[0].display_name, '员工甲')
  users.value = [{ id: 'b', display_name: '员工乙' }]
  props.modelValue = 'b'
  users.value = [{ id: 'c', display_name: '员工丙' }]
  assert.equal(choices.value[0].id, 'b')
  assert.equal(choices.value[0].display_name, '员工乙')
  props.modelValue = ''
  assert.equal(choices.value.length, 1)
  props.modelValue = 'a'
  assert.equal(choices.value[0].display_name, '员工甲')
})
