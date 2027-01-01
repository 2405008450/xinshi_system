// 原始协议只供公共解析器定位字段使用；展示文案仍须经过本模块净化。
export const getRawErrorDetail = error => error?.rawDetail ?? error?.response?.data?.detail ?? error?.detail

const FIELD_LABELS = {
  unit_price_decimals: '单价小数位数',
  subtotal_decimals: '小计小数位数',
  total_decimals: '总价小数位数',
  amount_decimals: '金额小数位数',
  username: '用户名',
  password: '密码',
  current_password: '当前密码',
  new_password: '新密码',
  confirm_password: '确认新密码',
  email: '邮箱',
  client_id: '客户',
  client_name: '客户名称',
  client_short_name: '客户简称',
  contact_id: '联系人',
  contact_name: '联系人',
  consultation_type: '咨询类型',
  consultation_time: '咨询时间',
  consultation_method: '咨询方式',
  consultation_description: '咨询描述',
  project_name: '项目名称',
  project_type: '项目类型',
  project_types: '项目类型',
  locations: '地点',
  time_ranges: '预定时段',
  scheduled_start: '开始时间',
  scheduled_end: '结束时间',
  language_pair: '翻译方向',
  language_directions: '语言方向',
  language_items: '语言范围',
  task_description: '具体任务',
  executor_id: '执行人',
  arranger_id: '安排人',
  allocations: '执行人分工',
  position_title: '职位名称/类型',
  headcount_min: '招聘人数',
  headcount_max: '招聘人数上限',
  employment_range: '拟履职周期',
  work_location: '工作地点',
  user_id: '用户',
  role_id: '角色',
  project_id: '项目',
  translator_id: '译员',
  customer_deadline_time: '客户交稿时间',
  sent_to_client_time: '发客户时间',
  translator_assignment_time: '译员安排时间',
  translator_delivery_progress: '译员交付进度',
  pre_review_qc_progress: '审前质检进度',
  review_progress: '审校进度',
  review1_progress: '一审进度',
  review2_progress: '二审进度',
  post_review_qc_progress: '审后质检进度',
  layout_progress: '排版进度',
  consolidation_progress: '汇总进度',
  status: '状态',
  name: '名称',
  phone: '联系电话',
  start_at: '开始时间',
  end_at: '结束时间',
  requested_start: '预计上班时间',
  reason: '申请原因',
  start_date: '开始日期',
  end_date: '结束日期',
  start_time: '开始时间',
  end_time: '结束时间'
}

const STATUS_FALLBACKS = {
  400: '请求内容有误，请检查后重试',
  401: '登录状态已失效，请重新登录',
  403: '没有权限执行此操作',
  404: '请求的内容不存在或已被删除',
  408: '请求超时，请稍后重试',
  409: '数据状态已发生变化，请刷新后重试',
  422: '提交内容校验失败，请检查后重试',
  429: '操作过于频繁，请稍后重试',
  500: '服务暂时异常，请稍后重试',
  502: '上游服务暂时不可用，请稍后重试',
  503: '服务暂时不可用，请稍后重试'
}

const INVOICE_REQUEST_FIELD_LABELS = {
  project_ids: '待开票订单',
  settlement_scope: '结算范围',
  subject_key: '开票主体',
  invoice_type: '发票类型',
  tax_rate: '专票税率',
  note: '说明'
}

const INVOICE_REQUEST_RELOAD_MESSAGES = {
  idempotency_key: '系统未能生成有效的开票发送标识，请保留说明内容，刷新页面后重试',
  settings_revision: '开票接收人设置无法校验，请重新打开开票需求后核对接收人',
  expected_user_ids: '开票接收人信息无效，请重新打开开票需求后核对接收人',
  selection_revisions: '订单开票选择无法校验，请重新打开开票需求后核对订单'
}

const hasChinese = (value) => /[\u3400-\u9fff]/.test(value)
const hasEnglishWord = (value) => /[A-Za-z]{2,}/.test(value)
const hasTechnicalDetail = (value) => /(?:axios|pydantic|sqlalchemy|integrityerror|operationalerror|traceback|validationerror|field required|network error|request failed with status code|timeout of \d+ms exceeded|\b(?:select|insert|update|delete)\b[^\n]*(?:from|into|set|where))/i.test(value)

export function fieldLabelFromLocation(location) {
  if (!Array.isArray(location)) return '相关字段'
  const parts = location.filter(part => !['body', 'query', 'path', 'header'].includes(part))
  if (parts.includes('timing') && (parts.includes('payment_plan') || parts.includes('PaymentPeriod'))) {
    const i = parts.indexOf('items')
    return '付款计划' + (i >= 0 && Number.isInteger(parts[i+1]) ? '第' + (parts[i+1]+1) + '笔' : '') + '的付款时间'
  }
  if (parts.includes('payment_timing')) {
    const i = parts.findIndex(key=>key==='payment_draft'||key==='payments')
    const prefix = i >= 0 && Number.isInteger(parts[i+1]) ? '付款明细第' + (parts[i+1]+1) + '笔' : '实际付款'
    const transfer = parts.includes('transfer')
    const key = parts.at(-1)
    const section = prefix + (transfer?' · 中转后支付':'')
    if (transfer && parts.includes('project')) {
      const fields = {module:'项目类型',project_id:'项目编号',order_no:'订单号',client_name:'客户名称',project_name:'项目名称',received_at:'接稿或确认时间'}
      return section+' · 关联项目'+(Object.hasOwn(fields,key)?' · '+fields[key]:'')
    }
    const fields = {payer:'付款人',remark:'付款备注',proofs:'客户经理支付截图及备注',method:'客户付款接受账户',channel:'付款方式',operator_name:'操作人',payer_account:'付款账户',recipient:'接受人',name:'接受人姓名',date:'付款日期',time:'付款时分秒',start:'付款区间开始日期',end:'付款区间结束日期'}
    if (Object.hasOwn(fields,key)) return section+' · '+fields[key]
    return transfer?section:prefix+'的付款时间'
  }
  const resumeIndex = parts.indexOf('resume_profile')
  if (resumeIndex >= 0 && parts.includes('professional_domains')) {
    const domainIndex = parts.indexOf('professional_domains')
    const row = parts[domainIndex + 1]
    return `专业领域（本人自述）${typeof row === 'number' ? `第${row + 1}项` : ''}`
  }
  const field = [...location]
    .reverse()
    .find((part) => typeof part === 'string' && !['body', 'query', 'path', 'header'].includes(part))
  return FIELD_LABELS[field] || '相关字段'
}

const validationMessageByType = (item, label) => {
  const type = String(item?.type || '')
  const context = item?.ctx || {}
  if (type === 'missing') return `${label}为必填项`
  if (type.includes('string_too_short')) return `${label}不能少于 ${context.min_length ?? context.minLength ?? 1} 个字符`
  if (type.includes('string_too_long')) return `${label}不能超过 ${context.max_length ?? context.maxLength ?? ''} 个字符`
  if (type.includes('greater_than_equal')) return `${label}不能小于 ${context.ge ?? context.limit_value ?? ''}`
  if (type.includes('greater_than')) return `${label}必须大于 ${context.gt ?? context.limit_value ?? ''}`
  if (type.includes('less_than_equal')) return `${label}不能大于 ${context.le ?? context.limit_value ?? ''}`
  if (type.includes('less_than')) return `${label}必须小于 ${context.lt ?? context.limit_value ?? ''}`
  if (type.includes('date') || type.includes('datetime')) return `${label}的日期时间格式不正确`
  if (type.includes('uuid')) return `${label}标识无效`
  if (type.includes('email')) return `${label}格式不正确`
  if (type.includes('list') || type.includes('array')) return `${label}应为有效列表`
  if (type.includes('int') || type.includes('float') || type.includes('decimal') || type.includes('number')) return `${label}应为有效数字`
  if (type.includes('bool')) return `${label}应为有效状态值`
  if (type.includes('literal') || type.includes('enum')) return `${label}的选项无效`
  if (type === 'string_type') return `${label}应为文字`
  return `${label}内容格式不正确`
}

export function formatValidationErrors(errors, url = '') {
  if (!Array.isArray(errors) || !errors.length) return STATUS_FALLBACKS[422]
  if(errors.some(item=>item?.type==='extra_forbidden'&&['unit_price_decimals','subtotal_decimals','total_decimals'].includes(item?.loc?.at(-1)))){
    return '当前后台版本尚未支持单价、小计、总价分开设置位数，请更新并重启后台服务后重试；已填写内容请保留。'
  }
  const path = url.split('?')[0]
  const statementExport = /(?:^|\/)translation-statement-workspaces\/[^/]+\/(?:excel|pdf)\/?$/.test(path)
  const invoiceRequest = /(?:^|\/)invoice-workflow\/requests\/(?:preview|batch)\/?$/.test(path)
  const messages = errors.map((item) => {
    const location = item?.loc || []
    if (statementExport && location[0] === 'query') {
      const labels = { mode: '母子订单显示方式', settlement_scope: '结算范围', client_name_mode: '客户名称显示方式', sub_client_display: '子客户显示方式' }
      if (Object.hasOwn(labels, location[1]) && /literal|enum/.test(item.type)) {
        return `对账单的${labels[location[1]]}无效，请核对设置后重新导出`
      }
    }
    // 考勤的 client_id 是去重标识，与客户档案无关，也不是用户填写项。
    if (/(?:^|\/)attendance(?:\/|$)/.test(path) && location[0] === 'body' && location[1] === 'client_id') {
      return '申请提交校验失败，请保留填写内容并刷新页面后重试'
    }
    const invoiceField = invoiceRequest && location[0] === 'body' ? location[1] : undefined
    if (Object.hasOwn(INVOICE_REQUEST_RELOAD_MESSAGES, invoiceField)) return INVOICE_REQUEST_RELOAD_MESSAGES[invoiceField]
    const index = location.indexOf('initial_sub_order_details')
    const suffix = index >= 0 ? String(location[index + 1] || '') : ''
    const prefix = /^\d{3}(\.\d{3}){0,3}$/.test(suffix) ? `子订单 ${suffix} · ` : ''
    const label = Object.hasOwn(INVOICE_REQUEST_FIELD_LABELS, invoiceField)
      ? INVOICE_REQUEST_FIELD_LABELS[invoiceField]
      : prefix + fieldLabelFromLocation(location)
    const message = String(item?.msg || '').trim()
    if(location.includes('payment_timing') && item.type==='extra_forbidden')
      return label+'：当前后台不支持此字段，请保留已填内容并核对前后台版本'
    return hasChinese(message) ? `${label}：${message}` : validationMessageByType(item, label)
  })
  return [...new Set(messages)].join('；')
}

export function statusFallback(status, fallback = '操作失败，请稍后重试') {
  return STATUS_FALLBACKS[Number(status)] || fallback
}

export function safeUserMessage(value, fallback) {
  if (typeof value !== 'string') return fallback
  const message = value.trim()
  if (!message) return fallback
  if (hasTechnicalDetail(message)) return fallback
  if (hasEnglishWord(message) && !hasChinese(message)) return fallback
  return message
}

export function getLocalizedErrorMessage(error, fallback = '操作失败，请稍后重试') {
  const status = error?.response?.status
  const resolvedFallback = statusFallback(status, fallback)
  const rawDetail = error?.rawDetail ?? error?.response?.data?.detail ?? error?.detail
  if (Array.isArray(rawDetail)) return formatValidationErrors(rawDetail, error?.config?.url || error?.response?.config?.url || '')
  if (rawDetail && typeof rawDetail === 'object') {
    return safeUserMessage(rawDetail.message, resolvedFallback)
  }
  return safeUserMessage(rawDetail, safeUserMessage(error?.message, resolvedFallback))
}

export function normalizeApiError(error) {
  const rawDetail = error?.response?.data?.detail ?? error?.detail
  const isNetworkError = !error?.response && (
    error?.code === 'ERR_NETWORK' || /network error/i.test(String(error?.message || ''))
  )
  const isTimeoutError = !error?.response && (
    ['ECONNABORTED', 'ETIMEDOUT'].includes(error?.code) || /timeout/i.test(String(error?.message || ''))
  )
  const fallback = isTimeoutError
    ? '请求超时，请稍后重试'
    : isNetworkError
      ? '网络异常，请检查网络后重试'
      : statusFallback(error?.response?.status, '请求失败，请稍后重试')
  const detail = Array.isArray(rawDetail)
    ? formatValidationErrors(rawDetail, error?.config?.url || error?.response?.config?.url || '')
    : getLocalizedErrorMessage({ ...error, rawDetail }, fallback)

  error.rawDetail = rawDetail
  error.detail = detail
  error.message = detail
  if (error.response?.data && Object.prototype.hasOwnProperty.call(error.response.data, 'detail')) {
    error.response.data.detail = detail
  }
  return error
}

export async function normalizeBlobApiError(error) {
  const blob = error?.response?.data
  if (typeof Blob === 'undefined' || !(blob instanceof Blob) || !blob.type?.includes('json')) {
    return error
  }
  try {
    const payload = JSON.parse(await blob.text())
    if (!Object.prototype.hasOwnProperty.call(payload || {}, 'detail')) return error
    const detail = getLocalizedErrorMessage(
      { ...error, rawDetail: payload.detail },
      statusFallback(error?.response?.status, '请求失败，请稍后重试'),
    )
    error.rawDetail = payload.detail
    error.detail = detail
    error.message = detail
  } catch {
    // Blob 不是有效 JSON 时保留响应拦截器已经生成的中文兜底信息。
  }
  return error
}

export function installChineseMessageGuard(messageService) {
  const fallbacks = {
    error: '操作失败，请稍后重试',
    warning: '请检查输入内容后重试'
  }
  Object.entries(fallbacks).forEach(([method, fallback]) => {
    const original = messageService?.[method]
    if (typeof original !== 'function' || original.__chineseMessageGuard) return
    const guarded = (options, ...args) => {
      if (typeof options === 'string') {
        return original(safeUserMessage(options, fallback), ...args)
      }
      if (options && typeof options === 'object' && typeof options.message === 'string') {
        return original({ ...options, message: safeUserMessage(options.message, fallback) }, ...args)
      }
      return original(options, ...args)
    }
    guarded.__chineseMessageGuard = true
    messageService[method] = guarded
  })
}

export { FIELD_LABELS, STATUS_FALLBACKS }

// 下载接口失败时 axios 仍把 JSON 错误体作为 Blob 返回。
export async function decodeBlobApiError(error) {
  const data=error?.response?.data
  if(typeof Blob==='undefined'||!(data instanceof Blob)||data.size>65536)return
  try {const payload=JSON.parse(await data.text());if(payload&&typeof payload==='object'&&!Array.isArray(payload))error.response.data=payload}catch{/* 非JSON错误沿用状态码提示。 */}
}
