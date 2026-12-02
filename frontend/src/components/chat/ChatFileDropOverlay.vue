<template><div v-if="active" class="chat-file-drop-overlay" role="status">松开鼠标，添加图片或文件<br><small>上传完成后点击发送</small></div></template>
<script setup>defineProps({active:Boolean})</script>
<style scoped>.chat-file-drop-overlay{position:absolute;inset:8px;z-index:30;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;pointer-events:none;border:2px dashed #64748b;border-radius:12px;background:rgb(241 245 249 / 95%);color:#334155;font-size:15px}.chat-file-drop-overlay small{font-size:12px;color:#64748b}</style>
