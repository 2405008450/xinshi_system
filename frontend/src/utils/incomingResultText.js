import {formatFinanceAmount,financeClientId} from '@/utils/financeAmountDisplay'
import {formatFinanceGap} from '@/utils/financeGap'
// 客户关联的应收、实收、差额只在显示时格式化，原始银行流水和核对入账参数保留实际精度。
export function displayMoney(row,value,empty='-'){
 const unit=row?.target||row?.removed_target||row
 const id=financeClientId(unit)
 return formatFinanceAmount(value,unit.module||'multi',2,empty,'total',id)
}
export function displayGap(row,value){
 const unit=row?.target||row?.removed_target||row
 return formatFinanceGap(value,unit.module||'multi',unit)
}
import {bocAccounts} from './incomingAccounts.js'
export const actionLabel=r=>r.batch_removed?'整批删除':r.resolution==='已取消核对'?'已删除匹配':r.resolution||r.reason||(r.reviewer?'人工核对':'系统核对')
export function conversionText(payment,row,unit=row,draftAt=null){
 const fx=payment.conversion
 const day=row.at?.slice(0,10)||draftAt?.slice(0,10)
 const note=day&&fx.day>day?'无同期记录，采用当前参考汇率 · ':''
 return note+fx.day+' · 1 '+payment.currency+' = '+fx.rate+' CNY · 折合 CNY '+displayMoney(unit,fx.converted)+' · 差 CNY '+displayGap(unit,fx.gap)
}
export const currency=r=>r?.currency||(bocAccounts[r?.account]?'币种待核实':'CNY')
export const paymentDate=p=>!p.start_date?'付款日期待核实':p.is_range?p.start_date+' 至 '+p.end_date:[p.start_date,p.time].filter(Boolean).join(' ')
export const stages={deposit:'定金',mid:'进度款',final:'尾款',full:'全款'}
export function stageLabel(row){
 const number=row.target?.mid_no||row.removed_target?.mid_no||row.mid_no
 return row.registered_link?.stage_label||(row.stage==='mid'&&number?'进度款'+number:stages[row.stage||'full'])
}
export function basisText(unit){
 const fields=[unit.match_basis,unit.matched_order]
 if(unit.remaining_after!=null&&!unit.possible_deposit_refund){
   fields.push((unit.missing_projects?.length?'已填部分入账后待收 ':'本次入账后待收 ')+(unit.currency||'CNY')+' '+displayMoney(unit,unit.remaining_after))
 }
 return fields.filter(Boolean).join(' · ')
}
export const refundMessage=target=>'可能需退定金 · 已收定金 '+(target.deposit_currency||'CNY')+' '+displayMoney(target,target.deposit_amount)
