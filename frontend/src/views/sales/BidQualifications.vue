<template>
  <section aria-label="所需资质">
    <header>
      <h3><button class="qualification-toggle" type="button" :aria-expanded="expanded" @click="expanded=!expanded">{{ expanded ? '▾' : '▸' }} 所需资质</button></h3>
      <FinanceWorkReportEntry v-if="expanded" />
      <el-button v-if="expanded && canEdit" type="primary" :disabled="!!form" @click="start()">新增资质</el-button>
    </header>
    <div v-show="expanded">
    <div class="query">
      <el-input v-model="keyword" clearable maxlength="200" placeholder="搜索资质名称、需求场景、安排人、实施人或填写人"
        @input="schedule" @keyup.enter="query()" />
      <el-button type="primary" @click="query()">查询</el-button>
      <el-button @click="reset">重置</el-button>
    </div>
    <AppForm v-if="form" ref="editor" :model="form" :rules="rules" label-position="top" :disabled="saving">
      <h4>{{ original ? '编辑资质' : '新增资质' }}</h4>
      <div class="fields">
        <el-form-item label="资质名称" prop="name">
          <el-input v-model="form.name" maxlength="200" placeholder="请输入资质名称" />
        </el-form-item>
        <el-form-item label="需求场景" prop="scenario">
          <el-select v-model="form.scenario" placeholder="请选择需求场景">
            <el-option v-for="value in scenarios" :key="value" :value="value"
              :label="value === '其他' ? '其他（自定义）' : value" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.scenario === '其他'" label="自定义需求场景" prop="custom_scenario">
          <el-input v-model="form.custom_scenario" maxlength="100" placeholder="请输入需求场景" />
        </el-form-item>
        <el-form-item label="安排人" prop="arranger_id">
          <QualificationPerson v-model="form.arranger_id" :initial-name="original?.arranger" />
        </el-form-item>
        <el-form-item label="实施人" prop="implementer_ids">
          <QualificationPerson v-model="form.implementer_ids" multiple :initial-people="original?.implementers || []" />
        </el-form-item>
        <el-form-item label="预定完成日期" prop="planned_on">
          <el-date-picker v-model="form.planned_on" type="date" value-format="YYYY-MM-DD" placeholder="选择预定完成日期" />
        </el-form-item>
        <el-form-item label="实际完成日期" prop="completed_on">
          <el-date-picker v-model="form.completed_on" type="date" value-format="YYYY-MM-DD" placeholder="选择实际完成日期" />
        </el-form-item>
      </div>
      <div class="actions">
        <span>填写人 {{ original?.creator || currentName }}　填写日期 {{ original?.filled_on || today() }}</span>
        <el-button @click="form = null">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </div>
    </AppForm>
    <el-alert v-if="failed" type="error" title="资质查询失败，请重新查询" :closable="false" />
    <el-table v-loading="loading" :data="rows" row-key="id" border empty-text="暂无匹配的资质">
      <el-table-column prop="name" label="资质名称" min-width="176" show-overflow-tooltip />
      <el-table-column label="需求场景" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">{{ row.custom_scenario || row.scenario }}</template>
      </el-table-column>
      <el-table-column label="详情" width="110">
        <template #default="{row}"><el-button type="primary" link @click="openDetails(row)">{{ canEdit ? '查看／编辑' : '查看详情' }}</el-button></template>
      </el-table-column>
      <el-table-column v-for="[key, label] in columns" :key="key" :label="label" :min-width="key.endsWith('_on') ? 126 : 96" show-overflow-tooltip>
        <template #default="{ row }">{{ row[key] || '-' }}</template>
      </el-table-column>
      <el-table-column v-if="canEdit" label="操作" fixed="right" width="80">
        <template #default="{ row }"><el-button type="primary" link :disabled="!!form" @click="start(row)">编辑</el-button></template>
      </el-table-column>
    </el-table>
    <el-pagination :current-page="page" v-model:page-size="pageSize" :page-sizes="[10, 20, 50]" :total="total" layout="total, sizes, prev, pager, next"
      :pager-count="5" @current-change="query" @size-change="query()" />
    </div>
    <DraggableFormDialog v-model="detailsVisible" title="资质详情" width="min(760px, calc(100vw - 32px))" top="5vh" :close-on-click-modal="false" :before-close="done=>{if(!detailsSaving)done()}">
      <p>{{ detailsRow?.name }}</p>
      <AppForm ref="detailsEditor" :model="detailsDraft" label-position="top" :disabled="detailsSaving">
        <el-form-item label="详情" prop="details"><el-input v-model="detailsDraft.details" type="textarea" :rows="10" maxlength="100000" show-word-limit :readonly="!canEdit" /></el-form-item>
      </AppForm>
      <template #footer><el-button :disabled="detailsSaving" @click="detailsVisible=false">取消</el-button><el-button v-if="canEdit" type="primary" :loading="detailsSaving" @click="saveDetails">保存</el-button></template>
    </DraggableFormDialog>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import api from '@/api'
import { hasPermission } from '@/utils/permission'
import { businessDateTimeInputValue } from '@/utils/dateTime'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import AppForm from '@/components/common/AppForm.vue'
import FinanceWorkReportEntry from '@/components/common/FinanceWorkReportEntry.vue'
import QualificationPerson from './QualificationPerson.vue'

const expanded = ref(false)
const detailsVisible=ref(false),detailsRow=ref(null),detailsDraft=ref({details:''}),detailsSaving=ref(false),detailsEditor=ref()
function openDetails(row){detailsRow.value=row;detailsDraft.value={details:row.details||''};detailsVisible.value=true}
async function saveDetails(){
  if(detailsSaving.value || !detailsRow.value)return
  detailsSaving.value=true
  try {const saved=await api.put(`${url}/${detailsRow.value.id}/details`,{details:detailsDraft.value.details,version:detailsRow.value.version});Object.assign(detailsRow.value,saved);detailsVisible.value=false;ElMessage.success('详情已保存')}
  catch(error){ElMessage.error(getLocalizedErrorMessage(error,'详情保存失败'))}
  finally{detailsSaving.value=false}
}

const url = '/bid-qualifications'
const scenarios = ['翻译', '翻译技术', '通用技术', 'AI技术', '其他']
const columns = [['arranger', '安排人'], ['implementer', '实施人'], ['planned_on', '预定完成日期'],
  ['completed_on', '实际完成日期'], ['creator', '填写人'], ['filled_on', '填写日期']]
const canEdit = computed(() => hasPermission('projects:write'))
const currentName = localStorage.getItem('user_full_name') || localStorage.getItem('user_name') || '保存后自动生成'
const today = () => businessDateTimeInputValue().slice(0, 10)
const form = ref(null), original = ref(null), editor = ref(), saving = ref(false)
const rules = {
  name: [{ required: true, whitespace: true, message: '请填写资质名称', trigger: 'blur' }],
  scenario: [{ required: true, message: '请选择需求场景', trigger: 'change' }],
  custom_scenario: [{ required: true, whitespace: true, message: '请填写自定义需求场景', trigger: 'blur' }]
}
const pageSize = ref(20)
const keyword = ref(''), page = ref(1), total = ref(0), rows = ref([])
const loading = ref(false), failed = ref(false)
let timer, controller, sequence = 0

function cancelQuery() {
  clearTimeout(timer)
  sequence++
  controller?.abort()
}
function schedule(value) {
  cancelQuery()
  if (!value.trim()) query()
  else timer = setTimeout(() => query(), 400)
}
function reset() {
  keyword.value = ''
  query()
}
let loaded = false
async function query(nextPage = 1) {
  cancelQuery()
  const request = sequence
  controller = new AbortController()
  loading.value = true
  failed.value = false
  try {
    const params = { keyword: keyword.value.trim(), page: nextPage, size: pageSize.value }
    const result = await api.get(url, { params, signal: controller.signal })
    if (request !== sequence) return
    loaded = true
    rows.value = result.items
    total.value = result.total
    page.value = nextPage
  } catch {
    if (request === sequence) failed.value = true
  } finally {
    if (request === sequence) loading.value = false
  }
}
function start(row) {
  original.value = row
  form.value = {
    name: row?.name || '', scenario: row?.scenario || '', custom_scenario: row?.custom_scenario || '',
    arranger_id: row?.arranger_id || null, implementer_ids: row?.implementer_ids || (row?.implementer_id ? [row.implementer_id] : []),
    planned_on: row?.planned_on || null, completed_on: row?.completed_on || null
  }
}
async function save() {
  if (saving.value) return
  try { if (!await editor.value.validate()) return }
  catch (error) { if(error instanceof Error) ElMessage.error(getLocalizedErrorMessage(error,'请检查必填字段')); return }
  saving.value = true
  try {
    const data = { ...form.value, custom_scenario: form.value.scenario === '其他' ? form.value.custom_scenario : null }
    const row = original.value
    if (row) await api.put(url + '/' + row.id, { ...data, version: row.version })
    else await api.post(url, data)
    form.value = null
    ElMessage.success('资质已保存')
    query(row ? page.value : 1)
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, '资质保存失败'))
  } finally {
    saving.value = false
  }
}
watch(expanded, value => { if(value&&!loading.value&&(!loaded||failed.value))query(page.value) })
onBeforeUnmount(cancelQuery)
</script>

<style scoped>
.qualification-toggle{border:0;background:transparent;padding:0;color:inherit;font:inherit;cursor:pointer}
header, .query, .actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 16px; }
h3, h4 { margin: 0 auto 0 0; font-size: 16px; }
h4 { margin-bottom: 12px; font-size: 14px; }
.query .el-input { flex: 1; min-width: min(250px, 100%); max-width: 500px; }
.el-button + .el-button { margin-left: 0; }
.fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%), 1fr)); gap: 0 16px; }
.fields :deep(.el-date-editor) { width: 100%; }
.actions span { margin-right: auto; color: var(--el-text-color-regular); font-size: 13px; }
.el-pagination { margin-top: 12px; overflow-x: auto; }
</style>
