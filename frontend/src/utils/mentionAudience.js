import { matchesSearch } from './searchMatching.js'
import { departmentMention } from './chatMentionInput.js'

// 默认只显示群内人员；主动展开或搜索时才展示可邀请人员。
export function mentionAudience(members, invitable, { query = '', expanded = false, currentUserId = '', selected = [] } = {}) {
  const seen = new Set([String(currentUserId)]), selectedIds = new Set(selected.map(String))
  const rows = [{ id: '__all__', name: '所有人', full_name: '所有人', all: true, outside: false }]
  const departments = new Map()
  for (const [people, outside] of [[members, false], [invitable, true]]) {
    for (const person of people) {
      const id = String(person.id)
      if (seen.has(id)) continue
      seen.add(id)
      if (outside && !expanded && !query.trim() && !selectedIds.has(id)) continue
      if (!outside && !person.outside && person.isActive !== false && !person.isDeleted) {
        for (const name of new Set(person.mentionDepartments || [])) {
          if (name) departments.set(name, (departments.get(name) || 0) + 1)
        }
      }
      rows.push({ ...person, name: person.name || person.full_name || person.username, outside })
    }
  }
  const groups = [...departments].sort(([a],[b])=>a.localeCompare(b,'zh-CN'))
    .map(([name,count])=>({...departmentMention(name),count}))
  rows.splice(1,0,...groups)
  return rows.filter(person => matchesSearch([person.name, person.full_name, person.username].filter(Boolean).join(' '), query))
}
