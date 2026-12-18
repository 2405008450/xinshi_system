<template>
  <div v-if="total" class="incoming-notices" :class="{'has-preview':total>limit}">
    <template v-for="group in visible" :key="group.title">
      <strong>{{ group.title }}（{{ group.count }}）</strong>
      <div v-for="(item,index) in group.items" :key="item.key || item.name || index"
        :class="{'preview-line':group.start+index<limit}">
        <slot :item="item">{{ item }}</slot>
      </div>
    </template>
    <el-button v-if="total>limit" link type="primary" class="notice-toggle"
      :class="{'across-groups':visible[0].count===1}" :aria-expanded="expanded" @click="expanded=!expanded">
      {{ expanded ? '收起' : '展开其余 '+(total-limit)+' 条' }}
    </el-button>
  </div>
</template>
<script setup>
import { computed, ref } from 'vue'
const props=defineProps({ title:String, items:{type:Array,default:()=>[]}, groups:Map })
const limit=2
const expanded=ref(false)
const sections=computed(()=>props.groups || [[props.title, props.items]])
const total=computed(()=>{
  let count=0
  for(const [,items] of sections.value)count+=items.length
  return count
})
const visible=computed(()=>{
  const result=[]
  let start=0
  for(const [title,items] of sections.value){
    if(!expanded.value && start>=limit)break
    if(!items.length)continue
    const shown=expanded.value?items:items.slice(0,limit-start)
    result.push({title,count:items.length,items:shown,start})
    start+=shown.length
  }
  return result
})
</script>
<style scoped>
.incoming-notices{margin:8px 0;overflow-wrap:anywhere}
.incoming-notices>strong{display:block;color:var(--el-color-danger)}
.incoming-notices>strong:not(:first-child){margin-top:8px}
/* 由前两条明细决定按钮位置，后续长文本展开时也不把按钮推到窗口右侧。 */
.has-preview{display:grid;grid-template-columns:minmax(0,max-content) minmax(max-content,1fr);column-gap:24px}
.has-preview>.preview-line{grid-column:1;min-width:0}
.has-preview>:is(strong,div:not(.preview-line)){grid-column:1/-1;contain:inline-size}
.has-preview>.notice-toggle{grid-column:2;grid-row:2/span 2;align-self:center;justify-self:start}
.has-preview>.notice-toggle.across-groups{grid-row:2/span 3}
.has-preview>.preview-line+strong:has(+.preview-line){grid-column:1}
</style>
