import { managerIds } from './annotationManagerChange.js'

export function projectMentionOrder(users, project) {
  if (!project) return users
  const projectManagers = managerIds(project, 'project_manager')
  if (!project?.roleAssignments && project?.projectManagerId) projectManagers.push(project.projectManagerId)
  const ranks = new Map()
  for (const [index, [ids, section]] of [
    [projectManagers, '项目经理'], [managerIds(project, 'client_manager'), '客户经理'],
  ].entries()) {
    for (const id of ids) if (!ranks.has(String(id))) ranks.set(String(id), { rank: index, section })
  }
  const seen = new Set()
  return users.filter(user => {
    const id = String(user.id)
    if (seen.has(id)) return false
    seen.add(id); return true
  }).map((user, index) => ({ ...user, index, rank: user.outside ? 4 : (ranks.get(String(user.id))?.rank ?? ((user.all || user.managerGroup) ? 2 : 3)),
    mentionSection: user.mentionSection || (user.outside ? '群外人员 · 发送后邀请入群' : (ranks.get(String(user.id))?.section || ((user.all || user.managerGroup) ? '群组提醒' : '本群成员'))),
  })).sort((a, b) => a.rank - b.rank || a.index - b.index)
    .map(({ rank, index, ...user }) => user)
}

// 从完整的本会话名单取人，输入单个姓名筛选时也不会漏掉其他项目经理。
export function projectManagerRecipients(members, project, currentUserId) {
  if (!project) return []
  return projectMentionOrder(members, project).filter(user =>
    user.mentionSection === '项目经理' && !user.outside && user.isActive !== false &&
    !user.isDeleted && String(user.id) !== String(currentUserId))
}
