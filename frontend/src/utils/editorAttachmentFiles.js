import { businessFileAccept, chatFileSupported } from './chatFileTypes.js'

export const editorAttachmentAccept = businessFileAccept
export const editorAttachmentHint = '支持 Word、Excel、PPT、PDF、TXT、CSV、ZIP/RAR/7Z、AI等附件，单个文件最多20MB'
export const isEditorImage = file => ['image/png','image/jpeg','image/gif','image/webp'].includes(file?.type)
export const isEditorAttachment = file => !isEditorImage(file)
export function checkEditorAttachment(file, chatAttachment = false) {
  const suffix = '.' + (file?.name || '').split('.').pop().toLowerCase()
  if (chatAttachment && !chatFileSupported(file.name)) throw new Error('附件名称无效或为高风险文件，无法发送')
  if (!chatAttachment && !editorAttachmentAccept.split(',').includes(suffix)) throw new Error('不支持此附件格式，请选择办公文档、PDF、ZIP等常见文件')
  if (!file.size || file.size > 20 * 1024 * 1024) throw new Error('附件须为20MB以内、非空的文件')
}
