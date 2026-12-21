/** 发送参数与讨论接口一致；候选人员等显示状态只保存在本地草稿中。 */
import {messageTextFormat} from './chatTextFormat.js'
export function discussionMessagePayload(source) {
  const contentJson=messageTextFormat(source.content,source.contentJson)
  return {
    content: source.content,
    ...(contentJson ? {contentJson} : {}),
    clientMessageId: source.clientMessageId,
    replyToId: source.replyToId ?? null,
    mentionedUserIds: [...(source.mentionedUserIds || [])],
    ...(source.mentionDepartments?.length ? {mentionDepartments:[...source.mentionDepartments]} : {}),
    mentionAll: !!source.mentionAll,
    ...(source.mentionManagers ? {mentionManagers:true} : {}),
  }
}
