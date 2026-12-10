import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { computed, nextTick, reactive, ref, watch } from 'vue'

const dialogSource = readFileSync(
  new URL('../src/views/client/components/ConsultationWorkReportDialog.vue', import.meta.url),
  'utf8',
)

test('ConsultationWorkReportDialog 保护只读订单号和项目名称不被草稿置空', () => {
  assert.match(dialogSource, /function syncReadonlyFields\(\)/)
  assert.match(dialogSource, /watch\(\(\)=>\[context\.value\?\.order_no,context\.value\?\.task_name,form\.order_no,form\.task_name\],syncReadonlyFields\)/)
  assert.match(dialogSource, /syncReadonlyFields\(\);if\(!await formRef\.value\.validate/)
  assert.match(dialogSource, /:model-value="form\.order_no \|\| context\.order_no"/)
  assert.match(dialogSource, /:model-value="form\.task_name \|\| context\.task_name"/)
})

test('只读项目名称被历史脏草稿覆盖为 null 时自动恢复权威值且保留其他草稿字段', async () => {
  const projectCaptureId = ref('eb9d36f2-85a3-4a47-b23f-8117cbef7c11')
  const context = ref({
    order_no: 'HP-261125-001',
    task_name: '山东康迈机械-西班牙语翻译岗',
    progress_content: '客户来稿',
  })
  const orderNoReadonly = computed(() => Boolean(projectCaptureId.value && String(context.value?.order_no ?? '').trim()))
  const taskNameReadonly = computed(() => Boolean(projectCaptureId.value && String(context.value?.task_name ?? '').trim()))
  const form = reactive({
    order_no: context.value.order_no,
    task_name: context.value.task_name,
    progress_content: context.value.progress_content,
    quantity: '',
    quantity_unit: '',
    duration_minutes: null,
  })
  function syncReadonlyFields() {
    if (orderNoReadonly.value && form.order_no !== context.value.order_no) form.order_no = context.value.order_no
    if (taskNameReadonly.value && form.task_name !== context.value.task_name) form.task_name = context.value.task_name
  }
  const stop = watch(
    () => [context.value?.order_no, context.value?.task_name, form.order_no, form.task_name],
    syncReadonlyFields,
  )

  // 模拟 autoDrafts.restoreAutoDraft() 用历史脏草稿执行 Object.assign(form, data)
  Object.assign(form, {
    order_no: 'HP-261125-001',
    task_name: null,
    progress_content: '客户来稿',
    quantity: '1',
    quantity_unit: '人',
    duration_minutes: 60,
  })
  await nextTick()

  assert.equal(form.order_no, 'HP-261125-001')
  assert.equal(form.task_name, '山东康迈机械-西班牙语翻译岗')
  assert.equal(form.quantity, '1')
  assert.equal(form.quantity_unit, '人')
  assert.equal(form.duration_minutes, 60)

  stop()
})
