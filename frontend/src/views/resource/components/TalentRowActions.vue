<template>
  <el-dropdown ref="dropdown" trigger="click" placement="bottom-end" :hide-on-click="false" @visible-change="menuOpen=$event">
    <el-button size="small" circle plain aria-label="更多操作" title="更多操作"><el-icon><MoreFilled /></el-icon></el-button>
    <template #dropdown><el-dropdown-menu>
      <el-dropdown-item v-if="editable" @click="run('edit')">编辑</el-dropdown-item>
      <el-dropdown-item v-if="showHistory" @click.stop><TalentEditHistory v-if="menuOpen" :person-id="personId" /></el-dropdown-item>
      <el-dropdown-item v-if="canJoinInterpretation" @click="run('join-interpretation')">加入口译项目</el-dropdown-item>
    </el-dropdown-menu></template>
  </el-dropdown>
</template>

<script setup>
import { ref } from 'vue'
import { MoreFilled } from '@element-plus/icons-vue'
import TalentEditHistory from './TalentEditHistory.vue'

defineProps({ personId: { type: String, required: true }, editable: Boolean, showHistory: Boolean, canJoinInterpretation: Boolean })
const emit=defineEmits(['edit','join-interpretation'])
const dropdown=ref(),menuOpen=ref(false)
function run(action){dropdown.value?.handleClose();emit(action)}
</script>
