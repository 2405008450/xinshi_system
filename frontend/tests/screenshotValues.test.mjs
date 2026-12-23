import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import { transformScreenshotValues } from '../plugins/screenshotValues.js'
import { screenshotParts, screenshotPreview } from '../src/utils/screenshotReferences.js'
import ScreenshotValue from '../src/components/common/ScreenshotValue.js'

const id = '12345678-1234-1234-1234-123456789012'
const ref = 'screenshot://' + id + '#' + 'f'.repeat(64)

test('正文、旧版裸地址和混合图文按原顺序预览，编辑器保留原文', () => {
  const value = `前![截图](${ref})中${ref}后`
  assert.deepEqual(screenshotParts(value,true).map(part => part.id || part.text), ['前',id,'中',id,'后'])
  assert.deepEqual(screenshotParts(ref), [{text:ref}])
  assert.equal(screenshotPreview(value),'前[截图]中[截图]后')
  assert.equal(ScreenshotValue({value}).props.text,value)
  assert.equal(ScreenshotValue({value:'<b>原文</b>'}),'<b>原文</b>')
  assert.equal(ScreenshotValue({value:0}),'0')
})

test('保留属性、编辑区、代码示例和已有摘要，正确转义表达式', () => {
  const before = '<template><p :title="row.reason">{{ row.reason || "无" }}</p><pre>{{row.content}}</pre><textarea>{{row.note}}</textarea><span>{{screenshotPreview(row.content)}}</span></template>'
  const after = transformScreenshotValues(before)
  assert.equal(after, before.replace('{{ row.reason || "无" }}','<ScreenshotValue :value="row.reason || &quot;无&quot;" />'))
  assert.equal(transformScreenshotValues(after),null)
})

test('请假原因、考勤详情、补卡、工作报告及通知均接入统一预览', () => {
  for (const [file, field] of Object.entries({
    'views/schedule/components/AttendanceOverview':'item.reason',
    'views/schedule/components/AttendancePolicyPanel':'leave.reason',
    'views/schedule/components/ReportWorkTimeLeave':'entry.reason',
    'views/schedule/components/AnnualLeavePanel':'row.reason',
    'views/schedule/components/ClockCorrections':'event.reason',
    'components/NotificationBell':'item.content',
    'components/ReceivedNotificationsDialog':'item.content',
    'components/chat/ChatRequestNotifications':'item.content',
  })) {
    const filename = file + '.vue'
    const source = readFileSync(new URL('../src/' + filename, import.meta.url),'utf8')
    const transformed = transformScreenshotValues(source,filename)
    assert.ok(transformed.includes('<ScreenshotValue :value="' + field),filename)
    const template = parse(transformed,{filename}).descriptor.template
    assert.deepEqual(compileTemplate({source:template.content,filename,id:'test'}).errors,[],filename)
  }
})
