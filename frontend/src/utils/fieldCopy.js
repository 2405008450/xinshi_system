const fieldKeys = new Set([
  'clientname', 'clientfullname', 'clientshortname', 'customername', 'customershortname',
  'subclientname', 'subclientshortname', 'parentclientname', 'parentclientshortname',
  'projectname', 'ordername', 'orderno', 'ordernumber', 'suborderno',
  'parentorderno', 'motherorderno', 'customerorderno', 'clientorderno',
  'consultationcode', 'sourcefilename',
  'companyname', 'companyshortname', 'payer', 'payeename', 'payername', 'counterpartyname',
  'amount', 'income', 'expense', 'balance', 'price', 'unitprice', 'totalprice',
])

export function isCopyableBusinessField(label, key = '') {
  const name = String(label || '').replace(/[\s：:*＊]/g, '')
  return /^(?:(?:母|子|当前|原|新|来源|关联|客户|三级|二级|内部|外部))*订单(?:号|编号)$/.test(name)
    || /^(?:(?:母|子|当前|原|新|来源|关联))*项目名称$/.test(name)
    || /^(?:(?:母|子|当前|原|新|来源|关联))*客户(?:名称|全称|简称)$/.test(name)
    || ['客户单号', '咨询编号', '客户单号/项目标识'].includes(name)
    || /(?:公司|企业)(?:名|名称|全称|简称)$|(?:付款|收款|对方|本方)户名|账户名|客户名/.test(name)
    || /金额|单价|总价|应收|实收|应付|实付|收入|支出|余额|费用|价款|报价|税额|退款|欠款|尾款|定金/.test(name)
    || /(?:amount|unitprice|totalprice|balance|receivable|payable)$/.test(String(key).replace(/[_\s-]/g, '').toLowerCase())
    || fieldKeys.has(String(key).replace(/[_\s-]/g, '').toLowerCase())
}

export function fieldCopyScope(target) {
  if (!target?.closest || target.closest('[data-field-copy="off"],.sensitive-contact-value,.chat-message-context-menu')) return null
  const marked = target.closest('[data-field-copy="true"]') || target.closest('td.app-field-copy-cell')
  if (marked) return marked
  const labeled = target.closest('[aria-label],[data-field-key]')
  if (labeled && isCopyableBusinessField(labeled.getAttribute('aria-label'), labeled.dataset.fieldKey)) return labeled
  // 卡片、汇总和正文中的独立币种金额，无需逐页补标签；不匹配日期、百分比或普通编号。
  const currencyAmount = /^(?:(?:CNY|RMB|USD|EUR|GBP|HKD|JPY|AUD|CAD|SGD|CHF|NZD|人民币|美元|欧元|港币)\s*|[¥￥$€£]\s*)[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$/i
  for (let node = target, depth = 0; node && depth < 3; node = node.parentElement, depth++) {
    if (node.matches('td,.el-form-item,.el-descriptions__content,button,input,textarea')) break
    if (currencyAmount.test(node.textContent?.trim())) return node
  }
  // 编辑和只读表单，以及原生表格与详情小窗，沿用界面实际标签。
  const form = target.closest('.el-form-item')
  if (form && isCopyableBusinessField(form.querySelector('.el-form-item__label')?.textContent)) {
    return form.querySelector('.el-form-item__content') || form
  }
  const detail = target.closest('.el-descriptions__content')
  if (detail) {
    const label = detail.previousElementSibling?.classList.contains('el-descriptions__label')
      ? detail.previousElementSibling : detail.closest('td')?.querySelector('.el-descriptions__label')
    if(isCopyableBusinessField(label?.textContent))return detail
  }
  const identity = target.closest('.chat-order-identity__title,.chat-order-identity__number,.progress-dialog-project__order-no,.progress-dialog-order,.progress-compare-project-name,.progress-compare-identity>b,.source-project-name,.order-no-link,.sub-order-no-link,.child-order-no-link,.project-name-link,.project-name-ellipsis,.task-project-name,.inline-sub-project-name__trigger,.inline-sub-project-name__readonly,.finance-amount-cell,.b-amount,.m-money')
  if(identity)return identity
  const cell = target.closest('td')
  if (!cell) return null
  if (cell.classList.contains('el-descriptions__content')) {
    const label = cell.previousElementSibling?.classList.contains('el-descriptions__label')
      ? cell.previousElementSibling : cell.querySelector('.el-descriptions__label')
    return isCopyableBusinessField(label?.textContent) ? cell : null
  }
  const table = cell.closest('table')
  const headings = table?.querySelector('thead tr') || cell.closest('.el-table')?.querySelector('.el-table__header-wrapper tr')
  const sourceHeading = headings?.children[cell.cellIndex]
  const heading = (sourceHeading?.querySelector('.column-header-filter__label') || sourceHeading)?.cloneNode(true)
  heading?.querySelectorAll('button,[role="button"],[role="separator"],[role="slider"]').forEach(node=>node.remove())
  const label = heading?.textContent
  return isCopyableBusinessField(label) ? cell : null
}

const ignored = '.el-form-item__label,.el-form-item__error,.el-descriptions__label,.path-action-buttons,.inline-text-field__hint,.inline-text-field__actions,.el-input__suffix,.el-input__prefix,.el-input__count,.el-select__input,.el-tag__close,svg,[aria-hidden="true"],[data-field-copy-ignore]'

export function wholeFieldText(scope) {
  if (!scope) return ''
  const input = scope.matches('input,textarea') ? scope : scope.querySelector('input:not([type="hidden"]),textarea')
  if (input && !input.closest('.el-select,.el-autocomplete-suggestion')) return input.value || ''
  const clone = scope.cloneNode(true)
  clone.querySelectorAll(ignored).forEach(node => node.remove())
  clone.querySelectorAll('button,.el-button,[role="button"]').forEach(node => {
    if (/^(?:编辑|编辑此笔|结束编辑|修改|删除|查看|详情|展开|收起|保存|取消|确定|复制)$/.test(node.textContent?.trim())) node.remove()
  })
  clone.querySelectorAll('br').forEach(node => node.replaceWith('\n'))
  return clone.textContent?.trim() || ''
}

// 组合单元格内按已标注字段分别复制，避免把户名、金额和操作文案混在一起。
export function fieldCopyChoices(scope) {
  return Array.from(scope?.querySelectorAll('[data-field-copy="true"][data-field-copy-label]') || [])
    .filter(node => !node.closest('[data-field-copy="off"]'))
    .map(node => ({label: node.dataset.fieldCopyLabel, text: wholeFieldText(node)}))
    .filter(item => item.text).slice(0, 10)
}

export function selectedFieldText(scope, target, selection = window.getSelection()) {
  if (target?.matches('input,textarea') && scope.contains(target)) {
    const { selectionStart: start, selectionEnd: end } = target
    if (Number.isInteger(start) && end > start) return target.value.slice(start, end)
  }
  if (!selection || selection.isCollapsed || !selection.rangeCount) return ''
  const range = selection.getRangeAt(0)
  return scope.contains(range.startContainer) && scope.contains(range.endContainer)
    ? selection.toString() : ''
}
