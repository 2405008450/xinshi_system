<template>
  <el-empty v-if="!clientId" description="请先保存客户档案，再进行客户转换。" />
  <section v-else v-loading="loading" class="client-conversions">
    <header>
      <strong>客户转换</strong>
      <span v-if="current">{{ current.client_short_name }} · {{ current.customer_type || '未填写客户类型' }}</span>
      <el-button link type="primary" :disabled="busy" @click="load">刷新</el-button>
    </header>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <template v-if="current">
      <el-alert v-if="warning" :title="warning" type="warning" :closable="false" />
      <div class="choices">
        <section v-for="(mode,key) in modes" :key="key" class="choice">
          <el-button type="primary" plain :disabled="busy || !allowed(key)" @click="open(key)">{{ mode.label }}</el-button>
          <details>
            <summary>{{ mode.label }}使用提示</summary>
            <p>{{ mode.help }}</p>
            <p>{{ adjustmentTip }}</p>
          </details>
        </section>
      </div>
      <p v-if="current.customer_type && current.customer_type!=='个人客户' && !current.contact_people.length" class="muted">
        如需转为个人客户，请先在基本信息中登记该联系人并保存。
      </p>
      <header>
        <strong>转换记录</strong>
        <span class="muted">点击转换前后的简称可查看当时的档案。</span>
        <el-button :disabled="!canWrite || !latest?.can_adjust || busy || stale" :loading="adjusting"
          @click="adjust">调整过往记录</el-button>
      </header>
      <p v-if="latest" class="muted">
        {{ latest.adjustment ? '最新转换已调整过往记录。' : latest.can_adjust
          ? '可按最新转换「' + latest.before + ' → ' + latest.after + '」调整过往记录。调整时仅在最新创建的关联会话中 @所有人 一次。'
          : '当前简称或类型与最新转换记录不符，已暂停调整。' }}
      </p>
      <el-table :data="state.items" border empty-text="暂无客户转换记录" row-key="id">
        <el-table-column label="转换时间" width="152">
          <template #default="{row}">{{ formatBusinessDateTime(row.occurred_at) }}</template>
        </el-table-column>
        <el-table-column label="转换方式" width="102">
          <template #default="{row}">{{ modes[row.direction]?.label }}</template>
        </el-table-column>
        <el-table-column v-for="(title,side) in sides" :key="side" :label="title" min-width="100">
          <template #default="{row}">
            <el-popover trigger="click" placement="left" :width="760" :title="title+'客户详情'"
              :popper-style="{maxWidth:'calc(100vw - 32px)'}" @show="showDetail(row)">
              <template #reference><el-button link type="primary">{{ row[side] || '查看详情' }}</el-button></template>
              <div class="conversion-detail" v-loading="!details[row.id] && !detailError">
                <el-alert v-if="!details[row.id] && detailError" :title="detailError" type="error" :closable="false" />
                <el-descriptions v-if="details[row.id]" :column="2" border size="small">
                  <el-descriptions-item v-for="(label,field) in profileFields" :key="field" :label="label">
                    {{ details[row.id][side][field] || '-' }}
                  </el-descriptions-item>
                  <el-descriptions-item v-for="(person,i) in details[row.id][side].contact_people"
                    :key="i" :label="'联系人 '+(i+1)" :span="2">
                    <strong>{{ person.name }}</strong>
                    <div v-for="(label,field) in personFields" :key="field">
                      <span v-if="person[field]">{{ label }}　{{ person[field] }}</span>
                    </div>
                  </el-descriptions-item>
                </el-descriptions>
              </div>
            </el-popover>
          </template>
        </el-table-column>
        <el-table-column label="操作人" prop="actor_name" min-width="84" />
        <el-table-column label="转换原因" min-width="118">
          <template #default="{row}">{{ row.reason || '-' }}</template>
        </el-table-column>
        <el-table-column label="过往记录" min-width="180">
          <template #default="{row}">
            <template v-if="row.adjustment">
              <div>{{ row.adjustment.actor_name }} · {{ formatBusinessDateTime(row.adjustment.occurred_at) }}</div>
              <div>更新 {{ totalChanges(row.adjustment) }} 条业务记录，关联 {{ row.adjustment.chat_count }} 个会话</div>
              <div>{{ row.adjustment.notified_chat_id ? '已在最新会话通知所有人' : '无可通知的会话' }}</div>
            </template>
            <span v-else>{{ row.can_adjust ? '待调整' : '已由后续变更取代' }}</span>
          </template>
        </el-table-column>
      </el-table>
    </template>
    <ClientConversionForm v-if="editing" v-model="editing" :state="state" :path="path" :direction="direction"
      :title="modes[direction].label" @saved="saved" />
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '@/api'
import { formatBusinessDateTime } from '@/utils/dateTime'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import ClientConversionForm from './ClientConversionForm.vue'

const props = defineProps({ clientId:String, canWrite:Boolean, hasEdits:Boolean, updatedAt:String })
const emit = defineEmits(['converted'])
const modes = {
  person_to_entity: {label:'个人转实体', help:'最初按个人登记，核实后发现实际委托方是企业等实体。原个人简称和联系方式会自动转入实体联系人，请补全实体名称、地址等资料。'},
  entity_to_person: {label:'实体转个人', help:'最初按企业等实体登记，核实后发现实际委托方是个人。请选择对应联系人，系统会带入姓名和联系方式。原实体资料可在转换记录中查看。实体破产或停业时请保留原档案。'},
  entity_to_entity: {label:'实体转实体', help:'误将甲实体登记为客户，实际委托方是乙实体。请填写乙实体的资料和联系人，甲实体的原资料会保留在转换记录中。实体破产或停业时请保留原档案。'},
}
const adjustmentTip = '转换后，关联咨询和项目会读取新简称。点击「调整过往记录」并确认，系统会更新该客户已留存的简称和关联群名称。会话顶部的客户名称将标红，点击可查看变更记录。仅在最新创建的关联会话中 @所有人 通知一次，无关联会话时不发送。'
const sides = {before:'转换前', after:'转换后'}
const profileFields = {client_code:'客户编号',customer_type:'客户类型',client_short_name:'客户简称',client_name:'客户全称',
  english_short_name:'英文简称',english_name:'英文全称',field_level1:'客户领域一级',field_level2:'客户领域二级',
  country:'国家',province:'省份',city:'地级市',district:'区县',detailed_address:'详细地址',full_address:'完整地址'}
const personFields = {job_title:'职位',department:'部门',company:'所在公司',contact_method:'联系方式',
  company_wechat:'所在微信（即公司手机）',description:'说明'}
const path = '/clients/' + props.clientId + '/conversions'
const state = ref(null)
const current = computed(()=>state.value?.current)
const latest = computed(()=>state.value?.items[0])
const loading = ref(false)
const error = ref('')
const details = ref({})
const detailError = ref('')
const editing = ref(false)
const direction = ref('')
const adjusting = ref(false)
const busy = computed(()=>loading.value || adjusting.value || editing.value)
const stale = computed(()=>props.updatedAt && current.value?.updated_at &&
  formatBusinessDateTime(props.updatedAt) !== formatBusinessDateTime(current.value.updated_at))
const warning = computed(()=>{
  if (stale.value) return '客户资料已变更，请关闭并重新打开客户档案。'
  if (props.hasEdits) return '客户档案有未保存的修改，请先保存后再转换。'
  if (!current.value.customer_type) return '请先在基本信息中填写原客户类型并保存。'
  return ''
})
function allowed(key) {
  if (!props.canWrite || warning.value) return false
  if (key === 'entity_to_person' && !current.value.contact_people.length) return false
  return (key === 'person_to_entity') === (current.value.customer_type === '个人客户')
}
function open(key) {
  direction.value = key
  editing.value = true
}
function saved(result) {
  state.value = result
  emit('converted', props.clientId, result.current)
  ElMessage.success('已保存客户转换。需要更新历史简称和群通知时，请点击「调整过往记录」。')
}
function totalChanges(adjustment) {
  return Object.values(adjustment.business_counts).reduce((sum, n)=>sum+n, 0)
}
const controller = new AbortController()
async function load() {
  if (!props.clientId || busy.value) return
  loading.value = true
  error.value = ''
  details.value = {}
  try {
    state.value = await api.get(path, {signal:controller.signal})
  } catch (e) {
    error.value = getLocalizedErrorMessage(e, '读取客户转换资料失败')
    state.value = null
  } finally {
    loading.value = false
  }
}
async function showDetail(row) {
  if (details.value[row.id]) return
  detailError.value = ''
  try {
    details.value[row.id] = await api.get(path + '/' + row.id, {signal:controller.signal})
  } catch (e) {
    detailError.value = getLocalizedErrorMessage(e, '读取档案失败，请重新点击简称')
  }
}
async function adjust() {
  const row = latest.value
  if (!row?.can_adjust || busy.value) return
  try {
    await ElMessageBox.confirm('将按「' + row.before + ' → ' + row.after +
      '」更新该客户的过往业务简称和关联群名称。会话顶部的客户名称将标红，点击可查看变更记录。系统会在最新创建的关联会话中 @所有人 通知一次，无关联会话时不发送。确认调整吗？',
      '调整过往记录', {type:'warning', confirmButtonText:'确认调整', cancelButtonText:'取消',closeOnClickModal:false})
  } catch { return }
  adjusting.value = true
  error.value = ''
  try {
    state.value = await api.post(path + '/' + row.id + '/adjust')
    ElMessage.success(latest.value.adjustment.notified_chat_id ? '已调整过往记录并在最新会话通知所有人' : '已调整过往记录，无关联会话')
  } catch (e) {
    error.value = getLocalizedErrorMessage(e, '调整失败，请刷新记录后重试')
  } finally {
    adjusting.value = false
  }
}
onMounted(load)
onBeforeUnmount(()=>controller.abort())
</script>

<style scoped>
.client-conversions { display:grid; grid-template-columns:minmax(0,1fr); gap:14px; padding:16px; border:1px solid var(--el-border-color); border-radius:8px }
header { display:flex; align-items:center; gap:12px; flex-wrap:wrap }
header .el-button { margin-left:auto }
.choices { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr)); gap:12px }
.choice { border:1px solid var(--el-border-color-light); border-radius:8px; padding:14px }
summary { cursor:pointer; color:var(--el-text-color-regular); margin-top:12px }
p { line-height:1.65; margin:8px 0 0 }
.muted { color:var(--el-text-color-secondary); font-size:13px; margin:0 }
.conversion-detail { max-height:560px; min-height:60px; overflow:auto; white-space:pre-wrap; overflow-wrap:anywhere }
</style>
