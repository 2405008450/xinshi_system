import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { compile, Comment } from 'vue'

const source = readFileSync(new URL('../src/utils/chatWorkStatus.js', import.meta.url), 'utf8')
const label = runInNewContext(source.replace('export function ', 'function ') + ';workStatusLabel')

test('讨论群、会话和项目沟通的 @ 列表均为离线人员传入班次，跳过群组提醒', () => {
  const status = { workState: 'working', shiftLabel: '晚班', shiftPeriods: ['11:00–12:00', '13:30–20:30'] }
  for (const [path, count] of [['chat/DiscussionMentionInput', 1], ['chat/ChatComposer', 1], ['ProjectChatPanel', 2]]) {
    const template = readFileSync(new URL(`../src/components/${path}.vue`, import.meta.url), 'utf8')
    const bindings = template.match(/<ChatDesktopPresence\b[^>]*\/>/g) || []
    assert.equal(bindings.length, count, path)
    for (const binding of bindings) {
      const render = compile(binding, { isCustomElement: tag => tag === 'ChatDesktopPresence' })
      const candidate = person => render({
        person, user: person, presence: { a: false }, desktopPresence: { a: false },
        workStatuses: { a: status }, presenceLoading: false, desktopPresenceLoading: false,
      }, [])
      const { props } = candidate({ id: 'a' })
      assert.equal(props.online, false, path)
      assert.equal(props['work-status'], status, path)
      assert.equal(candidate({ id: '__all__', all: true }).type, Comment, path)
      assert.equal(candidate({ id: '__managers__', managerGroup: true }).type, Comment, path)
      assert.equal(candidate({ id: '__department__IT部', departmentGroup: true }).type, Comment, path)
    }
  }
})

test('显示班次名称和实际时段，不仅在悬浮提示中提供', () => {
  assert.equal(label({workState:'working',shiftLabel:'早班',shiftPeriods:['09:00–12:00','13:30–18:30']}), '早班 · 09:00–12:00、13:30–18:30 · 工作时间')
  assert.equal(label({workState:'flexible',shiftLabel:'灵活班次',shiftPeriods:[]}), '灵活班次')
})

test('旧接口缺少排班字段、未排班与暂不可用分别显示', () => {
  assert.equal(label(undefined, true), '班次检测中')
  assert.equal(label({desktopOnline:true}), '班次信息未返回')
  assert.equal(label({workState:'unknown'}), '班次暂不可用')
  assert.equal(label({workState:'unscheduled'}), '未排班')
  assert.equal(label({workState:'on_leave'}), '请假中')
  assert.equal(label({workState:'lunch_break',shiftLabel:'早班'}), '早班 · 当班 · 午休中')
})
