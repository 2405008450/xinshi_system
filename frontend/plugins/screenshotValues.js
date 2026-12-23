import { parse } from '@vue/compiler-sfc'

// 表格、描述列表已有 screenshotDisplays 处理。补齐普通正文中的业务字段，
// 不接管表单编辑、代码示例、富文本、聊天摘要或属性绑定。
const containers = new Set(['p','div','span','li','td','dd','small','strong','blockquote','article','section','aside',
  'em','b','template','button','el-button'])
const excluded = new Set(['el-input','textarea','pre','code','el-option','select','svg','script','style','ScreenshotText'])
const field = /\b\w*(?:reason|evidence|remarks?|comments?|content|description|notes?|explanation|feedback|memo|requirements?|supplement|opinion|reply|instructions?|summary|advice|solution|purpose|proposal|conclusion|response|suggestions?|details?|message)(?:_?text)?\b/i

export function transformScreenshotValues(source, filename='component.vue') {
  if (!source.includes('{{') || !field.test(source)) return null
  const template = parse(source, {filename}).descriptor.template
  if (!template?.ast || template.lang && template.lang !== 'html') return null
  const edits = []
  function visit(node) {
    if (excluded.has(node.tag) || node.props?.some(p => p.name === 'contenteditable')) return
    for (const child of node.children || []) {
      if (child.type === 1) visit(child)
      if (child.type !== 5 || !containers.has(node.tag)) continue
      const expression = child.content.content
      if (!field.test(expression) || /\b(?:screenshotPreview|screenshotText|screenshotEditorText)\s*\(/.test(expression)) continue
      const value = expression.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;')
      edits.push([child.loc.start.offset, child.loc.end.offset, `<ScreenshotValue :value="${value}" />`])
    }
  }
  visit(template.ast)
  if (!edits.length) return null
  for (const [start,end,replacement] of edits.reverse()) {
    source = source.slice(0,start) + replacement + source.slice(end)
  }
  return source
}

export default function screenshotValues() {
  return {name:'xinshi-screenshot-values', enforce:'pre', transform(source,id) {
    if (!id.endsWith('.vue') || id.includes('node_modules') || /\/(ScreenshotText|ChatTalentText)\.vue$/.test(id)) return null
    const result = transformScreenshotValues(source,id)
    return result ? {code:result,map:null} : null
  }}
}
