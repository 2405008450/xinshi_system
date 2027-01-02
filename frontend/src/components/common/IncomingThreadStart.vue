<template>
  <el-popover :title="assigned?'邀请同事核对':'通知客户主负责人'" ref="pop" trigger="click" placement="left" :width="420" :popper-style="{maxWidth:'calc(100vw - 32px)'}" @show="load">
    <template #reference>
      <span class="thread-trigger">
        <el-button v-if="assigned" link type="primary">{{row.thread_ref?'补充通知':'创建子会话'}}</el-button>
        <el-tooltip v-else :content="threadLabel" placement="top" :show-after="250">
          <el-button link type="primary" :aria-label="threadLabel"><el-icon :size="18"><ChatDotRound/></el-icon></el-button>
        </el-tooltip>
      </span>
    </template>
    <div class="start" v-loading="loading">
      <b>内部财务群 · 进账子会话</b>
      <div>{{row.payer||'户名待核实'}} · {{row.at?.slice(0,10)}} · {{row.currency||'CNY'}} {{row.amount||row.possible_income||row.unverified_amount||'金额待核实'}}</div>
      <div>{{row.transaction_no?'流水截图 · 第'+row.transaction_no+'笔':'流水截图 · 笔次待核实'}}</div>
      <el-alert v-if="error" :title="error" type="error" :closable="false"/>
      <template v-else-if="options">
        <template v-if="options.existing_message">
          <el-button link type="primary" @click="open({room:options.room,message:options.existing_message})">打开子会话</el-button>
          <div v-if="options.auto_names.length">已自动通知 {{options.auto_names.join('、')}}。补充通知默认排除这些人，仍可单独选择。</div>
        </template>
        <div v-if="options.candidate_names">候选客户（待核实） · {{options.candidate_names.join('、')||'暂无候选'}}。请手动选择通知对象。</div>
        <el-select :teleported="false" :model-value="owners" multiple filterable collapse-tags collapse-tags-tooltip :multiple-limit="20" @update:model-value="choose" :placeholder="assigned?'@客户部或销售部同事（可多选）':'@客户主负责人（可多选）'">
          <el-option value="all" :label="options.auto_names?.length?'其余人员（销售部+客户部）':'全体（销售部+客户部）'" :disabled="!options.all_staff?.length"/>
          <el-option v-for="p in options.people" :key="p.id" :value="p.id" :label="p.name+(p.member?'':'（未入群）')"/>
        </el-select>
        <div v-if="allStaff">将 @ 销售部和客户部共 {{options.all_staff.length}} 人</div>
        <el-button link type="primary" :disabled="!!text" @click="fillDefault">填入默认说明</el-button>
        <el-input ref="editor" v-model="text" type="textarea" maxlength="1000" :rows="3" :placeholder="defaultText"/>
        <div>请在该子会话中沟通。行政与财务部全体默认加入群和本子会话，不单独 @。群成员可查看讨论、核对结果和完整流水截图（含其他行），截图仅供查看。</div>
        <el-checkbox v-model="notify">同时给所选人员发送铃铛通知</el-checkbox>
        <el-alert v-if="invites.length" type="warning" :closable="false" :title="invites.join('、')+' 尚未入群。邀请后可查看群内历史消息。'"/>
        <el-button type="primary" :loading="saving" :disabled="!owners.length" @click="start">{{invites.length?'邀请入群并':''}}{{(options.existing_message||row.thread_ref)?'在原子会话中补充通知':'发送 @ 并创建子会话'}}</el-button>
      </template>
    </div>
  </el-popover>
</template>
<script setup>
import {ref,computed,nextTick} from 'vue'
import {ChatDotRound} from '@element-plus/icons-vue'
import {ElMessageBox} from 'element-plus'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({row:Object,assigned:Boolean})
const threadLabel=computed(()=>props.row.delivery?.thread_ref?(props.row.delivery.thread_scope==='top3'?'补充通知或打开子会话':'打开子会话'):'@主负责人并创建子会话')
const emit=defineEmits(['sent','open-thread'])
const pop=ref(),owners=ref([]),text=ref(''),notify=ref(true),options=ref(),loading=ref(false),saving=ref(false),error=ref('')
const editor=ref()
const defaultText='请协助确认这笔进账归属。'
async function fillDefault(){
  text.value=defaultText
  await nextTick()
  editor.value?.$el?.querySelector('textarea')?.select()
}
const allStaff=computed(()=>owners.value.includes('all'))
function choose(ids){
  owners.value=ids.at(-1)==='all'?['all']:ids.filter(id=>id!=='all')
}
const invites=computed(()=>{
  if(!options.value)return []
  const selected=allStaff.value?options.value.all_staff:options.value.people.filter(p=>owners.value.includes(p.id))
  const people=[...selected,...(options.value.administration||[])]
  return [...(options.value.join_self?['本人']:[]),...new Map(people.filter(p=>!p.member).map(p=>[p.id,p.name])).values()]
})
const params=()=>({uid:props.row.receipt,image:props.row.image,line:props.row.line,token:props.row.assignment_token,assigned:props.assigned})
function open(result){
  pop.value?.hide()
  emit('open-thread',{...result,uid:props.row.receipt})
}
async function load(){
  loading.value=true
  options.value=null
  error.value=''
  try{
    const data=await api.get('/incoming-threads/options',{params:params()})
    if(data.message)return open(data)
    options.value=data
    owners.value=data.suggested.slice(0,20)
  }catch(e){error.value=getLocalizedErrorMessage(e,'读取客户主负责人失败')}
  finally{loading.value=false}
}
async function start(){
  saving.value=true
  try{
    if(invites.value.length)await ElMessageBox.confirm('将邀请 '+invites.value.join('、')+' 加入内部财务群，可查看群内历史消息。确认邀请并发送？','确认邀请')
    const result=await api.post('/incoming-threads/start',{...params(),room:options.value.room,all_staff:allStaff.value,owners:allStaff.value?[]:owners.value,text:text.value,notify:notify.value,invite:!!invites.value.length},{retry:false})
    open(result)
    emit('sent')
  }catch(e){if(e!=='cancel'&&e!=='close')error.value=getLocalizedErrorMessage(e,'发起子会话失败')}
  finally{saving.value=false}
}
</script>
<style scoped>.thread-trigger{display:inline-flex}.start{display:grid;gap:10px;max-height:65vh;overflow:auto;overflow-wrap:anywhere}</style>
