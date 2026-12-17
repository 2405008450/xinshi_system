<template>
  <el-input-number v-model="discount" :min="1" :max="99" :precision="0" :controls="false"
    :disabled="disabled" :aria-label="label" placeholder="01–99" @change="emit('commit')">
    <template #suffix>%</template>
  </el-input-number>
  <small v-if="preview" class="discount-preview">{{preview}}</small>
</template>

<script setup>
defineProps({preview:String,disabled:Boolean,label:{type:String,default:'折扣'}})
const discount=defineModel({type:Number})
const emit=defineEmits(['commit'])
</script>

<style scoped>
.discount-preview{display:block;flex-basis:100%;line-height:1.5;margin-top:4px;font-size:13px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
</style>
