export const emptyProjectContactDetails=()=>({clientContactMethod:undefined,clientContactDescription:'',clientContactJobTitle:'',clientContactDepartment:'',clientContactCompany:'',clientContactVersion:undefined,clientContactsVisible:false,clientContactEdits:null})

export const contactDetailKeys = {
  clientContactMethod: 'contact_method',
  clientContactDescription: 'description',
  clientContactJobTitle: 'job_title',
  clientContactDepartment: 'department',
  clientContactCompany: 'company',
}

export function contactIdentity(clientId, subClientId, name) {
  return JSON.stringify([clientId || '', subClientId || '', String(name || '').trim().toLowerCase()])
}

// 名录回填和旧草稿中的展示值不能当成用户修改。真正编辑时保留当时的版本。
export function editContactField(previous, identity, row, field, value) {
  const edits = previous?.identity === identity ? previous : null
  const values = { ...edits?.values }
  if ((value ?? '') === (row?.[contactDetailKeys[field]] ?? '')) delete values[field]
  else values[field] = value ?? ''
  return Object.keys(values).length
    ? { identity, version: edits?.version || row?.version || 'new', values }
    : null
}

export function translationContactPayload(form) {
  const result = { ...form }
  for (const field of Object.keys(emptyProjectContactDetails())) delete result[field]
  const edits = form.clientContactEdits
  if (!edits?.version || edits.identity !== contactIdentity(form.clientId, form.secondSubClientId || form.subClientId, form.contactName)) return result
  for (const field of Object.keys(contactDetailKeys)) {
    if (field === 'clientContactMethod' && !form.clientContactsVisible) continue
    if (!Object.hasOwn(edits.values, field)) continue
    result[field] = edits.values[field]
    result.clientContactVersion = edits.version
  }
  return result
}
export function projectContactPayload(form){
  if(!form.clientContactVersion)return {}
  return {clientContactDescription:form.clientContactDescription||'',clientContactVersion:form.clientContactVersion,
    clientContactJobTitle:form.clientContactJobTitle||'',clientContactDepartment:form.clientContactDepartment||'',clientContactCompany:form.clientContactCompany||'',
    ...(form.clientContactsVisible?{clientContactMethod:form.clientContactMethod||''}:{})}
}
