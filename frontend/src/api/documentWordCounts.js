import api from './index'

export const documentCountMetrics = [
  { key: 'words', label: '字数', width: 90 },
  { key: 'characters_no_spaces', label: '字符数（不计空格）', width: 145 },
  { key: 'cjk_chars_korean_words', label: '中朝统计', width: 100 },
]

export function documentCountValues(result) {
  if (result?.status !== 'counted') return {}
  return Object.fromEntries(documentCountMetrics
    .map(({ key }) => [key, result[key]])
    .filter(([, value]) => Number.isSafeInteger(value) && value >= 0))
}

export function uploadDocumentCount(files, signal, options = {}) {
  const form = new FormData()
  files.forEach(file => form.append('files', file))
  if (options.extraction_mode) form.append('extraction_mode', options.extraction_mode)
  form.append('include_hidden', String(!!options.include_hidden))
  form.append('include_extra', String(!!options.include_extra))
  return api.post('/document-word-count/upload', form, {
    signal, timeout: 120000, headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export const cancelDocumentCount = (id) =>
  api.post('/document-word-count/jobs/' + id + '/cancel', null, { timeout: 10000 })

export async function waitForDocumentCount(id, signal, onProgress) {
  const cancel = () => { cancelDocumentCount(id).catch(() => {}) }
  if (signal.aborted) { cancel(); return [] }
  signal.addEventListener('abort', cancel, {once:true})
  try {
    while (!signal.aborted) {
      const job = await api.get('/document-word-count/jobs/' + id, { signal })
      onProgress?.(job)
      if (job.status === 'completed' || job.status === 'failed' || job.status === 'cancelled') return job.files || []
      await new Promise(resolve => setTimeout(resolve, 800))
    }
    return []
  } finally { signal.removeEventListener('abort', cancel) }
}

export const inspectSingleSharedSource = (path, signal, options) =>
  api.post('/document-word-count/single-path', { path, ...options }, { signal, timeout: 60000 })
