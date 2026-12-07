const kinds=new Set(['annotation','translation','discussion','direct'])
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
let desktopWindow,desktopFrame,opening,cleanup,desktopContext,desktopIdentity=''

export function desktopChatUrl(chat) {
  if(!kinds.has(chat?.projectType)||!uuid.test(chat?.projectId||''))throw new Error('当前会话无法打开桌面置顶窗口')
  const query=new URLSearchParams({title:String(chat.title||'会话').slice(0,300),subtitle:String(chat.subtitle||'').slice(0,200)})
  return `/chat-desktop/${chat.projectType}/${chat.projectId}?${query}`
}
export function closeDesktopChat(){desktopWindow?.close()}

export function bootstrapDesktopChatFrame(frame,route,browser=window){
  // 空白同源文档加载当前应用的可信入口，不导航/嵌入受X-Frame-Options保护的业务页面。
  const entry=[...browser.document.querySelectorAll('script[type="module"][src]')].reverse().find(script=>{
    const url=new URL(script.src,browser.location.href)
    return url.origin===browser.location.origin&&!url.pathname.startsWith('/@vite/')
  })
  if(!entry)throw new Error('未找到会话应用入口，请刷新原页面后重试')
  frame.setAttribute('data-chat-desktop-route',route)
  const doc=frame.contentDocument
  if(!doc)throw new Error('桌面置顶窗口内容未能初始化')
  doc.open();doc.write('<!doctype html><html><head><meta charset="utf-8"></head><body><div id="app">正在加载会话…</div></body></html>');doc.close()
  const base=doc.createElement('base');base.href=browser.location.origin+'/';doc.head.appendChild(base)
  for(const style of browser.document.querySelectorAll('link[rel="stylesheet"],style'))doc.head.appendChild(style.cloneNode(true))
  const script=doc.createElement('script');script.type='module';script.src=entry.src;doc.body.appendChild(script)
}

// 浏览器提供的真正置顶窗口；普通window.open和网页z-index均无法跨软件置顶。
export async function openDesktopChat(chat,browser=window) {
  const source=desktopChatUrl(chat)
  const identity=`${chat.projectType}:${chat.projectId}`
  if(!browser.isSecureContext||!browser.documentPictureInPicture?.requestWindow)throw new Error('当前浏览器不支持桌面置顶，请使用支持此功能的桌面版 Chrome 或 Edge，并通过 HTTPS 或 localhost 访问。')
  if(!desktopWindow||desktopWindow.closed){
    if(opening)throw new Error('正在打开桌面置顶窗口，请稍候')
    // requestWindow必须在点击事件的用户激活期间直接调用。
    opening=browser.documentPictureInPicture.requestWindow({width:Math.round(chat.width||480),height:Math.round(chat.height||680)})
    try{desktopWindow=await opening}finally{opening=null}
    const owner=desktopWindow,doc=owner.document
    doc.title='会话 · 桌面置顶'
    const style=doc.createElement('style');style.textContent='html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#f4f8ff}iframe{display:block;width:100%;height:100%;border:0}'
    doc.head.appendChild(style)
    desktopFrame=doc.createElement('iframe');desktopFrame.title='桌面置顶会话';desktopFrame.setAttribute('allow','clipboard-read; clipboard-write')
    doc.body.appendChild(desktopFrame)
    const message=event=>{
      if(event.origin!==browser.location?.origin||event.source!==desktopFrame?.contentWindow)return
      if(event.data?.type==='xinshi-desktop-chat-annotation-filter'){desktopContext?.onAnnotationFilters?.({mine:event.data.mine===true});return}
      if(event.data?.type!=='xinshi-desktop-chat-minimize')return
      desktopContext?.onMinimize?.();owner.close()
    }
    owner.addEventListener('message',message)
    const close=()=>owner.close()
    const storage=event=>{if(event.key==='token'||event.key===null)close()}
    browser.addEventListener('pagehide',close)
    browser.addEventListener('auth-session-clearing',close)
    browser.addEventListener('storage',storage)
    cleanup=()=>{browser.removeEventListener('pagehide',close);browser.removeEventListener('auth-session-clearing',close);browser.removeEventListener('storage',storage);owner.removeEventListener?.('message',message)}
    owner.addEventListener('pagehide',()=>{cleanup?.();cleanup=null;desktopWindow=null;desktopFrame=null;desktopContext=null;desktopIdentity=''},{once:true})
  }
  desktopContext=chat
  if(desktopIdentity===identity){desktopWindow.focus();return desktopWindow}
  if(desktopIdentity){
    desktopFrame.remove()
    desktopFrame=desktopWindow.document.createElement('iframe');desktopFrame.title='桌面置顶会话';desktopFrame.setAttribute('allow','clipboard-read; clipboard-write')
    desktopWindow.document.body.appendChild(desktopFrame)
  }
  try{bootstrapDesktopChatFrame(desktopFrame,source,browser)}catch(error){desktopWindow.close();throw error}
  desktopIdentity=identity
  desktopWindow.focus()
  return desktopWindow
}
