// 服务项目不是翻译语种方向；历史方向中的同名标记仅作兼容读取。
export const TRANSLATION_SERVICE_TASKS = ['校对', '盖章', '润色', '审核', '修订']

export const TRANSLATION_SERVICE_CONTENT_OPTIONS = [
  '翻译', 'NAATI翻译', 'NAATI盖章', ...TRANSLATION_SERVICE_TASKS, 'Word排版', 'PPT排版', 'InDesign排版',
  'CorelDRAW排版', 'Illustrator排版', 'CAD排版', '其他排版',
]

// 继续使用现有文本字段保存；旧版“翻译+排版”组合和新多选值均可回显。
export function parseTranslationServiceContent(value) {
  const text = String(value || '').trim()
  const custom = /其他排版[：:]/.exec(text)
  const source = custom ? text.slice(0, custom.index) + '其他排版' : text
  const selected = [...new Set(source.split(/[+＋;；]/).map(item => item.trim()).filter(Boolean))]
  return { selected, customText: custom ? text.slice(custom.index + custom[0].length).trim() : '' }
}

export function serializeTranslationServiceContent(values, customText = '') {
  const selected = [...new Set((values || []).map(value => String(value).trim()).filter(Boolean))]
  const parts = selected.filter(value => value !== '其他排版')
  // 自定义说明放在最后，说明内的加号、分号不会被当成服务选项。
  if (selected.includes('其他排版')) parts.push(customText.trim() ? `其他排版：${customText.trim()}` : '其他排版')
  return parts.join('；')
}
