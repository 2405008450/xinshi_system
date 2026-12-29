/** 发送参数与讨论接口一致；候选人员等显示状态只保存在本地草稿中。 */
import {messageTextFormat} from './chatTextFormat.js'

// 手打或粘贴的名字只用于发送前确认，不从文本推断群外邀请或群组提醒。
export function pendingDiscussionNames(content, selected = []) {
  const names = new Set()
  const tokens = /(?<![A-Za-z0-9._%+@＠-])[@＠](所有项目经理\+客户经理|部门【[^】\n]+】|[\p{L}\p{N}_-]+)(?=$|[\s@＠，。！？；：、,!?;:）)]|\.(?![\p{L}\p{N}]))/gu
  for (const match of content.matchAll(tokens)) {
    const rest = content.slice(match.index + 1)
    if (selected.some(({name}) => name && rest.startsWith(name) && !/^[\p{L}\p{N}_]/u.test(rest.slice(name.length)))) continue
    names.add(match[1])
  }
  return [...names]
}

export function resolveDiscussionNames(names, users, currentUserId) {
  const people = [], unresolved = []
  for (const name of names) {
    const matches = users.filter(user => user.name === name)
    const person = matches[0]
    if (matches.length === 1 && !person.outside && person.id !== currentUserId &&
        !['所有人', '所有项目经理+客户经理'].includes(name) && !name.startsWith('部门【')) people.push(person)
    else unresolved.push(name)
  }
  return {people, unresolved}
}
export function discussionMessagePayload(source) {
  const contentJson=messageTextFormat(source.content,source.contentJson)
  return {
    content: source.content,
    ...(contentJson ? {contentJson} : {}),
    clientMessageId: source.clientMessageId,
    replyToId: source.replyToId ?? null,
    mentionedUserIds: [...(source.mentionedUserIds || [])],
    ...(source.skipInlineMentions ? {skipInlineMentions:true} : {}),
    ...(source.mentionDepartments?.length ? {mentionDepartments:[...source.mentionDepartments]} : {}),
    mentionAll: !!source.mentionAll,
    ...(source.mentionManagers ? {mentionManagers:true} : {}),
  }
}
