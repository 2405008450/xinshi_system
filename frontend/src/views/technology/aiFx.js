import { reactive, ref } from 'vue'
import { DEFAULT_FX_RATES, FX_CURRENCIES } from './aiUsage'

const FX_KEY = 'xinshi.aiUsage.fxRates.v1'
const CUR_KEY = 'xinshi.aiUsage.displayCurrency.v1'

function loadRates() {
  try {
    const saved = JSON.parse(localStorage.getItem(FX_KEY) || '{}')
    const out = { ...DEFAULT_FX_RATES }
    for (const k of FX_CURRENCIES) {
      const v = Number(saved[k])
      if (Number.isFinite(v) && v > 0) out[k] = v
    }
    return out
  } catch {
    return { ...DEFAULT_FX_RATES }
  }
}

export function useAiFx() {
  const rates = reactive(loadRates())
  // '' 表示按原币种展示，'CNY' / 'USD' 等表示折算到目标币种
  const savedCur = localStorage.getItem(CUR_KEY) || ''
  const displayCurrency = ref(['', 'CNY', 'USD', 'HKD', 'EUR', 'JPY'].includes(savedCur) ? savedCur : '')

  function setDisplayCurrency(cur) {
    displayCurrency.value = cur
    localStorage.setItem(CUR_KEY, cur)
  }

  function updateRates(next) {
    for (const k of FX_CURRENCIES) {
      const v = Number(next[k])
      if (Number.isFinite(v) && v > 0) rates[k] = Math.round(v * 10000) / 10000
    }
    rates.CNY = 1
    localStorage.setItem(FX_KEY, JSON.stringify({ ...rates }))
  }

  function resetRates() {
    updateRates(DEFAULT_FX_RATES)
  }

  return { rates, displayCurrency, setDisplayCurrency, updateRates, resetRates }
}
