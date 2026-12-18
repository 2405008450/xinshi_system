import { computed, ref, watch } from 'vue'
import * as api from '@/api/aiSubscriptions'
import { buildCostReport } from './aiReport'

// 汇总报告需要全部历史账单（订阅视图只读取趋势窗口内的账单），这里单独一次性读取。
export function useAiReport(accounts, apis, nowMonth, fx) {
  const bills = ref([])
  const loading = ref(false)
  const loaded = ref(false)
  const error = ref('')
  const currencyPick = ref('')
  const range = ref('all')

  async function load() {
    loading.value = true
    error.value = ''
    try {
      const jobs = [api.listAiCharges('2000-01', nowMonth)]
      if (!accounts.loaded.value && !accounts.loading.value) jobs.push(accounts.loadAccounts())
      if (!apis.loaded.value && !apis.loading.value) jobs.push(apis.load())
      const [charges] = await Promise.all(jobs)
      bills.value = charges.items
      loaded.value = true
    } catch (e) {
      error.value = e?.response?.data?.detail || e?.message || '读取汇总数据失败'
    } finally { loading.value = false }
  }
  // 订阅账单有增删改时重新读取，保证报告与其他视图一致。
  watch(() => accounts.historyVersion.value, () => { if (loaded.value) load() })

  const sources = computed(() => ({ bills: bills.value, usage: apis.reportingUsage.value, accounts: accounts.accounts.value, endpoints: apis.endpoints.value }))
  const currencies = computed(() => {
    const set = new Set([...bills.value.map(b => b.currency), ...apis.usage.value.filter(u => u.cost != null).map(u => u.currency)])
    return set.size ? [...set].sort((a, b) => (a === 'USD' ? -1 : b === 'USD' ? 1 : a.localeCompare(b))) : ['USD']
  })
  const rawCurrency = computed({ get: () => currencies.value.includes(currencyPick.value) ? currencyPick.value : currencies.value[0], set: v => { currencyPick.value = v } })
  const convertAll = computed(() => !!fx?.displayCurrency.value)
  const activeCurrency = computed(() => fx?.displayCurrency.value || rawCurrency.value)
  const report = computed(() => buildCostReport(sources.value, {
    currency: activeCurrency.value, now: nowMonth, range: range.value,
    convertAll: convertAll.value, rates: fx?.rates
  }))

  return { bills, loading, loaded, error, currencies, currency: rawCurrency, activeCurrency, convertAll, range, report, load }
}
