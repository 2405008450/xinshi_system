import { customEmojiPattern, emojiMarker, emojiPreview } from './chatEmojiTokens.js'

export const screenshotPattern=/!\[截图\]\(screenshot:\/\/([0-9a-f-]{36})(?:#[0-9a-f]{64})?\)/gi
export const invoiceDragType='application/x-xinshi-invoice-file'
export const screenshotMarker = '▧'

// 旧记录及转发文本可能只保留 URI。仅在展示时兼容，编辑与保存仍使用标准标记。
const displayPattern = new RegExp(screenshotPattern.source + '|screenshot://([0-9a-f-]{36})(?:#[0-9a-f]{64})?', 'gi')
export function screenshotParts(value, displayOnly = false) {
  const text = String(value ?? '')
  const parts = []
  let offset = 0
  for (const match of text.matchAll(displayOnly ? displayPattern : screenshotPattern)) {
    if (offset < match.index) parts.push({ text: text.slice(offset, match.index) })
    parts.push({ id: (match[1] || match[2]).toLowerCase(), token: match[0] })
    offset = match.index + match[0].length
  }
  if (offset < text.length) parts.push({ text: text.slice(offset) })
  return parts
}

export function editorParts(value, chatEmojis = false) {
  const parts = screenshotParts(value)
  if (!chatEmojis || !String(value).includes('[表情#')) return parts
  return parts.flatMap(part => {
    if (part.token) return part
    const tokens = []
    let offset = 0
    for (const match of part.text.matchAll(customEmojiPattern)) {
      if (match.index > offset) tokens.push({ text: part.text.slice(offset, match.index) })
      tokens.push({ token: match[0], marker: emojiMarker })
      offset = match.index + match[0].length
    }
    if (offset < part.text.length) tokens.push({ text: part.text.slice(offset) })
    return tokens
  })
}

export const screenshotEditorText = (value, chatEmojis = false) => editorParts(value, chatEmojis).map(part => part.token ? part.marker || screenshotMarker : part.text).join('')

export function editorSelection(event) {
  const field = event.target
  let start = field.selectionStart, end = field.selectionEnd
  if (!Number.isInteger(start) || event.inputType === 'deleteByDrag') return
  const isToken = char => char === screenshotMarker || char === emojiMarker
  if (start === end && event.inputType === 'deleteContentBackward' && isToken(field.value[start - 1])) start--
  if (start === end && event.inputType === 'deleteContentForward' && isToken(field.value[end])) end++
  return { value: field.value, start, end }
}

export function editScreenshotText(value, start, end, replacement, chatEmojis = false) {
  const parts = editorParts(value, chatEmojis)
  const slice = (from, to) => {
    let offset = 0
    return parts.map(part => {
      const length = part.token ? 1 : part.text.length
      const left = Math.max(from - offset, 0), right = Math.min(to - offset, length)
      offset += length
      return left < right ? part.token || part.text.slice(left, right) : ''
    }).join('')
  }
  return slice(0, start) + replacement + slice(end, Infinity)
}

export function updateScreenshotText(value, next, selection, chatEmojis = false) {
  const before = screenshotEditorText(value, chatEmojis)
  if (selection?.value === before) {
    const { start, end } = selection
    const suffix = before.slice(end)
    if (next.length >= start + suffix.length && next.startsWith(before.slice(0, start)) && next.endsWith(suffix)) {
      return editScreenshotText(value, start, end, next.slice(start, next.length - suffix.length), chatEmojis)
    }
  }
  let start = 0, end = before.length, nextEnd = next.length
  while (start < end && start < nextEnd && before[start] === next[start]) start++
  while (end > start && nextEnd > start && before[end - 1] === next[nextEnd - 1]) { end--; nextEnd-- }
  return editScreenshotText(value, start, end, next.slice(start, nextEnd), chatEmojis)
}

export function insertScreenshot(value, reference, start = screenshotEditorText(value).length, end = start, chatEmojis = false) {
  return editScreenshotText(value, start, end, `![截图](${reference})`, chatEmojis)
}
export const screenshotIds=value=>{current();return [...new Set(Array.from(String(value||'').matchAll(/screenshot:\/\/([0-9a-f-]{36})(?:#([0-9a-f]{64}))?/gi),match=>{const id=match[1].toLowerCase();if(match[2])signedRefs.set(id,match[0]);return id}))]}
const trailingRefs=/\n?(?:!\[截图\]\(screenshot:\/\/[0-9a-f-]{36}(?:#[0-9a-f]{64})?\)\n?)+$/i
export const screenshotText=value=>{const text=String(value??'');return screenshotIds(text).length?text.replace(trailingRefs,'').replace(screenshotPattern,''):text}
export const screenshotValue=(text,ids)=>{current();return ids.length?[String(text||''),...ids.map(id=>`![截图](${String(id).startsWith('screenshot://')?id:signedRefs.get(id)||`screenshot://${id}`})`)].filter(Boolean).join('\n'):String(text??'')}
export const screenshotPreview=value=>emojiPreview(String(value??'')).replace(/\[附件\]\(discussion-file:\/\/[0-9a-f-]{36}\)/gi,'[附件]').replace(/!\[截图\]\(screenshot:\/\/[^\s)]*(?:\)|$)/gi,'[截图]').replace(/screenshot:\/\/[0-9a-f-]*(?:#[0-9a-f]{1,64})?/gi,'[截图]')
let identity='',entries=new Map(),pending=new Map(),signedRefs=new Map()
function current(){const storage=globalThis.localStorage,key=storage?`${storage.getItem('user_id')}:${storage.getItem('token')}`:'unit';if(key!==identity){identity=key;entries=new Map();signedRefs=new Map()}}
export function rememberScreenshotGrant(response){
  if(response.config?.headers?.Authorization && response.config.headers.Authorization!==`Bearer ${localStorage.getItem('token')}`)return
  current();const grant=response.headers?.['x-screenshot-grant'];if(!grant)return
  const expires=Number(response.headers['x-screenshot-grant-expires']||0)*1000
  const ids=response.config?.screenshotIds||screenshotIds(typeof response.data==='string'?response.data:JSON.stringify(response.data))
  const source=response.config?.method==='get'?{url:response.config.url,params:response.config.params,responseType:response.config.responseType,screenshotIds:response.config.screenshotIds}:null
  ids.forEach(id=>entries.set(id,{grant,expires,source:response.config?.responseType==='blob'?(entries.get(id)?.source||source):(source||entries.get(id)?.source)}))
}
export async function screenshotGrantHeaders(ids,refresh){
  current();const sources=new Map()
  for(const id of ids){const entry=entries.get(id);if(entry&&entry.expires<Date.now()+30000&&entry.source)sources.set(JSON.stringify(entry.source),entry.source)}
  for(const [key,source] of sources){if(!pending.has(key))pending.set(key,Promise.resolve().then(()=>refresh(source)).finally(()=>pending.delete(key)));await pending.get(key)}
  return [...new Set(ids.map(id=>entries.get(id)?.grant).filter(Boolean))].join(',')
}
