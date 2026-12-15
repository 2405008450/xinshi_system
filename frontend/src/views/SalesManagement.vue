<template>
  <el-tabs :model-value="activeTab" @tab-change="switchTab">
    <el-tab-pane name="bids" label="招投标管理">
      <el-card shadow="never">
        <details class="materials" @toggle="opened ||= $event.target.open">
          <summary>招投标资料</summary>
          <BidMaterials v-if="opened" />
        </details>
      </el-card>
      <el-card shadow="never" class="qualifications">
        <BidQualifications />
      </el-card>
    </el-tab-pane>
    <el-tab-pane name="notices" label="销售/营销须知">
      <ProjectNotices v-if="activeTab === 'notices'" module="sales" module-label="销售/营销" />
    </el-tab-pane>
  </el-tabs>
</template>

<script setup>
import BidQualifications from './sales/BidQualifications.vue'
import BidMaterials from './sales/BidMaterials.vue'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ProjectNotices from './project/ProjectNotices.vue'

const opened = ref(false)
const route = useRoute()
const router = useRouter()
const activeTab = computed(() => route.query.section === 'notices' ? 'notices' : 'bids')
function switchTab(section) {
  router.push({ path: route.path, query: { section } })
}
</script>

<style scoped>
.qualifications { margin-top: 16px; }
.materials > summary { cursor: pointer; font-weight: 600; font-size: 16px; }
.materials[open] > summary { margin-bottom: 16px; }
</style>
