import { computed, reactive, ref, watch } from 'vue'

// 同一次 @ 中允许跨搜索词勾选。关闭菜单即丢弃未确认的选择。
export function useDepartmentPicker(open, insert) {
  const pending = reactive(new Map())
  watch(open, () => pending.clear(), { flush: 'sync' })
  function select(user) {
    if (!user) return
    if (!user.departmentGroup) return insert([...pending.values(), user])
    if (pending.has(user.id)) pending.delete(user.id)
    else pending.set(user.id, user)
  }
  function confirm(fallback) {
    if (pending.size) return insert([...pending.values()])
    if (fallback) return insert([fallback])
  }
  return { pending, select, confirm }
}

// 键盘和鼠标共用可见列表，避免折叠后回车仍选中隐藏的部门。
export function useDepartmentMentions(rows, open, query, cursor, isDepartment = row => row.departmentGroup) {
  const expanded = ref(false)
  const toggleIndex = computed(() => query.value.trim() ? -1 : rows.value.findIndex(isDepartment))
  const visible = computed(() => expanded.value || toggleIndex.value < 0
    ? rows.value
    : rows.value.filter(row => !isDepartment(row)))
  watch([open, query], () => { expanded.value = false }, { flush: 'sync' })
  function toggle() {
    expanded.value = !expanded.value
    if (cursor) cursor.value = 0
  }
  return { visible, expanded, toggleIndex, toggle }
}
