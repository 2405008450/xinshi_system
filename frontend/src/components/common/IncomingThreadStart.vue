<template>
  <el-popover title="通知客户主负责人" ref="pop" trigger="click" placement="left" :width="420" :popper-style="{maxWidth:'calc(100vw - 32px)'}" @show="load">
    <template #reference><el-button link type="primary">{{row.delivery?.thread_ref?'打开子会话':'@主负责人 · 子会话'}}</el-button></template>
    <div class="start" v-loading="loading">
      <b>内部财务群 · 进账子会话</b>
      <div>{{row.payer||'户名待核实'}} · {{row.at?.slice(0,10)}} · {{row.currency||'CNY'}} {{row.amount||row.possible_income||row.unverified_amount||'金额待核实'}}</div>
      <el-alert v-if="error" :title="error" type="error" :closable="false"/>
      <template v-else-if="options">
        <el-select :teleported="false" v-model="owners" multiple filterable :multiple-limit="20" placeholder="@客户主负责人（可多选）">
          <el-option v-for="p in options.people" :key="p.id" :value="p.id" :label="p.name+(p.member?'':'（未入群）')"/>
        </el-select>
        <el-input v-model="text" type="textarea" maxlength="1000" :rows="3" placeholder="请协助确认这笔进账归属"/>
        <div>请在该子会话窗口沟通。群成员可查看此流水及讨论。</div>
        <el-checkbox v-model="notify">同时给所选人员发送铃铛通知</el-checkbox>
        <el-alert v-if="invites.length" type="warning" :closable="false" :title="invites.join('、')+' 尚未入群。邀请后可查看群内历史消息。'"/>
        <el-button type="primary" :loading="saving" :disabled="!owners.length" @click="start">{{invites.length?'邀请入群并':''}}发送 @ 并打开子会话</el-button>
      </template>
    </div>
  </el-popover>
</template>
<script setup>
import {ref,computed} from 'vue'
import {ElMessageBox} from 'element-plus'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {openFinanceThread} from '@/utils/financeThreads'
const props=defineProps({row:Object})
const emit=defineEmits(['sent'])
const pop=ref(),owners=ref([]),text=ref(''),notify=ref(true),options=ref(),loading=ref(false),saving=ref(false),error=ref('')
const invites=computed(()=>options.value?.people?.filter(p=>!p.member&&owners.value.includes(p.id)).map(p=>p.name)||[])
const params=()=>({uid:props.row.receipt,image:props.row.image,line:props.row.line,token:props.row.assignment_token})
async function open(result){await openFinanceThread(result);pop.value?.hide()}
async function load(){
  loading.value=true
  error.value=''
  try{
    const data=await api.get('/incoming-threads/options',{params:params()})
    if(data.message)return await open(data)
    options.value=data
    owners.value=data.suggested.slice(0,20)
  }catch(e){error.value=getLocalizedErrorMessage(e,'读取客户主负责人失败')}
  finally{loading.value=false}
}
async function start(){
  saving.value=true
  try{
    if(invites.value.length)await ElMessageBox.confirm('将邀请 '+invites.value.join('、')+' 加入内部财务群，可查看群内历史消息。确认邀请并发送？','确认邀请')
    const result=await api.post('/incoming-threads/start',{...params(),room:options.value.room,owners:owners.value,text:text.value,notify:notify.value,invite:!!invites.value.length},{retry:false})
    await open(result)
    emit('sent')
  }catch(e){if(e!=='cancel'&&e!=='close')error.value=getLocalizedErrorMessage(e,'发起子会话失败')}
  finally{saving.value=false}
}
</script>
<style scoped>.start{display:grid;gap:10px;max-height:65vh;overflow:auto;overflow-wrap:anywhere}</style>
