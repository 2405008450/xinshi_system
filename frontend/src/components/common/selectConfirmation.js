import { nextTick, ref } from 'vue'

// 单选点击即确认；多选共用临时选择，Enter 确认前不触发业务 update/change。
export function useSelectConfirmation(control, attrs, kind) {
  const active = ref(false), draft = ref(), choosing = ref(false)
  let highlighted = false, listening = false, restoring = false, disposed = false
  const current = () => attrs.modelValue ?? attrs['model-value']
  const multiple = () => kind === 'cascader' ? attrs.props?.multiple === true
    : attrs.multiple !== undefined && attrs.multiple !== false
  const clone = value => Array.isArray(value) ? value.map(clone) : value
  const call = (name, ...args) => {
    const handlers = attrs[name]
    for (const handler of Array.isArray(handlers) ? handlers : [handlers]) if (typeof handler === 'function') handler(...args)
  }
  // Cascader 的 Tooltip 根节点可能是 Fragment 的文本锚点。
  const root = () => {
    const el = control.value?.$el
    return el?.nodeType === 1 ? el : el?.nextElementSibling
  }
  const popper = () => {
    const id = root()?.querySelector('input[aria-controls]')?.getAttribute('aria-controls')
    return (id ? document.getElementById(id)?.closest('.el-popper') : null)
      || control.value?.contentRef || control.value?.tooltipRef?.popperRef?.contentRef
  }
  const setOpen = value => {
    if (!control.value) return
    if (kind === 'cascader') control.value.togglePopperVisible(value)
    else control.value.expanded = value
  }
  const owns = target => root()?.contains(target) || popper()?.contains(target)
  function listen(value) {
    if (typeof document === 'undefined' || listening === value) return
    listening = value
    for (const [name, handler] of [['keydown', keydown], ['pointerdown', pointerdown], ['input', input]]) {
      document[value ? 'addEventListener' : 'removeEventListener'](name, handler, true)
    }
  }
  function begin() {
    if (active.value) return
    draft.value = clone(current())
    active.value = true
    highlighted = false
    listen(true)
  }
  async function reopen() {
    choosing.value = true
    await nextTick()
    if (!active.value || disposed) return
    restoring = true
    setOpen(true)
    await nextTick()
    restoring = false
    choosing.value = false
  }
  function update(value) {
    if (!active.value) { call('onUpdate:modelValue', value); return }
    draft.value = clone(value)
    choosing.value = true
    highlighted = false
    if (multiple()) void reopen()
    else void confirm()
  }
  function change(value) {
    if (!active.value) { call('onChange', value); return }
    draft.value = clone(value)
    choosing.value = true
    highlighted = false
    if (multiple()) void reopen()
    else void confirm()
  }
  function visible(value) {
    if (value) {
      const wasActive = active.value
      begin()
      if (!wasActive && !restoring) call('onVisibleChange', true)
    } else if (active.value && choosing.value) void reopen()
    else {
      cancel(false)
      call('onVisibleChange', false)
    }
  }
  function cancel(close = true) {
    active.value = false
    choosing.value = false
    draft.value = undefined
    listen(false)
    if (close) setOpen(false)
  }
  async function confirm() {
    if (!active.value) return
    // 等待本次选项的 v-model 更新后再提交，不触发表单提交或重复切换多选项。
    await nextTick()
    if (!active.value || disposed) return
    const value = clone(draft.value)
    const changed = JSON.stringify(value) !== JSON.stringify(current())
    active.value = false
    choosing.value = false
    listen(false)
    if (changed) {
      call('onUpdate:modelValue', value)
      call('onChange', value)
    }
    control.value?.focus?.()
    setOpen(false)
  }
  function keydown(event) {
    if (!active.value || !owns(event.target) || event.isComposing || event.keyCode === 229) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { highlighted = true; return }
    if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); cancel(); return }
    if (event.key !== 'Enter' || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey) return
    event.preventDefault()
    event.stopImmediatePropagation()
    // 显式的取消/清空按钮仍保留其键盘语义。
    const button = event.target.closest?.('button')
    if (button && !/确认|确定|完成/.test(button.textContent)) { button.click(); return }
    if (highlighted) {
      if (kind === 'select') control.value?.selectOption?.()
      else if (kind === 'virtual') control.value?.onKeyboardSelect?.()
      else event.target.closest?.('.el-cascader-node')?.click()
    }
    highlighted = false
    void confirm()
  }
  function input(event) { if (owns(event.target)) highlighted = true }
  function pointerdown(event) { if (!owns(event.target)) cancel() }
  function dispose() { disposed = true; listen(false) }
  return { active, draft, begin, update, change, visible, confirm, dispose }
}
