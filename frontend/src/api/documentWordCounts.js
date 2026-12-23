import {countFileBatches, countPathKey} from '../utils/translationFileCounts.js'
import {folderCountableFile} from '../utils/folderExtraction.js'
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

export const discoverWorkload = (path,signal) =>
  api.post('/document-word-count/discover',{path,recursive:true},{signal,timeout:60000}).then(data=>data.files)

export function verifySharedSelection(selection, files = [], total = files.length) {
  const returned = new Set(files.map(file => countPathKey(file.name)))
  if (total !== selection.length || files.length !== selection.length || returned.size !== selection.length ||
      selection.some(item => !returned.has(countPathKey(item.relative_path)))) {
    throw Error('统计结果与勾选文件不一致，请重新读取文件列表后再统计。')
  }
}

// 重新统计只使用工作量接口，不调用文件导入或订单创建接口。
export async function recountFiles(path, local, signal, options, selectedSharedFiles) {
  const shared = !local
  // 只有未打开文件列表时才扫描整个目录，空选不能回退到全目录。
  const inputs = shared ? (selectedSharedFiles ?? await discoverWorkload(path,signal))
    : local.filter(file=>folderCountableFile.test(file.name) && !file.name.startsWith('~$'))
  if (!inputs.length) throw Error('没有可统计的文件，请核对原文路径')
  const output = []
  for (const batch of countFileBatches(inputs)) {
    signal.throwIfAborted()
    const task = shared ? await api.post('/document-word-count/paths',{
      path,relative_paths:batch.map(item=>item.relative_path),...options,refresh:true,
    },{signal,timeout:120000}) : await uploadDocumentCount(batch,signal,options)
    const files = await waitForDocumentCount(task.job_id,signal)
    signal.throwIfAborted()
    if (selectedSharedFiles) verifySharedSelection(batch, files)
    const bySource = new Map(files.map(file=>[shared ? countPathKey(file.name) : file.file_index,file]))
    batch.forEach((item,index)=>{
      const file = bySource.get(shared ? countPathKey(item.relative_path) : index)
      if (!file) throw Error('统计结果不完整，保留原工作量')
      output.push({...file,name:shared?item.relative_path:item.webkitRelativePath||item.name})
    })
  }
  return output
}
