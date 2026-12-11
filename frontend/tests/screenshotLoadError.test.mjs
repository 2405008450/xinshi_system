import test from 'node:test'
import assert from 'node:assert/strict'
import {screenshotLoadError} from '../src/utils/screenshotLoadError.js'

test('消息同步和关联失败不误报附件已过期',()=>{
 assert.equal(screenshotLoadError({status:404,detail:'会话消息不存在'}),'消息暂未同步，请重试')
 assert.equal(screenshotLoadError({response:{status:404,data:{detail:'截图不属于该消息'}}}),'截图与消息未匹配，请重新打开消息')
 assert.equal(screenshotLoadError({response:{status:404}}),'附件不存在或已被删除')
})
test('仅服务端确认410时提示保留期，其他读取故障可重新加载',()=>{
 assert.equal(screenshotLoadError({status:410,detail:'聊天截图已超过30天保留期，文字记录仍保留'}),'聊天截图已超过30天保留期，文字记录仍保留')
 assert.equal(screenshotLoadError({status:403,detail:'无权查看此消息'}),'无权查看此消息')
 assert.equal(screenshotLoadError({status:503}),'附件暂时加载失败，请重试')
})
