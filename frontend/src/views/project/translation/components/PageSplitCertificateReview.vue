<template>
  <div class="certificate-review">
    <div class="review-heading">
      <strong>核对拆分结果</strong>
      <span v-if="rows.length">新增 {{ operation.groups.length }} 单 · {{ rows.some(row => row.remaining) ? '剩余页留在原单' : '原单不再单独计费' }}</span>
      <span v-if="loading" role="status">正在匹配证件单价…</span>
    </div>
    <el-alert v-if="failure" type="error" :title="failure" :closable="false" show-icon>
      <el-button type="primary" link @click="refresh()">重试</el-button>
    </el-alert>
    <template v-if="rows.length">
      <div class="review-list" role="region" aria-label="核对每组文件类型和客户单价" tabindex="0">
        <table>
          <thead><tr>
            <th scope="col">订单与页码</th>
            <th scope="col">文件类型二级</th>
            <th scope="col">份数</th>
            <th scope="col">我司统计</th>
            <th scope="col">客户单价与金额（人民币含税）</th>
          </tr></thead>
          <tbody>
            <tr v-for="(row, index) in rows" :key="row.label" :class="{ remaining:row.remaining }">
              <th scope="row"><strong>{{ row.remaining ? '原单剩余' : '新子单 ' + (index + 1) }}</strong>
                <span>第 {{ row.label }} 页</span>
              </th>
              <td data-label="文件类型二级">
                <CertificateField :model-value="row.certificate" :clearable="false" :disabled="saving"
                  confirm-hint="确认拆分后记录核实。"
                  @update:model-value="value => updateCategory(row, value)" />
              </td>
              <td data-label="份数">
                <el-input :model-value="String(row.documents)" :disabled="saving" inputmode="numeric" maxlength="8"
                  :aria-label="'第 ' + row.label + ' 页份数'" :aria-invalid="!validDocuments(row.documents)"
                  @update:model-value="value => updateDocuments(row, value)" />
                <span v-if="!validDocuments(row.documents)" class="warning">请填正整数</span>
                <span v-else-if="row.certificate.category === '户口簿' && !row.certificate.review_confirmed && Number(row.documents) > row.pages.length"
                  class="warning" role="status">手填份数超过本组页数（{{ row.pages.length }} 页），请核对。</span>
              </td>
              <td data-label="我司统计">
                {{ row.pages.length }} 页
                <span>{{ row.characters.toLocaleString('zh-CN') }} 字符（不计空格）</span>
              </td>
              <td data-label="客户单价与金额（人民币含税）">
                <template v-if="quotes[index]">
                  <div v-for="(price, n) in quotes[index].prices" :key="n" class="quote">
                    <span>{{ price.project_subtype }}</span>{{ splitPriceText(price) }}
                  </div>
                  <div v-if="quotes[index].missingVariant" class="warning">请人工选择银行流水版本，未选暂不匹配单价</div>
                  <span v-else-if="quotes[index].price_note">{{ quotes[index].price_note }}</span>
                  <span v-else-if="!quotes[index].prices.length">未匹配单价，请核对计价条件。</span>
                </template>
                <span v-else>{{ loading ? '正在匹配…' : '待核对' }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p>按每组页码核对证件、份数及银行流水版本。单价与金额仅供预览，实际计费请在财务主表核对。返回选页会放弃本次手动修改。</p>
    </template>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import api from '@/api'
import CertificateField from '@/components/common/CertificateField.vue'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import {
  reviewRows, setGroupCategory, splitCertificatePayload, splitPriceText, validDocuments,
} from '@/utils/pageSplitCertificates'

const props = defineProps({
  endpoint:{ type:String, required:true }, operation:{ type:Object, required:true },
  pages:{ type:Array, required:true }, saving:Boolean,
})
const emit = defineEmits(['ready'])
const rows = ref([])
const quotes = shallowRef([])
const failure = ref('')
const loading = ref(true)
let request, timer
function cancelPreview() {
  clearTimeout(timer)
  request?.abort()
}
onBeforeUnmount(cancelPreview)
onMounted(() => refresh())

function updateDocuments(row, value) {
  // 手填份数会改变户口簿的核实依据，不能沿用上一次输入的确认记录。
  if (row.certificate.category === '户口簿' && row.certificate.review_confirmed && String(row.documents) !== value) {
    row.certificate = { ...(row.household?.certificate || {category:'户口簿', review:true, review_reasons:row.certificate.review_reasons}) }
  }
  row.documents = value
  refresh(400)
}
function updateCategory(row, value) {
  setGroupCategory(row, value)
  refresh(200)
}
function refresh(delay = 0) {
  cancelPreview()
  emit('ready', null)
  failure.value = ''
  quotes.value = []
  const certificates = splitCertificatePayload(rows.value)
  if (rows.value.length && !certificates) {
    loading.value = false
    return
  }
  loading.value = true
  timer = setTimeout(() => preview(certificates), delay)
}
async function preview(certificates) {
  request = new AbortController()
  const { signal } = request
  try {
    const body = certificates ? { ...props.operation, certificates } : props.operation
    const { items } = await api.post(props.endpoint + '/preview', body, { signal, timeout:120000 })
    if (signal.aborted) return
    const suggested = reviewRows(props.pages, props.operation.groups, items)
    if (!rows.value.length) rows.value = suggested
    else suggested.forEach(({certificate}, index) => {
      const row = rows.value[index]
      // 采用服务端按新份数核算的原因，保留当前份数输入和已点击的核实动作。
      if (certificate.category === '户口簿' && row.certificate.category === '户口簿' && !row.certificate.review_confirmed) {
        row.certificate = certificate
      }
    })
    quotes.value = items.map(({ certificate, prices = [], price_note }) => ({
      // 未选版时翻译只有空价占位行，保留同组独立计费的 NAATI 盖章。
      missingVariant:certificate.category === '银行流水' && !certificate.variant &&
        (prices.some(price => price.unit_price == null) || (!price_note && !prices.length)),
      prices:prices.filter(price => price.unit_price != null), price_note,
    }))
    emit('ready', splitCertificatePayload(rows.value))
  } catch (error) {
    if (!signal.aborted) failure.value = getLocalizedErrorMessage(error, '拆分预览失败，请核对原文件。')
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
</script>

<style scoped>
.certificate-review { display:grid; gap:12px; grid-template-columns:minmax(0,1fr) }
.review-heading { display:flex; gap:8px 16px; align-items:center; flex-wrap:wrap }
.review-heading strong { color:var(--el-text-color-primary); font-size:16px }
.review-list { overflow:auto; max-height:52vh; border:1px solid var(--el-border-color); border-radius:6px }
table { width:100%; border-spacing:0; text-align:left; font-variant-numeric:tabular-nums }
td, th { padding:10px 12px; vertical-align:top; line-height:1.6; border-bottom:1px solid var(--el-border-color-lighter) }
thead th { position:sticky; top:0; z-index:2; background:var(--el-fill-color-light) }
tbody th { min-width:94px; max-width:172px; overflow-wrap:anywhere; font-weight:400 }
tbody tr:last-child > * { border-bottom:0 }
td:nth-child(2) { min-width:206px }
td:nth-child(3) { width:108px; min-width:100px }
td:nth-child(4) { min-width:132px }
td:last-child { min-width:220px }
td > span, th > span, .quote > span, p { display:block; margin:2px 0; font-size:13px; color:var(--el-text-color-secondary) }
.quote { color:var(--el-text-color-primary) }
.remaining { background:var(--el-color-primary-light-9) }
.warning { color:#b42318 }
@media(max-width:800px) {
  .review-list { max-height:none; overflow:visible }
  table, tbody, tr, td, th { display:block }
  thead { position:absolute; clip-path:inset(50%); overflow:hidden; height:1px; width:1px }
  td, th { padding:5px 12px; border:0 }
  tbody th { display:flex; gap:10px; max-width:none; align-items:center; background:var(--el-fill-color-light) }
  td::before { content:attr(data-label); display:block; font-size:13px; color:var(--el-text-color-secondary) }
  td:last-child { padding-bottom:14px }
}
</style>
