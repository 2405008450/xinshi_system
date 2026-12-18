<template>
  <div class="certificate-field">
    <el-select :model-value="model?.category" :disabled="disabled || categoryLocked" filterable :clearable="clearable"
      :title="categoryLocked ? '文件类型由拆页结果确定，撤销拆页后可修改' : undefined"
      aria-label="文件类型二级" placeholder="请选择证件类型"
      @update:model-value="category => model = changeCertificateCategory(model, category)">
      <el-option v-for="name in certificateTypes" :key="name" :label="name" :value="name" />
    </el-select>
    <BankVariantSelect v-if="!hideBankVariant && model?.category === '银行流水'" :model-value="model.variant"
      :disabled="disabled" class="bank-variant" @update:model-value="variant => model = certificateSelection({ ...model, variant })" />
    <CertificateReviewNotice :certificate="model" />
    <IdentitySplitNotice v-if="model?.identity_split || model?.identitySplit" :certificate="model" />
    <el-button v-if="model?.review && !disabled" type="primary" link size="small"
      :title="autoSave ? '点击后立即保存核实记录' : confirmHint"
      @click.stop="model = confirmCertificateReview(model)">已核实</el-button>
    <span v-if="!autoSave && (model?.review_confirmed || model?.reviewConfirmed)"
      class="review-pending" role="status">已标记核实，尚未保存。{{ confirmHint }}</span>
    <CertificateReviewHistory v-if="entityType && entityId" :entity-type="entityType" :entity-id="entityId" />
  </div>
</template>
<script setup>
import { certificateTypes, certificateSelection, changeCertificateCategory, confirmCertificateReview } from '@/utils/translationCertificate'
import BankVariantSelect from './BankVariantSelect.vue'
import CertificateReviewNotice from './CertificateReviewNotice.vue'
import IdentitySplitNotice from './IdentitySplitNotice.vue'
import CertificateReviewHistory from './CertificateReviewHistory.vue'
defineProps({
  disabled:Boolean, categoryLocked:Boolean, clearable:{type:Boolean,default:true},
  entityType:String, entityId:String, autoSave:Boolean, hideBankVariant:Boolean,
  confirmHint:{type:String,default:'保存当前表单后生成核实记录。'},
})
const model = defineModel({ type:Object, default:null })
</script>
<style scoped>
.certificate-field{min-width:168px;max-width:290px}
.bank-variant{margin-top:6px}
.review-pending{display:block;white-space:normal;font-size:12px;line-height:1.5;color:var(--el-color-primary)}
</style>
