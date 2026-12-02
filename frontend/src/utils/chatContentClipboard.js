import api from '@/api'
import {screenshotIds,screenshotParts} from './screenshotReferences'
import {copyTextToClipboard} from './clipboard'
import {copyImageBlob} from './imageClipboard'
export async function copyChatContent(message,excerpt='',kind='project'){
 const text=excerpt||message.content||'',ids=screenshotIds(text)
 if(ids.length===1&&!screenshotParts(text).some(part=>!part.id&&part.text.trim())){return copyImageBlob(api.get(`/editor-screenshots/${ids[0]}`,{responseType:'blob',timeout:60000,screenshotIds:ids,params:{chat_message_id:message.id,chat_kind:kind}})).then(()=>true)}
 return copyTextToClipboard(text||(message.attachments||[]).map(file=>file.originalName).join('\n'))
}
