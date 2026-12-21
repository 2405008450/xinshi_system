import { invalidateOptionCache } from '@/utils/optionCache'
import { clearListResults } from '@/utils/listResultCache'
import axios from 'axios'
import { decodeBlobApiError, normalizeApiError } from '@/utils/errorMessages'
import { trackChatRequest, trackChatResponse } from '@/utils/chatLocal'
import { clearAuthSession } from '@/utils/authSession'
import { chatConversationScope } from '@/utils/chatAccess'
import { screenshotIds, screenshotGrantHeaders, rememberScreenshotGrant } from '@/utils/screenshotReferences'
import {draftSubmitSnapshot,completeDraftSubmit} from '@/utils/autoDrafts'
import {rememberSavedRead,savedReadPromise} from '@/utils/savedDataRegistry'
import {numberLeaseHeaders} from '@/utils/businessNumberLeases'
import { retryDelayMs, withRetryMark } from '@/utils/requestRetry'
import { createSharedPageReads, invalidatePageReads } from '@/utils/sharedPageReads'
import { createLocalRequestQueue } from '@/utils/localRequestQueue'
import { captureUnsavedSave, completeUnsavedSave } from '@/utils/windowUnsavedState'

const api = axios.create({
  baseURL: '/api',
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json'
  }
})

const sendRequest = axios.getAdapter(api.defaults.adapter)
const localRequestQueue = createLocalRequestQueue({
  locks: typeof navigator === 'undefined' ? null : navigator.locks,
  hostname: typeof window === 'undefined' ? '' : window.location.hostname,
  // 正式域名也使用 Web Locks，防止多个标签页的后台补偿请求同时占满业务连接。
  shared: true,
  canceledError: config => new axios.CanceledError('请求已取消', config),
})
const reads = createSharedPageReads(
  config => localRequestQueue(config, sendRequest),
  config => api.getUri(config),
  config => new axios.CanceledError('请求已取消', config),
)
api.defaults.adapter = reads.request
if (import.meta.hot) import.meta.hot.dispose(reads.dispose)

// 请求拦截器
api.interceptors.request.use(
  async config => {
    trackChatRequest(config)
    config.windowUnsavedSubmission=captureUnsavedSave(config)
    numberLeaseHeaders(config)
    if(String(config.method).toLowerCase()==='post'&&/^\/projects\/(translation|interpretation|annotation|recruitment)\/?$/.test(String(config.url))){
      const {projectDateDraftHeaders}=await import('@/utils/projectDateDrafts')
      projectDateDraftHeaders(config)
    }
    if(config.data&&typeof config.data==='object')delete config.data.project_date_window_order_no
    if(!config.skipDraftSubmit&&['post','put','patch','delete'].includes(String(config.method).toLowerCase()))config.autoDraftSubmission=draftSubmitSnapshot(config.url)
    const token = localStorage.getItem('token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    const ids = config.screenshotIds || screenshotIds(JSON.stringify(config.data || '') + JSON.stringify(config.params || {}))
    if(ids.length && !config.refreshingScreenshotGrant) config.headers['X-Screenshot-Grants'] = await screenshotGrantHeaders(ids, source=>api.get(source.url,{params:source.params,responseType:source.responseType,screenshotIds:source.screenshotIds,refreshingScreenshotGrant:true}))
    return config
  },
  error => {
    return Promise.reject(error)
  }
)

// 响应拦截器
api.interceptors.response.use(
  response => {
    trackChatResponse(response.config)
    if (['post','put','patch','delete'].includes(response.config.method) &&
        !response.config.savedSyncReplay && !/^\/?(?:chat|notifications|saved-data-sync|project-status-sync|auth)\//.test(response.config.url)) {
      invalidatePageReads()
    }
    // 版本查询是只读 POST，每次显示新列表都会触发，不能由它清除刚加载的筛选项。
    if (['post', 'put', 'patch', 'delete'].includes(response.config?.method) && !response.config?.url?.endsWith('/language-reserves/lookup') && response.config?.url !== '/saved-data-sync/versions') { clearListResults(); invalidateOptionCache() }
    completeUnsavedSave(response.config?.windowUnsavedSubmission,response.data)
    completeDraftSubmit(response.config?.autoDraftSubmission)
    rememberScreenshotGrant(response)
    if (response.data instanceof Blob && response.headers?.['x-editor-attachment-name']) {
      try { response.data.attachmentName = decodeURIComponent(response.headers['x-editor-attachment-name']) } catch { /* 缺失名称仍允许下载。 */ }
    }
    const scope = chatConversationScope(response.config?.url)
    if (scope) window.dispatchEvent(new CustomEvent('chat-conversation-access-granted', { detail: scope }))
    // 实时同步是附加能力，隐藏界面的收集异常不能让成功的业务请求变成失败。
    try{return rememberSavedRead(response)}catch{return response.data}
  },
  async error => {
    // 读取瞬时故障，以及明确尚未执行的已启用业务请求，可有限重试。
    const retryDelay = retryDelayMs(error)
    if (retryDelay != null) {
      return new Promise(resolve => setTimeout(resolve, retryDelay)).then(() => {
        if (error.config.signal?.aborted) return Promise.reject(normalizeApiError(error))
        return api.request(withRetryMark(error.config))
      })
    }
    if ([401, 403].includes(error.response?.status)) clearListResults()
    await decodeBlobApiError(error)
    const detail=error.response?.data?.detail
    if(detail?.code==='attachment_cloud_login_required'&&String(error.config?.method).toLowerCase()==='get'&&!error.config?.cloudAttachmentRetried){
      const {requestAttachmentCloudLogin}=await import('@/utils/attachmentCloudLogin')
      await requestAttachmentCloudLogin(detail)
      return api.request({...error.config,cloudAttachmentRetried:true})
    }
    if(error.response?.status===409&&detail?.code==='project_multiple_active_statements'){
      const {ElMessageBox}=await import('element-plus/es/components/message-box/index.mjs')
      const affected=(detail.projects||[]).map(project=>`${project.order_no}：${(project.statements||[]).join('、')}`).join('\n')
      await ElMessageBox.alert(`${detail.message}\n\n${affected}`,'项目重复归属有效对账单',{type:'warning',confirmButtonText:'知道了'}).catch(()=>{})
      error.response.data.detail=detail.message
    }
    if(detail?.code==='special_difference_reason'&&error.config&&!error.config.differenceRetried){
      const {ElMessageBox}=await import('element-plus/es/components/message-box/index.mjs')
      const lines=detail.boards.map(board=>board.name+'　'+Object.entries(board.difference).map(([code,value])=>code+' '+value).join('、'))
      let reason
      try{
        const result=await ElMessageBox.prompt(lines.join('；'),'请填写结算差额原因（必填）',{
          type:'warning',inputType:'textarea',inputPlaceholder:'说明实际结算金额与原项目计费金额不一致的原因',
          inputValidator:value=>!!value?.trim()&&value.length<=1000||'请填写差额原因，最多 1000 字',
          confirmButtonText:'确认并保存',cancelButtonText:'取消',closeOnClickModal:false,
        })
        reason=result.value.trim()
      }catch{return Promise.reject(new axios.CanceledError('未填写差额原因，已取消保存',error.config))}
      const data=typeof error.config.data==='string'?JSON.parse(error.config.data):error.config.data
      return api.request({...error.config,differenceRetried:true,data:{...data,difference_reason:reason}})
    }
    if(error.response?.status===409&&detail?.code==='statement_billing_adjustment_required'&&error.config){
      const [{ElMessageBox},{h}]=await Promise.all([import('element-plus/es/components/message-box/index.mjs'),import('vue')])
      const label=value=>`${value.month} · ${value.number?`第${value.number}期`:'未分账期'}`
      const message=h('div',{style:{maxHeight:'min(440px,60vh)',overflowY:'auto'}},[
        h('p',detail.message),...(detail.projects||[]).map(row=>h('p',`${row.order_no}：${label(row.before.second||row.before.first)} → ${label(row.after)}`)),
      ])
      try{await ElMessageBox.confirm(message,'确认调整项目账单月份／账期',{type:'warning',confirmButtonText:'确认调整并生成',cancelButtonText:'取消',closeOnClickModal:false})}catch{return Promise.reject(new axios.CanceledError('已取消账期调整，本次未生成',error.config))}
      const data=typeof error.config.data==='string'?JSON.parse(error.config.data):error.config.data
      return api.request({...error.config,data:{...data,billing_adjustment_plan:detail.plan}})
    }
    if(error.response?.status===409&&detail?.code==='finance_note_sync_confirmation_required'&&error.config){
      const [{ElMessageBox},{h}]=await Promise.all([import('element-plus/es/components/message-box/index.mjs'),import('vue')])
      const rows=Array.isArray(detail.overwrites)?detail.overwrites:[]
      const message=h('div',{style:{maxHeight:'min(440px,60vh)',overflowY:'auto',whiteSpace:'pre-wrap'}},[
        h('p','以下子订单已有说明。确认后将覆盖这些内容；取消则不保存本次修改。'),
        ...rows.map(row=>h('div',{style:{borderTop:'1px solid #e2e8f0',padding:'8px 0'}},[h('strong',`${row.order_no} · ${row.field}`),h('div',`原内容：${row.before}`),h('div',`同步后：${row.after||'（清空）'}`)])),
      ])
      try{await ElMessageBox.confirm(message,'确认覆盖子订单说明',{type:'warning',confirmButtonText:'确认覆盖并同步',cancelButtonText:'取消',closeOnClickModal:false})}catch{return Promise.reject(new axios.CanceledError('已取消覆盖子订单说明',error.config))}
      let plans=[];try{plans=JSON.parse(error.config.headers?.['X-Finance-Note-Sync-Plans']||'[]')}catch{}
      error.config.headers['X-Finance-Note-Sync-Plans']=JSON.stringify([...new Set([...plans,detail.plan])])
      return api.request(error.config)
    }
    const scope = chatConversationScope(error.config?.url)
    if (scope && [403, 404].includes(error.response?.status)) window.dispatchEvent(new CustomEvent('chat-conversation-access-denied', { detail: scope }))
    if (error.response?.status === 401) {
      const token = localStorage.getItem('token')
      if (token && error.config?.headers?.Authorization === `Bearer ${token}`) {
        clearAuthSession()
        if (window.location.pathname !== '/login') window.location.replace('/login')
      }
    }
    return Promise.reject(normalizeApiError(error))
  }
)

const readGet=api.get.bind(api)
api.get=(...args)=>savedReadPromise(readGet(...args))
export default api
