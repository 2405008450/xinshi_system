import { computed, ref, watch } from 'vue'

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
