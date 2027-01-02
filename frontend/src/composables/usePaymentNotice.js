import {inject,provide,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {noticeDue,PAYMENT_NOTICE} from '@/utils/financeOpeningNotice.js'
import {businessDateTimeInputValue} from '@/utils/dateTime.js'

const key=Symbol('payment-entry-notice')

export function usePaymentNotice(){
  const inherited=inject(key,null)
  if(inherited)return inherited
  const visible=inject(Symbol.for('xinshi-hint-dialog-visible'),null)
  let shown=''
  if(visible)watch(visible,()=>{shown=''})
  function remind(event){
    if(event.type==='keydown' && ['Tab','Escape','Shift','Control','Alt','Meta'].includes(event.key))return
    if(!event.target.closest('input,textarea,.el-select,.el-date-editor,.el-input,.el-radio-button')
      ||event.target.closest('.is-disabled,[disabled],.review-flag,button'))return
    const today=businessDateTimeInputValue().slice(0,10)
    if(shown===today||!noticeDue('payment'))return
    shown=today
    const message=ElMessage({message:PAYMENT_NOTICE,type:'info',duration:2000,showClose:false,customClass:'payment-entry-notice'})
    setTimeout(()=>message.close(),2000)
  }
  const handlers={onPointerdownCapture:remind,onKeydownCapture:remind}
  provide(key,handlers)
  return handlers
}
