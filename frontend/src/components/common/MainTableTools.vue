<template>
  <div class="main-table-tools" :class="{ 'main-table-tools--inline': inline }">
    <span v-if="active">已加载 {{ total }} 条，当前显示 {{ shown }} 条</span>
    <el-button
      v-if="hierarchy"
      :size="inline ? undefined : 'small'"
      :type="isExpanded ? 'primary' : undefined"
      :plain="isExpanded"
      :aria-pressed="isExpanded"
      @click="toggleHierarchy"
    >
      {{ isExpanded ? '折叠子订单/子编号' : '展开子订单/子编号' }}
    </el-button>
    <el-popover v-if="main" title="筛选和排序" trigger="click" placement="bottom-end" :width="760" @show="prepare">
      <template #reference>
        <el-button :size="inline ? undefined : 'small'" :type="active ? 'primary' : undefined" :plain="active">
          筛选和排序{{ active ? '（已启用）' : '' }}
        </el-button>
      </template>
      <div class="main-table-filter-body">
        <p>对当前表格已加载的数据筛选和排序；页面原有查询仍用于检索全部记录。</p>
        <div v-for="(condition, index) in conditions" :key="index" class="main-table-condition">
          <el-select v-model="condition.field" placeholder="选择字段">
            <el-option v-for="column in columns" :key="column.id" :value="column.id" :label="column.label" />
          </el-select>
          <el-input v-model="condition.value" clearable placeholder="多关键词模糊筛选" @input="queue" @keyup.enter="apply" />
          <el-button @click="conditions.splice(index, 1); apply()">移除</el-button>
        </div>
        <el-button @click="conditions.push({ field: columns[0]?.id || '', value: '' })">增加筛选字段</el-button>
        <div class="main-table-condition">
          <el-select v-model="sortField" clearable placeholder="排序字段" @change="apply">
            <el-option v-for="column in columns" :key="column.id" :value="column.id" :label="column.label" />
          </el-select>
          <el-select v-model="sortDirection" @change="apply">
            <el-option value="ascending" label="升序" />
            <el-option value="descending" label="降序" />
          </el-select>
        </div>
        <div class="main-table-condition">
          <el-button type="primary" @click="apply">应用</el-button>
          <el-button @click="reset">清空筛选和排序</el-button>
        </div>
      </div>
    </el-popover>
  </div>
</template>
<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({
  bridge: { type: Object, required: true },
  main: Boolean,
  hierarchy: Boolean,
  inline: Boolean,
})

const conditions = ref([])
const sortField = ref('')
const sortDirection = ref('ascending')
const shown = ref(0)
const total = ref(0)
const isExpanded = ref(props.bridge.isExpanded ? props.bridge.isExpanded() : false)

const columns = computed(() =>
  props.bridge
    .columns()
    .filter(c => c.label && !['selection', 'expand', 'index'].includes(c.type) && !['操作', '详情', '上传文件'].includes(c.label))
)
const active = computed(() => !!sortField.value || conditions.value.some(c => c.value.trim()))

let timer

function prepare() {
  props.bridge.capture()
  total.value = props.bridge.rows().length
  shown.value = total.value
}

function queue(value) {
  clearTimeout(timer)
  if (!String(value || '').trim()) apply()
  else timer = setTimeout(apply, 400)
}

function apply() {
  clearTimeout(timer)
  const result = props.bridge.apply(conditions.value, sortField.value, sortDirection.value)
  shown.value = result.shown
  total.value = result.total
}

function reset() {
  conditions.value = []
  sortField.value = ''
  apply()
}

function toggleHierarchy() {
  const next = !isExpanded.value
  props.bridge.toggle(next)
  isExpanded.value = next
}

watch(
  () => props.bridge.rows(),
  () => {
    conditions.value = []
    sortField.value = ''
    shown.value = total.value = props.bridge.rows().length
    if (props.bridge.isExpanded) isExpanded.value = props.bridge.isExpanded()
  }
)

onBeforeUnmount(() => clearTimeout(timer))
</script>
<style scoped>
.main-table-tools {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
  margin: 8px 0;
}

.main-table-tools--inline {
  margin: 0;
  gap: 6px;
}

.main-table-tools > span {
  color: #64748b;
  font-size: 12px;
}

.main-table-tools :deep(.el-button + .el-button) {
  margin-left: 0;
}

.main-table-filter-body {
  max-height: min(560px, calc(100vh - 120px));
  overflow-y: auto;
}

.main-table-filter-body > p {
  color: #64748b;
  font-size: 12px;
}

.main-table-condition {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 12px 0;
}

.main-table-condition .el-select {
  min-width: 140px;
  max-width: 260px;
}
</style>
