import {onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import {businessNumberLeases,registerBusinessNumberField,newNumberWindowId,registerBusinessNumberController} from '@/utils/businessNumberLeases'

export function useBusinessNumber(options) {
  const error=ref('')
  let lease=null,request=null,renewRequest=null,generation=0,timer=null,retryTimer=null,retryDelay=2000,inputKey=''
  function releaseItem(item){fetch(`/api/business-numbers/${item.token}/release`,{method:'POST',keepalive:true,headers:{Authorization:`Bearer ${item.authToken}`}}).catch(()=>{})}
  function release(){
    generation++;clearInterval(timer);timer=null;clearTimeout(retryTimer);retryTimer=null;retryDelay=2000
    const old=lease;lease=null
    if(old){businessNumberLeases.delete(old.token);releaseItem(old)}
  }
  async function acquire(){
    release();error.value=''
    const current=generation,owner=localStorage.getItem('user_id'),model=options.model(),authToken=localStorage.getItem('token')
    registerBusinessNumberField(model,options.field())
    model[options.field()]=''
    request=api.post('/business-numbers/reserve',{kind:options.kind(),window_id:newNumberWindowId(),parent_id:options.parent()||null,business_date:options.date()||null}).then(result=>{
      const item={...result,kind:options.kind(),owner,authToken}
      if(current!==generation||owner!==localStorage.getItem('user_id')){releaseItem(item);return false}
      lease=item;businessNumberLeases.set(item.token,item);model[options.field()]=item.number
      if(options.field()==='orderNo'&&model.emailSubjectPreview)model.emailSubjectPreview=model.emailSubjectPreview.replace(/\b(?:TP|IP|AP|HP)-(?:\d{6}|\d{8})-\d{3,}\b/,item.number)
      return true
    }).catch(cause=>{if(current===generation)error.value=cause.message||'编号占用失败，请重新打开窗口重试';return false})
    const pending=request
    pending.finally(()=>{if(request===pending)request=null})
    timer=setInterval(()=>{void renew()},60000)
    return pending
  }
  // 提交事务已经锁定编号。仅暂停后台续期，保留凭证供请求拦截器使用。
  let pausedLease = null
  function pauseRenewal(){
    const item = lease
    pausedLease = item
    return () => { if(pausedLease === item) pausedLease = null }
  }
  async function renew(){
    if(lease && pausedLease === lease)return false
    if(!options.active()||!options.kind()||!localStorage.getItem('user_id'))return false
    if(request)return request
    if(!lease)return acquire()
    const item=lease,current=generation
    if(item.owner!==localStorage.getItem('user_id'))return false
    if(renewRequest?.item===item)return renewRequest.promise
    const pending=api.post(`/business-numbers/${item.token}/heartbeat`).then(()=>{
      if(current!==generation||lease!==item||item.owner!==localStorage.getItem('user_id'))return false
      error.value=''
      clearTimeout(retryTimer);retryTimer=null;retryDelay=2000
      return true
    }).catch(cause=>{
      if(current!==generation||lease!==item||item.owner!==localStorage.getItem('user_id'))return false
      if(cause?.response?.status===409)return acquire()
      const label=['translation','translation_suborder','interpretation','annotation','annotation_suborder','recruitment'].includes(options.kind())?'订单号':'编号'
      error.value=`${label}暂时无法确认，系统正在重试，填写内容已保留，请稍后保存。`
      if(!cause?.response||[408,429,500,502,503,504].includes(cause.response.status)){
        clearTimeout(retryTimer)
        retryTimer=setTimeout(()=>{retryTimer=null;if(document.visibilityState!=='hidden')void renew()},retryDelay)
        retryDelay=Math.min(30000,retryDelay*2)
      }
      return false
    }).finally(()=>{if(renewRequest?.promise===pending)renewRequest=null})
    renewRequest={item,promise:pending}
    return pending
  }
  async function skip(){
    if(!lease||!options.active())return false
    const old=lease,current=generation
    try{
      const result=await api.post(`/business-numbers/${old.token}/skip`)
      const item={...result,kind:options.kind(),owner:old.owner,authToken:old.authToken}
      if(current!==generation||lease!==old||old.owner!==localStorage.getItem('user_id')){
        releaseItem(item)
        return false
      }
      businessNumberLeases.delete(old.token)
      lease=item
      businessNumberLeases.set(item.token,item)
      options.model()[options.field()]=item.number
      error.value=''
      return true
    }catch(cause){
      error.value=cause?.detail||'重新取号失败，请稍后重试'
      return false
    }
  }
  async function changeSequence(sequence, reason) {
    if (!await ensure() || !lease) throw new Error(error.value || '项目编号占用尚未就绪，请稍后重试')
    const old = lease, current = generation
    const result = await api.post(`/business-numbers/${old.token}/sequence`, {sequence, reason, expected_order_no: old.number})
    const item = {...result, kind: options.kind(), owner: old.owner, authToken: old.authToken}
    if (current !== generation || lease !== old || old.owner !== localStorage.getItem('user_id')) {
      releaseItem(item)
      throw new Error('项目窗口或账号已切换，未应用旧窗口的编号')
    }
    businessNumberLeases.delete(old.token)
    lease = item
    businessNumberLeases.set(item.token, item)
    options.model()[options.field()] = item.number
    error.value = ''
    return item.number
  }
  const unregisterController = registerBusinessNumberController(options.model(), options.field(), changeSequence)
  onBeforeUnmount(unregisterController)
  const resume=()=>{if(document.visibilityState!=='hidden'&&options.active())void renew()}
  window.addEventListener('focus',resume);window.addEventListener('online',resume)
  document.addEventListener('visibilitychange',resume)
  watch(()=>[options.active(),options.kind(),options.parent(),options.date(),localStorage.getItem('user_id'),options.kind()==='greeting'?options.model()?.id:null],([active,kind,parent,date,owner,recordKey])=>{
    const key=JSON.stringify([kind,parent,date,owner,recordKey])
    if(!active||!kind||!owner){release();inputKey='';error.value='';return}
    if(key!==inputKey||!lease){inputKey=key;void acquire()}
  },{immediate:true,flush:'post'})
  watch(()=>options.model()?.[options.field()],value=>{if(lease&&options.active()&&value!==lease.number)options.model()[options.field()]=lease.number},{flush:'sync'})
  const logout=()=>{release();error.value='账号已退出，请重新登录后打开新增窗口'}
  const accountChanged=event=>{if(event.key==='user_id'&&lease?.owner!==localStorage.getItem('user_id'))logout()}
  window.addEventListener('auth-session-clearing',logout);window.addEventListener('pagehide',release)
  window.addEventListener('storage',accountChanged)
  onBeforeUnmount(()=>{release();window.removeEventListener('pagehide',release);window.removeEventListener('auth-session-clearing',logout);window.removeEventListener('storage',accountChanged);window.removeEventListener('focus',resume);window.removeEventListener('online',resume);document.removeEventListener('visibilitychange',resume)})
  async function ensure(){if(!options.active()||!options.kind())return true;const valid=await renew();return Boolean(valid&&lease)&&lease.owner===localStorage.getItem('user_id')&&!error.value}
  return {error,ensure,skip,pauseRenewal,headers:()=>lease?{'X-Business-Number-Leases':JSON.stringify([lease.token])}:{}}
}
