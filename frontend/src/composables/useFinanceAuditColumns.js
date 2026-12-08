import {computed} from 'vue'
import {useTableColumns} from './useTableColumns'
import {useTableColumnOrder} from './useTableColumnOrder'
import {financeAuditColumns,financeAuditDefaultKeys} from '@/utils/financeAuditRows'

export function useFinanceAuditColumns(module){
  const settingsKey='finance-audit:'+module
  const {selectedKeys,reset}=useTableColumns(settingsKey,financeAuditColumns,financeAuditDefaultKeys,{legacyDefaultKeys:[financeAuditColumns.map(column=>column.key)]})
  const {orderedColumns,resetOrder,order,custom}=useTableColumnOrder(settingsKey,'main',financeAuditColumns)
  const legacyOrder=['customer','subClient','pricing','settlement','amount','paymentStatus','received','difference','manager','rebate','notes','invoice','period','filled','profit']
  if(custom.value&&JSON.stringify(order.value)===JSON.stringify(legacyOrder))resetOrder()
  return {auditColumnChoices:financeAuditColumns,auditSelectedKeys:selectedKeys,auditSettingsKey:settingsKey,
    auditVisibleColumns:computed(()=>orderedColumns.value.filter(column=>selectedKeys.value.includes(column.key))),
    resetAuditColumns(){reset();resetOrder()},
  }
}
