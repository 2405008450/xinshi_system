<template>
  <el-alert v-if="review?.required" type="warning" :closable="false" show-icon title="母订单信息需要调整">
    <p>拆单时的原项目为“{{ review.originalName }}”。<template v-if="review.firstSubOrderNo">原信息保留在子订单 {{ review.firstSubOrderNo }}，当前文件名称为“{{ review.firstSubOrderName }}”。</template><template v-else-if="review.firstSubOrderId">原信息已保存至子订单，请核对该子订单的当前名称。</template><template v-else>原承接子订单已删除，原始信息快照仍保留，请核对现有子订单。</template>请核对母订单的汇总名称、服务内容、翻译方向、工作量、时间、要求、进度、路径及价格。</p>
    <CollapsibleHint><p>这是拆单后的核对提醒，不代表保存失败。核对后勾选母订单中的确认项，再保存即可解除提醒。</p></CollapsibleHint>
    <el-button type="warning" plain @click="$emit('edit')">编辑母订单</el-button>
  </el-alert>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
defineProps({review:Object});defineEmits(['edit'])</script>
