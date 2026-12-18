// 同一次目录提取的母订单路径、隐藏网络路径字段和项目文件草稿必须使用同一根路径。
export function applyFolderRootPath(form,rootPath){
  const root=String(rootPath||'').trim()
  if(!root)return
  Object.assign(form,{originalStoragePath:root,networkFilePath:root,
    filePathDraft:{...(form.filePathDraft||{}),storage_path:root},folderRootPathVersion:1})
}

// 只修复旧格式未保存目录草稿一次；之后保留用户独立修改的原文路径。
export function restoreFolderRootPath(form){
  if(form.pendingFolderImport?.rootPath&&!form.folderRootPathVersion)applyFolderRootPath(form,form.pendingFolderImport.rootPath)
}

// 目录建单草稿的自动路径由 rootPath 生成，手动填过的子单另有完整路径。
export function syncDraftFolderPath(form) {
  const plan = form.pendingFolderImport
  if (form.id || !plan) return
  const normalize = value => normalizeFolderRootInput(value).replaceAll('/', '\\').replace(/\\+$/, '')
  const old = normalize(plan.rootPath)
  const root = normalize(form.originalStoragePath)
  if (!old || !root || old === root || compareFolderRoot(plan.entries, root).nameMismatch) return
  if (!/^(?:[a-z]:\\|\\\\[^\\]+\\[^\\]+)/i.test(root)) return
  for (const detail of Object.values(form.pendingSubOrderDetails || {})) {
    const path = normalize(detail?.networkFilePath)
    if (path.toLowerCase() === old.toLowerCase() || path.toLowerCase().startsWith(old.toLowerCase() + '\\')) {
      detail.networkFilePath = root + path.slice(old.length)
    }
  }
  form.pendingFolderImport = {...plan, rootPath:root, sourceKind:root.startsWith('\\\\') ? 'unc' : 'local'}
  form.networkFilePath = root
}

export function normalizeFolderRootInput(value) {
  const path = String(value ?? '').trim()
  return path.startsWith('"') && path.endsWith('"') ? path.slice(1, -1).trim() : path
}

export function inheritedSourcePath(order, rows, rootPath) {
  if (order.networkFilePath !== '同上一级订单') return order.networkFilePath || ''
  let number = order.subOrderNo || ''
  while (number.includes('.')) {
    number = number.slice(0, number.lastIndexOf('.'))
    const parent = rows.find(row => row.subOrderNo === number)
    if (parent?.networkFilePath && parent.networkFilePath !== '同上一级订单') return parent.networkFilePath
  }
  return rootPath || ''
}

export function selectedFolderName(entries = []) {
  return (entries ?? []).map(entry => entry.relativePath ?? entry.relative_path ?? '')
    .find(path => path && !/[\\/]/.test(path)) ?? ''
}
export function compareFolderRoot(entries, enteredPath, selectedPath = '') {
  const name = selectedFolderName(entries)
  const entered = normalizeFolderRootInput(enteredPath)
  const selected = normalizeFolderRootInput(selectedPath)
  const comparable = path => path.replaceAll('/', '\\').replace(/\\+$/, '')
  const enteredName = comparable(entered).split('\\').at(-1)
  return {
    name, entered, selected, enteredName,
    nameMismatch: Boolean(name && entered && enteredName !== name),
    pathMismatch: Boolean(selected && entered
      && comparable(selected).toLowerCase() !== comparable(entered).toLowerCase()),
  }
}
