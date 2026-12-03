<template>
  <FinanceSubjectSelect :model-value="selection.subject_key" :disabled="disabled||loading||saving" auto-save @update:model-value="save" />
  <el-alert v-if="error" :title="error" type="error" :closable="false" />
</template>
<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import api from '@/api'
import FinanceSubjectSelect from './FinanceSubjectSelect.vue'
import {saveOrderInvoiceSelections,connectInvoiceParties,invoicePartiesEvent,notifyInvoiceParties} from '@/api/invoiceParties'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({projectId:String,disabled:Boolean})
const emit=defineEmits(['saved'])
const selection=ref({}),loading=ref(false),saving=ref(false),error=ref('')
let controller,sequence=0
async function load(){
  controller?.abort();if(!props.projectId)return
  const request=controller=new AbortController(),seq=++sequence
  loading.value=true;error.value=''
  try{const data=await api.get(`/invoice-parties/orders/${props.projectId}/subject`,{signal:request.signal});if(seq===sequence)selection.value=data}
  catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'主体加载失败')}
  finally{if(seq===sequence)loading.value=false}
}
async function save(key){
  if(props.disabled||saving.value||loading.value||key===selection.value.subject_key)return
  saving.value=true;error.value=''
  try{
    await saveOrderInvoiceSelections([{project_id:props.projectId,revision:selection.value.revision,subject_key:key,invoice_type:selection.value.order_invoice_type||null}])
    await load();notifyInvoiceParties({kind:'statement-subject',clientId:selection.value.client_id});emit('saved')
  }catch(e){error.value=getLocalizedErrorMessage(e,'主体保存失败')}
  finally{saving.value=false}
}
function changed(event){if(!saving.value&&String(event.detail?.clientId)===String(selection.value.client_id))void load()}
connectInvoiceParties();window.addEventListener(invoicePartiesEvent,changed)
watch(()=>props.projectId,load,{immediate:true})
onBeforeUnmount(()=>{sequence++;controller?.abort();window.removeEventListener(invoicePartiesEvent,changed)})
</script>
