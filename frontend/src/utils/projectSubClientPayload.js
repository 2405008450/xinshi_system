// 编辑回显时保留项目原关联。公共选择器加载客户详情后，再将末级 ID 拆成一级和二级。
export function projectSubClientFields(detail = {}) {
  return {
    parentClientShortName: detail.parentClientShortName || '',
    subClientId: detail.subClientId || '',
    subClientShortName: detail.subClientShortName || '',
    subClientName: detail.subClientName || '',
    secondSubClientId: detail.secondSubClientId || '',
    secondSubClientShortName: detail.secondSubClientShortName || '',
  }
}

export function projectSubClientPayload(form) {
  return {
    subClientId: form.secondSubClientId || form.subClientId || null,
    subClientShortName: form.subClientShortName?.trim() || null,
    subClientName: form.subClientName?.trim() || null,
    secondSubClientShortName: form.secondSubClientShortName?.trim() || null,
  }
}
