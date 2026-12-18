import { computed, reactive, ref, watch } from 'vue'
import * as api from '@/api/aiSubscriptions'
import { activeInMonth, shiftMonth, signedAmount, sumByCurrency } from './aiUsage'

export { money, moneyList, sumByCurrency, signedAmount, monthlyPlans } from './aiUsage'

export function useAiAccounts(month, trendEnd = month) {
  const accounts = ref([])
  const charges = ref([])
  const options = reactive({ providers: [], login_methods: [], payment_methods: [], currencies: ['USD', 'CNY'], bill_kinds: ['订阅'] })
  const loading = ref(false)
  const loaded = ref(false)
  const error = ref('')
  const passwords = reactive({})
  const historyVersion = ref(0)

  const range = computed(() => {
    const end = trendEnd.value >= month.value ? trendEnd.value : month.value
    const start = shiftMonth(end, -5)
    return { start: month.value < start ? month.value : start, end }
  })

  async function loadAccounts() {
    loading.value = true
    error.value = ''
    try {
      const data = await api.listAiAccounts()
      accounts.value = data.items
      Object.assign(options, data.options)
      await loadCharges()
      loaded.value = true
    } catch (e) {
      error.value = e?.response?.data?.detail || e?.message || '读取订阅账号失败'
    } finally { loading.value = false }
  }
  async function loadCharges() {
    const { start, end } = range.value
    charges.value = (await api.listAiCharges(start, end)).items
  }
  watch(range, () => { if (loaded.value) loadCharges().catch(() => {}) })

  async function reveal(id) {
    if (passwords[id] == null) passwords[id] = (await api.revealAiAccountPassword(id)).password
    return passwords[id]
  }
  async function save(form, id) {
    const saved = id ? await api.updateAiAccount(id, form) : await api.createAiAccount(form)
    delete passwords[saved.id]
    const index = accounts.value.findIndex(a => a.id === saved.id)
    if (index >= 0) accounts.value.splice(index, 1, saved)
    else accounts.value.push(saved)
    historyVersion.value++
    return saved
  }
  async function remove(account) {
    await api.deleteAiAccount(account.id, account.revision)
    accounts.value = accounts.value.filter(a => a.id !== account.id)
    charges.value = charges.value.filter(c => c.account_id !== account.id)
    delete passwords[account.id]
  }
  const inRange = bill => bill.month >= range.value.start && bill.month <= range.value.end
  async function saveBill(accountId, data, billId) {
    const saved = billId ? await api.updateAiBill(billId, data) : await api.createAiBill(accountId, data)
    charges.value = charges.value.filter(c => c.id !== saved.id)
    if (inRange(saved)) charges.value.push(saved)
    historyVersion.value++
    return saved
  }
  async function removeBill(billId) {
    await api.deleteAiBill(billId)
    charges.value = charges.value.filter(c => c.id !== billId)
    historyVersion.value++
  }
  async function recordExpected(ids) {
    const result = await api.recordExpectedAiCharges({ month: month.value, account_ids: ids })
    charges.value = [...charges.value, ...result.items]
    historyVersion.value++
    return result.created
  }

  const active = computed(() => accounts.value.filter(a => a.status === '使用中'))
  const monthCharges = computed(() => charges.value.filter(c => c.month === month.value))
  const billsOf = id => monthCharges.value.filter(c => c.account_id === id)
  const hasSubscriptionBill = id => billsOf(id).some(c => c.kind === '订阅')
  const hasSubscriptionBillIn = (id, m) => charges.value.some(c => c.account_id === id && c.month === m && c.kind === '订阅')
  const inPeriod = computed(() => accounts.value.filter(a => activeInMonth(a, month.value)))
  const inPeriodIds = computed(() => new Set(inPeriod.value.map(a => a.id)))
  const isInPeriod = id => inPeriodIds.value.has(id)
  const pending = computed(() => inPeriod.value.filter(a => a.monthly_fee != null && !hasSubscriptionBill(a.id)))
  const pendingIds = computed(() => new Set(pending.value.map(a => a.id)))
  const isPending = id => pendingIds.value.has(id)
  const stats = computed(() => ({
    actual: sumByCurrency(monthCharges.value, signedAmount),
    expected: sumByCurrency(inPeriod.value, a => a.monthly_fee),
    unpaid: monthCharges.value.filter(c => c.status === '未结').length,
    active: active.value.length,
    stopped: accounts.value.length - active.value.length,
    yearly: active.value.filter(a => a.billing_cycle === '年付').length,
    payers: new Set(active.value.map(a => a.payer_name).filter(Boolean)).size,
    pending: pending.value.length
  }))

  return { accounts, charges, options, loading, loaded, error, passwords, range, active, monthCharges, billsOf, hasSubscriptionBill, hasSubscriptionBillIn,
    inPeriod, isInPeriod, pending, isPending, stats, historyVersion, loadAccounts, reveal, save, remove, saveBill, removeBill, recordExpected,
    history: id => api.getAiAccountHistory(id),
    addPlanChange: async (id, data) => { const r = await api.createAiPlanChange(id, data); historyVersion.value++; return r },
    importBills: async (id, items) => { const r = await api.createAiBills(id, items); charges.value = [...charges.value, ...r.items.filter(inRange)]; historyVersion.value++; return r },
    rebuildTimeline: async (id, items, replace) => { const r = await api.createAiPlanChanges(id, items, replace); historyVersion.value++; return r },
    removePlanChange: async id => { await api.deleteAiPlanChange(id); historyVersion.value++ } }
}
