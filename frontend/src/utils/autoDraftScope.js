// 上级标识属于窗口上下文，不能由本机或云端草稿改写。
const parentKey = /^parent(?:[A-Z]\w*)?Id$|^parent_(?:\w+_)?id$/

export function parentScope(model) {
  if (!model || typeof model !== 'object') return ''
  const keys = Object.keys(model).filter(key => parentKey.test(key) && model[key] !== undefined).sort()
  return keys.length ? JSON.stringify(keys.map(key => [key, String(model[key] ?? '')])) : ''
}

export function draftScope(element, instance, form) {
  const parts = []
  const explicit = element?.closest('[data-draft-scope]')?.getAttribute?.('data-draft-scope')
  if (explicit) parts.push(explicit)
  const parent = parentScope(form)
  if (parent) parts.push(parent)
  // 独立控件（包括无 model 的批量表单）也必须按所属业务对象隔离。
  for (let vm = instance; vm; vm = vm.parent) {
    const props = vm.props || {}
    for (const key of ['numberParent', 'projectId', 'translationProjectId', 'subOrderId', 'taskId', 'clientId', 'parentId', 'parentProjectId']) {
      if (props[key]) parts.push([key, String(props[key])])
    }
    for (const key of ['project', 'parent', 'subOrder', 'client']) {
      if (props[key]?.id) parts.push([key, String(props[key].id)])
    }
  }
  return parts.length ? '|scope:' + JSON.stringify(parts) : ''
}

export function matchesDraft(info, record, form) {
  if (!record || record.id !== info.id || record.identity !== info.identity) return false
  if (!form) return true
  const data = record.data
  return !!data && typeof data === 'object' && !Array.isArray(data)
    && String(data.id ?? '') === String(form.id ?? '')
    && ['projectId', 'project_id', 'clientId', 'client_id', 'subOrderId', 'sub_order_id'].every(
      key => !form[key] || String(data[key] ?? '') === String(form[key]))
    && parentScope(data) === parentScope(form)
}
