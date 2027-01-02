<template>
  <el-card class="common-page-card consultations-card compact-list-card" :class="{'viewport-list-card':!props.embedded}">
    <template #header>
      <div class="card-header">
        <span>新咨询管理</span>
        <div class="header-actions">
          <el-button v-if="hasPermission('consultations:read')" @click="analysisVisible=true">数据分析</el-button>
          <TableColumnSettings settings-key="client-consultations"
            v-model="visibleColumnKeys"
            :columns="consultationColumnOptions"
            :column-count="2"
            title="咨询列表字段"
            @reset="resetVisibleColumns"
          />
          <BatchDeleteToolbar v-if="canWrite" :active="deleteMode" :selected-count="selectedRows.length" :loading="deleting" @enter="enterDeleteMode" @exit="exitDeleteMode" @confirm="confirmConsultationBatchDelete" />
          <el-tooltip content="快捷键：N" placement="bottom" :disabled="!canWrite || deleteMode">
            <el-button v-if="canWrite && !deleteMode" type="primary" :icon="Plus" @click="handleAdd">新增咨询</el-button>
          </el-tooltip>
        </div>
      </div>
    </template>

    <AppForm data-auto-draft="off" :inline="true" :model="searchForm" class="search-form project-list-search-form">
      <div class="project-list-primary-filters">
        <el-form-item label="关键词" class="project-list-keyword-filter">
          <el-input
            v-model="searchForm.keyword"
            placeholder="咨询编号、项目名称、客户名称或客户单号"
            clearable
            @input="handleDebouncedSearchInput"
            @keyup.enter="handleSearch"
          />
        </el-form-item>
        <el-form-item label="咨询状态" class="project-list-status-filter">
          <ListFilterSelect v-model="searchForm.status" collapse-tags :max-collapse-tags="1" collapse-tags-tooltip placeholder="全部" clearable @change="handleSearch">
            <el-option
              v-for="item in consultationStatusOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </ListFilterSelect>
        </el-form-item>
      </div>
      <el-form-item class="project-list-search-actions">
        <el-button type="primary" @click="handleSearch">查询</el-button>
        <el-button @click="resetSearch">重置</el-button>
        <AdvancedFilterPopover
          v-model:visible="advancedFilterVisible"
          :count="advancedFilterCount"
          popper-class="consultation-advanced-filter-popover"
          @clear="clearAdvancedFilters"
          @reset="resetSearch"
        >
          <CompactFilterGrid
            :fields="consultationAdvancedFilterFields"
            :model="searchForm"
            @update="updateConsultationFilter"
            @text-input="(_definition, value) => handleDebouncedSearchInput(value)"
            @change="handleSearch"
            @enter="handleSearch"
          />
        </AdvancedFilterPopover>
      </el-form-item>
    </AppForm>

    <CollapsibleHint><p class="consultation-follow-up-hint">点击每条咨询左侧的展开箭头，查看跟进记录或新增一次跟进。</p></CollapsibleHint>
    <div class="list-table-region" :class="{'viewport-list-table':!props.embedded}">
    <el-table :height="props.embedded ? undefined : '100%'" ref="consultationTableRef" :data="tableData" v-loading="loading" row-key="id" border class="consultation-list-table project-detail-list-table" @selection-change="handleDeleteSelectionChange">
<OrderedTableColumns settings-key="client-consultations">
      <el-table-column v-if="deleteMode" type="selection" width="48" fixed="left" />
      <el-table-column v-if="!deleteMode" type="expand" width="45"><template #default="{row}"><ConsultationFollowUps :consultation-id="row.id" :editable="canWrite" :people="userOptions" @saved="fetchData"/></template></el-table-column>
      <el-table-column label="序号" :width="PROJECT_LIST_COLUMN_WIDTHS.index" align="center">
        <template #default="{ $index }">{{ (pagination.page - 1) * pagination.limit + $index + 1 }}</template>
      </el-table-column>
      <el-table-column prop="consultation_code" label="咨询编号" :width="PROJECT_LIST_COLUMN_WIDTHS.consultationCode">
        <template #header>
          <ConfiguredColumnHeaderFilter
            :definition="headerFilterDefinition('consultation_code')"
            :model-value="searchForm.consultation_code"
            @update:model-value="updateConsultationFilter('consultation_code', $event)"
            @text-input="handleDebouncedSearchInput"
            @change="handleSearch"
            @enter="handleSearch"
            @clear="handleSearch"
          >
            <template #label><ClickableColumnHeader label="咨询编号" hint="点击咨询编号查看咨询详情" /></template>
          </ConfiguredColumnHeaderFilter>
        </template>
        <template #default="{ row }">
          <el-popover
            placement="left"
            :width="760"
            trigger="click"
            popper-class="consultation-detail-popover"
            :title="`${row.consultation_code || '咨询'} 详情`"
            @show="loadConsultationDetail(row.id)"
            @hide="cancelInlineDetailEdit"
          >
            <template #reference>
              <el-button
                type="primary"
                link
                class="consultation-code-link business-clickable-cell"
                :title="`${row.consultation_code || '-'}（点击查看详情）`"
                @click.stop
              >
                {{ row.consultation_code || '-' }}
              </el-button>
            </template>
            <div class="detail-popover" v-loading="detailLoadingId === row.id">
              <el-descriptions :column="2" border size="small">
                <el-descriptions-item label="咨询编号">
                  <span class="detail-value">{{ getDetailRow(row).consultation_code || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="客户编号">
                  <span class="detail-value">{{ getDetailRow(row).client_code || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="客户全称">
                  <span class="detail-value">{{ getDetailRow(row).client_name || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="客户简称" :client-row="getDetailRow(row)">
                  <span class="detail-value">{{ getDetailRow(row).client_short_name || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="子客户">
                  <span class="detail-value">{{ getDetailRow(row).sub_client_short_name || getDetailRow(row).sub_client_name || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="咨询时间">
                  <span class="detail-value">{{ formatConsultationTime(getDetailRow(row).consultation_time) }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="咨询状态">
                  <span class="detail-value">{{ getStatusText(getDetailRow(row).status) }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="咨询方式">
                  <span class="detail-value">{{ consultationMethodDisplay(getDetailRow(row)) }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="客户来源">
                  <InlineTextField :model-value="getDetailRow(row).client_source" :editable="canWrite && !deleteMode" label="客户来源" :maxlength="100" :save-field="(value) => saveConsultationTextField(row, 'client_source', value)" @conflict="loadConsultationDetail(row.id, true)" />
                </el-descriptions-item>
                <el-descriptions-item label="来源关键词">
                  <InlineTextField :model-value="getDetailRow(row).source_keyword" :editable="canWrite && !deleteMode" label="来源关键词" :maxlength="255" :save-field="(value) => saveConsultationTextField(row, 'source_keyword', value)" @conflict="loadConsultationDetail(row.id, true)" />
                </el-descriptions-item>
                <el-descriptions-item label="咨询类型">
                  <span class="detail-value">{{ consultationTypeLabel(getDetailRow(row).consultation_type) }}</span>
                </el-descriptions-item>
                <el-descriptions-item v-if="isSupportedProjectType(getDetailRow(row).consultation_type) || getDetailRow(row).linked_project_id" label="关联项目" :span="2">
                  <div class="linked-project-detail-cell">
                    <template v-if="getDetailRow(row).linked_project_id">
                      <el-button
                        link
                        type="primary"
                        @click="openLinkedProject(getDetailRow(row))"
                      >
                        {{ getDetailRow(row).linked_project_order_no || '查看项目' }}
                      </el-button>
                      <span v-if="getDetailRow(row).linked_project_name" class="linked-project-detail-name">
                        {{ getDetailRow(row).linked_project_name }}
                      </span>
                    </template>
                    <span v-else class="detail-value">未关联</span>
                  </div>
                </el-descriptions-item>
                <el-descriptions-item v-if="getDetailRow(row).failure_reason" label="未成交原因" :span="2">{{ failureReasonText(getDetailRow(row).failure_reason) }}</el-descriptions-item>
                <el-descriptions-item label="处理方式">
                  <InlineTextField :model-value="getDetailRow(row).handling_method" :editable="canWrite && !deleteMode" label="处理方式" :maxlength="100" :save-field="(value) => saveConsultationTextField(row, 'handling_method', value)" @conflict="loadConsultationDetail(row.id, true)" />
                </el-descriptions-item>
                <el-descriptions-item label="项目名称"><InlineTextField :model-value="getDetailRow(row).project_name" :editable="canWrite && !deleteMode" label="项目名称" :maxlength="500" :save-field="(value) => saveConsultationTextField(row, 'project_name', value)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                <el-descriptions-item label="子客户/联系人"><InlineTextField :model-value="getDetailRow(row).contact_name" :editable="canWrite && !deleteMode" label="子客户/联系人" :maxlength="255" :save-field="(value) => saveConsultationTextField(row, 'contact_name', value)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                <el-descriptions-item label="客户单号/标识"><InlineTextField :model-value="getDetailRow(row).customer_order_no" :editable="canWrite && !deleteMode" label="客户单号/标识" :maxlength="150" :save-field="(value) => saveConsultationTextField(row, 'customer_order_no', value)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                <el-descriptions-item label="客户经理">
                  <span class="detail-value">{{ getUserName(getDetailRow(row).customer_service_id) }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="销售人员">
                  <span class="detail-value">{{ getUserName(getDetailRow(row).sales_person_id) }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="编辑人">
                  <span class="detail-value">{{ getUserName(getDetailRow(row).editor_id) }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="跟进人">
                  <span class="detail-value">{{ getUserName(getDetailRow(row).follow_up_person_id) }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="跟进次数">
                  <span class="detail-value">{{ getDetailRow(row).follow_up_count ?? 0 }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="跟进时间">
                  <span class="detail-value">{{ formatDatetime(getDetailRow(row).follow_up_time) }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="跟进状态" :span="2">
                  <InlineTextField :model-value="getDetailRow(row).follow_up_status" :editable="canWrite && !deleteMode" label="跟进状态" :maxlength="20" :save-field="(value) => saveConsultationTextField(row, 'follow_up_status', value)" @conflict="loadConsultationDetail(row.id, true)" />
                </el-descriptions-item>
                <el-descriptions-item label="咨询描述" :span="2">
                  <InlineTextField :model-value="getDetailRow(row).consultation_description" :editable="canWrite && !deleteMode" label="咨询描述" multiline :save-field="(value) => saveConsultationTextField(row, 'consultation_description', value)" @conflict="loadConsultationDetail(row.id, true)" />
                </el-descriptions-item>
                <el-descriptions-item label="跟进备注" :span="2">
                  <InlineTextField :model-value="getDetailRow(row).follow_up_remarks" :editable="canWrite && !deleteMode" label="跟进备注" multiline :save-field="(value) => saveConsultationTextField(row, 'follow_up_remarks', value)" @conflict="loadConsultationDetail(row.id, true)" />
                </el-descriptions-item>
                <el-descriptions-item label="备注" :span="2">
                  <InlineTextField :model-value="getDetailRow(row).remarks" :editable="canWrite && !deleteMode" label="备注" multiline :save-field="(value) => saveConsultationTextField(row, 'remarks', value)" @conflict="loadConsultationDetail(row.id, true)" />
                </el-descriptions-item>
                <template v-if="isTranslationConsultationType(getDetailRow(row).consultation_type)">
                  <el-descriptions-item label="项目子类型"><InlineTextField :model-value="getDetailRow(row).project_intake?.service_content" :editable="canWrite && !deleteMode" label="项目子类型" :maxlength="255" :save-field="(value) => saveConsultationTextField(row, 'service_content', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="文本类型"><InlineTextField :model-value="getDetailRow(row).project_intake?.file_type_secondary" :editable="canWrite && !deleteMode" label="文本类型" :maxlength="100" :save-field="(value) => saveConsultationTextField(row, 'file_type_secondary', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="合同类型"><InlineTextField :model-value="getDetailRow(row).project_intake?.project_contract_type" :editable="canWrite && !deleteMode" label="合同类型" :maxlength="100" :save-field="(value) => saveConsultationTextField(row, 'project_contract_type', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="合同状态"><InlineTextField :model-value="getDetailRow(row).project_intake?.project_contract_status" :editable="canWrite && !deleteMode" label="合同状态" :maxlength="100" :save-field="(value) => saveConsultationTextField(row, 'project_contract_status', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="报价单状态"><InlineTextField :model-value="getDetailRow(row).project_intake?.quotation_status" :editable="canWrite && !deleteMode" label="报价单状态" :maxlength="100" :save-field="(value) => saveConsultationTextField(row, 'quotation_status', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="报价单路径" :span="2"><InlineTextField :model-value="getDetailRow(row).project_intake?.quotation_path" :editable="canWrite && !deleteMode" label="报价单路径" multiline :save-field="(value) => saveConsultationTextField(row, 'quotation_path', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="客户专业要求" :span="2"><InlineTextField :model-value="getDetailRow(row).project_intake?.customer_requirement_professional" :editable="canWrite && !deleteMode" label="客户专业要求" multiline :save-field="(value) => saveConsultationTextField(row, 'customer_requirement_professional', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="客户特殊要求" :span="2"><InlineTextField :model-value="getDetailRow(row).project_intake?.customer_requirement_special" :editable="canWrite && !deleteMode" label="客户特殊要求" multiline :save-field="(value) => saveConsultationTextField(row, 'customer_requirement_special', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                </template>
                <template v-else-if="isInterpretationConsultationType(getDetailRow(row).consultation_type)">
                  <el-descriptions-item label="具体任务" :span="2"><InlineTextField :model-value="getDetailRow(row).project_intake?.task_description" :editable="canWrite && !deleteMode" label="具体任务" multiline :save-field="(value) => saveConsultationTextField(row, 'task_description', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                </template>
                <template v-else-if="isAnnotationConsultationType(getDetailRow(row).consultation_type)">
                  <el-descriptions-item label="具体任务" :span="2"><InlineTextField :model-value="getDetailRow(row).project_intake?.task_description" :editable="canWrite && !deleteMode" label="具体任务" required multiline :save-field="(value) => saveConsultationTextField(row, 'task_description', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="潜在需求量" :span="2"><InlineTextField :model-value="getDetailRow(row).project_intake?.potential_demand" :editable="canWrite && !deleteMode" label="潜在需求量" multiline :save-field="(value) => saveConsultationTextField(row, 'potential_demand', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                </template>
                <template v-else-if="isRecruitmentConsultationType(getDetailRow(row).consultation_type)">
                  <el-descriptions-item label="职位名称/类型"><InlineTextField :model-value="getDetailRow(row).project_intake?.position_title" :editable="canWrite && !deleteMode" label="职位名称/类型" required :maxlength="255" :save-field="(value) => saveConsultationTextField(row, 'position_title', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="工作地点"><InlineTextField :model-value="getDetailRow(row).project_intake?.work_location" :editable="canWrite && !deleteMode" label="工作地点" required :maxlength="500" :save-field="(value) => saveConsultationTextField(row, 'work_location', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                  <el-descriptions-item label="职位描述" :span="2"><InlineTextField :model-value="getDetailRow(row).project_intake?.job_description" :editable="canWrite && !deleteMode" label="职位描述" multiline :save-field="(value) => saveConsultationTextField(row, 'job_description', value, true)" @conflict="loadConsultationDetail(row.id, true)" /></el-descriptions-item>
                </template>
                <el-descriptions-item label="创建时间">
                  <span class="detail-value">{{ formatDatetime(getDetailRow(row).created_at) }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="更新时间">
                  <span class="detail-value">{{ formatDatetime(getDetailRow(row).updated_at) }}</span>
                </el-descriptions-item>
              </el-descriptions>
            </div>
          </el-popover>
        </template>
      </el-table-column>
      <el-table-column
        v-for="column in displayedConsultationColumns"
        :key="column.key"
        :prop="column.key"
        :label="column.label"
        :width="column.width"
        :min-width="column.minWidth"
        :show-overflow-tooltip="column.key !== 'status'"
      >
        <template #header>
          <ConfiguredColumnHeaderFilter
            v-if="headerFilterDefinition(column.key)"
            :definition="headerFilterDefinition(column.key)"
            :model-value="searchForm[headerFilterDefinition(column.key).key]"
            @update:model-value="updateConsultationFilter(headerFilterDefinition(column.key).key, $event)"
            @text-input="handleDebouncedSearchInput"
            @change="handleSearch"
            @enter="handleSearch"
            @clear="handleSearch"
          >
            <template #label><ClickableColumnHeader v-if="column.key === 'client_short_name'" :label="column.label" hint="点击客户简称查看客户信息" /><span v-else>{{ column.label }}</span></template>
          </ConfiguredColumnHeaderFilter>
          <template v-else><ClickableColumnHeader v-if="column.key === 'client_short_name'" :label="column.label" hint="点击客户简称查看客户信息" /><span v-else>{{ column.label }}</span></template>
        </template>
        <template #default="{ row }">
          <el-popover
            v-if="column.key === 'client_short_name' && row.client_id"
            placement="left"
            :width="760"
            trigger="click"
            popper-class="consultation-client-detail-popover"
            :title="`${row.client_short_name || row.client_name || '客户'} 客户信息`"
            @show="loadClientDetail(row.client_id)"
          >
            <template #reference>
              <el-button
                type="primary"
                link
                class="client-short-name-link business-clickable-cell"
                :title="`${row.sub_client_short_name ? `${row.client_short_name || '-'} / ${row.sub_client_short_name}` : (row.client_short_name || '-')}（点击查看详情）`"
                @click.stop
              >
                {{ row.sub_client_short_name ? `${row.client_short_name || '-'} / ${row.sub_client_short_name}` : (row.client_short_name || '-') }}
              </el-button>
            </template>
            <div class="detail-popover" v-loading="clientDetailLoadingId === row.client_id">
              <el-descriptions :column="2" border size="small">
                <el-descriptions-item label="客户编号">
                  <span class="detail-value">{{ getClientDetailRow(row).client_code || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="客户全称">
                  <span class="detail-value">{{ getClientDetailRow(row).client_name || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="客户简称" :client-row="getClientDetailRow(row)">
                  <span class="detail-value">{{ getClientDetailRow(row).client_short_name || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="客户联系人">
                  <span class="detail-value">{{ getClientDetailRow(row).contact_names?.join('、') || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="客户联系人联系方式">
                  <span class="detail-value">{{ getClientDetailRow(row).manager_contact || '-' }}</span>
                </el-descriptions-item>
                <el-descriptions-item label="客户状态">
                  <span class="detail-value">{{ getClientStatusLabel(getClientDetailRow(row).client_status) }}</span>
                </el-descriptions-item>
              </el-descriptions>
            </div>
          </el-popover>
          <span v-else-if="column.key === 'client_short_name'">
            {{ row.sub_client_short_name ? `${row.client_short_name || '-'} / ${row.sub_client_short_name}` : (row.client_short_name || '-') }}
          </span>
          <el-dropdown
            v-else-if="column.key === 'status'"
            trigger="click"
            :disabled="statusUpdatingId === row.id"
            @command="(command) => handleInlineStatusChange(row, command)"
          >
            <el-tag
              :type="getStatusType(row.status)"
              size="small"
              class="status-switch-tag"
              :class="{ 'is-updating': statusUpdatingId === row.id }"
            >
              <span class="status-switch-text">{{ getStatusText(row.status) }}</span>
              <el-icon class="status-switch-caret"><CaretBottom /></el-icon>
            </el-tag>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="item in consultationStatusOptions"
                  :key="item.value"
                  :command="item.value"
                  :disabled="item.value === row.status || statusUpdatingId === row.id || (item.value === CONFIRMED_CONSULTATION_STATUS && isSimpleConsultationType(row.consultation_type))"
                >
                  <span class="status-option-row">
                    <el-tag :type="getStatusType(item.value)" size="small" effect="plain" class="status-option-tag">
                      {{ item.label }}
                    </el-tag>
                    <el-icon v-if="item.value === row.status" class="status-current-icon"><Check /></el-icon>
                  </span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <template v-else-if="column.key === 'consultation_time'">
            <el-tag
              v-if="isToday(row.consultation_time)"
              type="success"
              effect="light"
              round
              class="today-consultation-time"
            >
              今日 {{ formatTime(row.consultation_time) }}
            </el-tag>
            <el-tag
              v-else-if="isYesterday(row.consultation_time)"
              type="warning"
              effect="light"
              round
              class="yesterday-consultation-time"
            >
              昨日 {{ formatTime(row.consultation_time) }}
            </el-tag>
            <span v-else>{{ formatConsultationTime(row.consultation_time) }}</span>
          </template>
          <span v-else-if="column.type === 'datetime'">{{ formatDatetime(row[column.key]) }}</span>
          <span v-else-if="column.type === 'user'">{{ getUserName(row[column.key]) }}</span>
          <span v-else-if="column.key === 'consultation_method'">{{ consultationMethodDisplay(row) }}</span>
          <span v-else-if="column.key === 'consultation_type'">{{ consultationTypeLabel(row.consultation_type) }}</span>
          <template v-else-if="column.key === 'linked_project_order_no'">
            <el-button
              v-if="row.linked_project_id"
              link
              type="primary"
              class="linked-project-order-link"
              :title="row.linked_project_name ? `${row.linked_project_order_no} · ${row.linked_project_name}` : row.linked_project_order_no"
              @click.stop="openLinkedProject(row)"
            >
              {{ row.linked_project_order_no || '查看项目' }}
            </el-button>
            <span v-else>-</span>
          </template>
          <span v-else>{{ row[column.key] ?? '-' }}</span>
        </template>
      </el-table-column>
      <el-table-column v-if="canWrite && !deleteMode" label="操作" :width="PROJECT_LIST_COLUMN_WIDTHS.singleAction" fixed="right" align="center">
        <template #default="{ row }">
          <PrimaryEditButton @click="handleEdit(row)" />
        </template>
      </el-table-column>
    </OrderedTableColumns>
</el-table>
    </div>

    <el-pagination
      class="consultations-pagination"
      :current-page="pagination.page"
      :page-size="pagination.limit"
      :disabled="loading"
      :total="pagination.total"
      :page-sizes="[10, 20, 50]"
      layout="total, sizes, prev, pager, next, jumper"
      @update:page-size="handlePageSizeChange"
      @update:current-page="handlePageChange"
    />

    <DraggableFormDialog
      v-model="dialogVisible"
      class="consultation-dialog"
      width="min(1080px, calc(100vw - 32px))"
      top="5vh"
      @opened="handleConsultationDialogOpened"
      @close="handleDialogClose"
    >
      <template #header>
        <DialogFieldSearchHeader
          ref="fieldSearchRef"
          v-model="fieldSearchKeyword"
          :title="dialogTitle"
          subtitle="搜索并快速定位表单字段"
          :fetch-suggestions="fetchFieldSuggestions"
          placeholder="搜索字段，如客户交稿时间"
          @select="handleLocateConsultationField"
          @clear="clearFieldSearch"
        >
          <template v-if="isSupportedProjectType(form.consultation_type)" #tools>
            <el-dropdown
              v-if="currentFormLinkedProject"
              trigger="click"
              @command="handleFormProjectLinkCommand"
            >
              <el-button
                :loading="linkingConsultationId === form.id"
                class="consultation-header-link-btn is-linked"
                :title="`已关联项目 ${currentFormLinkedProject.linked_project_order_no || ''}${currentFormLinkedProject.linked_project_name ? ` · ${currentFormLinkedProject.linked_project_name}` : ''}`"
              >
                <span class="header-link-dot header-link-dot--linked" />
                <span>{{ currentFormLinkedProject.linked_project_order_no || '已关联项目' }}</span>
                <span class="header-link-caret">▾</span>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="open">查看关联项目</el-dropdown-item>
                  <el-dropdown-item command="unlink" divided class="dropdown-item-danger">解除关联</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-dropdown
              v-else-if="pendingLinkProject"
              trigger="click"
              @command="handleFormProjectLinkCommand"
            >
              <el-button
                class="consultation-header-link-btn is-pending"
                :title="`保存后将自动设为已确认并关联 ${pendingLinkProject.order_no}`"
              >
                <span class="header-link-dot header-link-dot--pending" />
                <span>待关联 · {{ pendingLinkProject.order_no }}</span>
                <span class="header-link-caret">▾</span>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="backfill">回填项目基础信息</el-dropdown-item>
                  <el-dropdown-item command="change">更换关联项目</el-dropdown-item>
                  <el-dropdown-item command="clear" divided>取消选择</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-button
              v-else
              class="consultation-header-link-btn is-unlinked"
              title="如已在对应板块提前新建项目，可直接关联，避免重复建单"
              @click="openLinkDialogForForm"
            >
              <span class="header-link-dot header-link-dot--pending" />
              <span>关联已有项目</span>
            </el-button>
          </template>
        </DialogFieldSearchHeader>
      </template>
      <template #header-meta><el-button link @click="formRef?.openNumberHistory()">编号删除记录</el-button></template>
      <div ref="consultationEditorRef" v-loading="editorLoading" class="consultation-editor">
      <AppForm :show-number-actions="false" number-scope="consultation" number-field="consultation_code" :number-active="dialogVisible && dialogTitle === '新增咨询' && !form.id"  ref="formRef" :model="form" :rules="rules" label-width="120px">
        <el-form-item label="咨询编号"><ReadonlyField :model-value="form.consultation_code" source="auto" :placeholder="form.id ? '咨询编号未登记' : '正在占用编号'" /></el-form-item>
        <section v-if="isSimpleConsultationType(form.consultation_type)" class="form-section consultation-form-section consultation-form-section--primary simple-consultation-form">
          <div class="consultation-form-section__header">
            <h3>简单咨询</h3>
            <span>仅记录初步咨询；如需确认建项，请先切换为具体项目类型</span>
          </div>
          <CollapsibleHint><el-alert title="简单咨询不能直接设为“已确认”，确定项目方向后再切换咨询类型并补充项目资料。" type="info" :closable="false" show-icon /></CollapsibleHint>
          <el-row :gutter="20">
            <el-col :xs="24" :md="12">
              <el-form-item label="咨询类型" prop="consultation_type">
                <el-select v-model="form.consultation_type" filterable allow-create placeholder="请选择咨询类型" style="width:100%" @change="handleConsultationTypeChange">
                  <el-option
                    v-for="item in consultationTypeOptions"
                    :key="item"
                    :label="consultationTypeLabel(item)"
                    :value="item"
                    :class="{ 'consultation-type-option--simple': isSimpleConsultationType(item) }"
                  />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="咨询状态" prop="status">
                <el-select :model-value="form.status" @update:model-value="handleFormStatusChange" placeholder="请选择" style="width:100%">
                  <el-option v-for="item in consultationStatusOptions" :key="item.value" :label="item.label" :value="item.value" :disabled="item.value === CONFIRMED_CONSULTATION_STATUS" />
                </el-select>
                <div v-if="form.status === 'failed'" class="failure-reason-summary">{{ failureReasonText(form.failure_reason) }} <el-button link type="primary" @click="editFormFailureReason">修改原因</el-button></div>
              </el-form-item>
            </el-col>
          </el-row>
          <el-row :gutter="20"><el-col :xs="24" :md="12"><el-form-item label="客户简称" prop="client_short_name">
                <el-autocomplete
                  v-model="form.client_short_name" autocomplete="off"
                  :fetch-suggestions="searchClientsByShortName"
                  placeholder="输入简称联想客户，无匹配时保存后自动新增"
                  value-key="client_short_name"
                  clearable
                  style="width:100%"
                  @select="handleExistingClientSelect"
                  @clear="handleClientShortNameClear"
                  @input="handleClientShortNameInput"
                >
                  <template #default="{ item }">
                    <div class="client-suggestion">
                      <span>{{ item.client_short_name || item.client_name }}</span>
                      <span class="client-suggestion-meta">{{ [item.client_code, item.client_name].filter(Boolean).join(' · ') }}</span>
                    </div>
                  </template>
                </el-autocomplete>
              <ClientNameGuidance />
</el-form-item></el-col></el-row>
          <el-row :gutter="20">
            <el-col :xs="24" :md="12">
              <el-form-item label="客户全称" prop="client_name">
                <el-autocomplete
                  v-model="form.client_name"
                  :fetch-suggestions="searchClientsByName"
                  placeholder="请输入客户全称"
                  value-key="client_name"
                  clearable
                  style="width: 100%"
                  @select="handleExistingClientSelect"
                  @clear="handleClientNameClear"
                  @input="handleClientNameInput"
                >
                  <template #default="{ item }">
                    <div class="client-suggestion">
                      <span>{{ item.client_name }}</span>
                      <span class="client-suggestion-meta">{{ item.client_code }}</span>
                    </div>
                  </template>
                </el-autocomplete>
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="客户来源" prop="client_source">
                <el-input v-model="form.client_source" placeholder="不知道可写“未知”" />
              </el-form-item>
            </el-col>
          </el-row>
          <el-row :gutter="20">
            <el-col :span="24">
              <ClientContactNamesEditor :key="editorSessionId" :model-value="form.contact_people" :required="true" @update:model-value="updateConsultationContacts" />
              <CollapsibleHint><p class="client-contact-sync-hint">联系人、联系方式及说明在保存咨询后同步到客户管理；关联子客户时同步到对应子客户。移除本次表单中的联系人不会删除客户名录中的已有联系人。</p></CollapsibleHint>
            </el-col>
          </el-row>
          <el-row :gutter="20">
            <el-col :xs="24" :md="12">
              <el-form-item label="咨询时间" prop="consultation_time">
                <el-date-picker v-model="form.consultation_time" type="datetime" placeholder="选择日期时间" value-format="YYYY-MM-DD HH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" />
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="咨询方式" prop="consultation_method">
                <div class="consultation-method-field">
                  <el-select v-model="form.consultation_method" placeholder="请选择" clearable>
                    <el-option v-for="item in consultationMethodOptions" :key="item.value" :label="item.label" :value="item.value" />
                  </el-select>
                  <el-input
                    v-if="form.consultation_method"
                    v-model="form.consultation_method_custom"
                    :placeholder="consultationMethodDetailPlaceholder(form.consultation_method)"
                    maxlength="255"
                    clearable
                  />
                </div>
              </el-form-item>
            </el-col>
          </el-row>
          <el-form-item label="咨询描述" prop="consultation_description">
            <el-input
              v-model="form.consultation_description"
              type="textarea"
              :rows="3"
              placeholder="不知道可写“无”"
            />
          </el-form-item>
        </section>

        <template v-else>
        <section class="form-section consultation-form-section consultation-form-section--primary">
          <div class="consultation-form-section__header">
            <h3>咨询基本信息</h3>
            <span>请先选择咨询类型，后续售前字段将按项目类型显示</span>
          </div>

          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="咨询类型" prop="consultation_type">
                <el-select
                  v-model="form.consultation_type"
                  filterable
                  allow-create
                  placeholder="请选择；其他项目可直接输入自定义类型"
                  style="width: 100%"
                  @change="handleConsultationTypeChange"
                >
                  <el-option
                    v-for="item in consultationTypeOptions"
                    :key="item"
                    :label="consultationTypeLabel(item)"
                    :value="item"
                    :class="{ 'consultation-type-option--simple': isSimpleConsultationType(item) }"
                  />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col v-if="!isCoreFieldsRequiredProjectType(form.consultation_type)" :span="12">
              <el-form-item
                label="客户来源"
                prop="client_source"
              >
                <el-input v-model="form.client_source" placeholder="不知道可写“未知”" />
              </el-form-item>
            </el-col>
          </el-row>

          <el-alert
            v-if="isSubtitleConsultationType(form.consultation_type)"
            class="consultation-subtitle-notice"
            title="该类项目属于标注类项目，可转交标注项目部同事"
            type="warning"
            show-icon
            :closable="false"
          />

          <div
            v-if="isCoreFieldsRequiredProjectType(form.consultation_type)"
            class="consultation-confirmation-fields consultation-core-required-fields"
          >
            <div class="consultation-confirmation-fields__title">
              {{ consultationTypeLabel(form.consultation_type) }}关键必填信息
              <span>请优先填写以下咨询信息</span>
            </div>
            <el-row :gutter="20">
              <el-col :xs="24" :md="12">
                <el-form-item label="客户来源" prop="client_source">
                  <el-input v-model="form.client_source" placeholder="不知道可写“未知”" />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :md="12">
                <el-form-item label="咨询方式" prop="consultation_method">
                  <div class="consultation-method-field">
                    <el-select v-model="form.consultation_method" placeholder="请选择" clearable>
                      <el-option
                        v-for="item in consultationMethodOptions"
                        :key="item.value"
                        :label="item.label"
                        :value="item.value"
                      />
                    </el-select>
                    <el-input
                      v-if="form.consultation_method"
                      v-model="form.consultation_method_custom"
                      :placeholder="consultationMethodDetailPlaceholder(form.consultation_method)"
                      maxlength="255"
                      clearable
                    />
                  </div>
                </el-form-item>
              </el-col>
            </el-row>
            <el-row :gutter="20">
              <el-col :xs="24" :md="12">
                <el-form-item label="咨询时间" prop="consultation_time">
                  <el-date-picker
                    v-model="form.consultation_time"
                    type="datetime"
                    placeholder="选择日期时间"
                    style="width: 100%"
                    value-format="YYYY-MM-DD HH:mm:ss"
                    format="YYYY-MM-DD HH:mm"
                    time-format="HH:mm"
                    :show-now="true"
                    :show-confirm="true"
                    :show-footer="true"
                  />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :md="12">
                <el-form-item label="来源关键词" prop="source_keyword">
                  <el-input v-model="form.source_keyword" placeholder="请输入来源渠道或推广关键词" />
                </el-form-item>
              </el-col>
            </el-row>
            <el-form-item label="咨询描述" prop="consultation_description">
              <el-input v-model="form.consultation_description" type="textarea" :rows="3" placeholder="不知道可写“无”" />
            </el-form-item>
          </div>

          <div v-if="isTranslationConsultationType(form.consultation_type)" class="consultation-confirmation-fields">
            <div class="consultation-confirmation-fields__title">
              笔译确认关键信息
              <span>将用于“已确认”后的邮件预览</span>
            </div>
            <el-row :gutter="20">
              <el-col :span="12">
                <el-form-item label="项目子类型" required>
                  <el-select
                    v-model="form.project_intake.service_content"
                    filterable
                    allow-create
                    default-first-option
                    clearable
                    placeholder="可选择翻译、排版，或输入自定义内容"
                    style="width: 100%"
                  >
                    <el-option v-for="item in serviceContentOptions" :key="item" :label="item" :value="item" />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="翻译方向" required>
                  <LanguagePairSelect allow-quick-input :hint-reset-key="dialogVisible" v-model="form.project_intake.language_pair" />
                </el-form-item>
              </el-col>
            </el-row>
            <el-row :gutter="20">
              <el-col :span="12">
                <el-form-item label="客户交稿时间">
                  <el-date-picker
                    v-model="form.project_intake.customer_deadline_time"
                    type="datetime"
                    value-format="YYYY-MM-DDTHH:mm:ss"
                    style="width: 100%"
                    format="YYYY-MM-DD HH:mm"
                    time-format="HH:mm"
                    :show-now="true"
                    :show-confirm="true"
                    :show-footer="true"
                  />
                </el-form-item>
              </el-col>
            </el-row>
            <div class="consultation-temporary-order-section" data-dialog-field-search-label="笔译临时订单">
              <ConsultationTranslationOrders ref="translationOrdersRef" v-model:pending-matrix="form.translation_word_count_draft" v-model="form.project_intake.translation_draft" v-model:matrix="form.project_intake.word_count_matrix" :consultation-code="form.consultation_code" :language-pair="form.project_intake.language_pair" :service-content="form.project_intake.service_content" :deadline="form.project_intake.customer_deadline_time" :professional="form.project_intake.customer_requirement_professional" :special="form.project_intake.customer_requirement_special" :client-name="form.sub_client_name||form.client_name" :client-id="form.client_id" :sub-client-id="form.sub_client_id" :customer-type="selectedCustomerType" @update:project-name="value=>form.project_name=value" />
            </div>
          </div>

          <el-row v-if="!isCoreFieldsRequiredProjectType(form.consultation_type)" :gutter="20">
            <el-col :span="12">
              <el-form-item label="咨询方式" prop="consultation_method">
                <div class="consultation-method-field">
                  <el-select v-model="form.consultation_method" placeholder="请选择" clearable>
                    <el-option
                      v-for="item in consultationMethodOptions"
                      :key="item.value"
                      :label="item.label"
                      :value="item.value"
                    />
                  </el-select>
                  <el-input
                    v-if="form.consultation_method"
                    v-model="form.consultation_method_custom"
                    :placeholder="consultationMethodDetailPlaceholder(form.consultation_method)"
                    maxlength="255"
                    clearable
                  />
                </div>
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="咨询时间" prop="consultation_time">
                <el-date-picker
                  v-model="form.consultation_time"
                  type="datetime"
                  placeholder="选择日期时间"
                  style="width: 100%"
                  value-format="YYYY-MM-DD HH:mm:ss"
                  format="YYYY-MM-DD HH:mm"
                  time-format="HH:mm"
                  :show-now="true"
                  :show-confirm="true"
                  :show-footer="true"
                />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="20">
            <el-col v-if="!isCoreFieldsRequiredProjectType(form.consultation_type)" :span="12">
              <el-form-item label="来源关键词" prop="source_keyword">
                <el-input v-model="form.source_keyword" placeholder="请输入来源渠道或推广关键词" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="咨询状态" prop="status">
                <el-select :model-value="form.status" @update:model-value="handleFormStatusChange" placeholder="请选择" style="width: 100%">
                  <el-option
                    v-for="item in consultationStatusOptions"
                    :key="item.value"
                    :label="item.label"
                    :value="item.value"
                  />
                </el-select>
                <div v-if="form.status === 'failed'" class="failure-reason-summary">{{ failureReasonText(form.failure_reason) }} <el-button link type="primary" @click="editFormFailureReason">修改原因</el-button></div>
              </el-form-item>
            </el-col>
          </el-row>

          <el-form-item
            v-if="!isCoreFieldsRequiredProjectType(form.consultation_type)"
            label="咨询描述"
            prop="consultation_description"
          >
            <el-input v-model="form.consultation_description" type="textarea" :rows="3" placeholder="不知道可写“无”" />
          </el-form-item>
        </section>

        <section class="form-section consultation-form-section consultation-form-section--plain">
          <div class="consultation-form-section__header">
            <h3>客户信息</h3>
          </div>

          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="客户简称" prop="client_short_name">
                <div class="client-short-name-field">
                  <div class="client-short-name-control">
                    <el-autocomplete
                      v-model="form.client_short_name" autocomplete="off"
                      :fetch-suggestions="searchClientsByShortName"
                      placeholder="输入简称联想客户，无匹配时保存后自动新增"
                      style="flex: 1;"
                      value-key="client_short_name"
                      clearable
                      @select="handleExistingClientSelect"
                      @clear="handleClientShortNameClear"
                      @input="handleClientShortNameInput"
                    >
                      <template #default="{ item }">
                        <div class="client-suggestion">
                          <span>{{ item.client_short_name || item.client_name }}</span>
                          <span class="client-suggestion-meta">
                            {{ [item.client_code, item.client_name].filter(Boolean).join(' · ') }}
                          </span>
                        </div>
                      </template>
                    </el-autocomplete>
                    <el-tag v-if="form.client_id" type="success" size="small" effect="plain">老客户</el-tag>
                    <el-tag v-else-if="form.client_short_name" type="warning" size="small" effect="plain">新客户</el-tag>
                  </div>
                  <CollapsibleHint><div class="client-short-name-hint">
                    未匹配已有客户时，新增或编辑咨询都会自动创建客户并完成关联。
                  </div></CollapsibleHint>
                </div>
              <ClientNameGuidance />
</el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="客户编号">
                <ReadonlyField
                  :model-value="form.client_code"
                  source="auto"
                  :placeholder="!form.client_id && form.client_short_name ? '保存后自动生成' : '选择客户后自动带出'"
                />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row v-if="form.client_id" :gutter="20">
            <el-col :span="12">
              <el-form-item label="子客户">
                <el-select
                  v-model="form.sub_client_id"
                  @change="handleSubClientContactsChange"
                  clearable
                  filterable
                  placeholder="不选则关联客户"
                  style="width: 100%"
                >
                  <el-option
                    v-for="item in availableSubClients"
                    :key="item.id"
                    :label="`${item.client_short_name || item.client_name}${item.sub_client_code ? `（${item.sub_client_code}）` : ''}`"
                    :value="item.id"
                  />
                </el-select>
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="客户全称" prop="client_name">
                <el-autocomplete
                  v-model="form.client_name"
                  :fetch-suggestions="searchClientsByName"
                  placeholder="请输入客户全称"
                  value-key="client_name"
                  clearable
                  style="width: 100%"
                  @select="handleExistingClientSelect"
                  @clear="handleClientNameClear"
                  @input="handleClientNameInput"
                >
                  <template #default="{ item }">
                    <div class="client-suggestion">
                      <span>{{ item.client_name }}</span>
                      <span class="client-suggestion-meta">{{ item.client_code }}</span>
                    </div>
                  </template>
                </el-autocomplete>
              </el-form-item>
            </el-col>
            <el-col :span="24">
              <ClientContactNamesEditor :key="editorSessionId" :model-value="form.contact_people" :required="true" @update:model-value="updateConsultationContacts" />
              <CollapsibleHint><p class="client-contact-sync-hint">联系人、联系方式及说明在保存咨询后同步到客户管理；关联子客户时同步到对应子客户。移除本次表单中的联系人不会删除客户名录中的已有联系人。</p></CollapsibleHint>
            </el-col>
          </el-row>
        </section>

        <div
          v-if="isSupportedProjectType(form.consultation_type)"
          class="form-section consultation-project-intake consultation-form-section--plain"
        >
          <div class="consultation-form-section__header">
            <h3>项目售前信息</h3>
            <span>以下内容随咨询类型变化，用于后续确认建项</span>
          </div>
          <el-row :gutter="20">
            <el-col v-if="!isTranslationConsultationType(form.consultation_type)" :xs="24" :md="12"><el-form-item label="项目名称" prop="project_name"><el-input v-model="form.project_name" :placeholder="isDevelopmentConsultationType(form.consultation_type) ? '可在确认建项时填写' : '可留空并在确认前自动生成'" /></el-form-item></el-col>
            <el-col :xs="24" :md="12"><el-form-item label="客户单号/标识"><el-input v-model="form.customer_order_no" /></el-form-item></el-col>
          </el-row>
          <el-row v-if="isTranslationConsultationType(form.consultation_type)&&!form.sub_client_id" :gutter="20"><el-col :xs="24" :md="12"><el-form-item label="新增子客户简称"><el-input v-model="form.sub_client_short_name" maxlength="100" placeholder="选填；保存时在当前客户下登记子客户" /></el-form-item></el-col><el-col :xs="24" :md="12"><el-form-item label="新增子客户全称"><el-input v-model="form.sub_client_name" maxlength="255" placeholder="选填；已有子客户可在上方直接选择" /></el-form-item></el-col></el-row>
          <el-form-item v-if="!isTranslationConsultationType(form.consultation_type)" label="子客户/联系人"><el-input v-model="form.contact_name" /></el-form-item>

          <template v-if="isTranslationConsultationType(form.consultation_type)">
            <el-row :gutter="20">
              <el-col :xs="24" :md="12"><el-form-item label="文本类型"><el-input v-model="form.project_intake.file_type_secondary" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="优先级"><el-select v-model="form.project_intake.priority" clearable style="width:100%"><el-option v-for="item in priorityOptions" :key="item" :label="item" :value="item" /></el-select></el-form-item></el-col>
            </el-row>
            <el-row :gutter="20">
              <el-col :xs="24" :md="12"><el-form-item label="合同类型"><el-input v-model="form.project_intake.project_contract_type" clearable /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="合同状态"><el-input v-model="form.project_intake.project_contract_status" clearable /></el-form-item></el-col>
            </el-row>
            <el-form-item label="需提供报价单"><el-checkbox v-model="form.project_intake.quotation_required" @change="handleTranslationQuotationRequiredChange">需要提供项目报价单</el-checkbox></el-form-item>
            <el-row v-if="form.project_intake.quotation_required" :gutter="20">
              <el-col :xs="24" :md="8"><el-form-item label="报价单状态"><el-input v-model="form.project_intake.quotation_status" clearable /></el-form-item></el-col>
              <el-col :xs="24" :md="16"><el-form-item label="报价单路径"><el-input v-model="form.project_intake.quotation_path" clearable placeholder="如：\\win-server\项目报价单" /></el-form-item></el-col>
            </el-row>
            <el-form-item label="客户专业要求"><el-input v-model="form.project_intake.customer_requirement_professional" type="textarea" :rows="2" /></el-form-item>
            <el-form-item label="客户特殊要求"><el-input v-model="form.project_intake.customer_requirement_special" type="textarea" :rows="2" /></el-form-item>
          </template>

          <template v-else-if="isInterpretationConsultationType(form.consultation_type)">
            <el-form-item label="项目子类型" prop="project_intake.project_types"><div style="display:flex;align-items:center;gap:12px;width:100%"><el-select v-model="form.project_intake.project_types" multiple style="flex:1;min-width:0"><el-option v-if="form.project_intake.project_types?.includes('escort')" label="陪同口译（历史类型）" value="escort" disabled /><el-option v-for="item in interpretationTypeOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select><InterpretationTypeHelp /></div></el-form-item>
            <el-form-item label="具体任务"><el-input v-model="form.project_intake.task_description" type="textarea" :rows="2" /></el-form-item>
            <el-form-item label="地点" prop="project_intake.locations">
              <el-input v-model="interpretationLocationText" clearable placeholder="请输入地点，如：广州" />
            </el-form-item>
            <el-form-item label="预定时段" prop="project_intake.time_ranges">
              <div class="intake-list-field">
                <div class="intake-list-header intake-list-header--field intake-list-header--actions-only"><el-button link type="primary" @click="addIntakeTimeRange">增加时段</el-button></div>
                <div v-for="(item,index) in form.project_intake.time_ranges" :key="index" class="intake-inline-row">
                  <StableDateTimePicker
                    :model-value="item.scheduled_start"
                    placeholder="开始时间"
                    @update:model-value="(value) => handleInterpretationTimeRangeChange(index, 'scheduled_start', value)"
                  />
                  <StableDateTimePicker
                    :model-value="item.scheduled_end"
                    placeholder="结束时间"
                    @update:model-value="(value) => handleInterpretationTimeRangeChange(index, 'scheduled_end', value)"
                  />
                  <el-button
                    link
                    type="danger"
                    :disabled="form.project_intake.time_ranges.length <= 1"
                    @click="removeIntakeTimeRange(index)"
                  >删除</el-button>
                </div>
              </div>
            </el-form-item>
            <el-form-item label="口译方向" prop="project_intake.language_directions">
              <div class="intake-list-field">
                <div class="intake-list-header intake-list-header--field">
                  <span>每个方向填写对应需求人数；合计 {{ interpretationRequiredTotal }} 人</span>
                  <el-button link type="primary" @click="addIntakeDirection">增加方向</el-button>
                </div>
                <div v-for="(item,index) in form.project_intake.language_directions" :key="index" class="intake-inline-row">
                  <el-select v-model="item.source_language_id" filterable placeholder="语种 A"><el-option v-for="lang in languageOptions" :key="lang.id" :label="lang.label" :value="lang.id" /></el-select>
                  <el-select v-model="item.target_language_id" filterable placeholder="语种 B"><el-option v-for="lang in languageOptions" :key="lang.id" :label="lang.label" :value="lang.id" /></el-select>
                  <el-input-number v-model="item.required_count" :min="1" :precision="0" placeholder="需求人数" class="intake-direction-count" />
                  <el-button
                    link
                    type="danger"
                    :disabled="form.project_intake.language_directions.length === 1"
                    @click="removeIntakeDirection(index)"
                  >删除</el-button>
                </div>
              </div>
            </el-form-item>
          </template>

          <template v-else-if="isAnnotationConsultationType(form.consultation_type)">
            <el-form-item label="项目子类型" prop="project_intake.project_types"><el-select v-model="form.project_intake.project_types" multiple filterable allow-create style="width:100%"><el-option v-for="item in annotationTypeOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item>
            <el-form-item label="具体任务" prop="project_intake.task_description"><el-input v-model="form.project_intake.task_description" type="textarea" :rows="2" /></el-form-item>
            <el-form-item label="潜在需求量"><el-input v-model="form.project_intake.potential_demand" /></el-form-item>
            <el-form-item label="语言范围" prop="project_intake.language_items">
              <div class="intake-list-field">
                <div class="intake-list-header intake-list-header--field"><span>至少保留一组语种</span><el-button link type="primary" @click="addAnnotationLanguage">增加语言</el-button></div>
                <div v-for="(item,index) in form.project_intake.language_items" :key="index" class="intake-inline-row">
                  <el-select v-model="item.source_language_id" filterable placeholder="语种"><el-option v-for="lang in languageOptions" :key="lang.id" :label="lang.label" :value="lang.id" /></el-select>
                  <el-select v-model="item.target_language_id" filterable clearable placeholder="目标语种（可选）"><el-option v-for="lang in languageOptions" :key="lang.id" :label="lang.label" :value="lang.id" /></el-select>
                  <el-button link type="danger" @click="form.project_intake.language_items.splice(index,1)">删除</el-button>
                </div>
              </div>
            </el-form-item>
          </template>

          <template v-else-if="isRecruitmentConsultationType(form.consultation_type)">
            <el-row :gutter="20"><el-col :xs="24" :md="12"><el-form-item label="职位名称/类型" prop="project_intake.position_title"><el-input v-model="form.project_intake.position_title" /></el-form-item></el-col><el-col :xs="24" :md="12"><el-form-item label="招聘人数" prop="project_intake.headcount_min"><div class="intake-inline-row"><el-input-number v-model="form.project_intake.headcount_min" :min="1" /><span>至</span><el-input-number v-model="form.project_intake.headcount_max" :min="form.project_intake.headcount_min || 1" /></div></el-form-item></el-col></el-row>
            <el-form-item label="职位描述"><el-input v-model="form.project_intake.job_description" type="textarea" :rows="3" /></el-form-item>
            <el-form-item label="外语/翻译方向" prop="project_intake.language_directions">
              <div class="intake-list-field">
                <div class="intake-list-header intake-list-header--field"><span>可选，确认建项时会同步到招聘项目</span><el-button link type="primary" @click="addRecruitmentDirection">增加方向</el-button></div>
                <div v-for="(item,index) in form.project_intake.language_directions" :key="index" class="intake-inline-row">
                  <el-select v-model="item.direction_type" style="width:126px" @change="item.direction_type==='single' && (item.target_language_id='')">
                    <el-option label="单语/方言" value="single" />
                    <el-option label="翻译方向" value="translation" />
                  </el-select>
                  <el-select v-model="item.source_language_id" filterable placeholder="语种/方言"><el-option v-for="lang in languageOptions" :key="lang.id" :label="lang.label" :value="lang.id" /></el-select>
                  <el-select v-if="item.direction_type==='translation'" v-model="item.target_language_id" filterable placeholder="目标语种"><el-option v-for="lang in languageOptions" :key="lang.id" :label="lang.label" :value="lang.id" /></el-select>
                  <el-button link type="danger" @click="form.project_intake.language_directions.splice(index,1)">删除</el-button>
                </div>
              </div>
            </el-form-item>
            <el-row :gutter="20"><el-col :xs="24" :md="12"><el-form-item label="拟履职周期" prop="project_intake.employment_range"><el-date-picker v-model="form.project_intake.employment_range" type="daterange" value-format="YYYY-MM-DD" clearable style="width:100%" /></el-form-item></el-col><el-col :xs="24" :md="12"><el-form-item label="工作地点" prop="project_intake.work_location"><el-input v-model="form.project_intake.work_location" /></el-form-item></el-col></el-row>
          </template>
        </div>

        <section class="form-section consultation-form-section">
          <div class="consultation-form-section__header">
            <h3>跟进信息</h3>
          </div>

          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="跟进状态" prop="follow_up_status">
                <el-input v-model="form.follow_up_status" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="跟进时间" prop="follow_up_time">
                <el-date-picker
                  v-model="form.follow_up_time"
                  type="datetime"
                  placeholder="选择日期时间"
                  style="width: 100%"
                  value-format="YYYY-MM-DD HH:mm:ss"
                  format="YYYY-MM-DD HH:mm"
                  time-format="HH:mm"
                  :show-now="true"
                  :show-confirm="true"
                  :show-footer="true"
                />
              </el-form-item>
            </el-col>
          </el-row>

          <section class="personnel-assignment-section">
          <button
            type="button"
            class="personnel-assignment-toggle"
            :aria-expanded="personnelAssignmentExpanded"
            @click="personnelAssignmentExpanded = !personnelAssignmentExpanded"
          >
            <span class="personnel-assignment-heading">
              <span class="personnel-assignment-title">人员分配</span>
              <span class="personnel-assignment-summary">{{ personnelAssignmentSummary }}</span>
            </span>
            <span class="personnel-assignment-action">
              {{ personnelAssignmentExpanded ? '收起' : '展开调整' }}
              <el-icon class="personnel-assignment-arrow" :class="{ 'is-expanded': personnelAssignmentExpanded }">
                <ArrowDown />
              </el-icon>
            </span>
          </button>

          <el-collapse-transition>
            <div v-show="personnelAssignmentExpanded" class="personnel-assignment-fields">
              <el-row :gutter="20">
                <el-col :span="12">
                  <el-form-item label="客户经理" prop="customer_service_id">
                    <el-select
                      v-model="form.customer_service_id"
                      filterable
                      clearable
                      placeholder="请选择客户经理"
                      style="width: 100%"
                    >
                      <el-option
                        v-for="user in userOptions"
                        :key="user.id"
                        :label="user.full_name || user.username"
                        :value="user.id"
                      />
                    </el-select>
                  </el-form-item>
                </el-col>
                <el-col :span="12">
                  <el-form-item label="销售人员" prop="sales_person_id">
                    <el-select
                      v-model="form.sales_person_id"
                      filterable
                      clearable
                      placeholder="请选择销售人员"
                      style="width: 100%"
                    >
                      <el-option
                        v-for="user in userOptions"
                        :key="user.id"
                        :label="user.full_name || user.username"
                        :value="user.id"
                      />
                    </el-select>
                  </el-form-item>
                </el-col>
              </el-row>

              <el-row :gutter="20">
                <el-col :span="12">
                  <el-form-item label="编辑人" prop="editor_id">
                    <el-select
                      v-model="form.editor_id"
                      filterable
                      clearable
                      placeholder="请选择编辑人"
                      style="width: 100%"
                    >
                      <el-option
                        v-for="user in userOptions"
                        :key="user.id"
                        :label="user.full_name || user.username"
                        :value="user.id"
                      />
                    </el-select>
                  </el-form-item>
                </el-col>
                <el-col :span="12">
                  <el-form-item label="跟进人" prop="follow_up_person_id">
                    <el-select
                      v-model="form.follow_up_person_id"
                      filterable
                      clearable
                      placeholder="请选择跟进人"
                      style="width: 100%"
                    >
                      <el-option
                        v-for="user in userOptions"
                        :key="user.id"
                        :label="user.full_name || user.username"
                        :value="user.id"
                      />
                    </el-select>
                  </el-form-item>
                </el-col>
              </el-row>
              <CollapsibleHint><div class="personnel-assignment-hint">默认使用当前用户；仅在需要转交或协作时调整。</div></CollapsibleHint>
            </div>
          </el-collapse-transition>
          </section>

          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="跟进备注" prop="follow_up_remarks">
                <el-input v-model="form.follow_up_remarks" type="textarea" :rows="2" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="备注" prop="remarks">
                <el-input v-model="form.remarks" type="textarea" :rows="2" />
              </el-form-item>
            </el-col>
          </el-row>
        </section>
        </template>
      </AppForm>
      </div>

      <template #footer>
        <el-button v-if="!form.id" type="warning" plain :disabled="formSubmitting" @click="clearConsultationForm">清空</el-button>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="formSubmitting" @click="handleSubmit()">保存</el-button>
      </template>
    </DraggableFormDialog>

    <ConsultationWorkReportDialog v-if="pendingWorkReportId" :key="pendingWorkReportId" :consultation-id="pendingWorkReportId" @saved="handleWorkReportSaved" />
    <!-- 咨询确认、建项与内部邮件发送中间层 -->
    <DraggableFormDialog
      v-model="confirmationDialogVisible"
      class="consultation-confirmation-dialog"
      title="确认咨询并生成项目"
      width="min(720px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      top="8vh"
      :before-close="done => { if (!confirmationSubmitting && !confirmationImageUploading) done() }"
      @close="resetConfirmationDraft"
    >
      <template #header>
        <DialogFieldSearchHeader
          ref="confirmationFieldSearchRef"
          v-model="confirmationFieldSearchKeyword"
          title="确认咨询并生成项目"
          :fetch-suggestions="fetchConfirmationFieldSuggestions"
          placeholder="搜索字段，如文件名称"
          @select="locateConfirmationField"
          @clear="clearConfirmationFieldSearch"
        />
      </template>
      <template #usage>
        <p v-if="confirmationActionMode === 'link' && !confirmationPreview.existing_project_id">选择已有项目，核对订单号和客户后点击“确认并关联所选项目”。系统将咨询更新为“已确认”并绑定该项目，不会重复建单、发送确认邮件或新建项目群。</p>
        <p v-else-if="confirmationIsDevelopment">核对客户，填写项目分工和交付时间。确认后项目将保存至开发/AI项目。</p>
        <p v-else>核对咨询与项目信息，选择只建项或同时发送通知。确认后将更新咨询状态并生成对应项目。发送前请核对收件人和内容，邮件投递失败不会回滚已生成的项目。</p>
      </template>
      <div ref="confirmationEditorRef" v-loading="confirmationPreviewLoading" class="confirmation-preview-body" data-auto-draft="off" :inert="confirmationSubmitting">
        <div v-if="!confirmationPreview.existing_project_id" class="confirmation-mode-switch">
          <el-radio-group v-model="confirmationActionMode" size="small">
            <el-radio-button value="create">生成新项目</el-radio-button>
            <el-radio-button value="link">关联已有项目（补录专用）</el-radio-button>
          </el-radio-group>
        </div>
        <template v-if="confirmationActionMode === 'link' && !confirmationPreview.existing_project_id">
          <div class="confirmation-link-picker-card">
            <template v-if="confirmationLinkedProject">
              <div class="confirmation-link-picker-card__summary">
                <el-tag type="success" size="small" effect="plain">已选项目</el-tag>
                <strong>{{ confirmationLinkedProject.order_no }}</strong>
                <span v-if="confirmationLinkedProject.project_name"> · {{ confirmationLinkedProject.project_name }}</span>
                <span v-if="confirmationLinkedProject.client_short_name || confirmationLinkedProject.client_name">
                  （{{ confirmationLinkedProject.client_short_name || confirmationLinkedProject.client_name }}）
                </span>
              </div>
              <div class="confirmation-link-picker-card__actions">
                <el-button type="primary" plain size="small" @click="openLinkDialogForConfirmation">更换项目</el-button>
                <el-button link type="info" size="small" @click="confirmationLinkedProject = null">清除</el-button>
              </div>
            </template>
            <template v-else>
              <div class="confirmation-link-picker-card__empty">尚未选择要关联的已有项目</div>
              <el-button type="primary" plain @click="openLinkDialogForConfirmation">选择已有项目</el-button>
            </template>
          </div>
        </template>
        <template v-else>
        <el-descriptions :column="2" border size="small" class="confirmation-summary">
          <el-descriptions-item label="咨询类型">{{ confirmationTypeLabel }}</el-descriptions-item>
          <el-descriptions-item label="预计订单号">{{ confirmationPreview.order_no || '-' }}</el-descriptions-item>
          <el-descriptions-item label="客户简称" :client-row="confirmationPreview">{{ confirmationPreview.client_short_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="客户联系人联系方式">{{ confirmationPreview.manager_contact || '-' }}</el-descriptions-item>
          <el-descriptions-item v-if="!confirmationIsDevelopment" label="发件人" :span="2">
            {{ confirmationPreview.sender_name || '未识别' }}
            <span v-if="confirmationPreview.sender_email"> · {{ confirmationPreview.sender_email }}</span>
            <el-tag
              v-if="confirmationPreview.sender_mode === 'personal'"
              size="small"
              :type="confirmationPreview.sender_verified ? 'success' : 'warning'"
              effect="plain"
            >个人邮箱</el-tag>
            <el-button
              v-if="confirmationPreview.sender_mode === 'personal' && !confirmationPreview.sender_verified"
              type="primary"
              link
              @click="openMailProfile"
            >查看发件邮箱状态</el-button>
          </el-descriptions-item>
        </el-descriptions>
        <AppForm v-if="confirmationIsDevelopment" ref="confirmationFormRef" :model="confirmationForm" label-width="120px" @submit.prevent>
          <el-alert v-if="confirmationPreview.existing_project_id" type="info" :closable="false"
            :title="'已关联项目「' + confirmationPreview.project_name + '」，确认后保留原项目及进度。'" />
          <template v-else>
            <el-form-item label="项目名称" prop="projectName" :rules="confirmationNameRules">
              <el-input v-model="confirmationForm.projectName" maxlength="255" />
            </el-form-item>
            <el-form-item label="项目子类型" prop="development.project_subtype" :rules="requiredDevelopmentField('项目子类型')">
              <el-select v-model="confirmationForm.development.project_subtype">
                <el-option v-for="item in developmentOptions.types" :key="item" :value="item"/>
              </el-select>
            </el-form-item>
            <el-form-item v-for="(label, key) in developmentRoles" :key="key" :label="label"
              :prop="'development.' + key" :rules="requiredDevelopmentField(label)">
              <el-select v-model="confirmationForm.development[key]" :multiple="key !== 'client_manager_id'" filterable clearable>
                <el-option v-for="person in developmentOptions.people" :key="person.id" :value="person.id" :label="person.name">
                  {{ person.name }} · {{ person.departments.join(' / ') || person.username }}
                </el-option>
              </el-select>
            </el-form-item>
            <el-form-item v-for="(label, key) in developmentDates" :key="key" :label="label"
              :prop="'development.' + key" :rules="developmentDateRules(key, label)">
              <el-date-picker v-model="confirmationForm.development[key]" type="datetime" style="width:100%" value-format="YYYY-MM-DD HH:mm:ss"/>
            </el-form-item>
            <el-form-item label="项目备注" prop="remarks">
              <el-input v-model="confirmationForm.remarks" type="textarea" :rows="3" maxlength="10000" show-word-limit/>
            </el-form-item>
          </template>
        </AppForm>
        <AppForm v-else :model="confirmationForm" ref="confirmationFormRef" label-width="120px" @submit.prevent>
          <el-form-item
            :label="confirmationIsTranslation && !confirmationPreview.sub_order_count ? '文件名称' : '项目名称'"
            prop="projectName"
            :rules="confirmationNameRules"
          >
            <ReadonlyField v-if="confirmationPreview.project_type==='translation'" :model-value="confirmationForm.projectName" source="auto" /><el-input v-else v-model="confirmationForm.projectName" maxlength="255" show-word-limit @input="regenerateConfirmationSubject" />
            <CollapsibleHint><div class="project-name-hint">{{confirmationPreview.project_type==='translation'?'从咨询临时订单带入，确认建项后同步转为正式笔译项目名称':'已按“客户简称-当前日期”预填，可在确认前修改'}}</div></CollapsibleHint>
          </el-form-item>
          <el-form-item label="标题前缀">
            <el-select
              v-model="confirmationForm.subjectPrefix"
              filterable
              allow-create
              default-first-option
              clearable
              placeholder="可直接选择常用前缀，也可自行输入"
              style="width: 100%"
              @change="regenerateConfirmationSubject"
            >
              <el-option v-for="item in COMMON_SUBJECT_PREFIX_OPTIONS" :key="item" :label="item" :value="item" />
            </el-select>
          </el-form-item>
          <el-form-item v-if="confirmationPreview.project_type !== 'translation'" label="客户单号/标识">
            <el-input
              v-model="confirmationForm.customerOrderNo"
              maxlength="150"
              show-word-limit
              clearable
              @input="regenerateConfirmationSubject"
            />
          </el-form-item>
          <template v-if="confirmationPreview.project_type === 'translation'">
            <el-form-item label="客户联系人联系方式" prop="managerContact">
              <el-input
                v-model="confirmationForm.managerContact"
                maxlength="100"
                show-word-limit
                clearable
                placeholder="可在此补充，填写后将同步到客户资料"
                @input="handleConfirmationManagerContactInput"
              />
            </el-form-item>
            <el-form-item
              label="项目子类型"
              prop="serviceContent"
              :rules="[{ required: true, message: '请选择或输入项目子类型', trigger: 'change' }]"
            >
              <el-select
                v-model="confirmationForm.serviceContent"
                filterable
                allow-create
                default-first-option
                clearable
                placeholder="请选择翻译、排版，或输入自定义内容"
                style="width: 100%"
                @change="refreshConfirmationMailPreview"
              >
                <el-option v-for="item in serviceContentOptions" :key="item" :label="item" :value="item" />
              </el-select>
            </el-form-item>
            <el-form-item
              label="翻译方向"
              prop="languagePair"
              :rules="[{ required: true, message: '请选择翻译方向', trigger: 'change' }]"
            >
              <LanguagePairSelect allow-quick-input :hint-reset-key="confirmationDialogVisible"
                :model-value="confirmationForm.languagePair"
                @update:model-value="handleConfirmationLanguagePairChange"
              />
            </el-form-item>
          </template>
          <template v-if="confirmationPreview.project_type==='translation'">
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="临时母订单号">{{temporaryTranslationNumber(confirmationSource.consultation_code||form.consultation_code)}}</el-descriptions-item>
              <el-descriptions-item label="原文路径">{{confirmationSource.project_intake?.translation_draft?.source_path||'-'}}</el-descriptions-item>
              <el-descriptions-item label="客户类型">{{confirmationSource.project_intake?.translation_draft?.customer_type||'-'}}</el-descriptions-item>
              <el-descriptions-item label="是否需对账单">{{confirmationSource.project_intake?.translation_draft?.statement_required===false?'不需要':'需要'}}</el-descriptions-item>
            </el-descriptions>
            <el-form-item label="客户专业要求"><el-input v-model="confirmationForm.professional" type="textarea" @change="refreshConfirmationMailPreview" /></el-form-item>
            <el-form-item label="客户特殊要求"><el-input v-model="confirmationForm.special" type="textarea" @change="refreshConfirmationMailPreview" /></el-form-item>
          </template>
          <el-form-item label="补充说明"><ProjectSupplementInput v-model="confirmationForm.remarks" new-customer :rows="3" placeholder="可继续填写本项目的补充说明，将随会话发送" @change="refreshConfirmationMailPreview" /></el-form-item>
          <el-form-item label="收件人" required>
            <InternalMailRecipientSelector
              v-model="confirmationForm.toUserIds"
              :users="validInternalUsers"
              :groups="confirmationRecipientGroups"
              placeholder="请选择收件人"
            />
          </el-form-item>
          <el-form-item label="抄送">
            <InternalMailRecipientSelector
              v-model="confirmationForm.ccUserIds"
              :users="validInternalUsers"
              :groups="confirmationRecipientGroups"
              :excluded-user-ids="confirmationForm.toUserIds"
              placeholder="请选择抄送人"
            />
          </el-form-item>
          <el-form-item label="邮件主题" required>
            <el-input v-model="confirmationForm.emailSubject" @input="customMailSubject = true" type="textarea" :rows="2" maxlength="1000" />
          </el-form-item>
          <MailDraftRestoredAlert :sync-status="confirmationMailDraft.syncStatus.value" :saved-at="confirmationMailDraft.restoredAt.value" :written-at="confirmationMailDraft.savedAt.value || ''" :disabled="confirmationPreviewLoading || confirmationSubmitting" @reset="resetConfirmationMailContent" />
          <el-form-item label="邮件正文" required>
            <MailBodyEditor
              ref="confirmationBodyEditorRef"
              retain-draft-images
              v-model="confirmationForm.emailBody"
              v-model:html-value="confirmationForm.emailBodyHtml"
              :images="confirmationForm.inlineImages"
              @update:images="confirmationForm.inlineImages = $event"
              @uploading-change="confirmationImageUploading = $event"
            />
          </el-form-item>
          <el-form-item v-if="confirmationMissingFields.length" label="缺失字段">
            <div class="missing-field-list">
              <el-tag v-for="item in confirmationMissingFields" :key="item" type="warning" effect="plain">{{ item }}</el-tag>
              <span class="missing-field-hint">核心缺失项会阻止确认，其余字段只提示。</span>
            </div>
          </el-form-item>
          <el-alert v-if="confirmationPreview.blocking_reasons?.length" :title="confirmationPreview.blocking_reasons.join('；')" type="error" :closable="false" show-icon />
        </AppForm>
        </template>
      </div>
      <template #footer>
        <el-alert v-if="confirmationSubmitError" :title="confirmationSubmitError" :type="confirmationRecoveredProject ? 'warning' : 'error'" :closable="false" show-icon style="margin-bottom: 12px; text-align: left" />
        <el-button v-if="confirmationRecoveredProject" type="primary" @click="openRecoveredConfirmationProject">查看已生成项目</el-button>
        <el-button :disabled="confirmationSubmitting || confirmationImageUploading" @click="confirmationDialogVisible = false">取消</el-button>
        <template v-if="confirmationActionMode === 'link' && !confirmationPreview.existing_project_id">
          <el-button
            type="primary"
            :loading="confirmationSubmitting && confirmationSubmitAction === 'link-existing'"
            :disabled="confirmationSubmitting || !confirmationLinkedProject"
            @click="handleConfirmLinkExistingProject"
          >
            确认并关联所选项目
          </el-button>
        </template>
        <el-button v-else-if="confirmationIsDevelopment" type="primary" :loading="confirmationSubmitting"
          :disabled="confirmationPreviewLoading || !confirmationPreview.order_no" @click="handleConfirmConsultation(false)">
          {{ confirmationPreview.existing_project_id ? '确认并查看项目' : '确认建项' }}
        </el-button>
        <template v-else>
        <el-button
          :loading="confirmationSubmitting && confirmationSubmitAction === 'project-only'"
          :disabled="confirmationSubmitting || confirmationImageUploading || confirmationPreviewLoading || !confirmationPreview.order_no"
          @click="handleConfirmConsultation(false)"
        >只建项（不发邮件）</el-button>
        <el-button
          type="primary"
          :loading="confirmationSubmitting && confirmationSubmitAction === 'with-email'"
          :disabled="!!confirmationRecoveredProject || confirmationSubmitting || confirmationImageUploading || confirmationPreviewLoading || !confirmationPreview.order_no || !confirmationPreview.can_send || !confirmationForm.toUserIds.length || !confirmationForm.emailSubject.trim() || !confirmationForm.emailBody.trim()"
          @click="handleConfirmConsultation(true)"
        >确认建项并发送邮件</el-button>
        <template v-if="['translation','interpretation','annotation','recruitment','development'].includes(confirmationPreview.project_type)">
          <ConversationAudiencePicker v-model="confirmationChatAudience" :disabled="confirmationSubmitting" audience-endpoint="/consultations/translation-chat/audience" />
          <el-button :loading="confirmationSubmitting&&confirmationSubmitAction==='chat'" :disabled="!!confirmationRecoveredProject||confirmationSubmitting||confirmationPreviewLoading||!confirmationPreview.order_no" @click="handleConfirmConsultation(false,true)">确认建项并发送会话</el-button>
          <el-button type="primary" :loading="confirmationSubmitting&&confirmationSubmitAction==='chat-email'" :disabled="!!confirmationRecoveredProject||confirmationSubmitting||confirmationPreviewLoading||!confirmationPreview.can_send||!confirmationForm.toUserIds.length" @click="handleConfirmConsultation(true,true)">确认建项并发送会话和邮件</el-button>
        </template>
        </template>
      </template>
    </DraggableFormDialog>
    <ConsultationLinkProjectDialog
      v-model="linkProjectDialog.visible"
      :consultation-type="linkProjectDialog.consultationType"
      :client-id="linkProjectDialog.clientId"
      :consultation-code="linkProjectDialog.consultationCode"
      :confirm-text="linkProjectDialog.confirmText"
      :submitting="linkProjectDialog.submitting"
      :show-backfill-option="linkProjectDialog.mode === 'form'"
      :default-backfill="!form.id"
      @confirm="handleLinkProjectDialogConfirm"
    />
    <DraggableFormDialog v-model="analysisVisible" title="新咨询数据分析" width="min(1280px, calc(100vw - 32px))" top="5vh" class="consultation-analysis-dialog" append-to-body destroy-on-close><DataAnalysis v-if="analysisVisible"/><template #footer><el-button @click="analysisVisible=false">关闭</el-button></template></DraggableFormDialog>
    <ConsultationFailureReasonDialog v-model="failureDialogVisible" :initial-value="failureInitialValue" @confirm="finishFailureReason" @cancel="finishFailureReason(null)" />
  </el-card>
</template>

<script setup>
import { useFilterSession } from '@/composables/useFilterSession'
import ProjectSupplementInput from '@/components/common/ProjectSupplementInput.vue'
import {withNewCustomerSupplement} from '@/utils/projectSupplement'


import {pairedProjectTypes} from "@/utils/annotationPaired"
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
import { TRANSLATION_SERVICE_TASKS } from '@/utils/translationServiceContent'
import { projectTypeOptions as interpretationTypeOptions } from '@/utils/interpretationProjectDetail'
import InterpretationTypeHelp from '@/components/interpretation/InterpretationTypeHelp.vue'
import ClientContactNamesEditor from '@/components/common/ClientContactNamesEditor.vue'
import ConsultationFailureReasonDialog from '@/components/common/ConsultationFailureReasonDialog.vue'
import ClientNameGuidance from '@/components/common/ClientNameGuidance.vue'
import OrderedTableColumns from '@/components/common/OrderedTableColumns.vue'
const ConsultationFollowUps=defineAsyncComponent(()=>import('./components/ConsultationFollowUps.vue'))
const DataAnalysis=defineAsyncComponent(()=>import('./DataAnalysis.vue'))
const analysisVisible=ref(false)
const props=defineProps({embedded:Boolean,myProjects:Boolean})
import { managedProjectFilters } from "@/utils/managedProjectFilters"
import { ref, reactive, computed, onMounted, onBeforeUnmount, nextTick, watch, defineAsyncComponent } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import ConsultationWorkReportDialog from './components/ConsultationWorkReportDialog.vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, CaretBottom, Plus } from '@element-plus/icons-vue'
import api from '@/api'
import * as consultationApi from '@/api/consultations'
import * as mailApi from '@/api/businessMails'
import BatchDeleteToolbar from '@/components/common/BatchDeleteToolbar.vue'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import AdvancedFilterPopover from '@/components/common/AdvancedFilterPopover.vue'
import CompactFilterGrid from '@/components/common/CompactFilterGrid.vue'
import ListFilterSelect from '@/components/common/ListFilterSelect.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import * as clientApi from '@/api/clients'
import * as userApi from '@/api/users'
import { getProjectLanguages } from '@/api/projectLanguages'
import { buildAutoProjectName } from '@/utils/projectNaming'
import { translationFileNameError } from '@/utils/translationFileName'
import { buildTranslationEmailSubject } from '@/utils/translationEmailSubject'
import { businessDateTimeInputValue, formatDateTimeMinute as formatDatetime } from '@/utils/dateTime'
import { useBatchDelete } from '@/composables/useBatchDelete'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import { useFormDraft } from '@/composables/useFormDraft'
import {useBusinessNumber} from '@/composables/useBusinessNumber'
import ClickableColumnHeader from '@/components/common/ClickableColumnHeader.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import InternalMailRecipientSelector from '@/components/common/InternalMailRecipientSelector.vue'
import MailDraftRestoredAlert from '@/components/common/MailDraftRestoredAlert.vue'
import { useMailDraftCache, projectMailDraftKey, validDraftRecipients } from '@/composables/useMailDraftCache'
import MailBodyEditor from '@/components/common/MailBodyEditor.vue'
import LanguagePairSelect from '@/components/LanguagePairSelect.vue'
import PrimaryEditButton from '@/components/common/PrimaryEditButton.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import StableDateTimePicker from '@/components/common/StableDateTimePicker.vue'
import {
  switchConsultationIntake,
  normalizeConsultationIntakePriority,
  interpretationDirectionsError,
  interpretationTimeRangesError,
} from '@/utils/consultationIntakeValidation'
import InlineTextField from '@/components/common/InlineTextField.vue'
import {materializeFormSections} from '@/utils/lazyFormSections.js'
const ConsultationTranslationOrders=defineAsyncComponent(()=>import('@/components/consultation/ConsultationTranslationOrders.vue'))
import ConsultationLinkProjectDialog from '@/components/consultation/ConsultationLinkProjectDialog.vue'
import ConversationAudiencePicker from '@/components/common/ConversationAudiencePicker.vue'
import {emptyTranslationDraft,consultationTranslationReady,temporaryTranslationNumber,temporaryFolderChildCount} from '@/utils/consultationTranslationDraft'
import { hasPermission } from '@/utils/permission'
import { COMMON_SUBJECT_PREFIX_OPTIONS } from '@/utils/emailSubject'
import { createEmptyWordCountMatrix, formatWordCountMatrix, normalizeWordCountMatrix } from '@/utils/wordCountMatrix'
import { PROJECT_LIST_COLUMN_WIDTHS } from '@/constants/projectListTable'
import { countActiveFilters, createFilterModel, resetFilterModel, serializeFieldFilters } from '@/utils/listFieldFilters'

const route = useRoute()
const router = useRouter()
const failureDialogVisible = ref(false), failureInitialValue = ref(null)
let failureResolver = null
const failureReasonText = value => value ? `${value.reason}${value.details ? `：${value.details}` : ''}` : '尚未填写未成交原因'
function requestFailureReason(initial) {
  if (failureResolver) finishFailureReason(null)
  failureInitialValue.value = initial ? { ...initial } : null
  failureDialogVisible.value = true
  return new Promise(resolve => { failureResolver = resolve })
}
function finishFailureReason(value) {
  const resolve = failureResolver
  failureResolver = null; failureDialogVisible.value = false
  resolve?.(value)
}
async function handleFormStatusChange(value) {
  if (value === form.status) return
  if (value === 'failed') {
    const result = await requestFailureReason(form.failure_reason)
    if (!result) return
    form.failure_reason = result
  }
  form.status = value
  if(value===CONFIRMED_CONSULTATION_STATUS&&isTranslationConsultationType(form.consultation_type)){
    formRef.value?.clearValidate()
    ElMessageBox.alert('新增（临时）母订单：填写项目名称，或提取文件名即可。新增（临时）母子订单：填写原文路径，并提取至少两个文件名。工作量、客户类型等未标星内容可暂不填写。完成后点击保存进入建项窗口。','已确认 · 建项准备',{confirmButtonText:'知道了',type:'info'}).catch(()=>{})
  }
}
async function editFormFailureReason() {
  const result = await requestFailureReason(form.failure_reason)
  if (result) form.failure_reason = result
}
const pendingWorkReportId = ref(null)
async function restorePendingWorkReport(){
  const rows=await consultationApi.getPendingConsultationReports()
  pendingWorkReportId.value=rows[0]?.id||null
}
async function handleWorkReportSaved({result,continueCreate,dismissed,deferred} = {}){
  pendingWorkReportId.value=null
  if(deferred)return
  if(!dismissed && result?.report_date)ElMessage.success(`已加入 ${result.report_date} 工作报告`)
  await restorePendingWorkReport()
  if(!pendingWorkReportId.value && continueCreate)await handleAdd()
  await fetchData()
}
function pendingBeforeUnload(event){if(pendingWorkReportId.value){event.preventDefault();event.returnValue=''}}
onBeforeRouteLeave(()=>{if(!pendingWorkReportId.value)return true;ElMessage.warning('请先保存本次新咨询工作报告');return false})
const loading = ref(false)
const dialogVisible = ref(false)
const dialogTitle = ref('新增咨询')
const formRef = ref(null)
const translationOrdersRef=ref(null)
const consultationEditorRef = ref(null)
const {
  fieldSearchRef,
  fieldSearchKeyword,
  fetchFieldSuggestions,
  locateDialogField,
  clearFieldSearch,
} = useDialogFieldSearch(consultationEditorRef)
const userOptions = ref([])
const languageOptions = ref([])
const detailCache = reactive({})
const detailLoadingId = ref(null)
const clientDetailCache = reactive({})
const clientDetailLoadingId = ref(null)
const clientSearchLoading = ref(false)

// 口译/笔译咨询确认中间层
const confirmationDialogVisible = ref(false)
const confirmationPreviewLoading = ref(false)
const confirmationSubmitting = ref(false)
const confirmationSubmitAction = ref('')
const confirmationSubmitError = ref('')
const confirmationRecoveredProject = ref(null)
const confirmationChatAudience=ref([]),confirmationChatKey=ref('')
const confirmationActionMode = ref('create')
const confirmationLinkedProject = ref(null)
const pendingLinkProject = ref(null)
const linkingConsultationId = ref(null)
const linkProjectDialog = reactive({
  visible: false,
  mode: 'row',
  consultationId: null,
  consultationType: '',
  clientId: '',
  consultationCode: '',
  confirmText: '确认关联',
  submitting: false,
})
const formSubmitting = ref(false)
const editorLoading = ref(false)
const createIdempotencyKey = ref('')
const confirmationFormRef = ref(null)
const confirmationEditorRef = ref(null)
const {
  fieldSearchRef: confirmationFieldSearchRef,
  fieldSearchKeyword: confirmationFieldSearchKeyword,
  fetchFieldSuggestions: fetchConfirmationFieldSuggestions,
  locateDialogField: locateConfirmationField,
  clearFieldSearch: clearConfirmationFieldSearch,
} = useDialogFieldSearch(confirmationEditorRef)
const confirmationBodyEditorRef = ref(null)
const confirmationImageUploading = ref(false)
const confirmationRecipientGroups = ref([])
let confirmationMailPreviewRequestId = 0
let confirmationMailPreviewController = null
let confirmationManagerContactPreviewTimer = null
let confirmationRecipientGroupsLoaded = false
let confirmationRecipientGroupsPromise = null
let editorSessionId = 0
let subClientRequestId = 0
const confirmationContext = reactive({ mode: '', consultationId: null, consultationPayload: null, row: null, continueCreate: false })
const confirmationSource=computed(()=>confirmationContext.consultationPayload||confirmationContext.row||{})
const confirmationForm = reactive({
  projectName: '', subjectPrefix: '', customerOrderNo: '', managerContact: '', serviceContent: '', languagePair: '',
  emailSubject: '', emailBody: '', emailBodyHtml: '', inlineImages: [], toUserIds: [], ccUserIds: [],
})
const confirmationPreview = reactive({
  project_type: '', order_no: '', existing_project_id:null, client_short_name: '', manager_contact: '',
  language_pair: '', customer_deadline_time: null, sub_order_count: 0,
  project_name: '', customer_order_no: '', email_subject_preview: '', missing_fields: [],
  to_users: [], cc_users: [], email_body: '', can_send: false, blocking_reasons: [],
  sender_mode: 'system', sender_name: '', sender_email: '', sender_verified: false,
})
const CONFIRMED_CONSULTATION_STATUS = 'success'
const confirmationIsDevelopment = computed(() => isDevelopmentConsultationType(confirmationSource.value.consultation_type))
const developmentOptions = ref({ types: [], people: [] })
const developmentRoles = { client_manager_id: '客户经理', project_manager_ids: '项目经理', assignee_ids: '任务承担人' }
const developmentDates = { customer_consultation_time: '需求时间', delivery_time: '交付时间' }
const requiredDevelopmentField = label => ({ required: true, message: '请选择' + label, trigger: 'change' })
const developmentDateRules = (key, label) => {
  const rules = [requiredDevelopmentField(label)]
  if (key === 'delivery_time') rules.push({
    trigger: 'change',
    validator: (_, value, done) => done(value && value < confirmationForm.development.customer_consultation_time
      ? new Error('交付时间不能早于需求时间') : undefined),
  })
  return rules
}
const developmentPayload = () => {
  const data = { ...confirmationForm.development }
  for (const key of Object.keys(developmentDates)) data[key] = data[key].replace(' ', 'T') + '+08:00'
  return data
}
const confirmationIsTranslation = computed(() => confirmationPreview.project_type === 'translation'
  || isTranslationConsultationType((confirmationContext.consultationPayload || confirmationContext.row)?.consultation_type))
const confirmationNameHint = computed(() => confirmationIsTranslation.value
  ? confirmationPreview.sub_order_count
    ? '已有子订单的母项目可填写业务名称；各子订单保留独立文件名。'
    : '请输入单个真实文件名，包含完整扩展名，如 合同.docx。'
  : '可在确认前修改项目名称。')
const confirmationNameRules = computed(() => [{
  required: true,
  trigger: 'blur',
  validator: (_rule, value, callback) => {
    const message = confirmationIsTranslation.value
      ? translationFileNameError(value, { allowMissingExtension: !!confirmationPreview.sub_order_count })
      : (value?.trim() ? '' : '请输入项目名称')
    callback(message ? new Error(message) : undefined)
  },
}])
const confirmationNumbering=useBusinessNumber({model:()=>confirmationPreview,kind:()=>confirmationPreview.project_type,field:()=>'order_no',active:()=>confirmationDialogVisible.value&&!!confirmationPreview.project_type&&!confirmationPreview.existing_project_id,parent:()=>null,date:()=>null})
const currentUserId = localStorage.getItem('user_id') || null
const CONSULTATION_COLUMNS_STORAGE_KEY = `consultation_visible_columns:${currentUserId || 'anonymous'}`

const consultationColumnOptions = [
  { key: 'client_code', label: '客户编号', width: 108 },
  { key: 'client_name', label: '客户全称', minWidth: 160 },
  { key: 'client_short_name', label: '客户简称', minWidth: PROJECT_LIST_COLUMN_WIDTHS.clientShortName },
  { key: 'status', label: '咨询状态', width: PROJECT_LIST_COLUMN_WIDTHS.projectStatus },
  { key: 'consultation_time', label: '咨询时间', width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
  { key: 'consultation_method', label: '咨询方式', width: 96 },
  { key: 'consultation_type', label: '咨询类型', width: 112 },
  { key: 'linked_project_order_no', label: '关联项目', width: 148 },
  { key: 'client_source', label: '客户来源', width: 96 },
  { key: 'source_keyword', label: '来源关键词', minWidth: 116 },
  { key: 'handling_method', label: '处理方式', width: 96 },
  { key: 'customer_service_id', label: '客户经理', width: 88, type: 'user' },
  { key: 'sales_person_id', label: '销售人员', width: 88, type: 'user' },
  { key: 'editor_id', label: '编辑人', width: 88, type: 'user' },
  { key: 'follow_up_person_id', label: '跟进人', width: 88, type: 'user' },
  { key: 'follow_up_count', label: '跟进次数', width: PROJECT_LIST_COLUMN_WIDTHS.shortCount },
  { key: 'follow_up_time', label: '跟进时间', width: PROJECT_LIST_COLUMN_WIDTHS.dateTime, type: 'datetime' },
  { key: 'follow_up_status', label: '跟进状态', width: 116 },
  { key: 'consultation_description', label: '咨询描述', minWidth: 180 },
  { key: 'follow_up_remarks', label: '跟进备注', minWidth: 180 },
  { key: 'remarks', label: '备注', minWidth: 180 },
  { key: 'created_at', label: '创建时间', width: PROJECT_LIST_COLUMN_WIDTHS.dateTime, type: 'datetime' },
  { key: 'updated_at', label: '更新时间', width: PROJECT_LIST_COLUMN_WIDTHS.dateTime, type: 'datetime' },
]
const defaultVisibleColumnKeys = [
  'status',
  'client_short_name',
  'follow_up_person_id',
  'consultation_time',
  'client_source',
  'source_keyword',
  'handling_method',
  'customer_service_id',
  'consultation_method',
  'consultation_type',
]
const legacyDefaultVisibleColumnKeysList = [
  [
    'status',
    'client_short_name',
    'follow_up_person_id',
    'consultation_time',
    'client_source',
    'source_keyword',
    'consultation_method',
    'consultation_type',
  ],
  [
    'status',
    'client_short_name',
    'follow_up_person_id',
    'consultation_time',
    'client_source',
    'source_keyword',
    'handling_method',
    'customer_service_id',
    'consultation_method',
    'consultation_type',
    'linked_project_order_no',
  ],
]

const loadVisibleColumnKeys = () => {
  try {
    const savedKeys = JSON.parse(localStorage.getItem(CONSULTATION_COLUMNS_STORAGE_KEY) || 'null')
    if (!Array.isArray(savedKeys)) return [...defaultVisibleColumnKeys]
    const availableKeys = new Set(consultationColumnOptions.map((column) => column.key))
    const filteredKeys = savedKeys.filter((key) => availableKeys.has(key))
    const usesLegacyDefault = legacyDefaultVisibleColumnKeysList.some(
      (legacyKeys) => filteredKeys.length === legacyKeys.length
        && filteredKeys.every((key, index) => key === legacyKeys[index])
    )
    return usesLegacyDefault ? [...defaultVisibleColumnKeys] : filteredKeys
  } catch {
    localStorage.removeItem(CONSULTATION_COLUMNS_STORAGE_KEY)
    return [...defaultVisibleColumnKeys]
  }
}

const visibleColumnKeys = ref(loadVisibleColumnKeys())
const displayedConsultationColumns = computed(() => {
  const visibleKeys = new Set(visibleColumnKeys.value)
  return consultationColumnOptions.filter((column) => visibleKeys.has(column.key))
})

watch(visibleColumnKeys, (keys) => {
  localStorage.setItem(CONSULTATION_COLUMNS_STORAGE_KEY, JSON.stringify(keys))
}, { deep: true })

const resetVisibleColumns = () => {
  visibleColumnKeys.value = [...defaultVisibleColumnKeys]
}
const SEARCH_DEBOUNCE_MS = 400
let searchDebounceTimer = null
let consultationSearchController = null
let consultationRequestId = 0

const tableData = ref([])
const consultationTableRef = ref(null)
const pagination = reactive({
  page: 1,
  limit: 10,
  total: 0,
})
useFilterSession("views/client/Consultations.vue", { pagination })

const {deleteMode,deleting,selectedRows,enterDeleteMode,exitDeleteMode,handleDeleteSelectionChange,confirmBatchDelete}=useBatchDelete({rows:tableData,tableRef:consultationTableRef,pagination,deleteRow:(row)=>consultationApi.deleteConsultation(row.id),getLabel:(row)=>row.client_name||row.client_short_name||row.consultation_description,reload:()=>fetchData(),onDeleted:(row)=>{delete detailCache[row.id]},entityName:'咨询记录'})

const linkedProjectIdFields = [
  'translation_project_id',
  'interpretation_project_id',
  'annotation_project_id',
  'recruitment_project_id',
  'development_project_id',
]

const isProtectedConsultation = (row) => (
  row?.status === CONFIRMED_CONSULTATION_STATUS
  || linkedProjectIdFields.some((field) => Boolean(row?.[field]))
)

const confirmConsultationBatchDelete = async () => {
  const protectedRows = selectedRows.value.filter(isProtectedConsultation)
  if (protectedRows.length) {
    const codes = protectedRows
      .slice(0, 5)
      .map((row) => row.consultation_code)
      .filter(Boolean)
      .join('、')
    const codeHint = codes ? `（${codes}${protectedRows.length > 5 ? ' 等' : ''}）` : ''
    await ElMessageBox.alert(
      `已确认或已关联项目的咨询无法删除。当前选择中有 ${protectedRows.length} 条此类咨询${codeHint}，请取消选择后重试。`,
      '无法删除',
      { type: 'warning', confirmButtonText: '知道了' },
    )
    return
  }
  await confirmBatchDelete()
}

const consultationFilterFields = [
  { key: 'consultation_code', label: '咨询编号', type: 'text' },
  { key: 'client_code', label: '客户编号', type: 'text' },
  { key: 'client_name', label: '客户全称', type: 'text' },
  { key: 'client_short_name', label: '客户简称', type: 'text', autocomplete: 'client', headerWidth: 360 },
  { key: 'status', label: '咨询状态', type: 'select', options: () => consultationStatusOptions },
  { key: 'consultation_date_range', apiKey: 'consultation_time', label: '咨询时间', type: 'date-range', wide: true },
  { key: 'consultation_method', label: '咨询方式', type: 'select', options: () => consultationMethodOptions },
  { key: 'consultation_type', label: '咨询类型', type: 'select', options: () => consultationTypeOptions.map((value) => ({ value, label: consultationTypeLabel(value) })) },
  { key: 'client_source', label: '客户来源', type: 'text' },
  { key: 'source_keyword', label: '来源关键词', type: 'text' },
  { key: 'handling_method', label: '处理方式', type: 'text' },
  { key: 'customer_service_id', label: '客户经理', type: 'select', options: () => userOptions.value.map((user) => ({ value: user.id, label: user.full_name || user.username })) },
  { key: 'sales_person_id', label: '销售人员', type: 'select', options: () => userOptions.value.map((user) => ({ value: user.id, label: user.full_name || user.username })) },
  { key: 'editor_id', label: '编辑人', type: 'select', options: () => userOptions.value.map((user) => ({ value: user.id, label: user.full_name || user.username })) },
  { key: 'follow_up_person_id', label: '跟进人', type: 'select', options: () => userOptions.value.map((user) => ({ value: user.id, label: user.full_name || user.username })) },
  { key: 'follow_up_count', label: '跟进次数', type: 'number-range', wide: true, min: 0 },
  { key: 'follow_up_time', label: '跟进时间', type: 'date-range', wide: true },
  { key: 'follow_up_status', label: '跟进状态', type: 'text' },
  { key: 'consultation_description', label: '咨询描述', type: 'text', wide: true },
  { key: 'follow_up_remarks', label: '跟进备注', type: 'text', wide: true },
  { key: 'remarks', label: '备注', type: 'text', wide: true },
  { key: 'created_at', label: '创建时间', type: 'date-range', wide: true },
  { key: 'updated_at', label: '更新时间', type: 'date-range', wide: true },
]
const searchForm = reactive({ keyword: '', ...createFilterModel(consultationFilterFields) })
useFilterSession("views/client/Consultations.vue", { searchForm })

const advancedFilterVisible = ref(false)
const consultationAdvancedFilterFields = consultationFilterFields.filter((field) => field.key !== 'status')
const advancedFilterCount = computed(() => countActiveFilters(searchForm, consultationAdvancedFilterFields))
const headerFilterDefinition = (key) => {
  const fieldKey = key === 'consultation_time' ? 'consultation_date_range' : key
  return consultationFilterFields.find((field) => field.key === fieldKey) || null
}
const updateConsultationFilter = (key, value) => { searchForm[key] = value }

const handleSearch = () => {
  exitDeleteMode()
  if (searchDebounceTimer) {
    clearTimeout(searchDebounceTimer)
    searchDebounceTimer = null
  }
  pagination.page = 1
  fetchData()
}

const handlePageChange = (page) => {
  if (page === pagination.page || loading.value) return
  // 输入尚未提交时，先在新筛选条件下从第一页查询。
  if (searchDebounceTimer) return handleSearch()
  exitDeleteMode()
  pagination.page = page
  fetchData()
}

const handlePageSizeChange = (limit) => {
  if (limit === pagination.limit || loading.value) return
  pagination.limit = limit
  handleSearch()
}

const handleDebouncedSearchInput = (value) => {
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer)

  // 清空时立即恢复完整列表；有内容时等待用户结束本轮输入。
  if (!value?.trim()) {
    searchDebounceTimer = null
    handleSearch()
    return
  }

  searchDebounceTimer = setTimeout(() => {
    searchDebounceTimer = null
    handleSearch()
  }, SEARCH_DEBOUNCE_MS)
}

const resetSearch = () => {
  searchForm.keyword = ''
  resetFilterModel(searchForm, consultationFilterFields)
  handleSearch()
}

const clearAdvancedFilters = () => {
  resetFilterModel(searchForm, consultationAdvancedFilterFields)
  handleSearch()
}

const emptyProjectIntake = () => ({
  translation_draft: emptyTranslationDraft(),
  service_content: '', language_pair: '', customer_deadline_time: '', file_type_secondary: '',
  priority: '', project_contract_type: '', project_contract_status: '', quotation_required: false,
  quotation_status: '', quotation_path: '',
  customer_requirement_professional: '', customer_requirement_special: '',
  project_types: [], task_description: '', locations: [], time_ranges: [], language_directions: [],
  required_interpreter_count: null, potential_demand: '', language_items: [], price_items: [],
  position_title: '', job_description: '', headcount_min: null, headcount_max: null,
  employment_range: [], employment_start: null, employment_end: null, work_location: '',
  target_onboard_type: 'date', target_onboard_date: null,
  word_count_matrix: createEmptyWordCountMatrix(),
})

const serializeWordCountMatrix = (matrix) => {
  const normalized = normalizeWordCountMatrix(matrix)
  return {
    company: normalized.company,
    customer: normalized.customer,
    translator_estimate: normalized.translatorEstimate,
    preliminary: normalized.preliminary,
  }
}

const emptyLanguageDirection = () => ({ source_language_id: '', target_language_id: '', required_count: null })
const emptyTimeRange = () => ({ scheduled_start: '', scheduled_end: '' })

const normalizeLegacyInterpretationIntake = (projectIntake) => {
  const normalized = { ...emptyProjectIntake(), ...(projectIntake || {}) }
  const directions = (normalized.language_directions || []).map((item) => ({ ...item }))
  const legacyTotal = normalized.required_interpreter_count
  const missing = directions.filter((item) => !item.required_count)
  if (directions.length === 1 && missing.length === 1 && Number.isInteger(legacyTotal) && legacyTotal > 0) {
    directions[0].required_count = legacyTotal
  } else if (directions.length > 1 && missing.length === directions.length && legacyTotal === directions.length) {
    directions.forEach((item) => { item.required_count = 1 })
  }
  normalized.language_directions = directions
  const counts = directions.map((item) => item.required_count)
  if (counts.length && counts.every((value) => Number.isInteger(value) && value > 0)) {
    normalized.required_interpreter_count = counts.reduce((total, value) => total + value, 0)
  }
  return normalized
}

const ensureInterpretationDirection = (projectIntake = form.project_intake) => {
  if (!Array.isArray(projectIntake.language_directions) || !projectIntake.language_directions.length) {
    projectIntake.language_directions = [emptyLanguageDirection()]
  }
}

const ensureInterpretationTimeRange = (projectIntake = form.project_intake) => {
  if (!Array.isArray(projectIntake.time_ranges) || !projectIntake.time_ranges.length) {
    projectIntake.time_ranges = [emptyTimeRange()]
  }
}

const defaultForm = () => ({
  mailDraftId: '',
  translation_word_count_draft:null,
  id: null,
  consultation_code: '',
  client_id: null,
  sub_client_id: null,
  sub_client_name:'',sub_client_short_name:'',
  client_code: '',
  client_name: '',
  client_short_name: '',
  manager_contact: '',
  manager_contact_protected: false,
  contact_people: [{ name: '', contact_method: '', description: '' }],
  contact_people_updated_at: null,
  contact_name: '',
  customer_order_no: '',
  project_name: '',
  project_intake: emptyProjectIntake(),
  project_intake_drafts: {},
  project_intake_type: '',
  consultation_time: '',
  consultation_method: '',
  consultation_method_custom: '',
  client_source: '',
  source_keyword: '',
  consultation_description: '',
  status: 'following',
  failure_reason: null,
  consultation_type: '',
  handling_method: '',
  remarks: '',
  customer_service_id: currentUserId,
  sales_person_id: currentUserId,
  editor_id: currentUserId,
  follow_up_count: 0,
  follow_up_time: '',
  follow_up_status: '',
  follow_up_remarks: '',
  follow_up_person_id: currentUserId,
  updated_at: null,
})

const form = reactive(defaultForm())
const selectedCustomerType=computed(()=>availableSubClients.value.find(row=>row.id===form.sub_client_id)?.customer_type||clientDetailCache[form.client_id]?.customer_type||null)
const interpretationLocationText = computed({
  get: () => (Array.isArray(form.project_intake.locations) ? form.project_intake.locations : [])
    .filter((item) => String(item || '').trim())
    .join('、'),
  set: (value) => {
    const location = String(value || '')
    form.project_intake.locations = location.trim() ? [location] : []
  },
})
const interpretationRequiredTotal = computed(() => (
  form.project_intake.language_directions || []
).reduce((total, item) => total + (Number.isInteger(item.required_count) && item.required_count > 0 ? item.required_count : 0), 0))
const canWrite = hasPermission('consultations:write')
const availableSubClients = ref([])
const personnelAssignmentExpanded = ref(false)
const { beginDraft, pauseDraft, clearDraft,startFreshDraft } = useFormDraft({
  namespace: 'consultation',
  form,
  createDefault: defaultForm,
  formRef,
  legacyStorageKeys: [`consultation_form_drafts:${currentUserId || 'anonymous'}`],
  applyDraft: (draft,key) => {
    const identity = { id: form.id, consultation_code: form.consultation_code, updated_at: form.updated_at }
    Object.assign(form, defaultForm(), draft, identity)
    form.project_intake_type = consultationIntakeType(form.consultation_type)
    if(key==='create')Object.assign(form,{client_id:null,client_short_name:'',client_name:'',sub_client_id:null,sub_client_name:'',sub_client_short_name:'',contact_people:[{name:'',contact_method:'',description:''}],manager_contact:'',manager_contact_protected:false})
    ++contactEditRevision
    if (key!=='create'&&!draft.contact_people?.length) form.contact_people = [{ name: '', contact_method: draft.manager_contact || '', description: '' }]
    if (!Object.prototype.hasOwnProperty.call(draft, 'manager_contact_protected')) {
      form.manager_contact_protected = Boolean(form.client_id && form.manager_contact?.trim())
    }
    if (form.consultation_method && !consultationMethodLabels[form.consultation_method]) {
      form.consultation_method_custom = form.consultation_method
      form.consultation_method = 'other'
    }
    if (isInterpretationConsultationType(form.consultation_type)) {
      form.project_intake = normalizeLegacyInterpretationIntake(form.project_intake)
      ensureInterpretationDirection()
      ensureInterpretationTimeRange()
    }
  },
})
const consultationTypeOptions = [
  '简单咨询',
  '笔译项目',
  '口译项目',
  '招聘项目',
  '开发/AI项目',
  '标注项目',
  '配音项目',
  '（音视频）转录/字幕项目',
  '公证项目',
  '认证项目',
  '同传设备租赁',
  '翻译耳机',
  '翻译软件/平台',
  '其他项目',
]
const consultationStatusOptions = [
  { label: '跟进中', value: 'following' },
  { label: '重点跟进', value: 'emphasis' },
  { label: '未成交', value: 'failed' },
  { label: '已确认', value: CONFIRMED_CONSULTATION_STATUS },
]
const consultationMethodOptions = [
  { label: '电话', value: 'phone' },
  { label: '邮件', value: 'email' },
  { label: '在线咨询', value: 'online' },
  { label: '微信', value: 'wechat' },
  { label: '上门', value: 'onsite' },
  { label: '其他', value: 'other' },
]
const consultationMethodLabels = Object.fromEntries(
  consultationMethodOptions.map((item) => [item.value, item.label])
)
const consultationMethodLabel = (value) => consultationMethodLabels[value] || value || '-'
const consultationMethodDisplay = (row) => {
  const label = consultationMethodLabel(row?.consultation_method)
  const detail = row?.consultation_method_detail?.trim()
  return detail ? `${label}（${detail}）` : label
}
const consultationMethodDetailPlaceholder = (method) => (
  method === 'other'
    ? '请输入具体咨询方式'
    : '可补充具体号码、邮箱、平台或联系人（选填）'
)
const normalizeConsultationMethod = (value, detail = '') => {
  if (value === '微信') return { method: 'wechat', custom: detail || '' }
  if (!value || consultationMethodLabels[value]) {
    return { method: value || '', custom: detail || '' }
  }
  return { method: 'other', custom: detail || value }
}
const legacyConsultationTypeLabels = {
  simple: '简单咨询',
  translation: '笔译项目',
  interpretation: '口译项目',
  recruitment: '招聘项目', development:'开发/AI项目',
  annotation: '标注项目',
  dubbing: '配音项目',
  subtitle: '（音视频）转录/字幕项目',
  字幕项目: '（音视频）转录/字幕项目',
  notarization: '公证项目',
  certification: '认证项目',
  equipment_rental: '其他项目',
  other: '其他项目',
  笔译: '笔译项目',
  口译: '口译项目',
  招聘: '招聘项目',
  其他: '其他项目',
}
const consultationTypeLabel = (value) => legacyConsultationTypeLabels[value] || value || '-'
const isSubtitleConsultationType = (value) => ['（音视频）转录/字幕项目', '字幕项目', 'subtitle'].includes(value)
const isSimpleConsultationType = (value) => ['简单咨询', 'simple'].includes(value)
const isInterpretationConsultationType = (value) => (
  ['口译项目', 'interpretation', '口译'].includes(value)
)
const isAnnotationConsultationType = (value) => (
  ['标注项目', 'annotation'].includes(value)
)
const isRecruitmentConsultationType = (value) => (
  ['招聘项目', 'recruitment', '招聘'].includes(value)
)
const isTranslationConsultationType = (value) => (
  [
    '笔译项目', 'translation', '笔译',
    '配音项目', 'dubbing',
    '（音视频）转录/字幕项目', '字幕项目', 'subtitle',
    '公证项目', 'notarization',
    '认证项目', 'certification',
    '其他项目', 'equipment_rental', 'other', '其他',
  ].includes(value)
)
const isCoreFieldsRequiredProjectType = (value) => (
  isInterpretationConsultationType(value)
  || isRecruitmentConsultationType(value)
  || isAnnotationConsultationType(value)
)
const isDevelopmentConsultationType = value => ['开发/AI项目', '开发/AI', 'development'].includes(value)
const isSupportedProjectType = (value) => (
  isDevelopmentConsultationType(value) || isTranslationConsultationType(value) || isInterpretationConsultationType(value)
  || isAnnotationConsultationType(value) || isRecruitmentConsultationType(value)
)

const annotationTypeOptions = [
  ...pairedProjectTypes,
  { value: 'audio_collection', label: '音频采集' },
  { value: 'audio_annotation', label: '音频标注' },
  { value: 'audio_evaluation', label: '音频评测' },
  { value: 'text_evaluation', label: '文本评测' },
  { value: 'text_annotation', label: '文本标注' },
  { value: 'quality_inspection', label: '质检' },
  { value: 'listening_test', label: '测听' },
  { value: 'slot_deduction', label: '扣槽' },
  { value: 'generalization', label: '泛化' },
  { value: 'translation', label: '翻译' },
  { value: 'ai_evaluation', label: 'ai评测' },
]
const serviceContentOptions = ['翻译', ...TRANSLATION_SERVICE_TASKS, '排版']
const priorityOptions = ['低', '中', '高', '紧急']
// 共用笔译表单的业务类型沿用同一份输入；其余类型分别保存。
const consultationIntakeType = (type) => isTranslationConsultationType(type)
  ? 'translation'
  : consultationTypeLabel(type)
const handleConsultationTypeChange = (consultationType) => {
  pendingLinkProject.value = null
  const nextType = consultationIntakeType(consultationType)
  switchConsultationIntake(form, form.project_intake_type, nextType, emptyProjectIntake)
  form.project_intake_type = nextType
  if (isSimpleConsultationType(consultationType) && form.status === CONFIRMED_CONSULTATION_STATUS) {
    form.status = 'following'
    ElMessage.info('简单咨询不能直接确认，咨询状态已调整为“跟进中”')
  }
  if (isInterpretationConsultationType(consultationType)) {
    ensureInterpretationDirection()
    ensureInterpretationTimeRange()
  }
  nextTick(() => formRef.value?.clearValidate())
}
const handleTranslationQuotationRequiredChange = (required) => {
  if (required) return
  form.project_intake.quotation_status = ''
  form.project_intake.quotation_path = ''
}
const addIntakeTimeRange = () => form.project_intake.time_ranges.push(emptyTimeRange())
const removeIntakeTimeRange = (index) => {
  if (form.project_intake.time_ranges.length <= 1) return
  form.project_intake.time_ranges.splice(index, 1)
}
const addIntakeDirection = () => form.project_intake.language_directions.push(emptyLanguageDirection())
const removeIntakeDirection = (index) => {
  if (form.project_intake.language_directions.length <= 1) return
  form.project_intake.language_directions.splice(index, 1)
}
const addAnnotationLanguage = () => form.project_intake.language_items.push({ source_language_id: '', target_language_id: null })
const addRecruitmentDirection = () => form.project_intake.language_directions.push({ direction_type: 'single', source_language_id: '', target_language_id: '' })
const projectRouteName = (consultationType) => {
  if (isTranslationConsultationType(consultationType)) return 'TranslationProjectDetails'
  if (isInterpretationConsultationType(consultationType)) return 'InterpretationProjectDetails'
  if (isAnnotationConsultationType(consultationType)) return 'AnnotationProjectDetails'
  if (isDevelopmentConsultationType(consultationType)) return 'DevelopmentProjectDetails'
  if (isRecruitmentConsultationType(consultationType)) return 'RecruitmentProjectDetails'
  return ''
}
const routeToProjectBoard = async (consultationType, projectId = null) => {
  const name = projectRouteName(consultationType)
  if (!name) return false
  if (!hasPermission('projects:read')) {
    ElMessage.warning('项目已生成，但当前账号没有项目查看权限，无法打开项目编辑窗口')
    return false
  }
  const query = projectId ? { projectId, openEditor: '1' } : undefined
  try {
    await router.push({ name, query })
    return true
  } catch {
    ElMessage.warning('项目已生成，但项目页面打开失败，请稍后从项目列表进入')
    return false
  }
}

const currentFormLinkedProject = computed(() => {
  if (!form.id) return null
  const row = detailCache[form.id] || tableData.value.find((item) => item.id === form.id)
  return row?.linked_project_id ? row : null
})

const openLinkedProject = async (row) => {
  if (!row?.linked_project_id) return
  const targetType = row.linked_project_type || row.consultation_type
  await routeToProjectBoard(targetType, row.linked_project_id)
}

const handleFormProjectLinkCommand = (command) => {
  if (command === 'open' && currentFormLinkedProject.value) return openLinkedProject(currentFormLinkedProject.value)
  if (command === 'unlink' && currentFormLinkedProject.value) return handleUnlinkProject(currentFormLinkedProject.value)
  if (command === 'backfill' && pendingLinkProject.value) return applyProjectBackfill(pendingLinkProject.value)
  if (command === 'change') return openLinkDialogForForm()
  if (command === 'clear') pendingLinkProject.value = null
}

const extractLinkErrorDetail = (error) => {
  const raw = error?.response?.data?.detail ?? error?.detail ?? null
  if (raw && typeof raw === 'object') return raw
  return null
}

const executeLinkWithClientMismatchConfirm = async (submitter) => {
  try {
    return await submitter(false)
  } catch (error) {
    const detail = extractLinkErrorDetail(error)
    if (detail?.code === 'CLIENT_MISMATCH') {
      try {
        await ElMessageBox.confirm(
          detail.message || '当前咨询客户与所选项目客户不一致，确认仍要关联吗？',
          '客户不一致确认',
          {
            type: 'warning',
            confirmButtonText: '仍要关联',
            cancelButtonText: '取消',
          }
        )
      } catch {
        return null
      }
      return await submitter(true)
    }
    throw error
  }
}

const applyProjectBackfill = (project) => {
  const backfill = project?.backfill || {}
  let changed = false

  if (!form.client_id && backfill.client_id) {
    form.client_id = backfill.client_id
    if (backfill.client_code) form.client_code = backfill.client_code
    if (backfill.client_name) form.client_name = backfill.client_name
    if (backfill.client_short_name) form.client_short_name = backfill.client_short_name
    if (!form.manager_contact && backfill.manager_contact) form.manager_contact = backfill.manager_contact
    if (backfill.sub_client_id) form.sub_client_id = backfill.sub_client_id
    void loadSubClients(form.client_id)
    changed = true
  } else {
    if (!form.client_name && backfill.client_name) {
      form.client_name = backfill.client_name
      changed = true
    }
    if (!form.client_short_name && backfill.client_short_name) {
      form.client_short_name = backfill.client_short_name
      changed = true
    }
    if (!form.manager_contact && backfill.manager_contact) {
      form.manager_contact = backfill.manager_contact
      changed = true
    }
  }

  if (!form.contact_name && backfill.contact_name) {
    form.contact_name = backfill.contact_name
    changed = true
  }
  if (!form.customer_order_no && backfill.customer_order_no) {
    form.customer_order_no = backfill.customer_order_no
    changed = true
  }
  if (!form.project_name && backfill.project_name) {
    form.project_name = backfill.project_name
    changed = true
  }
  if (!form.consultation_description && backfill.consultation_description) {
    form.consultation_description = backfill.consultation_description
    changed = true
  }
  if (!form.remarks && backfill.remarks) {
    form.remarks = backfill.remarks
    changed = true
  }

  if (project?.project_type === 'translation' && backfill.translation_intake && form.project_intake) {
    const intake = backfill.translation_intake
    const stringFields = [
      'service_content',
      'language_pair',
      'customer_deadline_time',
      'file_type_secondary',
      'project_contract_type',
      'project_contract_status',
      'quotation_status',
      'quotation_path',
      'customer_requirement_professional',
      'customer_requirement_special',
    ]
    for (const key of stringFields) {
      if (!form.project_intake[key] && intake[key]) {
        form.project_intake[key] = intake[key]
        changed = true
      }
    }
    if (intake.quotation_required && !form.project_intake.quotation_required) {
      form.project_intake.quotation_required = true
      changed = true
    }
  }

  if (changed) {
    ElMessage.success('已从所选项目回填空白的基础信息')
  } else {
    ElMessage.info('当前表单字段均已填写，未覆盖现有内容')
  }
}

const openLinkDialogForRow = (row) => {
  if (!row?.id || !isSupportedProjectType(row.consultation_type)) return
  Object.assign(linkProjectDialog, {
    visible: true,
    mode: 'row',
    consultationId: row.id,
    consultationType: row.consultation_type,
    clientId: row.client_id || '',
    consultationCode: row.consultation_code || '',
    confirmText: '确认关联',
    submitting: false,
  })
}

const openLinkDialogForForm = () => {
  if (!isSupportedProjectType(form.consultation_type)) {
    ElMessage.warning('请先选择笔译、口译、标注或招聘咨询类型')
    return
  }
  Object.assign(linkProjectDialog, {
    visible: true,
    mode: 'form',
    consultationId: form.id || null,
    consultationType: form.consultation_type,
    clientId: form.client_id || '',
    consultationCode: form.consultation_code || '',
    confirmText: '选定该项目',
    submitting: false,
  })
}

const openLinkDialogForConfirmation = () => {
  const sourceType = confirmationContext.consultationPayload?.consultation_type
    || confirmationContext.row?.consultation_type
    || confirmationPreview.project_type
  const sourceClientId = confirmationContext.consultationPayload?.client_id
    || confirmationContext.row?.client_id
    || ''
  const sourceCode = confirmationContext.row?.consultation_code || form.consultation_code || ''
  Object.assign(linkProjectDialog, {
    visible: true,
    mode: 'confirmation',
    consultationId: confirmationContext.consultationId || null,
    consultationType: sourceType || '',
    clientId: sourceClientId || '',
    consultationCode: sourceCode,
    confirmText: '选定该项目',
    submitting: false,
  })
}

const handleLinkProjectDialogConfirm = async ({ project, applyBackfill }) => {
  if (!project) return
  if (linkProjectDialog.mode === 'form') {
    pendingLinkProject.value = project
    linkProjectDialog.visible = false
    if (applyBackfill) applyProjectBackfill(project)
    return
  }
  if (linkProjectDialog.mode === 'confirmation') {
    confirmationLinkedProject.value = project
    linkProjectDialog.visible = false
    return
  }
  if (linkProjectDialog.mode === 'row' && linkProjectDialog.consultationId) {
    linkProjectDialog.submitting = true
    try {
      const result = await executeLinkWithClientMismatchConfirm((confirmMismatch) => (
        consultationApi.linkExistingProject(linkProjectDialog.consultationId, {
          project_type: project.project_type,
          project_id: project.project_id,
          confirm_client_mismatch: confirmMismatch,
          mark_confirmed: true,
        })
      ))
      if (!result) return
      delete detailCache[linkProjectDialog.consultationId]
      linkProjectDialog.visible = false
      ElMessage.success(`已关联项目 ${result.order_no}`)
      await fetchData()
    } catch (error) {
      const detail = extractLinkErrorDetail(error)
      ElMessage.error(detail?.message || error?.detail || error?.message || '关联项目失败')
    } finally {
      linkProjectDialog.submitting = false
    }
  }
}

const handleUnlinkProject = async (row) => {
  if (!row?.id || !row?.linked_project_id || linkingConsultationId.value === row.id) return
  const orderLabel = row.linked_project_order_no ? `（${row.linked_project_order_no}）` : ''
  try {
    await ElMessageBox.confirm(
      `确定解除该咨询与项目${orderLabel}的关联吗？解除后不会删除项目本身，后续可重新关联其他项目。`,
      '解除项目关联',
      { type: 'warning', confirmButtonText: '确认解除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  linkingConsultationId.value = row.id
  try {
    const updated = await consultationApi.unlinkExistingProject(row.id)
    detailCache[row.id] = updated
    ElMessage.success('已解除项目关联')
    await fetchData()
  } catch (error) {
    ElMessage.error(error?.detail || error?.message || '解除关联失败')
  } finally {
    linkingConsultationId.value = null
  }
}

const handleConfirmLinkExistingProject = async () => {
  if (confirmationSubmitting.value || !confirmationLinkedProject.value) return
  confirmationSubmitError.value = ''
  confirmationSubmitAction.value = 'link-existing'
  confirmationSubmitting.value = true
  try {
    const project = confirmationLinkedProject.value
    const result = await executeLinkWithClientMismatchConfirm((confirmMismatch) => {
      if (confirmationContext.mode === 'create') {
        return consultationApi.createAndLinkConsultation(
          {
            consultation: confirmationContext.consultationPayload,
            project_type: project.project_type,
            project_id: project.project_id,
            confirm_client_mismatch: confirmMismatch,
          },
          createIdempotencyKey.value,
        )
      }
      return consultationApi.updateAndLinkConsultation(confirmationContext.consultationId, {
        consultation: confirmationContext.consultationPayload || null,
        project_type: project.project_type,
        project_id: project.project_id,
        confirm_client_mismatch: confirmMismatch,
      })
    })
    if (!result) return

    if (confirmationContext.consultationId) {
      delete detailCache[confirmationContext.consultationId]
    }
    confirmationDialogVisible.value = false
    clearDraft()
    ElMessage.success(`咨询已确认并关联项目 ${result.order_no}`)

    if (confirmationContext.mode === 'create' && result.consultation?.id) {
      pendingWorkReportId.value = result.consultation.id
      dialogVisible.value = false
      await fetchData()
      return
    }
    if (confirmationContext.continueCreate) {
      resetForm()
      await beginDraft('create')
      await fetchData()
      await nextTick()
      resetConsultationDialogScroll()
    } else {
      dialogVisible.value = false
      await fetchData()
    }
  } catch (error) {
    const detail = extractLinkErrorDetail(error)
    confirmationSubmitError.value = detail?.message || error?.detail || error?.message || '关联已有项目失败'
  } finally {
    confirmationSubmitting.value = false
    confirmationSubmitAction.value = ''
  }
}
const confirmationTypeLabel = computed(() => {
  const sourceType = confirmationContext.consultationPayload?.consultation_type
    || confirmationContext.row?.consultation_type
  if (sourceType) return consultationTypeLabel(sourceType)
  return ({ translation: '笔译项目', interpretation: '口译项目', annotation: '标注项目', recruitment: '招聘项目', development:'开发/AI项目' }[confirmationPreview.project_type] || '-')
})
const validInternalUsers = computed(() => userOptions.value.filter((item) => item.is_active && item.email))
const confirmationRecipientCount = computed(() => new Set([
  ...confirmationForm.toUserIds,
  ...confirmationForm.ccUserIds,
]).size)
const confirmationAllMembersSelected = computed(() => (
  validInternalUsers.value.length > 1
  && confirmationRecipientCount.value >= validInternalUsers.value.length
))
const confirmationSubjectParts = computed(() => {
  if (confirmationPreview.project_type === 'translation') {
    return buildTranslationEmailSubject({
      subjectPrefix: confirmationForm.subjectPrefix,
      orderNo: confirmationPreview.order_no,
      clientShortName: confirmationPreview.client_short_name,
      subClientName: confirmationPreview.sub_client_name || confirmationContext.row?.sub_client_name || '',
      managerContact: confirmationPreview.manager_contact,
      serviceContent: confirmationForm.serviceContent,
      languagePair: confirmationForm.languagePair,
      customerDeadlineTime: confirmationPreview.customer_deadline_time,
      subOrderCount: confirmationPreview.sub_order_count,
    }).parts
  }
  const parts = [
    confirmationForm.subjectPrefix,
    confirmationPreview.order_no,
    confirmationPreview.client_short_name,
    confirmationPreview.manager_contact,
  ]
  if (confirmationPreview.project_type !== 'translation') {
    parts.push(confirmationForm.customerOrderNo)
  }
  parts.push(confirmationForm.projectName)
  return parts.map((item) => item?.trim()).filter(Boolean)
})
const confirmationSubjectPreview = computed(() => confirmationSubjectParts.value.join('，'))
const confirmationMissingFields = computed(() => {
  return (confirmationPreview.missing_fields || []).filter((item) => !(
    confirmationPreview.project_type === 'translation'
    && item === '客户联系人联系方式'
  ))
})
const regenerateConfirmationSubject = () => { if (!customMailSubject) confirmationForm.emailSubject = confirmationSubjectPreview.value }

const validateInterpretationDirections = (_rule, value, callback) => {
  if (!isInterpretationConsultationType(form.consultation_type)) {
    callback()
    return
  }
  const message = interpretationDirectionsError(value)
  callback(message ? new Error(message) : undefined)
}

const validateWhen = (match, validator) => (_rule, value, callback) => {
  if (!match()) return callback()
  return validator(_rule, value, callback)
}
const requireIntakeText = (message) => (_rule, value, callback) => {
  if (String(value || '').trim()) return callback()
  callback(new Error(message))
}
const requireIntakeArray = (message) => (_rule, value, callback) => {
  if (Array.isArray(value) && value.length) return callback()
  callback(new Error(message))
}
const validateInterpretationTimeRanges = (_rule, value, callback) => {
  const message = interpretationTimeRangesError(value)
  callback(message ? new Error(message) : undefined)
}
const handleInterpretationTimeRangeChange = (index, field, value) => {
  const timeRange = form.project_intake.time_ranges?.[index]
  if (!timeRange) return
  timeRange[field] = value
  nextTick(() => {
    formRef.value?.validateField('project_intake.time_ranges').catch(() => {})
  })
}
const validateAnnotationLanguages = (_rule, value, callback) => {
  if (!Array.isArray(value) || !value.length) {
    callback(new Error('请至少选择一组语言范围'))
    return
  }
  if (value.some((item) => !item?.source_language_id)) {
    callback(new Error('请选择完整的语言范围'))
    return
  }
  callback()
}
const validateRecruitmentHeadcount = (_rule, value, callback) => {
  if (value || form.project_intake.headcount_max) return callback()
  callback(new Error('请填写招聘人数'))
}
const validateCoreConsultationRequired = (message, includeSimple = false) => (_rule, value, callback) => {
  const required = isCoreFieldsRequiredProjectType(form.consultation_type)
    || (includeSimple && isSimpleConsultationType(form.consultation_type))
  if (!required) return callback()
  if (value !== null && value !== undefined && String(value).trim()) return callback()
  callback(new Error(message))
}
const validateConsultationMethod = (_rule, value, callback) => {
  if (!value) return callback(new Error('请选择咨询方式'))
  if (value === 'other' && !form.consultation_method_custom?.trim()) {
    return callback(new Error('请输入其他咨询方式'))
  }
  callback()
}
const validateConsultationStatus = (_rule, value, callback) => {
  if (!value) return callback(new Error('请选择咨询状态'))
  if (isSimpleConsultationType(form.consultation_type) && value === CONFIRMED_CONSULTATION_STATUS) {
    return callback(new Error('简单咨询不能直接确认，请先选择具体项目类型'))
  }
  callback()
}

const rules = {
  client_name: [{ required: true, pattern: /\S/, message: '请输入客户全称', trigger: ['blur','change'] }],
  client_short_name: [{ required: true, pattern: /\S/, message: '请输入客户简称', trigger: 'blur' }],
  status: [{ required: true, message: '请选择咨询状态', validator: validateConsultationStatus, trigger: 'change' }],
  consultation_type: [{ required: true, message: '请选择咨询类型', trigger: 'change' }],
  consultation_time: [{ required: true, message: '请选择咨询时间', validator: validateCoreConsultationRequired('请选择咨询时间', true), trigger: 'change' }],
  consultation_method: [{ required: true, message: '请选择咨询方式', validator: validateConsultationMethod, trigger: ['change', 'blur'] }],
  client_source: [{ required: true, message: '请输入客户来源，不知道可写“未知”', trigger: 'blur' }],
  source_keyword: [{ required: true, message: '请输入来源关键词', validator: validateCoreConsultationRequired('请输入来源关键词'), trigger: 'blur' }],
  consultation_description: [{ required: true, message: '请输入咨询描述，不知道可写“无”', trigger: 'blur' }],
  'project_intake.language_directions': [{
    required: true,
    message: '请至少添加一个口译方向',
    validator: validateInterpretationDirections,
    trigger: 'change',
  }],
  'project_intake.project_types': [{
    required: true,
    message: '请选择项目子类型',
    validator: validateWhen(
      () => isInterpretationConsultationType(form.consultation_type) || isAnnotationConsultationType(form.consultation_type),
      requireIntakeArray('请选择项目子类型'),
    ),
    trigger: 'change',
  }],
  'project_intake.locations': [{
    required: true,
    message: '请输入地点',
    validator: validateWhen(() => isInterpretationConsultationType(form.consultation_type), requireIntakeArray('请输入地点')),
    trigger: ['change', 'blur'],
  }],
  'project_intake.time_ranges': [{
    required: true,
    message: '请至少添加一个预定时段',
    validator: validateWhen(() => isInterpretationConsultationType(form.consultation_type), validateInterpretationTimeRanges),
    trigger: 'change',
  }],
  'project_intake.task_description': [{
    required: true,
    message: '请填写具体任务',
    validator: validateWhen(() => isAnnotationConsultationType(form.consultation_type), requireIntakeText('请填写具体任务')),
    trigger: 'blur',
  }],
  'project_intake.language_items': [{
    required: true,
    message: '请至少添加一个语言范围',
    validator: validateWhen(() => isAnnotationConsultationType(form.consultation_type), validateAnnotationLanguages),
    trigger: 'change',
  }],
  'project_intake.position_title': [{
    required: true,
    message: '请填写职位名称/类型',
    validator: validateWhen(() => isRecruitmentConsultationType(form.consultation_type), requireIntakeText('请填写职位名称/类型')),
    trigger: 'blur',
  }],
  'project_intake.headcount_min': [{
    required: true,
    message: '请填写招聘人数',
    validator: validateWhen(() => isRecruitmentConsultationType(form.consultation_type), validateRecruitmentHeadcount),
    trigger: 'change',
  }],
  'project_intake.employment_range': [{
    required: true,
    message: '请选择拟履职周期',
    validator: validateWhen(() => isRecruitmentConsultationType(form.consultation_type), requireIntakeArray('请选择拟履职周期')),
    trigger: 'change',
  }],
  'project_intake.work_location': [{
    required: true,
    message: '请填写工作地点',
    validator: validateWhen(() => isRecruitmentConsultationType(form.consultation_type), requireIntakeText('请填写工作地点')),
    trigger: 'blur',
  }],
}

const getStatusType = (status) => {
  const statusMap = {
    following: 'warning',
    emphasis: 'danger',
    failed: 'info',
    success: 'success',
  }
  return statusMap[status] || 'info'
}

const getStatusText = (status) => {
  const statusMap = {
    following: '跟进中',
    emphasis: '重点跟进',
    failed: '未成交',
    success: '已确认',
  }
  return statusMap[status] || status || '-'
}

const formatConsultationTime = value => value && businessDateTimeInputValue(value).slice(0, 16) || '-'
const formatTime = value => formatConsultationTime(value).slice(11)
const isToday = value => !!value && businessDateTimeInputValue(value).slice(0, 10) === businessDateTimeInputValue().slice(0, 10)
const isYesterday = value => !!value && businessDateTimeInputValue(value).slice(0, 10) === businessDateTimeInputValue(new Date(Date.now() - 86400000)).slice(0, 10)

const getDetailRow = (row) => detailCache[row.id] || row
const cancelInlineDetailEdit = () => window.dispatchEvent(new CustomEvent('business-inline-text-edit', { detail: 'popover-hidden' }))
const saveConsultationTextField = async (row, field, value, intake = false) => {
  const current = getDetailRow(row)
  const request = intake ? consultationApi.updateConsultationIntakeTextField : consultationApi.updateConsultationTextField
  const updated = await request(row.id, field, value, current.updated_at)
  detailCache[row.id] = updated
  Object.assign(row, updated)
  if (Object.values(buildSearchFilters()).some(Boolean)) void fetchData()
  return updated
}

const getClientDetailRow = (row) => clientDetailCache[row.client_id] || {
  client_code: row.client_code,
  client_name: row.client_name,
  client_short_name: row.client_short_name,
  manager_contact: row.manager_contact,
}

const getClientStatusLabel = (status) => {
  if (!status) return '-'
  return status === 'active' ? '合作中' : status === 'inactive' ? '已停止' : '待合作'
}

// el-autocomplete 模糊搜索客户
const searchClientsByName = async (queryString, cb) => {
  if (!queryString?.trim()) {
    cb([])
    return
  }
  clientSearchLoading.value = true
  try {
    const res = await clientApi.getClients({ client_name: queryString.trim(), skip: 0, limit: 10 })
    cb(Array.isArray(res) ? res : [])
  } catch {
    cb([])
  } finally {
    clientSearchLoading.value = false
  }
}

const searchClientsByShortName = async (queryString, cb) => {
  if (!queryString?.trim()) {
    cb([])
    return
  }
  clientSearchLoading.value = true
  try {
    const res = await clientApi.getClients({
      client_short_name: queryString.trim(),
      skip: 0,
      limit: 10,
    })
    cb(Array.isArray(res) ? res : [])
  } catch {
    cb([])
  } finally {
    clientSearchLoading.value = false
  }
}

// 用户从下拉列表选中了已有客户
const handleExistingClientSelect = (item) => {
  clientDetailCache[item.id]=item
  form.client_id = item.id
  form.sub_client_id = null
  form.sub_client_name='';form.sub_client_short_name=''
  form.client_name = item.client_name
  form.client_code = item.client_code || ''
  form.client_short_name = item.client_short_name || ''
  form.manager_contact = item.manager_contact || ''
  form.manager_contact_protected = Boolean(item.manager_contact?.trim())
  setConsultationContacts(item)
  availableSubClients.value = item.sub_clients || []
  void loadSubClients(item.id)
}

let contactEditRevision = 0
function setConsultationContacts(owner) {
  const people = owner?.contact_people?.length ? owner.contact_people : (owner?.contact_names || []).map((name, index) => ({ name, contact_method: index === 0 ? owner.manager_contact || '' : '', description: '' }))
  form.contact_people = people.length ? people.map(value => ({ ...value })) : [{ name: '', contact_method: owner?.manager_contact || '', description: '' }]
  form.contact_people_updated_at = owner?.contact_people_updated_at || owner?.updated_at || null
  form.manager_contact = contactSummary(form.contact_people)
}
function updateConsultationContacts(people) {
  ++contactEditRevision
  form.contact_people = people
  form.manager_contact = contactSummary(people)
}
function contactSummary(people) {
  const first = (people[0]?.contact_method || '').split(/\r?\n/, 1)[0]
  return Array.from(first).slice(0, 100).join('')
}
function handleSubClientContactsChange(value) {
  ++contactEditRevision
  if (!form.client_id) return
  const owner = value ? availableSubClients.value.find(item => item.id === value) : clientDetailCache[form.client_id]
  form.sub_client_name=value?owner?.client_name||'':''
  form.sub_client_short_name=value?owner?.client_short_name||'':''
  if (owner) setConsultationContacts(owner)
  else void loadSubClients(form.client_id)
}

const loadSubClients = async (clientId, sessionId = editorSessionId) => {
  const requestId = ++subClientRequestId
  const contactRevision = contactEditRevision
  const selectedSubClient = form.sub_client_id
  if (!clientId) {
    availableSubClients.value = []
    return
  }
  try {
    const detail = await clientApi.getClient(clientId)
    if (requestId !== subClientRequestId || sessionId !== editorSessionId || form.client_id !== clientId) return
    availableSubClients.value = detail?.sub_clients || []
    clientDetailCache[clientId] = detail
    if (contactRevision === contactEditRevision && selectedSubClient === form.sub_client_id) {
      const owner = selectedSubClient ? availableSubClients.value.find(item => item.id === selectedSubClient) : detail
      if (owner) setConsultationContacts(owner)
    }
  } catch {
    if (requestId !== subClientRequestId || sessionId !== editorSessionId) return
    availableSubClients.value = []
  }
}

// 用户手动输入（重新输入时清空已关联的客户）
const handleClientNameInput = () => {
  const hadSelectedClient = !!form.client_id
  form.client_id = null
  form.sub_client_id = null
  form.sub_client_name='';form.sub_client_short_name=''
  form.client_code = ''
  availableSubClients.value = []
  form.manager_contact_protected = false
  if (hadSelectedClient) {
    form.client_short_name = ''
    form.manager_contact = ''
    setConsultationContacts(null)
  }
}

// 新客户必须分别填写全称与简称；选择已有客户时带出全称。
const handleClientShortNameInput = (value) => {
  const hadSelectedClient = !!form.client_id
  form.client_id = null
  form.sub_client_id = null
  form.sub_client_name='';form.sub_client_short_name=''
  form.client_code = ''
  availableSubClients.value = []
  form.manager_contact_protected = false
  if (hadSelectedClient) {
    form.client_name = ''
    form.manager_contact = ''
    setConsultationContacts(null)
  }
}

const handleClientShortNameClear = () => {
  const hadSelectedClient = !!form.client_id
  form.client_id = null
  form.sub_client_id = null
  form.sub_client_name='';form.sub_client_short_name=''
  form.client_code = ''
  availableSubClients.value = []
  form.client_short_name = ''
  form.manager_contact_protected = false
  if (hadSelectedClient) {
    form.client_name = ''
    form.manager_contact = ''
    setConsultationContacts(null)
  }
}

// 用户点击清空按钮
const handleClientNameClear = () => {
  const hadSelectedClient = !!form.client_id
  form.client_id = null
  form.client_name = ''
  form.client_code = ''
  form.manager_contact_protected = false
  if (hadSelectedClient) {
    form.client_short_name = ''
    form.manager_contact = ''
    setConsultationContacts(null)
  }
}

const loadUsers = async ({ required = false } = {}) => {
  try {
    const res = await userApi.getUsers({ skip: 0, limit: 500 })
    userOptions.value = Array.isArray(res) ? res : []
  } catch {
    if (required) throw new Error('加载收件人列表失败')
  }
}

const loadLanguages = async () => {
  try {
    languageOptions.value = await getProjectLanguages()
  } catch {
    languageOptions.value = []
  }
}

const getUserName = (id) => {
  if (!id) return '-'
  const user = userOptions.value.find((u) => u.id === id)
  return user ? (user.full_name || user.username) : id
}

const personnelAssignmentSummary = computed(() => {
  const assignments = [
    ['客户经理', form.customer_service_id],
    ['销售', form.sales_person_id],
    ['编辑', form.editor_id],
    ['跟进', form.follow_up_person_id],
  ].map(([label, id]) => [label, id ? getUserName(id) : '未指定'])
  const names = assignments.map(([, name]) => name)
  if (names.every((name) => name === names[0])) {
    return `客服、销售、编辑、跟进均为 ${names[0]}`
  }
  return assignments.map(([label, name]) => `${label}：${name}`).join('｜')
})

const personnelFieldLabels = new Set(['客户经理', '销售人员', '编辑人', '跟进人'])
const handleLocateConsultationField = async (item) => {
  if (personnelFieldLabels.has(item?.searchLabel)) {
    personnelAssignmentExpanded.value = true
    await nextTick()
  }
  await locateDialogField(item)
}

const buildSearchFilters = () => {
  return {
    keyword: searchForm.keyword?.trim() || undefined,
    field_filters: managedProjectFilters(serializeFieldFilters(searchForm, consultationFilterFields), props.myProjects, localStorage.getItem('user_id')),
  }
}

const fetchData = async () => {
  consultationSearchController?.abort()
  consultationSearchController = new AbortController()
  const { signal } = consultationSearchController
  const requestId = ++consultationRequestId
  loading.value = true
  try {
    const limit = pagination.limit
    const filters = buildSearchFilters()
    let currentPage = pagination.page
    while (true) {
      const page = await consultationApi.getConsultationPage({ ...filters, skip: (currentPage - 1) * limit, limit }, { signal })
      if (requestId !== consultationRequestId || signal.aborted || searchDebounceTimer) return
      const items = Array.isArray(page?.items) ? page.items : []
      const total = page?.total || 0
      const lastPage = Math.max(1, Math.ceil(total / limit))
      // 空的后续页不能直接清空列表；重新读取仍有效的页，筛选参数保持不变。
      const fallbackPage = currentPage > lastPage ? lastPage : (!items.length && currentPage > 1 ? 1 : currentPage)
      if (fallbackPage < currentPage) {
        currentPage = fallbackPage
        continue
      }
      pagination.page = currentPage
      pagination.total = total
      tableData.value = items
      break
    }
  } catch (error) {
    if (requestId !== consultationRequestId) return
    if (error?.code === 'ERR_CANCELED' || error?.name === 'CanceledError' || error?.name === 'AbortError') return
    ElMessage.error(error?.detail || '网络异常，咨询列表未刷新，请检查网络后重试')
  } finally {
    if (requestId === consultationRequestId) loading.value = false
  }
}

const toNullable = (v) => (v === '' || v === undefined ? null : v)

const buildPayload = () => {
  const payload = {
    client_id: form.client_id,
    sub_client_id: toNullable(form.sub_client_id),
    sub_client_name:form.sub_client_name?.trim()||null,sub_client_short_name:form.sub_client_short_name?.trim()||null,
    client_code: form.client_code?.trim() || null,
    client_name: form.client_name?.trim() || null,
    client_short_name: form.client_short_name?.trim() || null,
    contact_name: form.contact_name?.trim() || form.contact_people.find(item => item.name?.trim())?.name.trim() || null,
    contact_people: form.contact_people
      .filter(item => item.name?.trim() || item.department?.trim() || item.company?.trim() || item.job_title?.trim() || item.contact_method?.trim() || item.description?.trim())
      .map(item => ({
        name: item.name.trim(),
        job_title: item.job_title?.trim(),
        department: item.department?.trim(),
        company: item.company?.trim(),
        contact_method: item.contact_method?.trim() || '',
        description: item.description?.trim() || '',
      })),
    contact_people_updated_at: form.contact_people_updated_at,
    failure_reason: form.failure_reason,
    customer_order_no: form.customer_order_no?.trim() || null,
    project_name: form.project_name?.trim() || null,
    project_intake: {
      ...normalizeConsultationIntakePriority(form.project_intake, form.consultation_type),
      word_count_matrix: serializeWordCountMatrix(form.project_intake.word_count_matrix),
      required_interpreter_count: isInterpretationConsultationType(form.consultation_type)
        ? (interpretationRequiredTotal.value || null)
        : form.project_intake.required_interpreter_count,
      employment_start: form.project_intake.employment_range?.[0] || null,
      employment_end: form.project_intake.employment_range?.[1] || null,
      employment_range: undefined,
    },
    project_intake_version: 2,
    consultation_time: toNullable(form.consultation_time),
    consultation_method: toNullable(form.consultation_method),
    consultation_method_detail: toNullable(form.consultation_method_custom?.trim()),
    client_source: toNullable(form.client_source),
    source_keyword: toNullable(form.source_keyword),
    consultation_description: toNullable(form.consultation_description),
    remarks: toNullable(form.remarks),
    customer_service_id: toNullable(form.customer_service_id),
    sales_person_id: toNullable(form.sales_person_id),
    status: toNullable(form.status),
    consultation_type: toNullable(form.consultation_type),
    handling_method: toNullable(form.handling_method),
    editor_id: toNullable(form.editor_id),
    follow_up_count: form.follow_up_count ?? 0,
    follow_up_time: toNullable(form.follow_up_time),
    follow_up_status: toNullable(form.follow_up_status),
    follow_up_remarks: toNullable(form.follow_up_remarks),
    follow_up_person_id: toNullable(form.follow_up_person_id),
    expected_updated_at: form.updated_at || null,
  }
  if (!form.manager_contact_protected) {
    payload.manager_contact = form.manager_contact?.trim() || null
  }
  return payload
}

const loadConsultationDetail = async (id, force = false) => {
  if (!id || (!force && detailCache[id])) return
  detailLoadingId.value = id
  try {
    const detail = await consultationApi.getConsultation(id)
    detailCache[id] = detail
  } catch {
    ElMessage.error('加载详情失败')
  } finally {
    detailLoadingId.value = null
  }
}

const loadClientDetail = async (clientId) => {
  if (!clientId || clientDetailCache[clientId]) return
  clientDetailLoadingId.value = clientId
  try {
    clientDetailCache[clientId] = await clientApi.getClient(clientId)
  } catch {
    ElMessage.error('加载客户信息失败')
  } finally {
    clientDetailLoadingId.value = null
  }
}

const handleAdd = async () => {
  if(pendingWorkReportId.value){ElMessage.warning('请先保存本次新咨询工作报告');return}
  editorSessionId += 1
  subClientRequestId += 1
  editorLoading.value = false
  dialogTitle.value = '新增咨询'
  clearFieldSearch()
  personnelAssignmentExpanded.value = false
  availableSubClients.value = []
  resetForm()
  await beginDraft('create')
  dialogVisible.value = true
}

async function clearConsultationForm(){
 if(formSubmitting.value || form.id)return
 const session = editorSessionId
 await ElMessageBox.confirm('清空本次新增咨询的全部填写内容及草稿？系统自动编号保留。','清空新增咨询',{confirmButtonText:'确认清空',cancelButtonText:'取消',type:'warning'}).then(async()=>{
  if(session !== editorSessionId || !dialogVisible.value || form.id || formSubmitting.value)return
  ++editorSessionId; ++subClientRequestId; ++contactEditRevision
  const identity={id:form.id,consultation_code:form.consultation_code,updated_at:form.updated_at}
  pauseDraft();clearDraft();resetForm();Object.assign(form,identity);availableSubClients.value=[];personnelAssignmentExpanded.value=false;clearFieldSearch();startFreshDraft('create')
 }).catch(()=>{})
}

const fillFormByRow = (row) => {
  const consultationMethod = normalizeConsultationMethod(
    row.consultation_method,
    row.consultation_method_detail,
  )
  const consultationType = consultationTypeLabel(row.consultation_type) === '-'
    ? ''
    : consultationTypeLabel(row.consultation_type)
  let projectIntake = {
    ...emptyProjectIntake(),
    ...(row.project_intake || {}),
    employment_range: row.project_intake?.employment_start && row.project_intake?.employment_end
      ? [row.project_intake.employment_start, row.project_intake.employment_end]
      : [],
  }
  if (isInterpretationConsultationType(consultationType)) {
    projectIntake = normalizeLegacyInterpretationIntake(projectIntake)
    ensureInterpretationDirection(projectIntake)
    ensureInterpretationTimeRange(projectIntake)
  }
  Object.assign(form, {
    id: row.id,
    translation_word_count_draft:null,
    consultation_code: row.consultation_code || '',
    client_id: row.client_id || null,
    sub_client_id: row.sub_client_id || null,
    sub_client_name:row.sub_client_name||'',sub_client_short_name:row.sub_client_short_name||'',
    client_code: row.client_code || '',
    client_name: row.client_name || '',
    client_short_name: row.client_short_name || '',
    manager_contact: row.manager_contact || '',
    manager_contact_protected: Boolean(row.manager_contact?.trim()),
    contact_people: row.contact_people?.length ? row.contact_people.map(item => ({ ...item })) : [{ name: row.contact_name || '', contact_method: row.manager_contact || '', description: '' }],
    contact_people_updated_at: row.contact_people_updated_at || null,
    contact_name: row.contact_name || '',
    customer_order_no: row.customer_order_no || '',
    project_name: row.project_name || '',
    project_intake: projectIntake,
    project_intake_drafts: {},
    project_intake_type: consultationIntakeType(consultationType),
    consultation_time: businessDateTimeInputValue(row.consultation_time || ''),
    consultation_method: consultationMethod.method,
    consultation_method_custom: consultationMethod.custom,
    client_source: row.client_source || '',
    source_keyword: row.source_keyword || '',
    consultation_description: row.consultation_description || '',
    status: row.status || 'following',
    failure_reason: row.failure_reason ? { ...row.failure_reason } : null,
    consultation_type: consultationType,
    handling_method: row.handling_method || '',
    remarks: row.remarks || '',
    customer_service_id: row.customer_service_id ?? null,
    sales_person_id: row.sales_person_id ?? null,
    editor_id: row.editor_id ?? null,
    follow_up_count: row.follow_up_count ?? 0,
    follow_up_time: row.follow_up_time || '',
    follow_up_status: row.follow_up_status || '',
    follow_up_remarks: row.follow_up_remarks || '',
    follow_up_person_id: row.follow_up_person_id ?? null,
    updated_at: row.updated_at || null,
  })
  availableSubClients.value = []
  void loadSubClients(row.client_id, editorSessionId)
}

const handleEdit = async (row) => {
  pauseDraft()
  editorSessionId += 1
  const sessionId = editorSessionId
  subClientRequestId += 1
  editorLoading.value = true
  dialogTitle.value = '编辑咨询'
  clearFieldSearch()
  personnelAssignmentExpanded.value = false
  // 打开表单前先确定编辑身份，避免把已有咨询当作新增记录申请并清空编号。
  detailCache[row.id] = row
  fillFormByRow(row)
  dialogVisible.value = true
  await nextTick()
  if (sessionId !== editorSessionId) return
  editorLoading.value = false
  await nextTick()
  await beginDraft(`edit:${row.id}`)
}

const statusUpdatingId = ref(null)

// 列表内直接切换咨询状态：仅提交 status 字段（后端支持局部更新）。
// 普通状态直接切换；切到「已确认」时保留与编辑弹窗一致的联动：
// 各项目类型共用确认窗口，按类型显示建项字段和通知选项。
const handleInlineStatusChange = async (row, newStatus) => {
  if (!newStatus || newStatus === row.status || statusUpdatingId.value === row.id) return
  let failureReason = null
  if (newStatus === 'failed') {
    failureReason = await requestFailureReason(row.failure_reason)
    if (!failureReason) return
  }

  if (newStatus === CONFIRMED_CONSULTATION_STATUS && isSimpleConsultationType(row.consultation_type)) {
    ElMessage.warning('简单咨询不能直接确认，请先编辑并选择具体项目类型')
    return
  }

  if (
    newStatus === CONFIRMED_CONSULTATION_STATUS
    && isSupportedProjectType(row.consultation_type)
  ) {
    await openConfirmationDialog({
      mode: 'inline',
      consultationId: row.id,
      consultationPayload: null,
      row,
      previewSource: row,
    })
    return
  }

  if (newStatus === CONFIRMED_CONSULTATION_STATUS) {
    try {
      await ElMessageBox.confirm(
        isAnnotationConsultationType(row.consultation_type)
            ? '切换为「已确认」后，系统将自动建立标注项目档案，是否继续？'
            : isRecruitmentConsultationType(row.consultation_type)
              ? '切换为「已确认」后，系统将自动生成招聘项目，是否继续？'
              : '确定将该咨询切换为「已确认」吗？',
        '切换咨询状态',
        { type: 'warning', confirmButtonText: '确认切换', cancelButtonText: '取消' }
      )
    } catch {
      return
    }
  }

  statusUpdatingId.value = row.id
  try {
    const saved = await consultationApi.updateConsultation(row.id, { status: newStatus, expected_updated_at: row.updated_at, ...(failureReason ? { failure_reason: failureReason } : {}) })
    Object.assign(row, saved)
    delete detailCache[row.id]
    ElMessage.success(`状态已切换为「${getStatusText(newStatus)}」`)
    // 列表若按状态筛选，切换后该行可能不再命中条件，重新拉取保持一致。
    if (searchForm.status?.length) fetchData()

    if (newStatus === CONFIRMED_CONSULTATION_STATUS) {
      if (isRecruitmentConsultationType(row.consultation_type)) {
        ElMessage.success(
          saved?.recruitment_project_id
            ? '咨询已确认，招聘项目已自动生成'
            : '咨询已确认，招聘项目已存在'
        )
      }
      await routeToProjectBoard(row.consultation_type)
    }
  } catch (error) {
    ElMessage.error(error?.detail || '切换状态失败')
  } finally {
    statusUpdatingId.value = null
  }
}

const handleSubmit = async (continueCreate = false) => {
  if (!formRef.value || formSubmitting.value) return
  formSubmitting.value = true

  try {
    const hasPendingLink = !!pendingLinkProject.value
    if (!hasPendingLink && isTranslationConsultationType(form.consultation_type)) {
      // 表单正文可能首次才创建；先补齐订单编辑器，再执行其同步提交检查。
      await materializeFormSections(consultationEditorRef.value)
      await nextTick()
    }
    if (!hasPendingLink && isTranslationConsultationType(form.consultation_type) && translationOrdersRef.value?.prepareSubmit?.() === false) {
      ElMessage.warning('临时订单尚未准备完成，请检查工作量统计后重试')
      return
    }
    await nextTick()
    if (!hasPendingLink && form.status === CONFIRMED_CONSULTATION_STATUS && isTranslationConsultationType(form.consultation_type) && !detailCache[form.id]?.translation_project_id) {
      const problem = consultationTranslationReady(form.project_intake)
      if (problem) {
        await ElMessageBox.alert(problem, '建项准备', { type: 'warning', confirmButtonText: '返回填写' }).catch(() => {})
        return
      }
    }
    if (form.status === 'failed' && !form.failure_reason) {
      const result = await requestFailureReason(null)
      if (!result) return
      form.failure_reason = result
    }
    const valid = await formRef.value.validate().catch(error => {
      const messages=Object.values(error||{}).flat().map(item=>item?.message).filter(Boolean)
      ElMessage.warning('尚未保存或进入建项：'+(messages.length?[...new Set(messages)].join('；'):error?.message||'请检查必填项及编号状态'))
      return false
    })
    if (!valid) return
    try {
      const payload = buildPayload()
      const isUpdate = !!form.id
      const shouldContinueCreate = continueCreate === true && !isUpdate

      if (hasPendingLink) {
        const selected = pendingLinkProject.value
        const linked = await executeLinkWithClientMismatchConfirm((confirmMismatch) => {
          if (isUpdate) {
            return consultationApi.updateAndLinkConsultation(form.id, {
              consultation: payload,
              project_type: selected.project_type,
              project_id: selected.project_id,
              confirm_client_mismatch: confirmMismatch,
            })
          }
          return consultationApi.createAndLinkConsultation(
            {
              consultation: payload,
              project_type: selected.project_type,
              project_id: selected.project_id,
              confirm_client_mismatch: confirmMismatch,
            },
            createIdempotencyKey.value,
          )
        })
        if (!linked) return
        if (isUpdate) delete detailCache[form.id]
        pendingLinkProject.value = null
        clearDraft()
        ElMessage.success(`保存成功，已关联项目 ${linked.order_no}`)
        if (!isUpdate && linked.consultation?.id) {
          pendingWorkReportId.value = linked.consultation.id
          dialogVisible.value = false
          await fetchData()
          return
        }
        if (shouldContinueCreate) {
          resetForm()
          await beginDraft('create')
          await fetchData()
          await nextTick()
          resetConsultationDialogScroll()
        } else {
          dialogVisible.value = false
          await fetchData()
        }
        return
      }
      // 记录提交前咨询的旧状态（用于判断是否首次变为已确认）
      const prevStatus = isUpdate
        ? (detailCache[form.id]?.status ?? tableData.value.find((r) => r.id === form.id)?.status)
        : null
      const existingRow = isUpdate ? detailCache[form.id] || tableData.value.find(row => row.id === form.id) : null
      const translationProjectId = existingRow?.translation_project_id || form.project_intake?.translation_draft?.conversion?.project_id
      const needsTranslationProject = isTranslationConsultationType(payload.consultation_type) && !translationProjectId
      const needsDevelopmentProject = isDevelopmentConsultationType(payload.consultation_type) && !existingRow?.development_project_id
      const consultationId = form.id
      let savedConsultation = null

      if (
        payload.status === CONFIRMED_CONSULTATION_STATUS
        && (prevStatus !== CONFIRMED_CONSULTATION_STATUS || needsTranslationProject || needsDevelopmentProject)
        && isSupportedProjectType(payload.consultation_type)
      ) {
        await openConfirmationDialog({
          mode: isUpdate ? 'update' : 'create',
          consultationId,
          consultationPayload: payload,
          row: null,
          previewSource: form.manager_contact_protected
            ? { ...payload, manager_contact: form.manager_contact }
            : payload,
          continueCreate: shouldContinueCreate,
        })
        return
      }

      if (isUpdate) {
        savedConsultation = await consultationApi.updateConsultation(consultationId, payload)
        delete detailCache[consultationId]
        ElMessage.success('更新成功')
      } else {
        const created = await consultationApi.createConsultation(payload, createIdempotencyKey.value)
        savedConsultation = created
        if (created?.id && form.mailDraftId) confirmationMailDraft.move(newMailKey(), `consultation:${created.id}`)
        ElMessage.success(shouldContinueCreate ? '创建成功，可继续录入下一条' : '创建成功')
        // 新建咨询也支持立即确认并生成项目详情。
        if (payload.status === CONFIRMED_CONSULTATION_STATUS && created?.id) {
          if (isRecruitmentConsultationType(payload.consultation_type)) {
            ElMessage.success('咨询已确认，招聘项目已自动生成')
          }
        }
      }
      clearDraft()
      if (!isUpdate && savedConsultation?.id) {
        pendingWorkReportId.value = savedConsultation.id
        dialogVisible.value = false
        await fetchData()
        return
      }
      if (shouldContinueCreate) {
        // 连续录入：保持弹窗打开并重置表单，草稿键切回 create 以继续记录新草稿。
        resetForm()
        await beginDraft('create')
        await fetchData()
        await nextTick()
        resetConsultationDialogScroll()
      } else {
        dialogVisible.value = false
        await fetchData()
      }

      // 若编辑时首次改为「已确认」，使用统一命名规则预填项目名称并二次确认。
      if (
        isUpdate &&
        payload.status === CONFIRMED_CONSULTATION_STATUS &&
        prevStatus !== CONFIRMED_CONSULTATION_STATUS
      ) {
        if (isRecruitmentConsultationType(payload.consultation_type)) {
          ElMessage.success(
            savedConsultation?.recruitment_project_id
              ? '咨询已确认，招聘项目已自动生成'
              : '咨询已确认，招聘项目已存在'
          )
        }
      }
      if (
        payload.status === CONFIRMED_CONSULTATION_STATUS
        && prevStatus !== CONFIRMED_CONSULTATION_STATUS
      ) {
        await routeToProjectBoard(payload.consultation_type)
      }
    } catch (error) {
    await formRef.value?.applyServerErrors(error)
      ElMessage.error(error?.detail || error?.message || '操作失败')
    } finally {
      formSubmitting.value = false
    }
  } catch (error) {
    ElMessage.error(error?.detail||error?.message||'保存准备未完成，请重试')
  } finally {
    formSubmitting.value=false
  }
}

const confirmationMailDraft = useMailDraftCache(() => ElMessage.warning('本机邮件草稿保存失败，请保留当前窗口并复制正文'))
const newMailKey = () => `consultation:new:${form.mailDraftId}`
const confirmationMailKey = () => confirmationContext.consultationId
  ? `consultation:${confirmationContext.consultationId}` : newMailKey()
const confirmationProjectFields = () => ({
  projectName: confirmationForm.projectName, customerOrderNo: confirmationForm.customerOrderNo,
  managerContact: confirmationForm.managerContact, languagePair: confirmationForm.languagePair,
  serviceContent: confirmationForm.serviceContent,
})
let initialProjectFields
const confirmationMailFields = () => ({
  ...confirmationProjectFields(),
  subjectPrefix: confirmationForm.subjectPrefix,
  emailSubject: confirmationForm.emailSubject,
  toUserIds: confirmationForm.toUserIds,
  ccUserIds: confirmationForm.ccUserIds,
  emailBody: confirmationForm.emailBody,
  emailBodyHtml: confirmationForm.emailBodyHtml,
  inlineImages: confirmationForm.inlineImages,
})
let customMailSubject = false
const resetConfirmationMailContent = async () => {
  confirmationMailDraft.clear()
  customMailSubject = false
  Object.assign(confirmationForm, initialProjectFields, { subjectPrefix: '' })
  await refreshConfirmationMailPreview()
}

const applyConfirmationPreview = (preview, { preserveRecipients = false } = {}) => {
  if (preview?.project_type === 'development') {
    Object.assign(confirmationPreview, preview)
    return
  }
  confirmationMailDraft.pause()
  Object.assign(confirmationPreview, {
    project_type: preview?.project_type || '',
    order_no: preview?.order_no || '',
    existing_project_id: preview?.existing_project_id || null,
    client_short_name: preview?.client_short_name || '',
    manager_contact: preview?.manager_contact || '',
    language_pair: preview?.language_pair || '',
    customer_deadline_time: preview?.customer_deadline_time || null,
    sub_order_count: preview?.sub_order_count || (preview?.project_type==='translation' && !preview.existing_project_id
      ? temporaryFolderChildCount(confirmationSource.value.project_intake) : 0),
    project_name: preview?.project_name || '',
    customer_order_no: preview?.customer_order_no || '',
    email_subject_preview: preview?.email_subject_preview || '',
    missing_fields: Array.isArray(preview?.missing_fields) ? preview.missing_fields : [],
    to_users: Array.isArray(preview?.to_users) ? preview.to_users : [],
    cc_users: Array.isArray(preview?.cc_users) ? preview.cc_users : [],
    email_body: preview?.email_body || '',
    sender_mode: preview?.sender_mode || 'system',
    sender_name: preview?.sender_name || '',
    sender_email: preview?.sender_email || '',
    sender_verified: !!preview?.sender_verified,
    can_send: !!preview?.can_send,
    blocking_reasons: Array.isArray(preview?.blocking_reasons) ? preview.blocking_reasons : [],
  })
  if (!preserveRecipients) confirmationForm.projectName = preview?.project_name ?? confirmationForm.projectName
  confirmationForm.customerOrderNo = preview?.customer_order_no || confirmationForm.customerOrderNo
  confirmationForm.managerContact = preview?.manager_contact || ''
  confirmationForm.languagePair = preview?.language_pair || confirmationForm.languagePair
  if (!preserveRecipients) initialProjectFields = confirmationProjectFields()
  const defaults = {
    ...initialProjectFields,
    subjectPrefix: '', emailSubject: preview?.email_subject_preview || '',
    emailBody: preview?.email_body || '', emailBodyHtml: preview?.email_body_html || '',
    inlineImages: preview?.inline_images || [],
    toUserIds: (preview?.to_users || []).map(item => item.user_id),
    ccUserIds: (preview?.cc_users || []).map(item => item.user_id),
  }
  const draft = confirmationMailDraft.track(confirmationMailKey(), confirmationMailFields, defaults, fields=>{
    Object.assign(confirmationForm,fields,validDraftRecipients(fields,validInternalUsers.value))
    customMailSubject='emailSubject' in fields&&confirmationForm.emailSubject!==confirmationSubjectPreview.value
    if(confirmationForm.subjectPrefix&&!customMailSubject)regenerateConfirmationSubject()
  })
  const fields = draft?.fields || {}
  Object.assign(confirmationForm, defaults, fields, validDraftRecipients(fields, validInternalUsers.value))
  customMailSubject = 'emailSubject' in fields && confirmationForm.emailSubject !== confirmationSubjectPreview.value
  if (confirmationForm.subjectPrefix && !customMailSubject) regenerateConfirmationSubject()
}

const buildConfirmationProjectIntake = () => {
  const source = confirmationContext.consultationPayload || confirmationContext.row || {}
  const intake = normalizeConsultationIntakePriority(source.project_intake, source.consultation_type)
  intake.remarks = confirmationForm.remarks || '新客户'
  if (confirmationPreview.project_type === 'translation' || isTranslationConsultationType(source.consultation_type)) {
    intake.service_content = confirmationForm.serviceContent?.trim() || null
    intake.language_pair = confirmationForm.languagePair?.trim() || null
    intake.customer_requirement_professional=confirmationForm.professional||''
    intake.customer_requirement_special=confirmationForm.special||''
    if(intake.translation_draft)intake.translation_draft={...intake.translation_draft,remarks:confirmationForm.remarks||''}
    intake.word_count_matrix = serializeWordCountMatrix(intake.word_count_matrix)
  }
  return intake
}

const loadConfirmationRecipientGroups = async () => {
  if (confirmationRecipientGroupsLoaded) return confirmationRecipientGroups.value
  if (!confirmationRecipientGroupsPromise) {
    confirmationRecipientGroupsPromise = mailApi.getAvailableMailGroups()
      .then((groups) => {
        confirmationRecipientGroups.value = Array.isArray(groups) ? groups : []
        confirmationRecipientGroupsLoaded = true
        return confirmationRecipientGroups.value
      })
      .finally(() => {
        confirmationRecipientGroupsPromise = null
      })
  }
  return confirmationRecipientGroupsPromise
}

const beginConfirmationPreviewRequest = () => {
  confirmationMailPreviewController?.abort()
  confirmationMailPreviewController = new AbortController()
  return {
    requestId: ++confirmationMailPreviewRequestId,
    signal: confirmationMailPreviewController.signal,
  }
}

const isCanceledRequest = (error) => (
  error?.code === 'ERR_CANCELED'
  || error?.name === 'CanceledError'
  || error?.name === 'AbortError'
)

const refreshConfirmationMailPreview = async () => {
  if (confirmationManagerContactPreviewTimer) clearTimeout(confirmationManagerContactPreviewTimer)
  confirmationManagerContactPreviewTimer = null
  const { requestId, signal } = beginConfirmationPreviewRequest()
  const source = confirmationContext.consultationPayload || confirmationContext.row || {}
  confirmationPreviewLoading.value = true
  try {
    const preview = await consultationApi.previewConfirmation({
      consultation_id: confirmationContext.consultationId || null,
      consultation_type: source.consultation_type,
      client_id: source.client_id || null,
      sub_client_id: source.sub_client_id || null,
      sub_client_name:source.sub_client_name||null,sub_client_short_name:source.sub_client_short_name||null,
      client_short_name: source.client_short_name || null,
      manager_contact: confirmationForm.managerContact?.trim() || null,
      project_name: confirmationForm.projectName?.trim() || null,
      subject_prefix: confirmationForm.subjectPrefix?.trim() || null,
      customer_order_no: confirmationPreview.project_type !== 'translation'
        ? confirmationForm.customerOrderNo?.trim() || null
        : null,
      project_intake: confirmationIsDevelopment.value ? {} : buildConfirmationProjectIntake(),
      consultation_description: source.consultation_description || null,
      remarks: confirmationForm.remarks || '新客户',
    }, { signal, headers:confirmationNumbering.headers() })
    if (requestId !== confirmationMailPreviewRequestId) return
    applyConfirmationPreview(preview, { preserveRecipients: true })
    await nextTick()
    confirmationFormRef.value?.validateField(['serviceContent', 'languagePair']).catch(() => {})
    return true
  } catch (error) {
    if (requestId !== confirmationMailPreviewRequestId) return
    if (isCanceledRequest(error)) return
    ElMessage.error(error?.detail || '刷新邮件预览失败')
  } finally {
    if (requestId === confirmationMailPreviewRequestId) confirmationPreviewLoading.value = false
  }
}

const handleConfirmationLanguagePairChange = (value) => {
  confirmationForm.languagePair = value
  refreshConfirmationMailPreview()
}

const handleConfirmationManagerContactInput = (value) => {
  confirmationPreview.manager_contact = value?.trim() || ''
  scheduleConfirmationPreview()
}

const handleConfirmationNameInput = () => {
  if (confirmationIsTranslation.value) scheduleConfirmationPreview()
  else regenerateConfirmationSubject()
}

const scheduleConfirmationPreview = () => {
  confirmationMailPreviewController?.abort()
  confirmationMailPreviewController = null
  confirmationMailPreviewRequestId += 1
  confirmationPreviewLoading.value = false
  regenerateConfirmationSubject()
  if (confirmationManagerContactPreviewTimer) clearTimeout(confirmationManagerContactPreviewTimer)
  confirmationManagerContactPreviewTimer = setTimeout(() => {
    confirmationManagerContactPreviewTimer = null
    refreshConfirmationMailPreview()
  }, 400)
}

const openMailProfile = () => {
  confirmationDialogVisible.value = false
  router.push('/profile')
}

const openConfirmationDialog = async ({ mode, consultationId, consultationPayload, row, previewSource, continueCreate = false }) => {
  confirmationActionMode.value = 'create'
  confirmationLinkedProject.value = null
  const development = isDevelopmentConsultationType(previewSource?.consultation_type)
  if (development && mode === 'inline') {
    statusUpdatingId.value = consultationId
    try {
      previewSource = await consultationApi.getConsultation(consultationId)
    } catch (error) {
      ElMessage.error(error?.detail || '咨询资料加载失败，请刷新后重试')
      return
    } finally {
      statusUpdatingId.value = null
    }
  }
  if(isTranslationConsultationType(previewSource?.consultation_type)){
    if(mode==='inline'&&consultationId){previewSource=await consultationApi.getConsultation(consultationId);row=previewSource}
    const problem=previewSource?.translation_project_id?'':consultationTranslationReady(previewSource?.project_intake)
    if(problem){if(mode==='inline')await handleEdit(previewSource);ElMessage.warning(problem);await nextTick();return}
  }
  confirmationChatAudience.value=[];confirmationChatKey.value=globalThis.crypto?.randomUUID?.() || createIdempotencyKey.value || (Date.now()+'-'+Math.random().toString(16).slice(2))
  confirmationMailDraft.pause()
  customMailSubject = false
  if (!consultationId && !form.mailDraftId) form.mailDraftId = createIdempotencyKey.value
  const { requestId, signal } = beginConfirmationPreviewRequest()
  Object.assign(confirmationContext, { mode, consultationId, consultationPayload, row, continueCreate })
  Object.assign(confirmationForm, {
    development: development ? {
      project_subtype: '', client_manager_id: previewSource.customer_service_id || currentUserId,
      project_manager_ids: [], assignee_ids: [],
      customer_consultation_time: businessDateTimeInputValue(previewSource.consultation_time || new Date()),
      delivery_time: '',
    } : null,
    projectName: isTranslationConsultationType(previewSource?.consultation_type)
      ? (translationFileNameError(previewSource?.project_name, {
          allowMissingExtension: !!temporaryFolderChildCount(previewSource?.project_intake),
        }) ? '' : previewSource.project_name.trim())
      : previewSource?.project_name || buildAutoProjectName(
      previewSource?.client_short_name,
      0,
      new Date(),
      previewSource?.project_intake?.language_pair,
      previewSource?.project_intake?.customer_deadline_time,
    ),
    subjectPrefix: '',
    customerOrderNo: previewSource?.customer_order_no || '',
    managerContact: previewSource?.manager_contact || '',
    serviceContent: previewSource?.project_intake?.service_content || '',
    languagePair: previewSource?.project_intake?.language_pair || '',
    professional:previewSource?.project_intake?.customer_requirement_professional||'',special:previewSource?.project_intake?.customer_requirement_special||'',remarks:withNewCustomerSupplement(previewSource?.project_intake?._project_supplement||previewSource?.project_intake?.translation_draft?.remarks||previewSource?.project_intake?.remarks||''),
    emailSubject: '', emailBody: '', emailBodyHtml: '', inlineImages: [], toUserIds: [], ccUserIds: [],
  })
  if (development) {
    confirmationForm.projectName = previewSource.project_name || ''
    confirmationForm.remarks = [previewSource.consultation_description, previewSource.remarks].filter(Boolean).join('\n')
  }
  Object.assign(confirmationPreview, {
    project_type: '', order_no: '', existing_project_id:null, client_short_name: '', manager_contact: '',
    language_pair: '', customer_deadline_time: null, sub_order_count: 0,
    project_name: '', customer_order_no: '', email_subject_preview: '', missing_fields: [],
    to_users: [], cc_users: [], email_body: '', can_send: false, blocking_reasons: [],
    sender_mode: 'system', sender_name: '', sender_email: '', sender_verified: false,
  })
  confirmationDialogVisible.value = true
  confirmationPreviewLoading.value = true
  const previewRequest = {
        consultation_id: consultationId || null,
        consultation_type: previewSource?.consultation_type,
        client_id: previewSource?.client_id || null,
      sub_client_id: previewSource?.sub_client_id || null,
      sub_client_name:previewSource?.sub_client_name||null,sub_client_short_name:previewSource?.sub_client_short_name||null,
        client_short_name: previewSource?.client_short_name || null,
        manager_contact: previewSource?.manager_contact?.trim() || null,
        ...(!confirmationForm.projectName && isTranslationConsultationType(previewSource?.consultation_type)
          ? {} : { project_name: confirmationForm.projectName || null }),
        subject_prefix: null,
        customer_order_no: confirmationForm.customerOrderNo || null,
        project_intake: previewSource?.project_intake || {},
        consultation_description: previewSource?.consultation_description || null,
        remarks: previewSource?.remarks || null,
      }
  try {
    const [preview, options] = await Promise.all([
      consultationApi.previewConfirmation(previewRequest, { signal }),
      development ? api.get('/development-projects/options', { signal }) : loadConfirmationRecipientGroups(),
      development || userOptions.value.length ? Promise.resolve() : loadUsers({ required: true }),
    ])
    if (requestId !== confirmationMailPreviewRequestId) return
    if (development) developmentOptions.value = options
    else confirmationRecipientGroups.value = options || []
    applyConfirmationPreview(preview)
    if (confirmationIsTranslation.value && ['projectName', 'managerContact', 'serviceContent', 'languagePair']
      .some(key => confirmationForm[key] !== initialProjectFields[key])) {
      await refreshConfirmationMailPreview()
    }
    await nextTick()
    if(!await confirmationNumbering.ensure())throw new Error(confirmationNumbering.error.value||'订单号占用失败')
    if(Object.keys(confirmationNumbering.headers()).length){
      const reservedPreview=await consultationApi.previewConfirmation(previewRequest,{signal,headers:confirmationNumbering.headers()})
      if(requestId!==confirmationMailPreviewRequestId)return
      applyConfirmationPreview(reservedPreview)
    }
    confirmationFormRef.value?.clearValidate()
  } catch (error) {
    if (requestId !== confirmationMailPreviewRequestId || isCanceledRequest(error)) return
    confirmationDialogVisible.value = false
    ElMessage.error(error?.detail || error?.message || '加载确认预览失败')
  } finally {
    if (requestId === confirmationMailPreviewRequestId) confirmationPreviewLoading.value = false
  }
}

const openRecoveredConfirmationProject = async () => {
  const project = confirmationRecoveredProject.value
  if (!project) return
  confirmationDialogVisible.value = false
  dialogVisible.value = false
  await routeToProjectBoard(project.type, project.id)
}
const handleConfirmConsultation = async (sendEmail,sendChat=false) => {
  if (confirmationSubmitting.value || confirmationRecoveredProject.value) return
  confirmationSubmitError.value = ''
  confirmationSubmitAction.value = sendChat?(sendEmail?'chat-email':'chat'):sendEmail?'with-email':'project-only'
  confirmationSubmitting.value = true
  let submissionStarted = false
  try {
    if (!confirmationFormRef.value) throw new Error('建项表单尚未加载完成，请稍后重试')
    const valid = await confirmationFormRef.value.validate()
    if (!valid) throw new Error('请检查表单中标红的必填字段')
    if(!await confirmationNumbering.ensure())throw new Error(confirmationNumbering.error.value||'订单号尚未确认，请稍后重试')
    if (!confirmationPreview.order_no) throw new Error('尚未取得正式订单号，请重新打开建项窗口')
    const previewNeedsRefresh = confirmationManagerContactPreviewTimer
      || (confirmationIsTranslation.value && confirmationForm.projectName.trim() !== confirmationPreview.project_name.trim())
    if (previewNeedsRefresh && !await refreshConfirmationMailPreview()) return
    if (
      sendEmail
      && (!confirmationPreview.can_send
        || !confirmationForm.toUserIds.length
        || !confirmationForm.emailSubject.trim()
        || !confirmationForm.emailBody.trim()
        || confirmationImageUploading.value)
    ) throw new Error('邮件发送条件未完成，请检查收件人、邮件主题、正文及截图上传状态')
    if (sendEmail && confirmationAllMembersSelected.value) {
      try {
        await ElMessageBox.confirm(
          `本邮件将发送给全体 ${validInternalUsers.value.length} 名内部成员，并同时确认建项。确认继续吗？`,
          '全体成员发送确认',
          { type: 'warning', confirmButtonText: '确认发送', cancelButtonText: '取消' },
        )
      } catch { return }
    }

    const confirmation = {
      supplementary_notes: confirmationIsDevelopment.value ? confirmationForm.remarks : confirmationForm.remarks || '新客户',
      development: confirmationIsDevelopment.value && !confirmationPreview.existing_project_id ? developmentPayload() : null,
      send_project_chat:sendChat,chat_request_key:sendChat?confirmationChatKey.value:null,chat_audience:sendChat?confirmationChatAudience.value:[],
      project_name: confirmationIsDevelopment.value && confirmationPreview.existing_project_id
        ? confirmationPreview.project_name : confirmationForm.projectName?.trim() || null,
      expected_order_no: confirmationPreview.order_no,
      subject_prefix: confirmationForm.subjectPrefix?.trim() || null,
      manager_contact: confirmationForm.managerContact?.trim() || null,
      customer_order_no: confirmationPreview.project_type !== 'translation'
        ? confirmationForm.customerOrderNo?.trim() || null
        : null,
      project_intake: confirmationIsDevelopment.value ? {} : buildConfirmationProjectIntake(),
      to_user_ids: sendEmail ? confirmationForm.toUserIds : [],
      cc_user_ids: sendEmail
        ? confirmationForm.ccUserIds.filter((id) => !confirmationForm.toUserIds.includes(id))
        : [],
      email_subject: sendEmail ? confirmationForm.emailSubject.trim() : null,
      email_body: sendEmail ? confirmationForm.emailBody.trim() : null,
      email_body_html: sendEmail ? confirmationForm.emailBodyHtml || null : null,
      inline_image_ids: sendEmail ? confirmationForm.inlineImages.map(item => item.id) : [],
      idempotency_key: sendEmail
        ? confirmationChatKey.value
        : null,
    }
    if (confirmationContext.mode === 'inline') {
      statusUpdatingId.value = confirmationContext.consultationId
    }
    submissionStarted = true
    const result = confirmationContext.mode === 'create'
      ? await consultationApi.createConfirmedConsultation(confirmationContext.consultationPayload, confirmation, {headers:{...confirmationNumbering.headers(),'X-Idempotency-Key':createIdempotencyKey.value}})
      : await consultationApi.updateConfirmedConsultation(
          confirmationContext.consultationId,
          confirmationContext.mode === 'update' ? confirmationContext.consultationPayload : null,
          confirmation,
          {headers:confirmationNumbering.headers()}
        )
    // 关闭确认弹窗会重置 confirmationContext，跳转判断必须先保存快照。
    const createdConsultationId = confirmationContext.mode === 'create' ? result?.consultation?.id : null
    const shouldContinueCreate = (
      confirmationContext.mode === 'create'
      && confirmationContext.continueCreate
    )
    const targetProjectType = result?.project_type
    const targetProjectId = result?.project_id
    if (sendEmail && result?.mail?.status === 'sent') {
      confirmationMailDraft.clear()
    } else if (targetProjectType && targetProjectType !== 'development' && targetProjectId) {
      const sourceKey = confirmationMailKey()
      confirmationMailDraft.pause()
      confirmationMailDraft.move(sourceKey, projectMailDraftKey(targetProjectType, targetProjectId), fields => {
        const projectFields = {}
        for (const key of ['toUserIds', 'ccUserIds', 'inlineImages']) {
          if (key in fields) projectFields[key] = fields[key]
        }
        for (const [from, to] of [['emailSubject', 'subject'], ['emailBody', 'body'], ['emailBodyHtml', 'bodyHtml']]) {
          if (from in fields) projectFields[to] = fields[from]
        }
        if (projectFields.subject && confirmationPreview.order_no && result.order_no) {
          projectFields.subject = projectFields.subject.replace(confirmationPreview.order_no, result.order_no)
        }
        return projectFields
      })
    }

    if (confirmationContext.row) confirmationContext.row.status = CONFIRMED_CONSULTATION_STATUS
    if (confirmationContext.consultationId) delete detailCache[confirmationContext.consultationId]
    if (confirmationContext.mode === 'create' || confirmationContext.mode === 'update') {
      clearDraft()
      if (confirmationContext.mode === 'create' && confirmationContext.continueCreate) {
        // 连续录入：确认建项成功后同样保持主弹窗打开并重置表单。
        resetForm()
        await beginDraft('create')
        nextTick(resetConsultationDialogScroll)
      } else {
        dialogVisible.value = false
      }
    }
    if (sendEmail && result?.mail) confirmationBodyEditorRef.value?.markImagesSaved()
    confirmationDialogVisible.value = false
    if(result?.delivery_errors?.length)ElMessage.warning(result.delivery_errors.join('；'))
    if(sendChat&&result?.chat?.room_id)ElMessage.success('笔译项目会话已发送')
    if (targetProjectType === 'development') {
      ElMessage.success('开发/AI项目已确认，订单号 ' + result.order_no)
    } else if (!sendEmail) {
      ElMessage.success(`${confirmationTypeLabel.value}咨询已确认，项目已生成（未发送内部邮件）`)
    } else {
      ElMessage.success(
        result?.mail?.status === 'sent'
          ? `${confirmationTypeLabel.value}咨询已确认，项目已生成且内部邮件已发送`
          : `${confirmationTypeLabel.value}咨询已确认，项目已生成，但邮件发送失败：${result?.mail?.send_error || '未知错误'}`
      )
    }
    if (createdConsultationId) {
      dialogVisible.value = false
      pendingWorkReportId.value = createdConsultationId
      await fetchData()
      return
    }
    const navigated = shouldContinueCreate
      ? false
      : await routeToProjectBoard(targetProjectType, targetProjectId)
    if (!navigated) await fetchData()
  } catch (error) {
    if (submissionStarted && ['ECONNABORTED', 'ETIMEDOUT', 'ERR_NETWORK'].includes(error?.code)) {
      try {
        const saved = await consultationApi.findSavedConfirmation(confirmationContext.consultationId, form.consultation_code)
        for (const type of ['translation', 'interpretation', 'annotation', 'recruitment','development']) {
          if (!saved?.[`${type}_project_id`]) continue
          confirmationRecoveredProject.value = { type, id: saved[`${type}_project_id`] }
          const number = saved.project_intake?.translation_draft?.conversion?.order_no || confirmationPreview.order_no
          confirmationSubmitError.value = `已核实项目 ${number || ''} 已生成。发送结果尚未确认，请查看已生成项目，勿重复建项。`
          ElMessage.warning(confirmationSubmitError.value)
          return
        }
      } catch { /* 查询失败不能冒充未建项，更不能自动重发请求。 */ }
      confirmationSubmitError.value = '连接中断或等待超时，提交结果尚未确认；请先查看咨询及项目记录，勿连续重复提交。'
      ElMessage.warning(confirmationSubmitError.value)
      return
    }
    const fieldMessages = Object.values(error || {}).flat().map(item => item?.message).filter(Boolean)
    confirmationSubmitError.value = [...new Set(fieldMessages)].join('；') || error?.detail || error?.message || '确认咨询失败，请重试'
    if (typeof confirmationSubmitError.value !== 'string') confirmationSubmitError.value = '确认咨询失败，请检查表单中的错误提示'
    await confirmationFormRef.value?.applyServerErrors(error)
    const detail = error?.rawDetail || error?.detail
    if (error?.response?.status === 409 && detail?.preview) {
      applyConfirmationPreview(detail.preview)
      confirmationSubmitError.value = detail.message || '订单号已变化，请核对刷新后的主题并再次确认'
      ElMessage.warning(confirmationSubmitError.value)
    } else {
      ElMessage.error(confirmationSubmitError.value)
    }
  } finally {
    confirmationSubmitting.value = false
    confirmationSubmitAction.value = ''
    statusUpdatingId.value = null
  }
}

const resetConfirmationDraft = () => {
  clearConfirmationFieldSearch()
  confirmationMailDraft.pause()
  customMailSubject = false
  confirmationSubmitError.value = ''
  confirmationRecoveredProject.value = null
  confirmationBodyEditorRef.value?.cleanupDraftImages()
  confirmationMailPreviewController?.abort()
  confirmationMailPreviewController = null
  if (confirmationManagerContactPreviewTimer) {
    clearTimeout(confirmationManagerContactPreviewTimer)
    confirmationManagerContactPreviewTimer = null
  }
  confirmationMailPreviewRequestId += 1
  confirmationPreviewLoading.value = false
  Object.assign(confirmationContext, { mode: '', consultationId: null, consultationPayload: null, row: null, continueCreate: false })
  Object.assign(confirmationForm, {
    projectName: '', subjectPrefix: '', customerOrderNo: '', managerContact: '', serviceContent: '', languagePair: '',
    emailSubject: '', emailBody: '', emailBodyHtml: '', inlineImages: [], toUserIds: [], ccUserIds: [],
  })
  confirmationFormRef.value?.clearValidate()
}

const resetForm = () => {
  Object.assign(form, defaultForm())
  pendingLinkProject.value = null
  createIdempotencyKey.value = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`
  formRef.value?.clearValidate()
}

const handleDialogClose = () => {
  editorSessionId += 1
  subClientRequestId += 1
  clearFieldSearch()
  personnelAssignmentExpanded.value = false
  availableSubClients.value = []
  editorLoading.value = false
  pauseDraft()
  resetForm()
}

const resetConsultationDialogScroll = () => {
  const dialogBody = formRef.value?.$el?.closest('.el-dialog__body')
  if (dialogBody) dialogBody.scrollTop = 0
}

const handleConsultationDialogOpened = () => {
  resetConsultationDialogScroll()
}

const isEditableTarget = (target) => {
  if (!(target instanceof HTMLElement)) return false
  if (target.isContentEditable) return true
  return ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)
}

const handleGlobalKeydown = (event) => {
  if (pendingWorkReportId.value) return
  if (event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return
  if (event.key?.toLowerCase() !== 'n') return
  if (isEditableTarget(event.target)) return
  if (!canWrite || deleteMode.value || dialogVisible.value || confirmationDialogVisible.value) return
  event.preventDefault()
  handleAdd()
}

onMounted(async () => {
  const queryKeyword = typeof route.query?.keyword === 'string' ? route.query.keyword.trim() : ''
  if (queryKeyword) searchForm.keyword = queryKeyword
  window.addEventListener('keydown', handleGlobalKeydown)
  window.addEventListener('beforeunload', pendingBeforeUnload)
  await Promise.allSettled([fetchData(), loadUsers(), loadLanguages(), restorePendingWorkReport()])
})

watch(
  () => route.query?.keyword,
  (nextKeyword) => {
    const trimmed = typeof nextKeyword === 'string' ? nextKeyword.trim() : ''
    if (trimmed && trimmed !== searchForm.keyword) {
      searchForm.keyword = trimmed
      pagination.page = 1
      fetchData()
    }
  }
)

onBeforeUnmount(() => {
  finishFailureReason(null)
  window.removeEventListener('beforeunload', pendingBeforeUnload)
  window.removeEventListener('keydown', handleGlobalKeydown)
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer)
  if (confirmationManagerContactPreviewTimer) clearTimeout(confirmationManagerContactPreviewTimer)
  consultationSearchController?.abort()
  confirmationMailPreviewController?.abort()
})
</script>

<style scoped>
.client-contact-sync-hint { color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.7; margin: 8px 0 12px; }
.consultation-subtitle-notice { margin: 0 0 18px; border: 1px solid var(--el-color-warning); }
.consultation-subtitle-notice :deep(.el-alert__title) { font-size: 15px; font-weight: 700; line-height: 1.7; }
.failure-reason-summary { width: 100%; font-size: 12px; color: var(--el-text-color-secondary); line-height: 1.7; overflow-wrap: anywhere; }
.consultation-word-count-field {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  min-width: 0;
  padding: 0 12px;
  border: 1px solid var(--el-border-color);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-blank);
}

.consultation-word-count-field > span {
  min-width: 0;
  overflow: hidden;
  color: var(--el-text-color-regular);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.consultation-editor {
  padding: 0 4px;
}

.consultation-form-section,
.consultation-project-intake {
  position: relative;
  margin: 0 0 16px;
  padding: 16px 18px 4px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  background: var(--color-surface);
}

.consultation-form-section--primary {
  border-color: var(--el-color-primary-light-7);
  background: var(--el-color-primary-light-9);
}

.consultation-form-section--plain {
  background: var(--color-surface);
}

.consultation-confirmation-fields {
  margin: 2px 0 18px;
  padding: 14px 0 0;
  border: 0;
  border-top: 1px dashed var(--el-border-color-lighter);
  border-radius: 0;
  background: transparent;
}

.consultation-confirmation-fields__title {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px 10px;
  margin: 0 0 14px 4px;
  color: var(--el-text-color-regular);
  font-size: 13px;
  font-weight: 600;
}

.consultation-confirmation-fields__title span {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  font-weight: 400;
}

.consultation-form-section__header {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px 12px;
  margin: 0 0 20px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--el-border-color-extra-light);
}

.consultation-form-section__header h3 {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: var(--el-text-color-primary);
  font-size: 16px;
  line-height: 22px;
}

.consultation-form-section__header h3::before {
  width: 3px;
  height: 15px;
  border-radius: 2px;
  background: var(--el-color-primary);
  content: '';
}

.consultation-form-section__header span {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.intake-list-header { display: flex; align-items: center; justify-content: space-between; margin: 10px 0 8px; color: var(--el-text-color-regular); font-size: 14px; font-weight: 500; }
.intake-list-field { width: 100%; }
.intake-list-header--field { margin-top: 0; }
.intake-list-header--actions-only { justify-content: flex-end; }
.intake-list-header--field > span { color: var(--el-text-color-secondary); font-size: 12px; font-weight: 400; }
.intake-inline-row { display: flex; align-items: center; gap: 10px; width: 100%; margin-bottom: 8px; }
.intake-inline-row > .el-select, .intake-inline-row > .el-date-editor { flex: 1; }
.intake-direction-count { width: 150px; flex: 0 0 150px; }
@media (max-width: 768px) { .intake-inline-row { align-items: stretch; flex-direction: column; } .intake-direction-count { width: 100%; flex-basis: auto; } }

.advanced-filter-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  margin-left: 6px;
  padding: 0 6px;
  border-radius: 10px;
  color: var(--el-color-primary);
  background: var(--el-color-primary-light-8);
  font-size: 12px;
  line-height: 20px;
}

.advanced-filter-panel {
  max-height: min(560px, calc(100vh - 120px));
  padding: 4px 4px 0;
  overflow-y: auto;
}

.advanced-filter-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  color: var(--el-text-color-primary);
  font-size: 14px;
  font-weight: 600;
}

.advanced-filter-header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.advanced-filter-form :deep(.el-form-item) {
  margin-bottom: 16px;
}

.advanced-filter-form :deep(.el-select),
.advanced-filter-form :deep(.el-date-editor) {
  width: 100%;
}

:global(.consultation-advanced-filter-popover),
:global(.consultation-detail-popover),
:global(.consultation-client-detail-popover) {
  max-width: calc(100vw - 32px);
}

.consultations-pagination {
  overflow-x: auto;
}

.status-switch-tag.el-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-wrap: nowrap;
  max-width: 100%;
  cursor: pointer;
  user-select: none;
  vertical-align: middle;
  transition: opacity 0.15s ease;
}

.status-switch-tag :deep(.el-tag__content) {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-wrap: nowrap;
  white-space: nowrap;
  line-height: 1;
}

.status-switch-text {
  line-height: 1;
}

.status-switch-caret {
  width: 10px;
  height: 10px;
  font-size: 10px;
  flex-shrink: 0;
  margin: 0;
}

.status-switch-tag:hover {
  opacity: 0.85;
}

.status-switch-tag.is-updating {
  pointer-events: none;
  opacity: 0.55;
}

.status-option-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.status-current-icon {
  color: var(--el-color-primary);
}

.consultation-method-field {
  display: flex;
  flex-direction: column;
  width: 100%;
  gap: 8px;
}

.consultation-method-field .el-select {
  width: 100%;
}

.personnel-assignment-section {
  margin-bottom: 18px;
  overflow: hidden;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-extra-light);
}

.personnel-assignment-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
  min-height: 48px;
  padding: 10px 14px;
  border: 0;
  color: var(--el-text-color-primary);
  background: transparent;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.personnel-assignment-toggle:hover {
  background: var(--el-fill-color-light);
}

.personnel-assignment-toggle:focus-visible {
  outline: 2px solid var(--el-color-primary-light-5);
  outline-offset: -2px;
}

.personnel-assignment-heading {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 12px;
}

.personnel-assignment-title {
  flex: none;
  font-weight: 600;
}

.personnel-assignment-summary {
  overflow: hidden;
  color: var(--el-text-color-secondary);
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.personnel-assignment-action {
  display: inline-flex;
  align-items: center;
  flex: none;
  gap: 6px;
  color: var(--el-color-primary);
  font-size: 13px;
  line-height: 20px;
}

.personnel-assignment-arrow {
  width: 14px;
  height: 14px;
  flex: none;
  font-size: 14px;
  transition: transform 0.2s ease;
}

.personnel-assignment-arrow.is-expanded {
  transform: rotate(180deg);
}

.personnel-assignment-fields {
  padding: 16px 14px 2px;
  border-top: 1px solid var(--el-border-color-lighter);
  background: var(--el-bg-color);
}

.personnel-assignment-hint {
  margin: -4px 0 12px 120px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
}

.detail-popover {
  max-height: 560px;
  overflow-y: auto;
}

.detail-value {
  word-break: break-all;
  color: #606266;
  font-size: 13px;
}

.client-short-name-link,
.consultation-code-link {
  display: block;
  width: 100%;
  max-width: 100%;
  height: auto;
  min-width: 0;
  padding: 0;
  overflow: hidden;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  line-height: 1.35;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.today-consultation-time {
  font-weight: 600;
  letter-spacing: 0.2px;
}

.yesterday-consultation-time {
  font-weight: 600;
  letter-spacing: 0.2px;
}

.project-name-hint {
  width: 100%;
  margin-top: 4px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.4;
}

.confirmation-preview-body {
  min-height: 260px;
}

.confirmation-summary {
  margin: 16px 0 20px;
}

.missing-field-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.missing-field-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.client-short-name-field {
  width: 100%;
}

.client-short-name-control {
  display: flex;
  align-items: center;
  gap: 6px;
}

.client-short-name-hint {
  margin-top: 4px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.4;
}

.client-suggestion {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.client-suggestion-meta {
  overflow: hidden;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

:global(.el-select-dropdown__item.consultation-type-option--simple) {
  color: #47705a;
  font-weight: 600;
  background-color: #f1f8f3;
  box-shadow: inset 3px 0 #a8cdb3;
}

:global(.el-select-dropdown__item.consultation-type-option--simple:hover),
:global(.el-select-dropdown__item.consultation-type-option--simple.is-hovering),
:global(.el-select-dropdown__item.consultation-type-option--simple.is-selected) {
  color: #365b47;
  background-color: #e8f3eb;
}

:global(.consultation-dialog) {
  display: flex;
  flex-direction: column;
  max-height: 90vh;
  margin-bottom: 0;
  overflow: hidden;
  border-radius: 10px;
}

:global(.consultation-confirmation-dialog) {
  display: flex;
  flex-direction: column;
  max-height: 84vh !important;
  max-width: calc(100vw - 32px) !important;
  margin-bottom: 0;
  overflow: hidden;
}

:global(.consultation-confirmation-dialog .el-dialog__header),
:global(.consultation-confirmation-dialog .el-dialog__footer) {
  flex: none;
}

:global(.consultation-confirmation-dialog .el-dialog__body) {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

:global(.consultation-confirmation-dialog .el-dialog__footer) {
  display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px;
  border-top: 1px solid var(--el-border-color-lighter);
  background: var(--el-bg-color);
  box-shadow: 0 -4px 12px rgb(0 0 0 / 4%);
}

:global(.consultation-dialog .el-dialog__header) {
  flex: none;
  margin-right: 0;
  padding: 12px 20px 8px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

:global(.consultation-dialog .app-window-header-meta) {
  margin-top: 4px;
}

:global(.consultation-dialog .el-dialog__body) {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 12px 20px 4px;
}

:global(.consultation-dialog .el-dialog__footer) {
  flex: none;
  padding: 14px 24px;
  border-top: 1px solid var(--el-border-color-lighter);
  background: var(--el-bg-color);
  box-shadow: 0 -4px 12px rgb(0 0 0 / 4%);
}

@media (max-width: 768px) {
  :global(.consultation-confirmation-dialog .el-dialog__footer) {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 8px;
  }

  :global(.consultation-confirmation-dialog .el-dialog__footer .el-button) {
    margin-left: 0;
  }

  .search-form :deep(.el-form-item),
  .search-form :deep(.el-form-item__content),
  .search-form :deep(.el-input),
  .search-form :deep(.el-select) {
    width: 100%;
  }

  .search-form :deep(.el-form-item:last-child) {
    margin-left: 0;
  }

  :global(.consultation-dialog .el-col-12) {
    flex: 0 0 100%;
    max-width: 100%;
  }

  :global(.consultation-dialog .el-dialog__body) {
    padding: 16px 16px 4px;
  }

  .personnel-assignment-heading {
    align-items: flex-start;
    flex-direction: column;
    gap: 3px;
  }

  .personnel-assignment-summary {
    max-width: min(58vw, 420px);
  }

  .personnel-assignment-hint {
    margin-left: 0;
  }
}
</style>

<style>.consultation-analysis-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.consultation-analysis-dialog .el-dialog__header,.consultation-analysis-dialog .el-dialog__footer{flex-shrink:0}.consultation-analysis-dialog .el-dialog__body{flex:1;min-height:0;overflow:auto}.consultation-analysis-dialog .el-dialog__footer{border-top:1px solid #e2e8f0;background:#f8fafc}</style>

<style scoped>
.consultation-follow-up-hint{margin:6px 0 10px;font-size:12px;color:#64748b}

.linked-project-detail-cell {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.linked-project-detail-name {
  color: #475569;
  font-size: 13px;
}

.linked-project-order-link {
  font-weight: 600;
  padding: 0;
}

.linked-project-bind-btn {
  padding: 0;
  font-size: 12px;
}

.consultation-header-link-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.consultation-header-link-btn.is-linked {
  color: #0f766e;
  border-color: #99f6e4;
  background-color: #f0fdfa;
}

.consultation-header-link-btn.is-linked:hover {
  color: #115e59;
  border-color: #5eead4;
  background-color: #ccfbf1;
}

.consultation-header-link-btn.is-pending {
  color: #b45309;
  border-color: #fde68a;
  background-color: #fffbeb;
}

.header-link-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}

.header-link-dot--linked {
  background-color: #10b981;
}

.header-link-dot--pending {
  background-color: #f59e0b;
}

.header-link-caret {
  font-size: 11px;
  opacity: 0.7;
  margin-left: 1px;
}

:deep(.dropdown-item-danger) {
  color: var(--el-color-danger);
}

.confirmation-mode-switch {
  display: flex;
  justify-content: flex-start;
  margin-bottom: 12px;
}

.confirmation-link-picker-card {
  margin-top: 12px;
  padding: 16px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.confirmation-link-picker-card__summary {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 13px;
  color: #1e293b;
}

.confirmation-link-picker-card__empty {
  color: #64748b;
  font-size: 13px;
}

.confirmation-link-picker-card__actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
