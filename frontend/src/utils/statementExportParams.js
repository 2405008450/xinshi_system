import { statementOrderDisplayOptions } from './statementOrderDisplay.js'

const choices = {
  mode: [statementOrderDisplayOptions.map(option => option.value), '母子订单显示方式'],
  settlement_scope: [['standard', 'special'], '结算范围'],
  client_name_mode: [['full', 'short', 'hidden'], '客户名称显示方式'],
  sub_client_display: [['hidden', 'header', 'column'], '子客户显示方式'],
}

export function statementExportParams(params) {
  const result = { ...params }
  for (const [key, [options, label]] of Object.entries(choices)) {
    const value = result[key]
    const normalized = typeof value === 'string' ? value.trim().toLowerCase() : value
    if (normalized == null || normalized === '') {
      // 使用接口缺省值，不向枚举参数提交空字符串。
      delete result[key]
    } else if (options.includes(normalized)) {
      result[key] = normalized
    } else {
      throw new Error(`对账单的${label}无效，请重新选择后再导出`)
    }
  }
  return result
}
