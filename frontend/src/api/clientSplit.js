import api from './index'

const base = '/clients/split'
// 拆分会跨四类项目和财务记录复核归属，保存还需等待整笔事务结束。
const timeout = 120000

export const prepareClientSplit = (client_id, signal) =>
  api.post(base + '/prepare', { client_id }, { signal, timeout, skipDraftSubmit: true })

export const previewClientSplit = (data, signal) =>
  api.post(base + '/preview', data, { signal, timeout, skipDraftSubmit: true })

export const applyClientSplit = data => api.post(base + '/apply', data, { timeout })
