<template>
  <section v-if="visible" class="statement-account" @click.stop @pointerdown.stop>
    <h4>收款账户信息</h4>
    <template v-if="personal">
      <el-select v-if="choosing&&canChoose" :model-value="statement.collection_account_choice||''" :loading="loading" :placeholder="prompt" :aria-label="companyChoices?'收款账户信息':'个人收款信息'" style="width:min(380px,100%)" @update:model-value="select" @visible-change="value=>value&&load()">
        <el-option v-for="item in options" :key="item.id" :value="item.id" :disabled="!item.available" :label="item.name+(item.available?'':'（资料待完善）')" />
      </el-select>
      <button v-else-if="!account||account.kind==='unselected'" class="personal-account-prompt" :class="{'statement-ui':canChoose}" type="button" @click.stop="open">{{prompt}}</button>
      <template v-if="account?.kind==='bank'"><p>开户行：{{account.bank_name}}</p><p>账户名：{{account.account_name}}</p><p>账号：{{account.account_number}}</p></template>
      <template v-else-if="account?.kind==='wallet'"><p>{{account.name}}</p><img :src="account.image" class="personal-payment-image" :alt="account.name+'收款截图'" /></template>
      <p v-else-if="account?.kind==='cash'">收款方式：现金</p>
      <p v-else-if="account?.kind==='pending'">已选择{{account.name}}，保存修改后带入收款资料。</p>
      <el-button v-if="account&&canChoose&&!choosing" link class="statement-ui" @click.stop="open">{{companyChoices?'更换收款账户信息':'更换个人收款信息'}}</el-button>
      <small v-if="error" class="statement-ui personal-account-error">{{error}}</small>
    </template>
    <template v-else><p>开户行：<StatementEditableCell v-if="editable&&materialsEditable" v-model="statement.settings.bank_name" label="开户行" /><template v-else>{{statement.settings.bank_name}}</template></p><p>账户名：<StatementEditableCell v-if="editable&&materialsEditable" v-model="statement.settings.account_name" label="账户名" /><template v-else>{{statement.settings.account_name}}</template></p><p>账号：<StatementEditableCell v-if="editable&&materialsEditable" v-model="statement.settings.account_number" label="账号" /><template v-else>{{statement.settings.account_number}}</template></p></template>
  </section>
</template>
<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import {statementTaxLabel} from '@/utils/statementFormatting'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import StatementEditableCell from './StatementEditableCell.vue'
const props=defineProps({statement:{type:Object,required:true},canChoose:Boolean,editable:Boolean,materialsEditable:Boolean})
const emit=defineEmits(['select'])
const companyChoices=computed(()=>props.statement.collection_company_choices===true)
const prompt=computed(()=>companyChoices.value?'请选择公司或个人收款信息':'请选择个人收款信息')
const personal=computed(()=>companyChoices.value||statementTaxLabel(props.statement)==='不含税')
const account=computed(()=>props.statement.personal_collection_account)
const visible=computed(()=>!(props.statement.hidden_columns||[]).includes('account_information')&&(personal.value||props.statement.private_settings_available!==false))
const options=ref([]),loading=ref(false),error=ref(''),choosing=ref(false)
let sequence=0,disposed=false
async function load(){const seq=++sequence;loading.value=true;error.value='';try{const data=await api.get('/finance/collection-accounts/statement-options',{params:companyChoices.value?{include_companies:true}:{}});if(!disposed&&seq===sequence)options.value=data.items}catch(e){if(seq===sequence)error.value=getLocalizedErrorMessage(e,'收款选项加载失败，请重新点击重试')}finally{if(seq===sequence)loading.value=false}}
function open(){if(!props.canChoose)return;choosing.value=true;void load()}
function select(value){const item=options.value.find(item=>item.id===value&&item.available);if(!item)return;emit('select',value,item);choosing.value=false}
watch(()=>props.statement.collection_account_choice,()=>{choosing.value=false})
onBeforeUnmount(()=>{disposed=true;sequence++})
</script>
<style scoped>
.statement-account{margin-top:20px}.statement-account h4{font-weight:700;margin:12px 0 6px}.statement-account p{margin:4px 0}.personal-account-prompt{padding:0;border:0;background:none;color:#f00;font:inherit;text-align:left;cursor:pointer}.personal-account-error{display:block;color:#f00;margin-top:6px}.personal-payment-image{display:block;max-width:200px;max-height:180px;object-fit:contain}
</style>
