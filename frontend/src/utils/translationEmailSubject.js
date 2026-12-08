import { formatProjectNameLanguagePair } from './projectNaming.js'
import { businessDateTimeInputValue } from './dateTime.js'
import { extractSubjectPrefix } from './emailSubject.js'

function formatSubjectDeadline(value) {
  if (!value) return ''
  // 无时区表单值按业务本地时间处理，带偏移值统一转换为 UTC+8。
  const normalized = businessDateTimeInputValue(value)
  if (!normalized) return ''
  const [, month, day, hour, minute] = normalized.match(/^\d{4}-(\d{2})-(\d{2}) (\d{2}):(\d{2})/)
  const minuteText = Number(minute) ? `${Number(minute)}分` : ''
  return `${Number(month)}月${Number(day)}日${Number(hour)}点${minuteText}`
}

export function buildTranslationEmailSubject(source = {}) {
  const deadline = formatSubjectDeadline(source.customerDeadlineTime)
  const rawDirection = formatProjectNameLanguagePair(source.languagePair)
  const direction = String(source.serviceContent || '').trim() === '校对' ? `${rawDirection}校对` : rawDirection
  const fields = [
    ['标题前缀', source.subjectPrefix],
    ['订单号', source.orderNo],
    ['客户简称', source.clientShortName],
    ['子客户全称', source.subClientName],
    ['翻译方向', direction],
    ['客户交稿时间', deadline ? `${deadline}回稿` : ''],
  ]
  const count = Math.max(0, Number(source.subOrderCount) || 0)
  if (count) fields.push(['批次', `${count}批`])
  const values = fields.map(([label, value]) => [label, String(value || '').trim()])
  const optional = new Set(['标题前缀', '子客户全称', '批次'])
  const parts = values.map(([, value]) => value).filter(Boolean)
  return {
    parts,
    subject: parts.join('，'),
    missingFields: values.filter(([label, value]) => !optional.has(label) && !value).map(([label]) => label),
  }
}

export function stripTranslationManagerContact(preview, contact) {
  const text=String(preview||'').trim(),value=String(contact||'').trim(),parts=text.split(/[，,]/)
  return value && parts.some(part=>part.trim()===value) ? parts.map(part=>part.trim()).filter(part=>part&&part!==value).join('，') : text
}

export function extractTranslationSubjectPrefix(preview, form = {}) {
  const existing = String(form.subjectPrefix || '').trim()
  if (existing && existing.length <= 50) return existing
  const text = String(preview || '').trim()
  const { subject } = buildTranslationEmailSubject({ ...form, subjectPrefix: '' })
  if (subject && text === subject) return ''
  if (subject && text.endsWith(`，${subject}`)) {
    const prefix = text.slice(0, -(subject.length + 1)).trim()
    if (prefix.length <= 50) return prefix
  }
  // 用旧名称识别历史格式，不将历史业务摘要填回文件名。
  const legacyPrefix = extractSubjectPrefix(preview, form)
  if (legacyPrefix) return legacyPrefix
  // 名称改为文件名后，旧主题仍可通过前缀后紧接订单号的格式识别。
  const orderNo = String(form.orderNo || '').trim()
  const parts = text.split('，')
  return orderNo && parts[1]?.trim() === orderNo && parts[0].trim().length <= 50
    ? parts[0].trim() : ''
}
