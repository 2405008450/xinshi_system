import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useFormDraft } from './useFormDraft'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'

// 只保存用户输入、客户 ID 和选择。档案资料、编号、预览和提交凭据均从当前接口重新获取。
export function useClientWorkspaceDraft({ namespace, enabled, busy, restore, valid }) {
  const form = reactive({ data: null })
  const recovering = ref(false)
  const restoreError = ref('')
  const recovered = ref(false)
  let controller
  let changed = false

  async function recover(data) {
    controller?.abort()
    const request = controller = new AbortController()
    restoreError.value = ''
    recovering.value = true
    recovered.value = false
    try {
      await restore(data, request.signal)
      if (!request.signal.aborted) recovered.value = !!data
    } catch (e) {
      if (!request.signal.aborted) restoreError.value = getLocalizedErrorMessage(e, '读取资料失败')
    } finally {
      if (request === controller) recovering.value = false
    }
  }

  const key = 'workspace'
  const { beginDraft, clearDraft, startFreshDraft } = useFormDraft({
    namespace, form, draftVersion: 1,
    validateDraft: draft => !!draft.form?.data && valid(draft.form.data),
    canRestoreCloud: () => enabled() && !changed && !busy(),
    applyDraft: ({ data }) => {
      if (JSON.stringify(form.data) === JSON.stringify(data)) return
      form.data = data
      void recover(data)
    },
  })

  function clear() {
    controller?.abort()
    changed = true
    recovering.value = recovered.value = false
    restoreError.value = ''
    clearDraft()
    form.data = null
    startFreshDraft(key)
  }

  function remember(data) {
    if (!enabled() || recovering.value || restoreError.value) return
    changed = true
    if (data) form.data = data
    else if (form.data) clear()
  }

  onMounted(() => { if (enabled()) void beginDraft(key) })
  onBeforeUnmount(() => controller?.abort())
  return { remember, clear, recovering, restoreError, recovered, retry: () => recover(form.data) }
}
