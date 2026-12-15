<template>
<el-row :gutter="16">
  <el-col :xs="24" :md="12">
    <el-form-item label="客户简称" show-sub-client prop="clientShortName" data-field-key="clientShortName">
      <div class="client-autocomplete-field">
        <ExistingClientAutocomplete
          v-model="shortName"
          :fetch-suggestions="fetchParentClientSuggestions"
          value-key="client_short_name"
          placeholder="搜索并选择已有客户简称"
          clearable
          :debounce="300"
          :trigger-on-focus="true"
          style="width: 100%"
          @select="$emit('select',$event)"
          @input="$emit('input',$event)"
          @clear="$emit('clear')"
        >
          <template #default="{ item }">
            <div class="client-suggestion">
              <span>{{ item.client_short_name }}</span>
              <span class="client-suggestion__meta">{{ item.client_code }} · {{ item.client_name }}</span>
            </div>
          </template>
        </ExistingClientAutocomplete>
      </div>
      <ClientNameGuidance />
    </el-form-item>
  </el-col><el-col :xs="24" :md="12"><el-form-item label="客户全称" prop="clientName" data-field-key="clientName">
      <ClientFullNameInput existing-only v-model="fullName" :client-id="clientId" @select="$emit('select',$event)" />
    </el-form-item></el-col>
</el-row>
</template>
<script setup>
import ExistingClientAutocomplete from '@/components/common/ExistingClientAutocomplete.vue'
import ClientFullNameInput from '@/components/common/ClientFullNameInput.vue'
import ClientNameGuidance from '@/components/common/ClientNameGuidance.vue'
defineProps({clientId:String,fetchParentClientSuggestions:Function})
defineEmits(['select','input','clear'])
const shortName=defineModel('shortName',{type:String})
const fullName=defineModel('fullName',{type:String})
</script>
<style scoped>
.client-suggestion { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.client-suggestion__meta { color: var(--el-text-color-secondary); font-size: 12px; }
.client-autocomplete-field { width: 100%; }
</style>
