<template>
  <el-popover v-model:visible="opened" trigger="click" placement="right-start" title="隐藏导航" :width="340">
    <template #reference>
      <button type="button" class="navigation-hidden-trigger" :class="{'is-compact':compact,'is-active':hiddenItems.some(item=>item.key===activeKey)}" :aria-label="label" :title="label" :aria-expanded="opened">
        <el-icon><Hide /></el-icon><span v-if="!iconOnly">隐藏<span v-if="hiddenItems.length">（{{hiddenItems.length}}）</span></span><b v-if="badgeTotal" class="navigation-hidden-badge">{{badgeTotal>99?'99+':badgeTotal}}</b>
      </button>
    </template>
    <section class="navigation-hidden-panel" :aria-label="label">
      <p class="navigation-hidden-tip">不常用的入口可移入这里，仍可打开或恢复到导航栏。</p>
      <div v-if="!hiddenItems.length" class="navigation-hidden-empty">暂无隐藏的入口</div>
      <div v-for="item in hiddenItems" :key="item.key" class="navigation-hidden-row">
        <button type="button" class="navigation-hidden-open" :class="{'is-active':item.key===activeKey}" @click="select(item)"><el-icon v-if="item.icon"><component :is="item.icon" /></el-icon><span>{{item.label}}</span><b v-if="item.badge">{{item.badge>99?'99+':item.badge}}</b></button>
        <el-button text size="small" :aria-label="`恢复${item.label}`" @click="preferences.restore(item.key)">恢复</el-button>
      </div>
      <details class="navigation-hidden-manage"><summary>管理导航 · 排序与隐藏</summary>
        <p class="navigation-hidden-tip">可直接上下拖动导航图标，或使用下方按钮调整顺序。</p>
        <el-button text size="small" @click="preferences.resetOrder()">恢复默认顺序</el-button>
        <div v-for="(item, index) in visibleItems" :key="item.key" class="navigation-hidden-row">
          <span>{{item.label}}</span>
          <el-button text size="small" :disabled="!index" @click="preferences.move(item.key, visibleItems[index-1].key)">上移</el-button>
          <el-button text size="small" :disabled="index === visibleItems.length-1" @click="preferences.move(item.key, visibleItems[index+1].key)">下移</el-button>
          <el-button text size="small" :aria-label="`隐藏${item.label}`" @click="preferences.hide(item.key)">隐藏</el-button></div>
        <span v-if="!visibleItems.length" class="navigation-hidden-empty">所有入口均已收纳</span>
      </details>
      <el-button v-if="hiddenItems.length" text size="small" @click="preferences.restoreAll()">全部恢复</el-button>
    </section>
  </el-popover>
</template>
<script setup>
import {computed,ref} from 'vue'
import {Hide} from '@element-plus/icons-vue'
const props=defineProps({items:{type:Array,required:true},preferences:{type:Object,required:true},activeKey:{type:String,default:''},compact:Boolean,iconOnly:Boolean,label:{type:String,default:'隐藏导航'}})
const emit=defineEmits(['select'])
const opened=ref(false)
const hiddenItems=computed(()=>props.items.filter(item=>props.preferences.isHidden(item.key)))
const visibleItems=computed(()=>props.preferences.sorted(props.items).filter(item=>!props.preferences.isHidden(item.key)))
const badgeTotal=computed(()=>hiddenItems.value.reduce((sum,item)=>sum+(Number(item.badge)||0),0))
function select(item){opened.value=false;emit('select',item)}
</script>
<style scoped>
.navigation-hidden-trigger{position:relative;display:flex;align-items:center;gap:12px;width:100%;padding:14px 20px;border:0;background:transparent;color:inherit;cursor:pointer;font:inherit;text-align:left;border-radius:8px}
.navigation-hidden-trigger:hover,.navigation-hidden-trigger.is-active{background:#94a3b826}.navigation-hidden-trigger>.el-icon{font-size:20px;flex:none}
.navigation-hidden-trigger.is-compact{flex-direction:column;gap:4px;width:54px;padding:8px 2px;font-size:11px}.navigation-hidden-trigger.is-compact>span{white-space:nowrap}
.navigation-hidden-badge{font-size:10px;background:#dc2626;color:white;border-radius:10px;padding:1px 4px;margin-left:auto}.is-compact>.navigation-hidden-badge{position:absolute;top:0;right:0}
.navigation-hidden-panel{max-height:min(560px,calc(100dvh - 150px));overflow-y:auto;overflow-x:hidden}.navigation-hidden-tip{margin:0 0 12px;color:#64748b;font-size:12px;line-height:1.7}
.navigation-hidden-row{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:38px}.navigation-hidden-row>span{flex:1;min-width:0;overflow-wrap:anywhere}
.navigation-hidden-open{display:flex;align-items:center;gap:8px;flex:1;min-width:0;text-align:left;border:0;background:none;color:#334155;padding:8px;border-radius:6px;cursor:pointer;font:inherit}.navigation-hidden-open:hover,.navigation-hidden-open.is-active{background:#f1f5f9}.navigation-hidden-open>span{flex:1;overflow-wrap:anywhere}.navigation-hidden-open>b{color:#dc2626;font-size:12px}
.navigation-hidden-empty{display:block;padding:10px;color:#64748b;font-size:12px}.navigation-hidden-manage{border-top:1px solid #e2e8f0;margin-top:10px;padding-top:10px}.navigation-hidden-manage>summary{cursor:pointer;color:#475569;padding:4px 0;font-size:13px}
button:focus-visible,summary:focus-visible{outline:2px solid #60a5fa;outline-offset:2px}
</style>
