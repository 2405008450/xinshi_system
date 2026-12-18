<template>
  <el-button link type="danger" :disabled="disabled || confirming" @click="remove">删除存储框</el-button>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessageBox } from 'element-plus'

const props = defineProps({ disabled:Boolean, multi:Boolean, cycle:Number })
const emit = defineEmits(['confirm'])
const confirming = ref(false)
async function remove() {
  if (confirming.value || props.disabled) return
  const target = props.cycle ? `第${props.cycle}轮` : '当前'
  const sync = props.multi ? '本次合开的所有结算单元将同步删除。' : ''
  confirming.value = true
  try {
    await ElMessageBox.confirm(
      `删除${target}发票存储框内的文件及备注？${sync}开票状态保持不变，原内容、操作人及时间保留在记录中。`,
      '删除发票存储框', { type:'warning', confirmButtonText:'确认删除', cancelButtonText:'取消' }
    )
  } catch { return }
  finally { confirming.value = false }
  if (!props.disabled) emit('confirm')
}
</script>
