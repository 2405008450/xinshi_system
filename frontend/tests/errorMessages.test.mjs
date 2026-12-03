import test from 'node:test'
import assert from 'node:assert/strict'

import {
  formatValidationErrors,
  getLocalizedErrorMessage,
  normalizeApiError,
  normalizeBlobApiError,
} from '../src/utils/errorMessages.js'

test('必填、类型和长度错误使用业务字段中文提示', () => {
  const message = formatValidationErrors([
    { type: 'missing', loc: ['body', 'project_intake', 'locations'], msg: 'Field required' },
    { type: 'int_parsing', loc: ['body', 'headcount_min'], msg: 'Input should be a valid integer' },
    { type: 'string_too_long', loc: ['body', 'project_name'], ctx: { max_length: 20 } },
  ])

  assert.equal(message, '地点为必填项；招聘人数应为有效数字；项目名称不能超过 20 个字符')
})

test('子订单预填错误显示订单后缀及业务字段，不暴露内部路径',()=>{
  assert.equal(formatValidationErrors([{type:'datetime_parsing',loc:['body','initial_sub_order_details','001.002','customer_deadline_time'],msg:'Input should be a valid datetime'}]),'子订单 001.002 · 客户交稿时间的日期时间格式不正确')
})

test('旧后台拒绝新的位数字段时提示更新后台，不误报输入格式',()=>{
 const errors=['unit_price_decimals','subtotal_decimals','total_decimals'].map(field=>({type:'extra_forbidden',loc:['body',field],msg:'Extra inputs are not permitted',input:0}))
 const text=formatValidationErrors(errors,'/translation-statement-workspaces/demo/generation-status')
 assert.match(text,/后台版本尚未支持/)
 assert.doesNotMatch(text,/内容格式不正确|unit_price_decimals/)
 assert.equal(formatValidationErrors([{type:'int_parsing',loc:['query','unit_price_decimals'],msg:'Input should be a valid integer'}]),'单价小数位数应为有效数字')
})

test('未知接口字段不暴露字段路径', () => {
  const message = formatValidationErrors([
    { type: 'missing', loc: ['body', 'internal_field_name'], msg: 'Field required' },
  ])

  assert.equal(message, '相关字段为必填项')
  assert.doesNotMatch(message, /internal_field_name/)
})

test('开票发送标识缺失提示刷新，表单字段错误显示弹窗中的名称', () => {
  const error = normalizeApiError({
    config: { url: '/invoice-workflow/requests/batch' },
    response: {
      status: 422,
      data: { detail: [{ type: 'missing', loc: ['body', 'idempotency_key'], msg: '此字段为必填项' }] },
    },
  })
  assert.equal(getLocalizedErrorMessage(error), '系统未能生成有效的开票发送标识，请保留说明内容，刷新页面后重试')
  assert.equal(formatValidationErrors([
    { type: 'missing', loc: ['body', 'subject_key'], msg: '此字段为必填项' },
    { type: 'literal_error', loc: ['body', 'tax_rate'] },
  ], '/invoice-workflow/requests/batch'), '开票主体：此字段为必填项；专票税率的选项无效')
})

test('人才专业领域错误提示显示字段与明细序号', () => {
  assert.equal(formatValidationErrors([{type:'string_type',loc:['body','resume_profile','professional_domains',3],msg:'Input should be a valid string'}]),'专业领域（本人自述）第4项应为文字')
})

test('结构化业务错误保存在 rawDetail，展示字段保持中文字符串', () => {
  const rawDetail = { message: '发现重复人才', duplicate_ids: ['talent-1'] }
  const error = {
    response: { status: 409, data: { detail: rawDetail } },
    message: 'Request failed with status code 409',
  }

  const normalized = normalizeApiError(error)

  assert.equal(normalized.detail, '发现重复人才')
  assert.equal(normalized.message, '发现重复人才')
  assert.equal(normalized.rawDetail, rawDetail)
  assert.equal(normalized.response.data.detail, '发现重复人才')
})

test('HTTP、网络和超时异常使用统一中文兜底', () => {
  assert.equal(getLocalizedErrorMessage({ response: { status: 401 } }), '登录状态已失效，请重新登录')
  assert.equal(getLocalizedErrorMessage({ response: { status: 503 } }), '服务暂时不可用，请稍后重试')
  assert.equal(normalizeApiError({ code: 'ERR_NETWORK', message: 'Network Error' }).message, '网络异常，请检查网络后重试')
  assert.equal(normalizeApiError({ code: 'ECONNABORTED', message: 'timeout of 10000ms exceeded' }).message, '请求超时，请稍后重试')
})

test('数据库和未知技术信息不会直接展示', () => {
  const error = {
    response: { status: 500, data: { detail: '保存失败：SQLAlchemy IntegrityError duplicate key' } },
  }

  assert.equal(normalizeApiError(error).message, '服务暂时异常，请稍后重试')
})

test('Blob JSON 下载错误转换为统一中文业务提示', async () => {
  const error = normalizeApiError({
    response: {
      status: 404,
      data: new Blob([JSON.stringify({ detail: '所选范围内没有可导出的有效译员安排' })], {
        type: 'application/json',
      }),
    },
    message: 'Request failed with status code 404',
  })

  const normalized = await normalizeBlobApiError(error)

  assert.equal(normalized.rawDetail, '所选范围内没有可导出的有效译员安排')
  assert.equal(normalized.detail, '所选范围内没有可导出的有效译员安排')
  assert.equal(normalized.message, '所选范围内没有可导出的有效译员安排')
})
