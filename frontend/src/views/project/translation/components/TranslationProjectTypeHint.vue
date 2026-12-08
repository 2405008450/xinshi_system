<template>
  <CollapsibleHint class="translation-project-type-hint" title="校对、润色、审核及排版说明">
    <p><strong>校对：</strong>侧重发现并修正具体错误。通常对照原文核查错译、漏译、数字、术语、语法、拼写和标点，也可按约定只检查单语文字。</p>
    <p><strong>润色：</strong>侧重表达自然、流畅及文风统一，可调整措辞、句式和衔接。可采用单语润色或对照原文润色，均应保留原意。</p>
    <p><strong>审核：</strong>侧重整体质量把关，检查准确性、专业性、一致性及客户要求是否满足，并指出问题或提出修改意见；是否逐句修改应另行约定。</p>
    <p>三者会重合：校对也会改善表达，润色也会纠错，审核也可能要求修改。登记时按实际任务多选，并在客户要求中写清是否对照原文、修改范围及交付内容；选择项目子类型不会自动确定客户单价。</p>
    <ul>
      <li><strong>Word排版：</strong>适合可编辑文档，处理段落样式、表格、页眉页脚、目录、分页及版面还原。</li>
      <li><strong>PPT排版：</strong>适合演示文稿，处理文本框、母版、图表、对齐和字体，调整译文长度造成的溢出或布局变化。</li>
      <li><strong>InDesign排版：</strong>适合书刊、手册等多页出版物，处理页面、文字串流、段落样式、图片链接和字体。</li>
      <li><strong>CorelDRAW排版：</strong>适合矢量图形、宣传册和印刷设计稿，处理文字、图形及版面。</li>
      <li><strong>Illustrator排版：</strong>适合矢量插图、包装、图示等设计稿，处理画板、文字对象、图形和字体。</li>
      <li><strong>CAD排版：</strong>适合工程、建筑等图纸，处理图层、图中文字及标注的译文替换和位置调整，注意图形及尺寸关系。</li>
      <li><strong>其他排版：</strong>用于上述类别以外的软件或格式，请补充软件名称、文件格式及具体要求。</li>
    </ul>
    <p>排版类型按实际编辑的软件和源文件选择；涉及多个软件可多选，并核对源文件、字体、图片及最终交付格式。</p>
  </CollapsibleHint>
</template>

<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
</script>

<style scoped>
.translation-project-type-hint{width:100%}
.translation-project-type-hint p{margin:8px 0}
.translation-project-type-hint ul{margin:8px 0;padding-left:20px}
.translation-project-type-hint li{margin:6px 0;overflow-wrap:anywhere}
</style>
