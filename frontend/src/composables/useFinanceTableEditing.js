import {getCustomerFinanceProject,saveCustomerFinanceTable} from '@/api/translationCustomerFinance'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {createFinanceTableEditing} from './financeTableQueue.js'

export function useFinanceTableEditing(onSaved,options){
  return createFinanceTableEditing(onSaved,{
    ...options,getCustomerFinanceProject,saveCustomerFinanceTable,getLocalizedErrorMessage,
  })
}
