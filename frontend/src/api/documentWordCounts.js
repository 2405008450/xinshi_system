import api from './index'

export function uploadDocumentCount(files, signal, options = {}) {
  const form = new FormData()
  files.forEach(file => form.append('files', file))
  if (options.certificate) form.append('certificate', 'true')
  if (options.image_mode) form.append('image_mode', options.image_mode)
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
