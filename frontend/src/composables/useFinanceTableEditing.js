import {getCustomerFinanceProject,saveCustomerFinanceTable} from '@/api/translationCustomerFinance'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {parentChargeChoice} from '@/utils/parentCharge'
import {createFinanceTableEditing} from './financeTableQueue.js'

export function useFinanceTableEditing(onSaved,options){
  return createFinanceTableEditing(onSaved,{
    ...options,parentChargeChoice,getCustomerFinanceProject,saveCustomerFinanceTable,getLocalizedErrorMessage,
  })
}
