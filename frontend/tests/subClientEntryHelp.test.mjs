import assert from 'node:assert/strict'
import {existsSync} from 'node:fs'
import test from 'node:test'
import {customerManagementHelpSections} from '../src/utils/customerManagementHelp.js'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'

function covered(sections, id, count) {
  const matches = sections.filter(section => section.id === id)
  assert.equal(matches.length, 1, id)
  assert.equal(matches[0].images.length, count)
  for (const {src, alt} of matches[0].images) {
    assert.ok(alt && existsSync(new URL('../public' + src, import.meta.url)), src)
  }
  return matches[0]
}

test('客户管理帮助展示已保存资料、两级档案与项目单选', () => {
  covered(customerManagementHelpSections, 'customer-edit-saved-baseline', 1)
  covered(customerManagementHelpSections, 'customer-sub-client-levels', 2)
  covered(customerManagementHelpSections, 'project-single-sub-client', 3)
})

test('四类项目说明单选，仅笔译展示证件分类，财务不展示项目录入帮助', () => {
  for (const [key, title] of Object.entries({translation:'笔译', interpretation:'口译', annotation:'标注', recruitment:'招聘'})) {
    const sections = buildModuleHelp('/' + key + '-details', title + '项目管理')
    const picker = covered(sections, 'project-single-sub-client', 3)
    assert.match(picker.steps.join(''), /只关联一家/)
    if (key === 'translation') covered(sections, 'translation-certificate-file-types', 1)
    else assert.ok(!sections.some(item => item.id === 'translation-certificate-file-types'))
  }
  assert.ok(!buildModuleHelp('/finance', '财务管理').some(item => item.id === 'project-single-sub-client'))
})
