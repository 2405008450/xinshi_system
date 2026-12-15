import { ref, watch, onBeforeUnmount } from 'vue'
import { replayNetworkQueue } from '../utils/chatOutbox.js'
import { loadPreview, previewRows, savePreview } from '../utils/chatLocal.js'

// Keep snapshots out of the live timeline, unread observers and pagination cursors.
export function useChatLocal(props, kind, messages, ready, eligible) {
  const preview = ref([])
  const eligibleForPreview = () => kind() === 'discussion' || props.conversationMode
  const user = localStorage.getItem('user_id')
  const token = localStorage.getItem('token')
  const scope = () => kind() + ':' + props.projectId
  let denied = false
  function clear() { denied = true; preview.value = [] }
  function deny({ detail }) {
    if (detail.projectType === kind() && String(detail.projectId) === String(props.projectId)) clear()
  }
  window.addEventListener('auth-session-clearing', clear)
  window.addEventListener('chat-conversation-access-denied', deny)
  onBeforeUnmount(() => {
    window.removeEventListener('auth-session-clearing', clear)
    window.removeEventListener('chat-conversation-access-denied', deny)
  })
  const allowed = () => !denied && props.projectId && (!props.accessPending || props.catalogVisible) && !props.targetMessageId &&
    user && user === localStorage.getItem('user_id') && token && token === localStorage.getItem('token')
  watch(scope, () => { denied = false; preview.value = [] }, { flush: 'sync' })
  watch(() => [scope(), props.active, props.catalogVisible, props.accessPending, props.targetMessageId, ready.value], async (_, __, cleanup) => {
    preview.value = []
    if (!allowed() || !props.active || ready.value || !eligibleForPreview()) return
    let stale = false
    cleanup(() => { stale = true })
    const rows = await loadPreview(scope())
    if (!stale && allowed() && !ready.value) preview.value = rows
  }, { immediate: true })
  watch(() => ready.value && allowed() && eligible() ? previewRows(messages.value) : null, rows => {
    if (rows && allowed()) savePreview(scope(), rows)
  }, { flush: 'post' })
  return preview
}

export function useNetworkReplay(props, scope, deliver, ready) {
  const token = localStorage.getItem('token')
  let busy = false
  async function resume() {
    if (busy) return
    busy = true
    const target = scope()
    try {
      await replayNetworkQueue(target, () => ready() && props.active && !props.accessPending &&
        navigator.onLine && token && localStorage.getItem('token') === token &&
        target.userId === localStorage.getItem('user_id') && target.projectId === scope().projectId, deliver)
    } finally { busy = false }
  }
  watch(() => props.active && !props.accessPending && ready(), active => {
    if (active) void resume()
  })
  return resume
}
