<template>
  <section class="language-transcription-evidence">
    <h4>公开基准与人工听写对照</h4>
    <div v-for="endpoint in endpoints" :key="endpoint.id">
      <strong v-if="endpoints.length>1">{{endpoint.label}}</strong>
      <el-descriptions :column="1" border size="small">
        <el-descriptions-item label="报告语种">{{evidence(endpoint.id)?.language||'暂无可确定的对应语种'}}</el-descriptions-item>
        <el-descriptions-item v-for="kind in kinds" :key="kind.key" :label="kind.label">
          <template v-if="evidence(endpoint.id)?.[kind.key]?.agreement!=null">
            <strong>{{(evidence(endpoint.id)[kind.key].agreement*100).toFixed(2)}}%</strong>
            <span> · {{evidence(endpoint.id)[kind.key].model||'模型未标明'}} · {{evidence(endpoint.id)[kind.key].samples}} 个样本</span>
          <span v-if="kind.key==='public'&&evidence(endpoint.id).public.coverage!=null"> · 成功样本，返回覆盖率 {{(evidence(endpoint.id).public.coverage*100).toFixed(1)}}%</span>
          </template><span v-else>{{loading?'加载中':evidence(endpoint.id)?.unavailable?'报告暂不可用':'暂无数据'}}</span>
        </el-descriptions-item>
        <el-descriptions-item label="报告日期">{{evidence(endpoint.id)?.reportDate||'-'}}<template v-if="evidence(endpoint.id)?.humanDate">；人工对照：{{evidence(endpoint.id).humanDate}}</template></el-descriptions-item>
      </el-descriptions>
    </div>
    <p>公开基准：使用带有标准参考转写的公开音频数据集（如具备标准转写的 YouTube 音频），对 AI 转写结果进行文本比对评估；具体来源以报告记录为准。</p>
    <p>人工听写对照：将 AI 转写初稿与人工独立听写稿进行比对评估，不包含基于 AI 初稿校订的版本。</p>
    <p>字符一致率 = 1 − CER；两类结果的音频、参考文本和模型可能不同，不能直接视为实际识别准确率。</p>
  </section>
</template>
<script setup>
import {computed} from 'vue'
const props=defineProps({languageItem:Object,reserves:{type:Object,default:()=>({})},loading:Boolean})
const kinds=[{key:'public',label:'公开基准'},{key:'human',label:'人工听写对照'}]
const endpoints=computed(()=>[{id:props.languageItem?.sourceLanguageId,label:props.languageItem?.sourceLanguageLabel},...(props.languageItem?.targetLanguageId?[{id:props.languageItem.targetLanguageId,label:props.languageItem.targetLanguageLabel}]:[])].filter(item=>item.id))
const evidence=id=>props.reserves[id]?.transcriptionEvaluation
</script>
<style scoped>.language-transcription-evidence{margin-top:16px}.language-transcription-evidence h4{margin:8px 0}.language-transcription-evidence p{font-size:12px;color:var(--el-text-color-secondary);line-height:1.6}.language-transcription-evidence>div+div{margin-top:12px}</style>
