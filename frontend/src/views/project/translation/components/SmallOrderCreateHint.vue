<template>
  <el-alert :title="smallOrderCreateHint" type="info" :closable="false" show-icon />
</template>
<script setup>
import { smallOrderCreateHint } from '@/utils/translationSmallCreate'
</script>
