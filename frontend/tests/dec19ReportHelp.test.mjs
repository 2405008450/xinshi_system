import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {workReportHelpSections} from '../src/utils/workReportHelp.js'

test('工作报告填写说明、整份统计、分类排序及反馈均配有可读取的操作截图',()=>{
  const sections = [...workReportHelpSections, ...buildModuleHelp('/workbench','工作台')]
  for (const [id,buttons,count] of [
    ['report-autosave',['填写说明','自动保存'],2],
    ['reports-period-order',['仅看中午加班','非项目'],3],
    ['reports-type-details',['按任务类型排序','恢复原顺序','展开详情','反馈此项'],4],
  ]) {
    const section = sections.find(item=>item.id===id)
    const text = (section.steps || section.paragraphs).join('')
    for (const button of buttons) assert.ok(text.includes(button),button)
    assert.equal(new Set(section.images.map(image=>image.src)).size,count)
    for (const image of section.images) {
      const file = readFileSync(new URL('../public'+image.src,import.meta.url))
      assert.equal(file.subarray(0,8).toString('hex'),'89504e470d0a1a0a')
      assert.ok(image.alt && image.caption)
    }
  }
})
