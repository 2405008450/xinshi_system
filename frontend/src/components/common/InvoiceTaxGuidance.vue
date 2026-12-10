<template>
  <details class="invoice-tax-guidance" :open="embedded">
    <summary v-if="!embedded">税费与开票说明（点击展开）</summary>
    <p class="invoice-priority">{{INVOICE_PRIORITY_NOTICE}}</p>
    <h4>翻译公司常见税费</h4>
    <dl><template v-for="[name,text] in INVOICE_TAX_ROWS" :key="name"><dt>{{name}}</dt><dd>{{text}}</dd></template></dl>
    <h4>关于“代开发票”与受托办理</h4>
    <p>税务机关依法代开、受托办理开票手续，与借用其他公司名义开票是不同概念。委托办理不改变实际交易主体；票面销售方、购买方、服务内容和金额必须与真实业务相符，不得开具与实际经营业务不符的发票。</p>
    <p>对方需要了解业务范围时，可提供上海公司的有效营业执照及经营范围；资料不清楚时向家铭核实。经营范围不是可任意开票的项目清单，具体业务还需核实真实交易、资质和税收分类。</p>
    <p>真实服务的收费应结合业务内容、成本、合同及税负，由财务核定。6%—8%、约10%或“广州更高”等说法不能作为固定税率或未经核定的统一收费标准。</p>
    <p>收款和付款均应有真实合同、服务及凭证依据。向个人付款时还需判断代扣代缴等义务；“款入公账后转个人账户”本身不能构成合法开票依据，也不作为本系统的代开操作流程。</p>
    <p>本说明不代替具体税务核定，也不参与自动计税。政策核对日期：2026-11-30；各主体的纳税人身份、优惠资格及具体适用口径由财务确认。</p>
    <div class="invoice-tax-sources"><a v-for="[name,url] in INVOICE_TAX_SOURCES" :key="url" :href="url" target="_blank" rel="noopener noreferrer">{{name}}</a></div>
  </details>
</template>
<script setup>
defineProps({embedded:{type:Boolean,default:false}})
import {INVOICE_PRIORITY_NOTICE,INVOICE_TAX_ROWS,INVOICE_TAX_SOURCES} from '@/utils/invoiceGuidance'
</script>
<style scoped>.invoice-tax-guidance{margin:0 0 16px;border:1px solid #dbe3ed;border-radius:7px;padding:10px 12px;background:#f8fafc;font-size:13px;line-height:1.7;color:#475569}.invoice-tax-guidance summary{cursor:pointer;font-weight:600;color:#334155}.invoice-tax-guidance p{margin:10px 0}.invoice-priority{border-left:3px solid #3b82f6;padding-left:10px}.invoice-tax-guidance h4{margin:16px 0 6px}.invoice-tax-guidance dt{font-weight:600;color:#334155}.invoice-tax-guidance dd{margin:3px 0 12px}.invoice-tax-sources{display:flex;flex-wrap:wrap;gap:6px 14px}.invoice-tax-sources a{color:#2563eb}</style>
