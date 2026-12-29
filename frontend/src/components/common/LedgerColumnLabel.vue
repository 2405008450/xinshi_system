<template>
  <button type="button" class="ledger-column-label" :title="hint" :aria-label="hint" :aria-expanded="!folded"
    @mousedown.stop @click.stop="emit('toggle')">{{folded?ledgerShortLabel(column):column.label}}<span v-if="!folded" aria-hidden="true"> ›</span></button>
</template>
<script setup>
import {computed} from 'vue'
import {ledgerShortLabel} from '@/utils/ledgerColumnLayout'
const props=defineProps({column:Object,folded:Boolean})
const emit=defineEmits(['toggle'])
const hint=computed(()=>(props.folded?'展开':'折叠')+props.column.label+'列')
</script>
<style scoped>
.ledger-column-label{border:0;background:none;padding:0;font:inherit;color:inherit;cursor:pointer;max-width:100%;white-space:nowrap;text-overflow:ellipsis;overflow:hidden;vertical-align:middle}
.ledger-column-label:hover,.ledger-column-label span{color:var(--el-color-primary)}
</style>
