<template>
  <el-popover v-model:visible="detailVisible" trigger="click" placement="left" :width="760" :title="`${personName} 语言与证书`" popper-class="talent-detail-popper" @show="ensureDetail">
    <template #reference>
      <span class="talent-language-summary-reference"><el-tooltip placement="left" effect="light" :show-after="250" :disabled="detailVisible" popper-class="talent-language-context" @before-show="ensureDetail">
        <template #content>
          <div v-if="loading">正在加载语言与证书…</div>
          <div v-else-if="failed">语言与证书加载失败，请移开后重试</div>
          <template v-else>
            <div v-if="keyword" class="language-context-keyword">筛选关键词：{{ keyword }}</div>
            <div v-for="(row,index) in contexts" :key="index" class="language-context-row">
              <strong>{{ row.source }}<span v-if="row.matched" class="language-context-match"> · 命中</span></strong>
              <div><template v-for="(part,partIndex) in languageContextSegments(row.context,keyword)" :key="partIndex"><mark v-if="part.matched">{{ part.text }}</mark><span v-else>{{ part.text }}</span></template></div>
            </div>
            <span v-if="!contexts.length">暂无语言与证书记录</span>
          </template>
        </template>
        <el-button type="primary" link class="business-clickable-cell talent-language-summary" aria-label="查看语言与证书" @click.stop="detailVisible=!detailVisible">{{ summary || '-' }}</el-button>
      </el-tooltip></span>
    </template>
    <TalentDetailContent v-loading="loading" :detail="detail" section="language" />
  </el-popover>
</template>

<script setup>
import { computed, ref } from 'vue'
import TalentDetailContent from './TalentDetailContent.vue'
import { talentLanguageContext, languageContextSegments } from '@/utils/talentLanguageContext'

const props=defineProps({detail:{type:Object,required:true},summary:String,personName:String,keyword:{type:String,default:''},loadDetail:{type:Function,required:true}})
const loading=ref(false),failed=ref(false),detailVisible=ref(false)
const contexts=computed(()=>talentLanguageContext(props.detail,props.keyword))
async function ensureDetail(){
  if(loading.value || (Array.isArray(props.detail.languageSkills) && Array.isArray(props.detail.certificates)))return
  loading.value=true;failed.value=false
  try{failed.value=!(await props.loadDetail())}catch{failed.value=true}finally{loading.value=false}
}
</script>

<style>
.talent-language-summary{width:100%;min-height:24px;justify-content:flex-start;text-align:left}
.talent-language-summary-reference{display:block;width:100%}
.talent-language-context{max-width:min(520px,calc(100vw - 32px));max-height:min(560px,calc(100vh - 80px));overflow-y:auto;white-space:normal;overflow-wrap:anywhere}
.talent-language-context .language-context-row+.language-context-row{margin-top:10px;padding-top:8px;border-top:1px solid var(--el-border-color-lighter)}
.language-context-keyword{margin-bottom:10px;color:var(--el-text-color-secondary)}
.language-context-row strong{display:block;margin-bottom:3px}.language-context-match{color:var(--el-color-primary)}
.talent-language-context mark{background:#fef08a;color:#713f12;font-weight:600}
</style>
