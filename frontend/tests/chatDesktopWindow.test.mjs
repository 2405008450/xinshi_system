import test from 'node:test'
import assert from 'node:assert/strict'
import {desktopChatUrl,openDesktopChat,closeDesktopChat} from '../src/utils/chatDesktopWindow.js'
const chat={projectType:'annotation',projectId:'00000000-0000-4000-8000-000000000001',title:'测试 <项目>',subtitle:'AP-TEST'}
test('desktop route uses a supported conversation identity and encodes display text',()=>{
 const url=desktopChatUrl(chat)
 assert.ok(url.startsWith('/chat-desktop/annotation/'+chat.projectId))
 assert.equal(new URL(url,'https://example.test').searchParams.get('title'),chat.title)
 assert.throws(()=>desktopChatUrl({...chat,projectType:'other'}))
 assert.throws(()=>desktopChatUrl({...chat,projectId:'../login'}))
})
test('unsupported browser reports a clear error instead of pretending to be always on top',async()=>{
 await assert.rejects(openDesktopChat(chat,{isSecureContext:true}),/不支持桌面置顶/)
})
test('one native window is reused, auth changes close it and handlers are cleaned up',async()=>{
 const events=new Map(),children=[],nativeEvents=new Map();let calls=0
 const childDoc={open(){},write(){},close(){},head:{appendChild(){}},body:{appendChild(){}},createElement:()=>({})}
 const native={closed:false,document:{head:{appendChild(){}},body:{appendChild(e){children.push(e)}},createElement:()=>({contentDocument:childDoc,remove(){},attrs:{},setAttribute(k,v){this.attrs[k]=v}})},focus(){},addEventListener(n,fn){nativeEvents.set(n,fn)},close(){this.closed=true;nativeEvents.get('pagehide')?.()}}
 const browser={isSecureContext:true,location:{href:'https://example.test/workbench',origin:'https://example.test'},document:{querySelectorAll:selector=>selector.startsWith('script')?[{src:'https://example.test/assets/index.js'}]:[]},documentPictureInPicture:{requestWindow(){calls++;return Promise.resolve(native)}},addEventListener(n,fn){events.set(n,fn)},removeEventListener(n){events.delete(n)}}
 await openDesktopChat(chat,browser)
 await openDesktopChat({...chat,projectId:'00000000-0000-4000-8000-000000000002',title:'第二个'},browser)
 assert.equal(calls,1);assert.equal(children.length,2)
 assert.ok(children[1].attrs['data-chat-desktop-route'].includes(encodeURIComponent('第二个')))
 assert.equal(children[0].src,undefined)
 events.get('auth-session-clearing')()
 assert.equal(native.closed,true);assert.equal(events.size,0)
 closeDesktopChat()
})
