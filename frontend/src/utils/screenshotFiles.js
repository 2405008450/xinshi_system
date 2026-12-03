// 剪贴板同时提供 items 和 files 时只读取一份，避免同一张截图重复上传。
export function clipboardScreenshotFiles(data) {
  const items = Array.from(data?.items || [])
    .filter(item => item.kind === 'file' && item.type?.startsWith('image/'))
    .map(item => item.getAsFile()).filter(Boolean)
  return items.length ? items : Array.from(data?.files || []).filter(file => file.type?.startsWith('image/'))
}

export function screenshotFileError(file, types, maxBytes) {
  if (!types.includes(file.type)) return '图片格式不支持'
  if (!file.size) return '图片不能为空'
  if (file.size > maxBytes) return `图片不能超过${maxBytes / 1024 / 1024}MB`
  return ''
}
