import api from '@/api'
import { chatRequest, createProjectChatMessage, getProjectChatAttachmentBlob } from '@/api/projectChat'
import { readChatEmoji } from '@/composables/useChatCustomEmojis'
import { uploadEditorFile, uploadEditorScreenshot } from './uploadEditorScreenshot'
import { createUuid } from './uuid'
import { screenshotPattern, screenshotPreview } from './screenshotReferences'
import { customEmojiPattern } from './chatEmojiTokens'
import { messageTextFormat } from './chatTextFormat'

const discussionFile = /\[附件\]\(discussion-file:\/\/([0-9a-f-]{36})\)/gi
const inline = new RegExp([screenshotPattern.source, discussionFile.source, customEmojiPattern.source].join('|'), 'gi')
const fileBase = ({kind,projectId}) => ({
  translation:'/project-chat/translation', annotation:'/project-chat/annotation',
  direct:'/chat/direct', discussion:'/chat/discussions',
})[kind] + '/' + projectId + '/files'

export function forwardPreview(row){
  return [screenshotPreview(row.content), ...(row.attachments||[]).map(a=>'📎 '+a.originalName)].filter(Boolean).join(' ')
}

export function forwardable(m){
  return m.id && !m.recalledAt && !m.optimisticStatus && (!m.messageType || m.messageType==='user')
    && !!(m.content?.trim() || m.attachments?.length)
}

const blobOptions={responseType:'blob',timeout:300000}
async function attachmentBlob(source,file){
  if(source.kind==='translation')return getProjectChatAttachmentBlob(file.id)
  try{return await api.get(fileBase(source)+'/'+file.id,blobOptions)}
  catch(e){
    if(!file.contentType?.startsWith('image/'))throw e
    return getProjectChatAttachmentBlob(file.id)
  }
}

// 文件编号只在原会话内有效。按当前账号下载后重新上传，目标不会引用原会话的文件。
async function prepare(source,m,target,check){
  const attachmentIds=[]
  async function transfer(blob,name,image=false){
    check()
    if(!blob?.size)throw new Error('附件为空或不可用')
    const file=new File([blob],name,{type:blob.type})
    if(image || target.kind==='thread'){
      const saved=await (image ? uploadEditorScreenshot : uploadEditorFile)(file,'chat')
      return '![截图]('+saved.reference+')'
    }
    const form=new FormData()
    form.append('file',file)
    const saved=await api.post(fileBase(target),form,{timeout:300000,headers:{'Content-Type':'multipart/form-data'}})
    if(target.kind==='discussion')return '[附件](discussion-file://'+saved.id+')'
    attachmentIds.push(saved.id)
    return ''
  }
  let content='',offset=0
  const text=m.content||''
  const kind=source.kind
  for(const match of text.matchAll(inline)){
    check()
    content+=text.slice(offset,match.index)
    offset=match.index+match[0].length
    const [,shot,fileId,emoji]=match
    if(fileId){
      const path='/chat/discussions/'+source.projectId+'/files/'+fileId
      const info=await api.get(path,{params:{info:true}})
      content+=await transfer(await api.get(path,blobOptions),info.name)
    }else{
      const id=source.threadRef&&!m.discussion ? undefined : String(m.id)
      const blob=emoji ? await readChatEmoji(emoji,id,kind) : await api.get('/editor-screenshots/'+shot,{
        ...blobOptions,screenshotIds:[shot],params:id?{chat_message_id:id,chat_kind:kind}:undefined,
      })
      const image=!blob.attachmentName && blob.type.startsWith('image/')
      const name=blob.attachmentName||((emoji?'表情':'截图')+'.'+blob.type.split('/')[1])
      content+=await transfer(blob,name,image)
    }
  }
  content+=text.slice(offset)
  for(const file of m.attachments||[]){
    check()
    const token=await transfer(await attachmentBlob(source,file),file.originalName,
      ['discussion','thread'].includes(target.kind)&&/^image\/(jpeg|png|webp|gif)$/.test(file.contentType))
    if(token)content=[content,token].filter(Boolean).join('\n')
  }
  return {content,attachmentIds,clientMessageId:createUuid(),mentionedUserIds:[],mentionAll:false,
    ...(content===text && m.contentJson ? {contentJson:messageTextFormat(content,m.contentJson)} : {})}
}

export async function sendForward(job,source,check){
  const {target,message}=job
  check()
  // 重试复用同一发送编号和附件，避免响应丢失后重复投递。
  job.payload ??= await prepare(source,message,target,check)
  check()
  const {content,clientMessageId,attachmentIds,...rest}=job.payload
  if(target.kind==='thread'){
    return api.post('/incoming-threads/'+target.projectId+'/'+target.threadRef+'/reply',{
      receipt:target.receipt,root_id:target.rootId,client_id:clientMessageId,text:content,owners:[],inline_mentions:true,
    },{retry:false})
  }
  if(target.kind==='discussion'){
    return chatRequest('discussions/'+target.projectId+'/messages',{method:'post',data:{content,clientMessageId,...rest}})
  }
  return createProjectChatMessage(target.projectId,job.payload,target.kind)
}
