import test from 'node:test'
import assert from 'node:assert/strict'
import { TRANSLATION_SERVICE_CONTENT_OPTIONS, parseTranslationServiceContent as parse, serializeTranslationServiceContent as serialize } from '../src/utils/translationServiceContent.js'

test('NAATI盖章紧跟NAATI翻译，可与普通盖章分别选择并回显', () => {
  const index = TRANSLATION_SERVICE_CONTENT_OPTIONS.indexOf('NAATI翻译')
  assert.ok(index >= 0)
  assert.equal(TRANSLATION_SERVICE_CONTENT_OPTIONS[index + 1], 'NAATI盖章')
  const values = ['NAATI翻译', 'NAATI盖章', '盖章']
  assert.deepEqual(parse(serialize(values)).selected, values)
})

test('五个历史组合拆成独立服务，不再提供组合选项', () => {
  for (const layout of ['InDesign排版', 'CorelDRAW排版', 'Illustrator排版', 'CAD排版', '其他排版']) {
    assert.ok(!TRANSLATION_SERVICE_CONTENT_OPTIONS.includes('翻译+' + layout))
    assert.deepEqual(parse('翻译+' + layout).selected, ['翻译', layout])
  }
})

test('多选保存为文本并能完整回显，单选、清空和自定义名称继续可用', () => {
  assert.equal(serialize(['翻译', '盖章', '翻译', 'InDesign排版']), '翻译；盖章；InDesign排版')
  assert.deepEqual(parse('翻译；盖章；InDesign排版').selected, ['翻译', '盖章', 'InDesign排版'])
  assert.deepEqual(parse(''), {selected:[],customText:''})
  assert.equal(serialize([]), '')
  assert.equal(serialize(['新增服务']), '新增服务')
})

test('其他排版说明中的加号和分号保留，不误拆为服务项目', () => {
  const value = serialize(['其他排版', '翻译'], 'A+B；CAD排版')
  assert.equal(value, '翻译；其他排版：A+B；CAD排版')
  assert.deepEqual(parse(value), {selected:['翻译','其他排版'],customText:'A+B；CAD排版'})
  assert.deepEqual(parse('翻译+其他排版:设计+图表'), {selected:['翻译','其他排版'],customText:'设计+图表'})
  assert.equal(serialize(['翻译'], '被取消的说明'), '翻译')
})
