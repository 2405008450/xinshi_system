<template>
  <CollapsibleHint title="使用说明" class="dialog-usage-instructions" @toggle="onToggle">
    <div class="dialog-usage-content">
      <slot>
        <template v-if="content">
          <p v-if="content.purpose">{{content.purpose}}</p>
          <ol><li v-for="step in content.steps" :key="step">{{step}}</li></ol>
        </template>
      </slot>
    </div>
  </CollapsibleHint>
</template>

<script setup>
import {shallowRef, useSlots} from 'vue'
import {dialogUsageContent} from '@/utils/dialogUsageHelp'
import CollapsibleHint from './CollapsibleHint.vue'

const props=defineProps({title:String})
const slots=useSlots()
const content=shallowRef(null)

// Read only this window on demand. Child windows and hidden tabs have their own instructions.
function onToggle({currentTarget:details}){
  if(!details.open || slots.default) return
  const root=details.closest('.el-dialog')
  if(!root) return
  const ownVisible=selector=>Array.from(root.querySelectorAll(selector)).filter(el=>
    el.closest('.el-dialog')===root && el.getClientRects().length &&
    !el.closest('tbody,.el-dialog__header,.dialog-usage-instructions'))
  const title=props.title || root.querySelector(':scope > .el-dialog__header :is(.dialog-field-search-header__title,.el-dialog__title,h2,h3,strong)')?.textContent?.trim()
  const fields=new Map()
  for(const item of ownVisible('.el-form-item')){
    const label=item.querySelector(':scope > .el-form-item__label,:scope > label')?.textContent?.trim().replace(/[：:]$/,'')
    if(label) fields.set(label,{label,required:item.classList.contains('is-required') || !!fields.get(label)?.required})
  }
  const footer=ownVisible('.el-dialog__footer button')
  const buttons=[...footer,...ownVisible('.el-dialog__body button')]
    .map(el=>(el.getAttribute('aria-label') || el.textContent || '').replace(/\s+/g,' ').trim())
    .filter(text=>text && text.length<50)
  const tabs=ownVisible('[role=tab]').map(el=>el.textContent.trim()).filter(Boolean)
  content.value=dialogUsageContent({title,fields:[...fields.values()],buttons,tabs})
}
</script>

<style scoped>
.dialog-usage-instructions { flex: none; grid-column: 1 / -1; width: 100%; margin: 0 0 10px; }
.dialog-usage-content { max-height: min(320px, 32vh); overflow-y: auto; color: var(--el-text-color-regular); }
.dialog-usage-content ol { margin: 4px 0; padding-left: 22px; }
.dialog-usage-content li { margin: 4px 0; }
</style>
