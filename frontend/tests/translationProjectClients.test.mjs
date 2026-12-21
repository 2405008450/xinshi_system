import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { getTranslationClientDetailItems } from '../src/utils/translationClientLabels.js'
import { projectSubClientPayload } from '../src/utils/projectSubClientPayload.js'
import { translationProjectDetailItems } from '../src/utils/translationProjectDetail.js'

const pagePath = fileURLToPath(new URL('../src/views/project/translation/ProjectDetails.vue', import.meta.url))
const page = readFileSync(pagePath, 'utf8')

test('笔译项目表单分别绑定母客户和可选子客户', () => {
  const parentFields=readFileSync(new URL('../src/views/project/translation/components/TranslationClientRow.vue',import.meta.url),'utf8')
  assert.match(parentFields, /label="客户简称"[\s\S]*v-model="shortName"/)
  assert.match(page, /<TranslationClientRow v-if="!form\.id" v-model:short-name="form\.clientShortName"[\s\S]*<el-tabs v-model="projectDialogTab"/)
  assert.match(page, /<TranslationClientRow v-if="form\.id" v-model:short-name="form\.clientShortName"/)
  assert.match(page, /<ProjectSubClientFields :project="form" @change="values=>Object\.assign\(form,values\)"/)
  const childFields=readFileSync(new URL('../src/components/common/ProjectSubClientFields.vue',import.meta.url),'utf8')
  assert.match(childFields, /label="子客户简称" prop="subClientShortName"/)
  assert.match(childFields, /label="子客户全称" prop="subClientName"/)
  assert.match(childFields, /:disabled="!project\.clientId"/)
  assert.match(childFields, /@select="select"/)
  assert.match(childFields, /@update:model-value="inputShortName"/)
  assert.match(childFields, /新增子客户随项目保存到客户管理/)
  assert.match(page, /const clearSubClientSelection = \(\) =>/)
  assert.match(childFields, /const requestId = \+\+subClientRequestId/)
  assert.match(childFields, /firstLevel.value.length===1/)
  assert.match(childFields, /firstLevel.value.length>1/)
  assert.match(childFields, /!projectId/)
})

test('子客户仅更新独立展示字段，不参与项目名称生成', () => {
  const handler = readFileSync(new URL('../src/components/common/ProjectSubClientFields.vue', import.meta.url),'utf8')
  assert.match(handler, /subClientShortName:/)
  assert.match(handler, /subClientCode:/)
  assert.doesNotMatch(handler, /projectName|syncProjectName|emailSubjectPreview/)
  assert.doesNotMatch(page, /buildAutoProjectName|syncProjectName/)
})

test('项目关联单个末级档案，新增二级沿用上级，清空后恢复一级', () => {
  const form = {subClientId:'first', subClientName:'全称', subClientShortName:'上级'}
  assert.equal(projectSubClientPayload(form).subClientId, 'first')
  const create = projectSubClientPayload({...form,secondSubClientShortName:' 广州 '})
  assert.equal(create.subClientId, 'first')
  assert.equal(create.secondSubClientShortName, '广州')
  const saved = projectSubClientPayload({...form,secondSubClientShortName:'广州',secondSubClientId:'second'})
  assert.equal(saved.subClientId,'second')
  assert.equal(projectSubClientPayload({}).subClientId,null)
})

test('列表详情和筛选均提供独立母子客户字段', () => {
  const detailFields = readFileSync(new URL('../src/utils/translationProjectDetail.js', import.meta.url), 'utf8')
  assert.match(detailFields, /label: '客户全称', key: 'clientName'/)
  assert.match(detailFields, /label: '子客户全称', key: 'subClientName'/)
  assert.match(page, /key: 'subClientShortName', label: '子客户简称', type: 'text'/)
  assert.match(page, /key: 'subClientCode', label: '子客户编号', type: 'text'/)
  const cell = readFileSync(new URL('../src/views/project/translation/components/TranslationProjectFieldCell.vue', import.meta.url), 'utf8')
  assert.match(cell, /:items="context\.getTranslationClientDetailItems\(detailItems, detailRow\)"/)
  assert.match(cell, /props\.context\.projectDetailItems\.filter\(item => item\.key !== 'projectFileTypeLevel2'\)/)
  const filters = page.slice(page.indexOf('const translationFilterFields = ['), page.indexOf('Object.assign(searchForm'))
  assert.doesNotMatch(filters, /母客户/)
})

const clientItems = [
  { key: 'clientName', label: '客户全称' },
  { key: 'clientShortName', label: '客户简称' },
  { key: 'clientCode', label: '客户编号' },
  { key: 'clientManager', label: '客户经理' },
  { key: 'managerContact', label: '客户联系方式' },
  { key: 'subClientShortName', label: '子客户简称' },
  { key: 'sourceFileName', label: '项目名称', editable: true, maxlength: 255 },
]

test('没有子客户简称时，客户字段均不带母字', () => {
  for (const row of [undefined, {}, { subClientShortName: null }, { subClientShortName: '' }, { subClientShortName: '  ' }]) {
    const items = getTranslationClientDetailItems(clientItems, row)
    assert.deepEqual(items.map((item) => item.label), clientItems.map((item) => item.label))
  }
})

test('存在子客户简称时，仅在详情中区分母客户，不修改字段及编辑配置', () => {
  const before = structuredClone(clientItems)
  const items = getTranslationClientDetailItems(clientItems, { subClientShortName: ' 分公司 ' })
  assert.deepEqual(items.map((item) => item.label), [
    '母客户全称', '母客户简称', '母客户编号', '客户经理', '母客户联系方式', '子客户简称', '项目名称',
  ])
  assert.deepEqual(items.map((item) => item.key), clientItems.map((item) => item.key))
  assert.deepEqual(items[6], clientItems[6])
  assert.deepEqual(clientItems, before)
})

test('笔译详情的客户经理独立于母客户、子客户及联系人', () => {
  const row = { subClientShortName: '分公司', contactName: '客户联系人' }
  const details = getTranslationClientDetailItems(translationProjectDetailItems, row)
  const manager = details.find(item => item.key === 'clientManager')
  assert.equal(manager.label, '客户经理')
  assert.equal(manager.formatter(null, row), '未登记')
  assert.equal(manager.formatter('项目登记经理', row), '项目登记经理')
  assert.equal(details.find(item => item.key === 'contactName').label, '客户联系人')
})
