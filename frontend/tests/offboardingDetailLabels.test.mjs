import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { getProjectStatusLabel } from '../src/utils/projectStatus.js'

const source = readFileSync(
  new URL('../src/components/hr/OffboardingDetailDialog.vue', import.meta.url),
  'utf8',
)

test('OffboardingDetailDialog 业务全景扫描表格不再直接裸露英文板块、角色、状态与班次', () => {
  assert.doesNotMatch(source, /<el-table-column\s+prop="module"/)
  assert.doesNotMatch(source, /<el-table-column\s+prop="role"/)
  assert.doesNotMatch(source, /<el-table-column\s+prop="status"/)
  assert.match(source, /formatModuleLabel\(row\.module\)/)
  assert.match(source, /formatManagerRoleLabel\(row\.role\)/)
  assert.match(source, /formatProjectStatusLabel\(row\.module,\s*row\.status\)/)
  assert.match(source, /NON_PROJECT_TASK_STATUS_LABEL\[row\.status\]/)
  assert.match(source, /formatShiftCodeLabel\(s\.shift_code\)/)
})

test('各板块项目状态可通过 projectStatus 统一映射为中文', () => {
  assert.equal(getProjectStatusLabel('annotation', 'trial_preparation'), '试标准备')
  assert.equal(getProjectStatusLabel('recruitment', 'recommending'), '简历推荐中')
  assert.equal(getProjectStatusLabel('translation', 'pending_confirmation'), '待确认')
  assert.equal(getProjectStatusLabel('interpretation', 'in_progress'), '进行中')
})

test('OffboardingDetailDialog 支持按板块与角色筛选、勾选分批移交及包含历史项目', () => {
  assert.match(source, /managerModuleFilter/)
  assert.match(source, /managerRoleFilter/)
  assert.match(source, /includeTerminal/)
  assert.match(source, /type="selection"/)
  assert.match(source, /items:\s*picked\.map/)
})

test('buildOffboardingTimeline 能清晰反映各流转阶段、负责人与当前待办动态', async () => {
  const { buildOffboardingTimeline } = await import('../src/utils/offboardingTimeline.js')

  const pendingMgr = buildOffboardingTimeline({
    status: 'pending_manager',
    initiate_source: 'self_apply',
    employee_name: 'Jimmy',
    manager_approver_name: '张三',
    hr_owner_name: '李四',
    last_working_date: '2026-12-10',
    checklist_progress: { completed: 0, total: 3 },
    business_scan: { summary: { manager_project_count: 3, workflow_task_count: 0 } },
  })
  assert.equal(pendingMgr.length, 5)
  assert.equal(pendingMgr[0].status, 'finish')
  assert.equal(pendingMgr[1].status, 'process')
  assert.equal(pendingMgr[1].owner, '张三')
  assert.match(pendingMgr[1].hint, /张三/)
  assert.equal(pendingMgr[2].status, 'wait')

  const inHandover = buildOffboardingTimeline({
    status: 'handover_in_progress',
    initiate_source: 'hr_direct',
    employee_name: 'Jimmy',
    manager_approver_name: '张三',
    hr_owner_name: '李四',
    checklist_progress: { completed: 2, total: 5 },
    business_scan: { summary: { manager_project_count: 1, workflow_task_count: 1 } },
  })
  assert.equal(inHandover[1].status, 'finish')
  assert.equal(inHandover[2].status, 'finish')
  assert.equal(inHandover[3].status, 'process')
  assert.match(inHandover[3].hint, /在途业务剩 2 项/)
  assert.match(inHandover[3].hint, /清单 2\/5/)
})

test('formatReasonMultiline 将原因与意见自动换行展示', async () => {
  const { formatReasonMultiline } = await import('../src/utils/offboardingTimeline.js')
  assert.equal(formatReasonMultiline('取消离职单。原因：测试'), '取消离职单\n原因：测试')
  assert.equal(formatReasonMultiline('直属主管驳回离职申请。意见：请先完成交接'), '直属主管驳回离职申请\n意见：请先完成交接')
})

test('offboardingModuleHelp 为离职管理返回完整图文帮助且截图文件全部存在', async () => {
  const { existsSync } = await import('node:fs')
  const { offboardingModuleHelp } = await import('../src/utils/offboardingHelp.js')
  const sections = offboardingModuleHelp('/hr-management/offboarding', '离职管理')
  assert.equal(sections.length, 4)
  for (const section of sections) {
    assert.ok(section.images.length >= 1, `${section.id} 应包含演示截图`)
    for (const img of section.images) {
      const fileUrl = new URL(`../public${img.src}`, import.meta.url)
      assert.ok(existsSync(fileUrl), `缺少帮助截图文件: ${img.src}`)
    }
  }
})
