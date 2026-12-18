import { computed, reactive, ref } from 'vue'
import * as api from '@/api/aiSubscriptions'
import { apiCardView, expandByok, loadOpenRouterSnapshot } from './openRouterStatement.js'
import { sumByCurrency } from './aiUsage'

// LLM API 接口与月度用量的数据状态；用量按当前月份往前取 6 个月（与趋势图一致）。
export function useAiApis(month) {
  const endpoints = ref([])
  const usage = ref([])
  const byokModels = ref([])
  try { byokModels.value = loadOpenRouterSnapshot(localStorage.getItem('user_id'))?.models || [] }
  catch { /* 读取失败时保留企业合并账单，对账区显示错误 */ }
  const reportingUsage = computed(() => expandByok(usage.value, endpoints.value, byokModels.value))
  const cardView = computed(() => apiCardView(endpoints.value, reportingUsage.value))
  const cards = computed(() => cardView.value.cards)
  const cardUsage = computed(() => cardView.value.usage)
  const options = reactive({ providers: [], currencies: ['USD', 'CNY'] })
  const loading = ref(false)
  const loaded = ref(false)
  const error = ref('')
  const version = ref(0)
  // 用量是按月汇总后的记录，数量不大，一次性全部读取，供趋势、分析与历史查看共用。
  const range = computed(() => ({ start: '2000-01', end: '2999-12' }))

  async function load() {
    loading.value = true
    error.value = ''
    try {
      const data = await api.listAiApiEndpoints()
      endpoints.value = data.items
      Object.assign(options, data.options)
      await loadUsage()
      loaded.value = true
    } catch (e) {
      error.value = e?.response?.data?.detail || e?.message || '读取 API 接口失败'
    } finally { loading.value = false }
  }
  async function loadUsage() {
    usage.value = (await api.listAiApiUsage(range.value.start, range.value.end)).items
  }
  async function refreshEndpoints() {
    endpoints.value = (await api.listAiApiEndpoints()).items
  }

  async function save(form, id) {
    const saved = id ? await api.updateAiApiEndpoint(id, form) : await api.createAiApiEndpoint(form)
    const i = endpoints.value.findIndex(e => e.id === saved.id)
    if (i >= 0) endpoints.value.splice(i, 1, saved)
    else endpoints.value.push(saved)
    return saved
  }
  async function remove(endpoint) {
    await api.deleteAiApiEndpoint(endpoint.id, endpoint.revision)
    endpoints.value = endpoints.value.filter(e => e.id !== endpoint.id)
    usage.value = usage.value.filter(u => u.endpoint_id !== endpoint.id)
  }
  async function saveUsage(endpointId, items, replaceMonths = true) {
    const result = await api.saveAiApiUsage(endpointId, items, replaceMonths)
    await Promise.all([loadUsage(), refreshEndpoints()])
    version.value++
    return result
  }
  async function removeUsage(id) {
    await api.deleteAiApiUsage(id)
    usage.value = usage.value.filter(u => u.id !== id)
    await refreshEndpoints()
    version.value++
  }
  async function addTopup(endpointId, data) {
    const r = await api.createAiApiTopup(endpointId, data)
    await refreshEndpoints()
    version.value++
    return r
  }
  async function removeTopup(id) {
    await api.deleteAiApiTopup(id)
    await refreshEndpoints()
    version.value++
  }

  const monthUsage = computed(() => cardUsage.value.filter(u => u.month === month.value))
  const usageOf = (id, m = month.value) => usage.value.filter(u => u.endpoint_id === id && u.month === m)
  const tokens = list => {
    const known = list.filter(u => u.input_tokens != null || u.output_tokens != null)
    return known.length ? known.reduce((n, u) => n + (u.input_tokens || 0) + (u.output_tokens || 0), 0) : null
  }
  const stats = computed(() => {
    const list = monthUsage.value
    const requests = list.filter(u => u.requests != null)
    return {
      cost: sumByCurrency(list, u => u.cost),
      tokens: tokens(list),
      requests: requests.length ? requests.reduce((n, u) => n + u.requests, 0) : null,
      endpoints: cards.value.filter(e => e.status === '使用中').length,
      recorded: new Set(list.map(u => u.endpoint_id)).size,
      projects: new Set(list.map(u => u.project || '未分配')).size,
      prepaid: endpoints.value.filter(e => e.billing_mode === '预充值' && e.status === '使用中')
    }
  })

  // 供「用量分析」使用：转换成与原月报相同的行结构，并带上费用。
  const analysisRows = computed(() => {
    const byId = new Map(endpoints.value.map(e => [e.id, e]))
    return reportingUsage.value.map(u => {
      const e = byId.get(u.endpoint_id) || {}
      const hasTokens = u.input_tokens != null || u.output_tokens != null
      return {
        month: u.month, provider: u.byokProvider || e.provider || '未知', type: 'API', name: u.byokProvider ? u.project : e.name || '已删除接口', channel: u.byokProvider ? 'BYOK' : e.channel || '官方',
        project: u.project, model: u.model, resource: u.byokProvider ? u.endpoint_id + u.byokProvider : u.endpoint_id,
        input: hasTokens ? u.input_tokens || 0 : null, output: hasTokens ? u.output_tokens || 0 : null,
        total: hasTokens ? (u.input_tokens || 0) + (u.output_tokens || 0) : null,
        cost: u.cost, currency: u.currency, requests: u.requests
      }
    })
  })

  return { endpoints, cards, cardUsage, usage, reportingUsage, byokModels, options, loading, loaded, error, version, range, monthUsage, usageOf, stats, analysisRows, tokens,
    load, loadUsage, save, remove, saveUsage, removeUsage, addTopup, removeTopup,
    topups: id => api.listAiApiTopups(id), usageHistory: (id, start, end) => api.listAiApiUsage(start, end, id) }
}
