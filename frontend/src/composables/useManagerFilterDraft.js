import { financeManagerSelection } from '../utils/financeManagerSelection.js'
import { computed, ref, watch } from 'vue'

export function useManagerFilterDraft(getApplied) {
  const managerPickerVisible = ref(false)
  const managerDraftScope = ref('all')
  const managerDraftIds = ref([])

  const managerDraftBasis = ref('customer')
  const managerDraftValid = computed(() =>
    ['self', 'all', 'name'].includes(managerDraftScope.value) &&
    ['customer', 'project', 'either'].includes(managerDraftBasis.value) &&
    (managerDraftScope.value !== 'name' || managerDraftIds.value.some(id => String(id ?? '').trim()))
  )

  function resetManagerDraft() {
    const { only_mine, manager_ids, manager_basis } = financeManagerSelection(getApplied(), false)
    managerDraftBasis.value = manager_basis
    managerDraftIds.value = [...(manager_ids || [])]
    managerDraftScope.value = only_mine ? 'self' : managerDraftIds.value.length ? 'name' : 'all'
  }

  watch(managerPickerVisible, visible => { if (visible) resetManagerDraft() }, { flush: 'sync' })
  watch(() => JSON.stringify(getApplied()), resetManagerDraft, { immediate: true })

  function cancelManagerPicker() {
    resetManagerDraft()
    managerPickerVisible.value = false
  }

  function getManagerSelection() {
    if (!managerDraftValid.value) return null
    const ids = managerDraftScope.value === 'name' ? managerDraftIds.value.filter(id => String(id ?? '').trim()) : []
    return { scope: managerDraftScope.value, ids, basis: managerDraftBasis.value }
  }

  return { managerDraftBasis, managerDraftValid, managerPickerVisible, managerDraftScope, managerDraftIds, resetManagerDraft, cancelManagerPicker, getManagerSelection }
}
