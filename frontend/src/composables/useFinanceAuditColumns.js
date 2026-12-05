import {computed} from 'vue'
import {useTableColumns} from './useTableColumns'
import {useTableColumnOrder} from './useTableColumnOrder'
import {financeAuditColumns,financeAuditDefaultKeys} from '@/utils/financeAuditRows'

export function useFinanceAuditColumns(module){
  const settingsKey='finance-audit:'+module
  const {selectedKeys,reset}=useTableColumns(settingsKey,financeAuditColumns,financeAuditDefaultKeys,{legacyDefaultKeys:[financeAuditColumns.map(column=>column.key)]})
  const {orderedColumns,resetOrder}=useTableColumnOrder(settingsKey,'main',financeAuditColumns)
  return {auditColumnChoices:financeAuditColumns,auditSelectedKeys:selectedKeys,auditSettingsKey:settingsKey,
    auditVisibleColumns:computed(()=>orderedColumns.value.filter(column=>selectedKeys.value.includes(column.key))),
    resetAuditColumns(){reset();resetOrder()},
  }
}
