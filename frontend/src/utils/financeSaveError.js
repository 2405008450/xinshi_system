export function financeSaveError(error, fallback) {
  const detail = error?.rawDetail || error?.response?.data?.detail
  if (detail?.code === 'finance_saved_refresh_failed') return detail.message
  const status = error?.response?.status
  if (status === 408 || status >= 500 || ['ECONNABORTED','ETIMEDOUT','ERR_NETWORK'].includes(error?.code)) {
    return '暂时无法确认保存结果。请保留当前输入，稍后核对最新价格与付款记录，避免重复提交。'
  }
  return fallback
}
