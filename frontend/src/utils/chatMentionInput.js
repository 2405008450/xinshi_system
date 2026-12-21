// 只在独立的 @ 后选人，避免在输入邮箱、连续 @ 时打开列表。
export function mentionTriggerAt(value, cursor) {
  const before = value.slice(0, cursor)
  const match = before.match(/(?:^|[^A-Za-z0-9._%+@＠-])[@＠]([^\s@＠，。！？；：、,!?;:]*)$/u)
  if (!match) return null
  return { start: cursor - match[1].length - 1, query: match[1] }
}

// 富文本位置按文档节点计数，只看光标所在段落，不用裁剪过的纯文本反推位置。
export function richMentionTrigger(selection) {
  if (!selection.empty || !selection.$from.parent.isTextblock) return -1
  const { parent, parentOffset } = selection.$from
  const before = parent.textBetween(Math.max(0, parentOffset - 2), parentOffset, '', '\uFFFC')
  return mentionTriggerAt(before, before.length)?.query === '' ? selection.from - 1 : -1
}

// 只校验主动选过的人员。末尾、换行、标点均可结束提及，避免把 @张三丰 算作 @张三。
export function hasSelectedMention(text, name) {
  if (!name) return false
  const token = '@' + name
  for (let at = text.indexOf(token); at >= 0; at = text.indexOf(token, at + 1)) {
    if (/[A-Za-z0-9._%+@＠-]/.test(text[at - 1] || '')) continue
    if (!/^[\p{L}\p{N}_]/u.test(text.slice(at + token.length))) return true
  }
  return false
}

const departmentPrefix = '__department__'
export const departmentToken = name => `部门【${name}】`
export function departmentMention(name) {
  return { id: departmentPrefix + name, name: departmentToken(name), full_name: name,
    departmentGroup: true, outside: false, mentionSection: '按部门 · 仅本会话成员' }
}
export function departmentFromId(id) {
  return typeof id === 'string' && id.startsWith(departmentPrefix) ? id.slice(departmentPrefix.length) : ''
}
export const isIndividualMention = id => !departmentFromId(id) && !['__all__','__managers__'].includes(id)

// 普通用户和群组提醒是不同的接口字段，引用、恢复草稿时也不能把群组标识当作用户 ID。
export function mentionSelection(selectedUsers) {
  const isAll = user => user.all || user.id === '__all__'
  const isManager = user => user.managerGroup || user.id === '__managers__'
  const departments = [...new Set(selectedUsers.map(user => departmentFromId(user.id)).filter(Boolean))]
  return {
    mentionedUserIds: selectedUsers.filter(user => !isAll(user) && !isManager(user) && !departmentFromId(user.id)).map(user => user.id),
    ...(departments.length ? {mentionDepartments:departments} : {}),
    mentionAll: selectedUsers.some(isAll),
    mentionManagers: selectedUsers.some(isManager),
  }
}
