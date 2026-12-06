import {legacyBusinessPaymentRegistration} from './businessFinancePayment.js'

export const ledgerPaymentStatuses = value => (Array.isArray(value) ? value : value ? [value] : [])

export function ledgerPaymentState(row) {
  if (row.payment_status) return row.payment_status
  const registration = row.payment_registration || legacyBusinessPaymentRegistration(row.payload || {})
  const confirmation = registration.confirmation || {}
  const payments = (registration.payments || []).filter(item => item.actual_amount != null)
  if (row.paid_full || confirmation.is_paid && confirmation.payment_option === 'full' || payments.some(item => item.stage_type === 'final')) return 'full'
  if (payments.some(item => item.stage_type === 'mid')) return 'mid'
  if (confirmation.is_paid || payments.some(item => Number(item.actual_amount) > 0) || Object.values(row.received_totals || {}).some(value => Number(value) > 0)) return 'deposit'
  return 'unpaid'
}

export function matchesLedgerPaymentStatus(row, selected) {
  const statuses = ledgerPaymentStatuses(selected)
  if (!statuses.length) return true
  const state = ledgerPaymentState(row)
  return statuses.includes(state) || statuses.includes('partial') && ['deposit','mid'].includes(state) || statuses.includes('paid') && state !== 'unpaid' ||
    statuses.includes('full_mismatch') && state === 'full' && Object.values(row.payment_difference || {}).some(value => Number(value) !== 0)
}
