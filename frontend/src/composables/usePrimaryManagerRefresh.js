import { onMounted, onBeforeUnmount } from 'vue'

// 只刷新列表，不重载正在编辑的价格、单据或客户表单。
export function usePrimaryManagerRefresh(refresh, enabled = () => true) {
  const handler = () => { if (enabled()) refresh() }
  onMounted(() => window.addEventListener('client-primary-manager-saved', handler))
  onBeforeUnmount(() => window.removeEventListener('client-primary-manager-saved', handler))
}
