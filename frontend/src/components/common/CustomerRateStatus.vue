<template>
  <button v-if="status" class="rate-status" type="button" :data-kind="status.kind"
    :disabled="disabled" @click.stop="emit('choose',status.clientOnly)">{{status.label}}</button>
</template>
<script setup>
import {computed} from 'vue'
import {customerRateStatus} from '@/utils/customerRateMatching'
const props=defineProps({price:Object,references:Array,matrix:Object,disabled:Boolean})
const emit=defineEmits(['choose'])
const status=computed(()=>customerRateStatus(props.price,props.references,props.matrix))
</script>
<style scoped>
.rate-status{display:block;padding:2px 0;border:0;background:none;font:inherit;font-size:13px;line-height:1.5;text-align:left;white-space:normal;color:#1755a1;cursor:pointer}
.rate-status:not(:disabled):hover{text-decoration:underline}
.rate-status:disabled{cursor:default}
.rate-status[data-kind=linked]{color:#087447}
.rate-status[data-kind=missing]{color:#bd2424}
.rate-status:is([data-kind=multiple],[data-kind=different]){color:#a14c00}
</style>
