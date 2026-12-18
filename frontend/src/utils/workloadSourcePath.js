import { countPathKey } from './translationFileCounts.js'
import { normalizeFolderRootInput } from './translationFolderPaths.js'

export const workloadPath = value => normalizeFolderRootInput(value).replaceAll('/', '\\').replace(/\\+$/, '')
export const sameWorkloadPath = (a, b) => countPathKey(workloadPath(a)) === countPathKey(workloadPath(b))

// 浏览器拿不到绝对路径时，必须由用户给出路径并确认，不能从旧目录或盘符推算。
export function matchingWorkloadPath(value, name) {
  const path = workloadPath(value)
  const shared = path.startsWith('\\\\')
  if (!shared && !/^[a-z]:\\/i.test(path)) return ''
  const parts = path.slice(shared ? 2 : 3).split('\\')
  if (shared ? parts.length < 2 : parts[0].toLowerCase() === 'fakepath') return ''
  if (parts.some(part => !part || /[<>:"|?*\x00-\x1f]|[. ]$/.test(part))) return ''
  return name && parts.at(-1).toLowerCase() === name.toLowerCase() ? path : ''
}

export function localWorkloadSource(files) {
  const first = files[0]
  const relative = first?.webkitRelativePath
  if (!relative && files.length !== 1) return { reason: '单独选择的多个文件没有唯一原文路径。如需同步整个目录，请选择本机文件夹。' }
  const name = relative ? relative.split('/')[0] : first.name
  const full = workloadPath(first.path)
  const tail = relative ? workloadPath(relative.slice(name.length)) : ''
  const path = full.toLowerCase().endsWith(tail.toLowerCase())
    ? matchingWorkloadPath(full.slice(0, full.length - tail.length), name) : ''
  return { name, path, manual: !path }
}

// 只有完整目录可按目录回填。部分勾选时只能定位到单个文件，不能把整个目录作为统计来源。
export function sharedWorkloadSource(root, selected, available, recursive, recount, original) {
  const path = workloadPath(root)
  const complete = recursive && selected.length && selected.length === available.length
  if (recount || (complete && (selected.length > 1 || sameWorkloadPath(path, original)))) return { path }
  if (selected.length !== 1) return { reason: '本次只统计了目录中的部分文件，无法用一条原文路径表示。' }
  const relative = workloadPath(selected[0].relative_path)
  const name = relative.split('\\').at(-1)
  if (available.length === 1 && sameWorkloadPath(path.split('\\').at(-1), relative)) return { path }
  const file = matchingWorkloadPath(path + '\\' + relative, name)
  return file ? { path: file } : { reason: '无法确认所选文件的完整路径。' }
}
