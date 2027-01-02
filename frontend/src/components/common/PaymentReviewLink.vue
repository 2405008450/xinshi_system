<template>
  <button v-for="field in links" :key="field.id+field.path" type="button" class="review-flag"
    :title="field.label+' · 点击对照原图'" @click.stop.prevent="reader.openReview(field)">
    {{field.screen?'状态栏时间 · ':''}}待复核{{links.length>1?'（'+field.label+'）':''}}
  </button>
  <el-popover v-if="change" trigger="click" placement="bottom" :width="310" :title="change.label+'已覆盖'">
    <template #reference><button type="button" class="review-flag" @click.stop>已覆盖</button></template>
    <div class="change-value">覆盖前　{{change.before}}</div>
    <div class="change-value">提取后　{{change.after}}</div>
    <el-button type="primary" size="small" @click.stop="reader.restoreField(change)">恢复覆盖前的值</el-button>
  </el-popover>
</template>
<script setup>
import {computed} from 'vue'
const props=defineProps({reader:Object,kind:String})
const change=computed(()=>props.reader?.overwrites?.find(c=>c.kind===props.kind))
const keys={
  time:['transaction_time','timestamp'],date:['transaction_date','timestamp'],
  amount:['payer.amount','transaction_amount','payer.currency','currency'],
  account:['payee.account_name','payee.account_number','payee.bank_name'],
  payer:['payer.account_number','payer.account_name']
}
const links=computed(()=>{
  const fields=props.reader?.reviews||[]
  return fields.filter(f=>keys[props.kind].includes(f.key))
})
</script>
<style scoped>
.change-value{overflow-wrap:anywhere;padding-bottom:10px}
.review-flag{font:inherit;font-size:13px;font-weight:600;border:0;background:transparent;color:#b42318;cursor:pointer;text-decoration:underline;text-underline-offset:3px;padding:2px 4px;line-height:1.45}
</style>
