<template>
  <DraggableFormDialog v-model="visible" :title="title" append-to-body destroy-on-close
    class="client-conversion-form" width="min(960px, calc(100vw - 32px))" top="5vh"
    :close-on-click-modal="false" :close-on-press-escape="!saving" :before-close="done=>{ if (!saving) done() }" help-scope="local">
    <template #header>
      <DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="title"
        :subtitle="'原客户 · ' + state.current.client_short_name + '（' + state.current.client_code + '）'"
        :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" />
    </template>
    <template #usage>核对实际委托方和联系人，补全名称、地址等资料。点击「确认转换」后立即保存并留痕。此步骤不会发送群通知。</template>
    <div ref="body">
      <el-alert v-if="error" type="error" :closable="false" :title="error" />
      <AppForm ref="formRef" :model="draft" :rules="rules" label-position="top" :disabled="saving">
        <template v-if="personal">
          <el-form-item label="转为个人客户的联系人" prop="source_contact">
            <el-select v-model="draft.source_contact" filterable placeholder="选择原实体下的一位联系人" @change="choosePerson">
              <el-option v-for="person in state.current.contact_people" :key="person.name" :value="person.name"
                :label="[person.name,person.department,person.job_title].filter(Boolean).join(' · ')" />
            </el-select>
          </el-form-item>
          <p class="hint">只将所选联系人及其联系方式转入个人档案。原实体的其他联系人、名称和地址可在转换记录中查看。</p>
        </template>
        <template v-else>
          <el-form-item label="实际客户类型" prop="customer_type">
            <el-select v-model="draft.customer_type">
              <el-option v-for="type in entities" :key="type" :label="type" :value="type" />
            </el-select>
          </el-form-item>
        </template>
        <div v-if="preview.length" class="preview">
          <strong>{{ personal ? '转入个人档案' : '自动创建或保留的联系人' }}</strong>
          <div v-for="person in preview" :key="person.name">
            {{ [person.name,person.department,person.job_title,person.contact_method].filter(Boolean).join(' · ') }}
          </div>
        </div>
        <el-row :gutter="16">
          <el-col v-for="field in fields" :key="field.key" :xs="24" :sm="12">
            <el-form-item :label="field.label" :prop="field.key">
              <el-input v-model="draft[field.key]" :maxlength="field.max || 100" :placeholder="'填写' + field.label" />
            </el-form-item>
          </el-col>
        </el-row>
        <ClientContactNamesEditor v-if="direction==='entity_to_entity'" v-model="draft.contact_people" />
        <CustomerRegionFields :model-value="draft" @update:model-value="value=>Object.assign(draft,value)" />
        <el-form-item label="转换原因" prop="reason">
          <el-input v-model="draft.reason" type="textarea" :rows="2" maxlength="1000" placeholder="可填写核实委托方的经过，便于日后查阅" />
        </el-form-item>
      </AppForm>
      <p class="hint">确认后立即更新当前档案，保留客户编号和项目关联。请核对新资料，原资料将保留在转换记录中。</p>
    </div>
    <template #footer>
      <el-button :disabled="saving" @click="visible=false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="submit">确认转换</el-button>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import api from '@/api'
import { CUSTOMER_TYPES } from '@/utils/customerTypes'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import CustomerRegionFields from './CustomerRegionFields.vue'
import ClientContactNamesEditor from './ClientContactNamesEditor.vue'

const props = defineProps({ state: Object, path: String, direction: String, title: String })
const visible = defineModel({ type: Boolean })
const emit = defineEmits(['saved'])
const formRef = ref(null)
const body = ref(null)
const {fieldSearchRef, fieldSearchKeyword, fetchFieldSuggestions, locateDialogField, clearFieldSearch} = useDialogFieldSearch(body)
const entities = CUSTOMER_TYPES.filter(type => type !== '个人客户')
const personal = props.direction === 'entity_to_person'
const fields = [
  {key:'client_short_name', label:'客户简称'}, {key:'client_name', label:'客户全称', max:255},
  {key:'english_short_name', label:'英文简称'}, {key:'english_name', label:'英文全称', max:255},
  {key:'field_level1', label:'客户领域一级'}, {key:'field_level2', label:'客户领域二级'},
]
const draft = reactive({
  version:props.state.version, direction:props.direction,
  customer_type:personal ? '个人客户' : '企业客户', source_contact:'', reason:'',
  ...Object.fromEntries(fields.map(field=>[field.key,''])),
  country:'', province:'', city:'', district:'', detailed_address:'', full_address:'',
  contact_people:[],
})
const rules = {
  customer_type:[{required:true, message:'请选择实际客户类型'}],
  source_contact:[{required:true, message:'请选择联系人'}],
  client_short_name:[{required:true, whitespace:true, message:'请填写客户简称'}],
  client_name:[{required:true, whitespace:true, message:'请填写客户全称'}],
}
const preview = computed(() => personal
  ? props.state.current.contact_people.filter(person => person.name === draft.source_contact)
  : props.state.suggested_contacts)
function choosePerson(name) {
  draft.source_contact = draft.client_short_name = draft.client_name = name
}
if (personal && props.state.current.contact_people.length === 1) choosePerson(props.state.current.contact_people[0].name)

const saving = ref(false)
const error = ref('')
async function submit() {
  if (saving.value || !await formRef.value.validate().catch(()=>false)) return
  saving.value = true
  error.value = ''
  try {
    const result = await api.post(props.path, draft)
    emit('saved', result)
    visible.value = false
  } catch (e) {
    error.value = getLocalizedErrorMessage(e, '客户转换失败，请核对资料后重试')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.preview { padding:12px 16px; border:1px solid var(--el-border-color); border-radius:8px; margin-bottom:16px; line-height:1.7; overflow-wrap:anywhere; white-space:pre-line }
.hint { color:var(--el-text-color-secondary); margin:0 0 12px; line-height:1.6 }
.contact-names-editor,.customer-region-section,.el-alert { margin-bottom:16px }
:global(.client-conversion-form.el-dialog) { display:flex; flex-direction:column; max-height:90vh; max-width:calc(100vw - 32px) !important; min-width:0; overflow:hidden }
:global(.client-conversion-form > .el-dialog__header),:global(.client-conversion-form > .el-dialog__footer) { flex:none }
:global(.client-conversion-form > .el-dialog__body) { flex:1; min-height:0; overflow-y:auto }
</style>
