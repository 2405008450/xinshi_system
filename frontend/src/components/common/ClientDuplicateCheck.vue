<template>
  <section v-if="matches?.items?.length" class="client-duplicate-check" aria-live="polite">
    <header>
      <strong>{{ matches.exact_count ? '已有 ' + matches.exact_count + ' 份同名档案' : '发现相似客户' }}</strong>
      <span v-if="matches.total > matches.items.length">显示前 {{ matches.items.length }} 份，共 {{ matches.total }} 份</span>
    </header>
    <ClientDuplicateCandidates :items="matches.items" :reuse="reuse" @select="select" />
  </section>
  <div v-else-if="failed" class="duplicate-error" role="status">
    暂时无法查询相似客户，保存时仍会检查同名档案。
    <el-button link type="primary" @click="refresh">重试</el-button>
  </div>

  <DraggableFormDialog v-if="confirmation" :model-value="true" title="发现同名客户"
    class="client-duplicate-confirm" width="min(680px, calc(100vw - 32px))" top="8vh"
    append-to-body :close-on-click-modal="false" help-scope="local" @update:model-value="answer(false)">
    <template #usage>
      请根据编号、全称和联系人核对同名档案。{{ reuse ? '如为同一客户，点击「选用此客户」即可关联。' : '可另打开已有档案核实，当前输入会保留。' }}
      确认属于不同客户时才继续保存。
    </template>
    <p class="duplicate-message">
      已有 {{ confirmation.exact_count }} 份档案与当前客户的全称或简称相同。
      {{ reuse ? '如为同一客户，请直接选用。' : '可打开已有档案核对，当前输入会保留。' }}
    </p>
    <ClientDuplicateCandidates :items="exactItems" :reuse="reuse" @select="select" />
    <p v-if="confirmation.exact_count > exactItems.length">此处仅显示前 {{ exactItems.length }} 份同名档案。</p>
    <template #footer>
      <el-button @click="answer(false)">返回核对</el-button>
      <el-button type="warning" @click="answer(true)">{{ model.id ? '确认不同客户，继续保存' : '确认不同客户，继续新增' }}</el-button>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { getClientDuplicates } from '@/api/clients'
import { getRawErrorDetail } from '@/utils/errorMessages'
import ClientDuplicateCandidates from './ClientDuplicateCandidates.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'

const props = defineProps({ model: {type:Object, required:true}, reuse:Boolean })
const emit = defineEmits(['select'])
const matches = ref(null)
const failed = ref(false)
const confirmation = ref(null)
const exactItems = computed(() => confirmation.value?.items.filter(row => row.exact) || [])
const identity = computed(() => ({
  client_name: props.model.client_name?.trim() || '',
  client_short_name: props.model.client_short_name?.trim() || '',
  contact_names: JSON.stringify((props.model.contact_names || []).map(name => name?.trim()).filter(Boolean)),
  exclude_id: props.model.id || undefined,
}))
// 父窗口每次打开或载入已转换的档案时，都会重新挂载并建立新的比对基准。
const original = props.model.id ? identity.value : null
const nameChanged = computed(() => !original || original.client_name !== identity.value.client_name ||
  original.client_short_name !== identity.value.client_short_name)
const signature = computed(() => JSON.stringify(identity.value))
let timer
let controller
let resolveConfirmation
let disposed = false

function answer(accepted) {
  const resolve = resolveConfirmation
  confirmation.value = null
  resolveConfirmation = null
  resolve?.(accepted)
}
function select(row) {
  answer(false)
  emit('select',row)
}
function invalidate() {
  clearTimeout(timer)
  controller?.abort()
  controller = null
}
async function refresh() {
  invalidate()
  const params = identity.value
  if (!params.client_name && !params.client_short_name && params.contact_names === '[]') return
  const request = controller = new AbortController()
  failed.value = false
  try {
    const result = await getClientDuplicates(params, request.signal)
    if (controller === request) matches.value = result
  } catch {
    if (controller === request) failed.value = true
  }
}
watch(signature, () => {
  invalidate()
  answer(false)
  matches.value = null
  failed.value = false
  if (nameChanged.value || original?.contact_names !== identity.value.contact_names) {
    timer = setTimeout(refresh, 400)
  }
}, { immediate:true })

// 服务端在写事务内再次查重。用户快速提交、查重预览失败或他人刚新建同名档案时，
// 按 409 返回的最新名单确认，确认值仅供本次写入，不保存到草稿。
async function save(write) {
  const key = signature.value
  let result = nameChanged.value ? matches.value : null
  while (!disposed && key === signature.value) {
    let token
    if (result?.exact_count) {
      const accepted = await new Promise(resolve => {
        resolveConfirmation = resolve
        confirmation.value = result
      })
      if (!accepted || disposed || key !== signature.value) return null
      token = result.confirmation
    }
    try {
      return await write(token)
    } catch (error) {
      const conflict = getRawErrorDetail(error)
      if (conflict?.code !== 'client_duplicate' || !conflict.confirmation || conflict.confirmation === token) throw error
      if (disposed || key !== signature.value) return null
      invalidate()
      failed.value = false
      result = matches.value = conflict
    }
  }
  return null
}
onBeforeUnmount(() => {
  disposed = true
  invalidate()
  answer(false)
})
defineExpose({ save, refresh })
</script>

<style scoped>
.client-duplicate-check { background:var(--el-color-warning-light-9); border:1px solid var(--el-color-warning-light-7); border-radius:8px; padding:8px 14px 2px; margin-bottom:16px; text-align:left }
.client-duplicate-check header { display:flex; justify-content:space-between; flex-wrap:wrap; gap:6px; padding-bottom:8px; font-size:14px }
.client-duplicate-check header strong, .duplicate-error { color:var(--el-color-warning-dark-2) }
.client-duplicate-check .duplicate-candidates { max-height:min(230px,32vh); overflow:auto }
.duplicate-message { margin:0 0 12px; line-height:1.7 }
:global(.client-duplicate-confirm.el-dialog) { display:flex; flex-direction:column; max-width:calc(100vw - 32px) !important; max-height:90vh; overflow:hidden }
:global(.client-duplicate-confirm > .el-dialog__body) { flex:1; min-height:0; overflow-y:auto }
:global(.client-duplicate-confirm > .el-dialog__header), :global(.client-duplicate-confirm > .el-dialog__footer) { flex:none }
:global(.client-duplicate-confirm > .el-dialog__footer) { display:flex; justify-content:flex-end; flex-wrap:wrap; gap:8px }
</style>
