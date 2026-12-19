<template>
  <section class="customer-contracts" data-auto-draft="off" data-dialog-field-search-label="客户合同" data-dialog-field-search-aliases="合同路径 合同文件">
    <div class="contract-toolbar">
      <el-radio-group :model-value="module" aria-label="合同项目类型" @update:model-value="switchModule">
        <el-radio-button v-for="(label,key) in financeAmountModules" :key="key" :value="key">{{ label }}</el-radio-button>
      </el-radio-group>
      <el-button :disabled="busy" @click="reload">刷新</el-button>
    </div>
    <el-card shadow="never" v-loading="loading">
      <template #header>
        <div class="contract-toolbar">
          <strong>{{ label }}通用合同</strong>
          <el-button v-if="canWrite" type="primary" :disabled="busy || !!error || !dirty" :loading="saving" @click="save">保存合同</el-button>
        </div>
      </template>
      <el-alert v-if="error" type="error" :closable="false" :title="error" />
      <template v-else>
        <p class="contract-tip">{{ module === 'interpretation'
          ? '新增口译项目时自动带入文件。合同路径需在确认签署后点击带入。'
          : '新增' + label + '项目时，选择该客户会自动带入这里保存的合同路径和文件。' }}修改通用合同不会更改已保存的项目。</p>
        <div class="contract-line" :data-dialog-field-search-label="label+'合同路径'">
          <span>合同路径</span>
          <ContractPathInput v-model="path" :readonly="!canWrite" :disabled="busy" />
        </div>
        <div class="contract-line" :data-dialog-field-search-label="label+'合同文件'">
          <span>合同文件</span>
          <ContractFiles :key="clientId+':'+module" v-model="files" :readonly="!canWrite" :disabled="saving || loading" @uploading-change="uploading=$event" />
        </div>
      </template>
    </el-card>
    <el-card v-if="canReadProjects" shadow="never">
      <template #header><strong>{{ label }}项目合同（{{ total }}）</strong></template>
      <el-alert v-if="listError" type="error" :title="listError" :closable="false" />
      <el-table v-else v-loading="listing" :data="orders" row-key="id" empty-text="暂无已填写合同路径或上传合同文件的项目">
        <el-table-column label="订单号 / 项目名称" min-width="185">
          <template #default="{row}">
            <strong>{{ row.order_no }}</strong>
            <div>{{ row.project_name }}</div>
            <small v-if="row.sub_client">子客户 · {{ row.sub_client }}</small>
          </template>
        </el-table-column>
        <el-table-column label="合同路径" min-width="220">
          <template #default="{row}"><ContractPathInput readonly :model-value="row.path" /></template>
        </el-table-column>
        <el-table-column label="合同文件" min-width="240">
          <template #default="{row}"><ContractFiles readonly :model-value="row.files" /></template>
        </el-table-column>
        <el-table-column v-if="canWrite" label="操作" width="136" fixed="right">
          <template #default="{row}">
            <el-button type="primary" link :disabled="busy || !!error" @click="adopt(row)">用作通用合同</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination v-if="total>10" v-model:current-page="page" v-model:page-size="size"
        layout="total, sizes, prev, pager, next" :total="total" :page-sizes="[10,20,50]" @change="loadProjects" />
    </el-card>
  </section>
</template>

<script setup>
import { ref, computed, onBeforeUnmount, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { financeAmountModules } from '@/utils/financeAmountDisplay'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { hasPermission } from '@/utils/permission'
import { readCustomerContract, readProjectContracts, saveCustomerContract } from '@/api/customerContracts'
import ContractFiles from './ContractFiles.vue'
import ContractPathInput from './ContractPathInput.vue'

const props = defineProps({clientId: {type:[String,Number],required:true}, canWrite:Boolean})
const canReadProjects = hasPermission('projects:read')
const module = ref('translation')
const label = computed(() => financeAmountModules[module.value])
const path = ref(''), files = ref([]), original = ref(null)
const loading = ref(false), saving = ref(false), uploading = ref(false), listing = ref(false)
const busy = computed(() => loading.value || uploading.value || saving.value)
const dirty = computed(() => original.value && (path.value !== original.value.path ||
  JSON.stringify(files.value) !== JSON.stringify(original.value.files)))
const error = ref(''), listError = ref('')
const orders = ref([]), total = ref(0), page = ref(1), size = ref(10)
let request, listRequest

function assign(data) {
  path.value = data.path || ''
  files.value = [...(data.files || [])]
}
async function loadProjects() {
  if (!canReadProjects) return
  listRequest?.abort()
  const controller = listRequest = new AbortController()
  listing.value = true
  listError.value = ''
  try {
    const data = await readProjectContracts(props.clientId, module.value, {page:page.value,page_size:size.value}, controller.signal)
    if (!controller.signal.aborted) {
      orders.value = data.items
      total.value = data.total
    }
  } catch (err) {
    if (!controller.signal.aborted) listError.value = getLocalizedErrorMessage(err, '项目合同加载失败')
  } finally {
    if (!controller.signal.aborted) listing.value = false
  }
}
async function load() {
  request?.abort()
  const controller = request = new AbortController()
  page.value = 1
  orders.value = []
  total.value = 0
  void loadProjects()
  loading.value = true
  error.value = ''
  original.value = null
  assign({})
  try {
    const data = await readCustomerContract(props.clientId, module.value, controller.signal)
    if (!controller.signal.aborted) {
      original.value = data
      assign(data)
    }
  } catch (err) {
    if (!controller.signal.aborted) error.value = getLocalizedErrorMessage(err, '客户合同加载失败')
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}
async function canLeave() {
  if (saving.value || uploading.value) {
    ElMessage.warning('请等待合同上传或保存完成')
    return false
  }
  if (!dirty.value) return true
  try {
    await ElMessageBox.confirm('通用合同尚未保存，是否放弃本次修改？', '合同未保存',
      {confirmButtonText:'放弃修改',cancelButtonText:'继续编辑',type:'warning'})
    return true
  } catch { return false }
}
async function switchModule(key) {
  if (key !== module.value && await canLeave()) module.value = key
}
async function reload() {
  if (await canLeave()) await load()
}
async function adopt(row) {
  if (!await canLeave()) return
  assign(row)
  ElMessage.info('已带入所选项目合同，核对后请点击「保存合同」')
}
async function save() {
  if (saving.value || uploading.value) {
    ElMessage.warning('请等待合同上传或保存完成')
    return false
  }
  if (!props.canWrite || !dirty.value) return true
  saving.value = true
  try {
    const data = await saveCustomerContract(props.clientId, module.value, {
      path: path.value, files: files.value, revision: original.value.revision,
    })
    original.value = data
    assign(data)
    ElMessage.success(label.value+'通用合同已保存')
    return true
  } catch (err) {
    ElMessage.error(getLocalizedErrorMessage(err, '合同保存失败'))
    return false
  } finally {
    saving.value = false
  }
}
watch([() => props.clientId, module], load, {immediate:true})
onBeforeUnmount(() => { request?.abort(); listRequest?.abort() })
defineExpose({save,canLeave})
</script>

<style scoped>
.customer-contracts {display:grid;gap:14px;min-width:0;grid-template-columns:minmax(0,1fr)}
.contract-toolbar {display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}
.contract-tip {margin:0 0 14px;color:var(--el-text-color-secondary);font-size:13px;line-height:1.6}
.contract-line {display:grid;grid-template-columns:76px minmax(0,1fr);gap:8px;margin-top:12px;align-items:start}
.contract-line > span {line-height:30px}
.customer-contracts :deep(.cell) {overflow-wrap:anywhere}
@media (max-width:640px) {
  .contract-line {grid-template-columns:minmax(0,1fr);gap:2px}
  .contract-toolbar :deep(.el-radio-button__inner) {padding:8px 10px}
}
</style>
