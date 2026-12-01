import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const component = readFileSync(new URL('../src/components/common/InternalMailRecipientSelector.vue', import.meta.url), 'utf8')
const setupScript = component.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
function mount(users, overrides = {}) {
  const props = {users, groups: [], modelValue: [], excludedUserIds: [], ...overrides}
  return runInNewContext(`${setupScript};({availableUsers, departmentGroups, selectedUsers})`, {
    defineProps: () => props, defineEmits: () => () => {},
    ref: value => ({value}), computed: getter => ({get value() {return getter()}}),
    // Vue watch 在注册时立即收集 getter 的依赖，不能推迟到 setup 完成后。
    watch: source => {if (typeof source === 'function') source()},
    onBeforeUnmount: () => {}, normalizeDepartment: value => value || '',
  })
}
const user = (id, name, extra = {}) => ({id, full_name: name, email: `${id}@example.test`, is_active: true, ...extra})

test('收件人组件首次挂载支持零名、一名及多名内部用户', () => {
  for (const users of [[], [user('one', '甲')], [user('two', '乙'), user('one', '甲')]]) {
    const state = mount(users)
    assert.equal(state.availableUsers.value.length, users.length)
    assert.equal(state.departmentGroups.value.length, users.length ? 1 : 0)
  }
})

test('初始化按显示名排序并按部门分组，不改动传入用户数组', () => {
  const users = [user('two', '乙', {department: '客户部'}), user('one', '甲', {department: '销售部'})]
  const state = mount(users)
  assert.deepEqual(Array.from(state.availableUsers.value, row => row.id), ['one', 'two'])
  assert.deepEqual(users.map(row => row.id), ['two', 'one'])
  assert.equal(state.departmentGroups.value.length, 2)
})

test('无效及已排除用户不进入可选列表，已有不可用成员仍可见', () => {
  const state = mount([user('one', '甲'), user('two', '乙'), user('inactive', '丙', {is_active: false})], {
    excludedUserIds: ['two'], modelValue: ['missing'],
  })
  assert.deepEqual(Array.from(state.availableUsers.value, row => row.id), ['one'])
  assert.equal(state.selectedUsers.value[0].full_name, '不可用成员')
})
