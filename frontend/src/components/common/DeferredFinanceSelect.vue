<template>
  <button v-if="deferEditor && !activated" type="button" class="finance-select-preview"
    :style="$attrs.style" :disabled="disabled" :aria-label="$attrs['aria-label']"
    :title="displayLabel || placeholder" aria-haspopup="listbox"
    @click="activate" @keydown.down.prevent="activate" @keydown.up.prevent="activate">
    <span>{{displayLabel || placeholder}}</span>
  </button>
  <el-select v-else ref="control" v-bind="$attrs" :placeholder="placeholder"
    :disabled="disabled" :automatic-dropdown="deferEditor"><slot /></el-select>
</template>

<script setup>
import {nextTick, ref} from 'vue'

defineOptions({inheritAttrs:false})
const props=defineProps({deferEditor:Boolean,displayLabel:String,placeholder:{type:String,default:'请选择'},disabled:Boolean})
const activated=ref(false)
const control=ref(null)

// 保留首次激活的控件，避免选项浮层切换焦点时中断原有 change / 保存流程。
async function activate(){
  if(props.disabled)return
  activated.value=true
  await nextTick()
  control.value?.focus()
}
</script>

<style scoped>
.finance-select-preview {
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:5px;
  width:100%;
  min-width:0;
  min-height:24px;
  box-sizing:border-box;
  padding:0 8px;
  border:1px solid var(--el-border-color);
  border-radius:var(--el-border-radius-base);
  color:var(--el-text-color-regular);
  background:#fff;
  cursor:pointer;
  text-align:left;
  font:inherit;
  font-size:12px;
}
.finance-select-preview span{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.finance-select-preview::after{content:'';flex:none;width:6px;height:6px;margin:0 2px 4px;border:solid var(--el-text-color-placeholder);border-width:0 1px 1px 0;transform:rotate(45deg)}
.finance-select-preview:disabled{cursor:not-allowed;color:var(--el-text-color-disabled);background:#f1f5f9}
.finance-select-preview:not(:disabled):hover,.finance-select-preview:focus-visible{border-color:var(--el-color-primary)}
</style>
