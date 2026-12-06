<template><div class="ledger-order-numbers"><div v-for="number in numbers" :key="number">{{number}}</div><span v-if="!numbers.length">—</span></div></template>
<script setup>
import {computed} from 'vue'
import {ledgerOrderNumbers} from '@/utils/ledgerOrderNumbers'
const props=defineProps({row:{type:Object,required:true}})
const numbers=computed(()=>ledgerOrderNumbers(props.row))
</script>
<style scoped>.ledger-order-numbers{white-space:normal;overflow-wrap:anywhere;user-select:text}</style>
