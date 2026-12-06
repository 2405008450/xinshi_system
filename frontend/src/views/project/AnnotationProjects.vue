<template>
  <el-card class="common-page-card annotation-card compact-list-card" :class="{'viewport-list-card':!progressOnly && !createOnly && !editorOnly}" :style="progressOnly || createOnly || editorOnly ? {display:'none'} : undefined">
    <template #header>
      <div class="card-header">
        <span>{{ props.orderScope === 'child' ? (effectiveOrderScope === 'grandchild' ? '标注三级订单管理' : '标注子订单管理') : '标注项目管理' }}</span>
        <div class="header-actions">
          <template v-if="!props.conversationPicker">
          <el-button @click="projectHelpVisible=true">帮助</el-button>
          <el-button v-if="!deleteMode" @click="statisticsVisible=true">数据统计</el-button>
          <ProjectExportMenu v-if="!deleteMode" module="annotation" :build-filters="buildFilters" />
          <el-button v-if="props.orderScope === 'child'" @click="props.embedded ? emit('close-child-management') : router.push({ name: 'AnnotationProjectDetails' })">返回订单列表</el-button>
          <el-button v-if="props.orderScope !== 'child'" @click="departmentRosterVisible=true">标注项目部</el-button>
          <el-button v-if="props.orderScope !== 'child'" @click="goChildManagement()">子订单管理</el-button>
          <el-button v-if="props.orderScope === 'child' && effectiveOrderScope !== 'grandchild' && canWrite && !deleteMode" @click="openChildCreate(null, false, true)">分拆订单</el-button>
          <el-button v-if="props.orderScope === 'child' && canWrite && !deleteMode" @click="openChildCreate(null, true)">{{ effectiveOrderScope === 'grandchild' ? '新增三级订单' : '新增子订单' }}</el-button>
          <el-button v-if="props.orderScope === 'child' && canWrite && !deleteMode" @click="openChildCreate(null, false)">{{ effectiveOrderScope === 'grandchild' ? '批量新增三级订单' : '批量新增子订单' }}</el-button>
          <el-button @click="progressSearchVisible = true">进度记录</el-button>
          <CustomFieldManager v-if="canWrite" table-code="project" @changed="loadProjectCustomFields" />
          </template>
          <TableColumnSettings :settings-key="props.orderScope === 'child' ? 'annotation-child-orders' : 'annotation-projects'" v-model="visibleColumnKeys" :columns="configurableTableColumns" :column-count="2" hint="订单号始终显示，点击可查看详情。" @reset="resetColumns" />
          <template v-if="!props.conversationPicker">
          <el-button v-if="canAdjustManagers && !deleteMode" @click="managerTransferVisible = true">交接与记录</el-button>
          <BatchDeleteToolbar v-if="canWrite" :active="deleteMode" :selected-count="selectedRows.length" :loading="deleting" @enter="enterDeleteMode" @exit="exitDeleteMode" @confirm="confirmBatchDelete" />
          <el-button v-if="canWrite && !deleteMode && props.orderScope !== 'child'" type="primary" @click="handleAdd">新增标注项目</el-button>
          </template>
        </div>
      </div>
    </template>

    <AppForm data-auto-draft="off" :inline="true" :model="searchForm" class="search-form project-list-search-form">
      <div class="project-list-primary-filters">
        <el-form-item v-if="props.orderScope === 'child'" :label="effectiveOrderScope === 'grandchild' ? '子订单' : '订单'" class="project-list-parent-filter"><el-select v-model="parentFilterId" filterable remote clearable :remote-method="searchParentFilters" @change="handleSearch"><el-option v-for="parent in parentFilterOptions" :key="parent.id" :value="parent.id" :label="`${parent.orderNo} · ${parent.projectName || ''}`" /></el-select></el-form-item>
        <el-form-item label="关键词" class="project-list-keyword-filter">
          <el-input
            v-model="searchForm.keyword"
            placeholder="订单号、项目名称、类型/状态、客户/联系人等"
            clearable
            @input="handleTextSearch"
            @keyup.enter="handleSearch"
          />
        </el-form-item>
        <el-form-item label="项目进度" class="project-list-status-filter">
          <ListFilterSelect v-model="searchForm.projectStatus" collapse-tags :max-collapse-tags="1" clearable placeholder="全部" @change="handleSearch">
            <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </ListFilterSelect>
        </el-form-item>
      </div>
      <el-form-item class="project-list-search-actions">
        <el-button type="primary" @click="handleSearch">查询</el-button>
        <el-button @click="resetSearch">重置</el-button>
        <el-button :type="progressSortActive ? 'primary' : 'default'" plain :title="progressSortActive ? '当前按最新进度排序，点击恢复订单号排序' : '点击按最新进度排序'" @click="toggleProgressSort">
          最新进度排序
        </el-button>
        <AdvancedFilterPopover v-model:visible="advancedVisible" :count="advancedCount" popper-class="annotation-advanced-popover" @clear="clearAdvanced" @reset="resetSearch">
          <CompactFilterGrid :fields="annotationAdvancedFilterFields" :model="searchForm" @update="updateConfiguredFilter" @text-input="handleConfiguredTextInput" @change="handleSearch" @enter="handleSearch" />
        </AdvancedFilterPopover>
      </el-form-item>
    </AppForm>

    <CollapsibleHint v-if="capabilitiesLoaded && !supportsGrandchildOrders"><el-alert title="当前后端尚未启用三级订单、片区和字段继承；订单、子订单仍可正常使用。" type="info" :closable="false" show-icon /></CollapsibleHint>
    <CollapsibleHint v-if="capabilitiesLoaded && !supportsLanguageRegions"><el-alert title="当前后端尚未启用语种地区，暂不能录入城市、区县、街道；其他项目字段仍可正常使用。" type="info" :closable="false" show-icon /></CollapsibleHint>
    <div class="viewport-list-table">
    <span v-if="listRefreshing" role="status">更新中…</span>
    <AnnotationOrderTable :column-settings-key="props.orderScope === 'child' ? 'annotation-child-orders' : 'annotation-projects'" :conversation-picker="props.conversationPicker" :picker-action-label="props.pickerActionLabel" ref="projectTableRef" :supports-grandchild-orders="supportsGrandchildOrders" :rows="tableData" :columns="visibleTableColumns" :page-offset="(pagination.page - 1) * pagination.limit" :editable="canWrite" :delete-mode="deleteMode" :revision="childRevision" :area-ids="supportsGrandchildOrders ? searchForm.areaIds : []" :row-class="projectRowClass" v-loading="loading" class="annotation-table" @selection-change="handleDeleteSelectionChange" @create="openChildCreate" @manage="row => goChildManagement(row.id, row.orderLevel)" @updated="handleOrderUpdated">
      <template #header="{ column }">
          <AnnotationRegionColumnHeader v-if="column.key === 'regionSummary'" v-model:level="regionDisplayLevel" :definition="regionFilterDefinition" :model="searchForm" @update-field="(key,value)=>searchForm[key]=value" @text-input="handleConfiguredTextInput" @change="handleSearch" @enter="handleSearch" @clear="handleSearch" />
          <ConfiguredColumnHeaderFilter v-else-if="headerFilterDefinition(column.key)" :definition="headerFilterDefinition(column.key)" :model-value="searchForm[headerFilterDefinition(column.key).key]" @update:model-value="searchForm[headerFilterDefinition(column.key).key]=$event" @text-input="handleConfiguredTextInput" @change="handleSearch" @enter="handleSearch" @clear="handleSearch">
            <template #label><ClickableColumnHeader v-if="column.clickHint" :label="column.label" :hint="column.clickHint" /><span v-else>{{ column.label }}</span></template>
          </ConfiguredColumnHeaderFilter>
          <template v-else><ClickableColumnHeader v-if="column.clickHint" :label="column.label" :hint="column.clickHint" /><span v-else>{{ column.label }}</span></template>
        </template>
      <template #order="{ row, toggle }">
          <div class="order-cell">
            <AnnotationProjectDetailPopover v-if="row.id" :project-id="row.id" :summary="row" :editable="canWrite && !deleteMode" @updated="handleOrderUpdated">
              <template #reference><el-button type="primary" link class="order-no-link business-clickable-cell" :title="row.orderNo" @click.stop>{{ row.orderNo }}</el-button></template>
            </AnnotationProjectDetailPopover>
            <div v-if="row.childProgressCount > 0" class="order-cell-progress-read"><AnnotationChildProgressNotice :project-id="row.id" :count="row.childProgressCount || 0" :record-keys="row.childProgressKeys || []" :has-children="row.childCount > 0" /></div>
            <div class="order-cell-secondary">
              <el-tag v-if="row.parentProjectId" size="small" type="warning">{{ row.orderLevel === 2 ? '三级订单' : '子订单' }}</el-tag>
              <el-button v-if="row.orderLevel < (supportsGrandchildOrders ? 2 : 1) && (!props.conversationPicker || Number(row.childCount) > 0)" link type="primary" @click="props.conversationPicker ? toggle() : goChildManagement(row.id, row.orderLevel)">{{ row.orderLevel === 1 ? '三级订单' : '子订单' }}{{ Number(row.childCount) > 0 ? ` ${row.childCount}` : '管理' }}</el-button>
              <AnnotationMaterialPopover :project-id="row.id" :file-count="row.materialFileCount??0" />
              <PathActionButtons class="annotation-copy-path" :show-open="false" @copy="copyProjectPath(row)" />
            </div>
          </div>
        </template>
      <template #cell="{ row, column }">
          <el-button
            v-if="column.key === 'projectStatus' && !props.conversationPicker"
            type="primary"
            link
            class="project-progress-link"
            :loading="projectStatusSavingIds.has(row.id)"
            @click.stop="openProgress(row)"
          >
            <el-tag
              :type="statusType(row.projectStatus)"
              size="small"
              class="status-switch-tag"
              :class="{ 'is-updating': projectStatusSavingIds.has(row.id) }"
            >
              <span class="status-switch-text">{{ statusLabel(row.projectStatus) }}</span>
              <el-icon class="status-switch-caret"><EditPen /></el-icon>
            </el-tag>
          </el-button>
          <el-tag v-else-if="column.key === 'projectStatus'" :type="statusType(row.projectStatus)" size="small">{{ statusLabel(row.projectStatus) }}</el-tag>
          <el-button v-else-if="column.key === 'latestCustomerProgressNote'" link type="primary" class="customer-progress-summary-link" @click.stop="openProgress(row, '', 'progress', 'customer')">{{ row.latestCustomerProgressNote || '-' }}</el-button>
          <el-dropdown
            v-else-if="column.key === 'priority' && canWrite"
            trigger="click"
            :disabled="prioritySavingIds.has(row.id)"
            @command="(command) => updatePriority(row, command)"
          >
            <el-tag
              :type="priorityType(row.priority)"
              size="small"
              class="status-switch-tag"
              :class="{ 'is-updating': prioritySavingIds.has(row.id) }"
            >
              <span class="status-switch-text">{{ priorityLabel(row.priority) }}</span>
              <el-icon class="status-switch-caret"><CaretBottom /></el-icon>
            </el-tag>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="item in priorityOptions"
                  :key="item.value"
                  :command="item.value"
                  :disabled="item.value === row.priority || prioritySavingIds.has(row.id)"
                >
                  <span class="status-option-row">
                    <el-tag :type="priorityType(item.value)" size="small" effect="plain">{{ item.label }}</el-tag>
                    <el-icon v-if="item.value === row.priority" class="status-current-icon"><Check /></el-icon>
                  </span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-tag v-else-if="column.key === 'priority'" :type="priorityType(row.priority)" size="small">{{ priorityLabel(row.priority) }}</el-tag>
          <AnnotationManagerSelect
            v-else-if="['clientManagerName', 'projectManagerName'].includes(column.key) && canAdjustManagers"
            :row="row" :role="column.key === 'projectManagerName' ? 'project_manager' : 'client_manager'"
            :options="annotationManagerUsers" :disabled="deleteMode" @updated="handleOrderUpdated"
          />
          <ProjectClientManagerHistory v-else-if="column.key === 'clientManagerName'" project-type="annotation" :project-id="row.id" :label="row.clientManagerName || '未分配'" />
          <el-button v-else-if="column.key === 'projectName'" type="primary" link class="project-name-ellipsis business-clickable-cell" :title="textValue(row.projectName)" @click.stop="openProgress(row)">{{ textValue(row.projectName) }}</el-button>
          <ProjectTaskPopover v-else-if="column.key==='taskDescription'" :row="row" module="annotation"
            :editable="canWrite&&!deleteMode" @saved="updated=>{Object.assign(row,updated);detailCache[row.id]=updated}" />
          <span v-else-if="column.key === 'projectTypes'">{{ projectTypesText(row.projectTypes) }}</span>
          <span v-else-if="column.key === 'projectManagerName'">{{ roleAssignmentName(row, 'project_manager') }}</span>
          <el-popover
            v-else-if="column.key === 'clientShortName'"
            trigger="click"
            placement="bottom-start"
            :width="360"
            title="客户关联信息"
            popper-class="annotation-client-popover"
            @show="loadDetail(row.id)"
          >
            <template #reference>
              <el-button type="primary" link class="business-clickable-cell" @click.stop>{{ textValue(row.parentClientShortName || row.clientShortName) }}</el-button>
            </template>
            <div v-loading="detailLoadingId === row.id">
              <el-descriptions :column="1" border size="small">
                <el-descriptions-item label="子客户/联系人">{{ textValue(detailRow(row).subClientContact) }}</el-descriptions-item>
                <el-descriptions-item label="客户单号/项目标识">{{ textValue(detailRow(row).customerOrderNo) }}</el-descriptions-item>
              </el-descriptions>
            </div>
          </el-popover>
          <LanguageTalentReservePopover
            v-else-if="column.key === 'languageItemsDisplay' && row.languageItems?.length"
            :language-items="row.languageItems" :reserves="languageReserveById" :loading="languageReserveLoading" :error="languageReserveError"
          />
          <span v-else-if="column.key === 'taskSubmittedAt' && !row.taskSubmittedAt">待定</span>
          <span v-else-if="column.key === 'latestCustomerProgressEffectiveOn'">{{ formatDateTime(row.latestCustomerProgressEffectiveOn) }}</span>
          <el-tooltip
            v-else-if="column.type === 'datetime'"
            :content="formatDateTime(row[column.key])"
            :disabled="!row[column.key]"
            placement="top"
          >
            <span class="compact-datetime">{{ compactDateTime(row[column.key]) }}</span>
          </el-tooltip>
          <AnnotationRegionSummary v-else-if="column.key === 'regionSummary'" :row="row" :level="regionDisplayLevel" />
          <span v-else-if="column.customField">{{ customFieldText(row.customValues?.[column.customField.id]) }}</span>
          <span v-else>{{ textValue(row[column.key]) }}</span>
        </template>
      <template #actions="{ row }">
          <AnnotationConversationEntry v-if="props.conversationPicker && props.pickerActionLabel !== '加入关注'" :project-id="row.id" @joined="emit('join-conversation',row)" />
          <el-button v-else-if="props.conversationPicker" link type="primary" :disabled="props.joinedProjectIds.includes(row.id)" :loading="props.joiningProjectIds.includes(row.id)" @click="emit('join-conversation', row)">{{ props.joinedProjectIds.includes(row.id) ? props.pickerJoinedLabel : props.pickerActionLabel }}</el-button>
          <div v-else class="annotation-row-actions">
            <span class="arrangement-status-slot">
              <el-tooltip
                v-if="row.arrangementIncluded"
                :content="row.arrangementMembershipNote ? `已加入安排池：${row.arrangementMembershipNote}` : '已加入安排池'"
                placement="top"
              >
                <el-icon class="arrangement-included-indicator" aria-label="已加入安排池"><Check /></el-icon>
              </el-tooltip>
            </span>
            <ProjectListRowActions
              :annotation-project-id="row.id"
              :editable="canWrite"
              edit-in-more
              :show-start-request="canWrite"
              :start-request-label="'资源需求'"
              :extra-actions="projectRowExtraActions(row)"
              @edit="handleEdit(row)"
              @start-request="startResourceRequest(row)"
              @extra-command="(command) => handleProjectExtraAction(command, row)"
            />
          </div>
        </template>
    </AnnotationOrderTable>
    </div>

    <el-pagination v-model:current-page="pagination.page" v-model:page-size="pagination.limit" :total="pagination.total" :page-sizes="[10, 20, 50]" :layout="isMobile ? 'total, sizes, prev, pager, next' : 'total, sizes, prev, pager, next, jumper'" :small="isMobile" :pager-count="isMobile ? 5 : 7" class="pagination" @size-change="handlePageSizeChange" @current-change="handlePageChange" />

    <AnnotationProgressSearchDialog
      ref="progressSearchDialogRef"
      v-model="progressSearchVisible"
      @open-context="queueProgressSearchContext"
      @closed="openQueuedProgressContext"
    />

    <AnnotationProjectArrangementQuickDialog
      v-model="arrangementVisible"
      :initial-project="arrangementProject"
      :can-write="canWrite"
      @project-change-rejected="arrangementProject = $event"
    />

    <DraggableFormDialog v-model="progressVisible" :append-to-body="embedded" :z-index="embedded ? 9995 : undefined" width="min(760px, calc(100vw - 32px))" top="5vh" class="annotation-progress-dialog" :before-close="closeProgressDialog" @closed="resetProgressDialog">
      <template #header>
        <div class="progress-dialog-heading">
          <span class="progress-dialog-title">项目进度</span>
          <div class="progress-dialog-project">
            <span class="progress-dialog-project__item" @mousedown.stop>
              <span class="progress-dialog-project__label">订单号</span>
              <span class="progress-dialog-project__order-no">{{ textValue(activeProgressProject?.orderNo) }}</span>
            </span>
            <span class="progress-dialog-project__separator" aria-hidden="true" />
            <span class="progress-dialog-project__item progress-dialog-project__item--name" @mousedown.stop>
              <span class="progress-dialog-project__label">项目名称</span>
              <span class="progress-dialog-project__name" :title="textValue(activeProgressProject?.projectName)">{{ textValue(activeProgressProject?.projectName) }}</span>
            </span>
          </div>
        </div>
      </template>
      <el-tabs v-model="progressDialogTab" class="annotation-progress-tabs">
        <el-tab-pane label="进度记录" name="progress">
      <section v-if="canWrite" v-show="entryTrack === 'project'" ref="progressEntryPanelRef" class="progress-entry-panel">
        <div class="progress-entry-panel__header">
          <div class="progress-entry-panel__title">
            项目进度
            <span v-if="statusForm.projectStatus" class="progress-entry-panel__selection">· {{ statusLabel(statusForm.projectStatus) }}</span>
          </div>
        </div>
        <AppForm ref="statusFormRef" :model="statusForm" :rules="statusRules" :disabled="progressWriting || progressTrackSwitching" label-width="76px" size="small" class="progress-entry-form">
          <el-row :gutter="14" class="progress-entry-metadata">
            <el-col :xs="24" :sm="12">
              <el-form-item label="项目状态" prop="projectStatus">
                <el-select v-model="statusForm.projectStatus" :validate-event="!progressBusy && entryTrack === 'project'" :loading="statusEntryMode === 'progress' && progressLoading" style="width:100%" @change="handleProgressStatusSelect">
                  <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
                </el-select>
                <div v-if="selectedProgressStageKey" class="progress-status-hint">正在补充所选流程节点，不改变当前状态；重新选择下拉状态可切换状态。</div>
                <div v-else class="progress-status-hint">状态不变时追加进度，选择新状态时一并更新项目状态。</div>
              </el-form-item>
            </el-col>
            <el-col :xs="24" :sm="12">
              <el-form-item label="节点时间" prop="effectiveOn">
                <el-date-picker v-model="statusForm.effectiveOn" :validate-event="!progressBusy && entryTrack === 'project'" type="datetime" format="YYYY-MM-DD HH:mm" value-format="YYYY-MM-DD HH:mm:ss" style="width:100%" :show-now="true" :show-confirm="true" :show-footer="true" />
              </el-form-item>
            </el-col>
          </el-row>
          <el-form-item label="进度/说明" prop="changeNote" label-width="124px" class="progress-note-item annotation-progress-note-item">
            <template #label><div class="unified-progress-note-label">
              <AnnotationProgressTrackSelect :model-value="entryTrack" :disabled="progressBusy" :project-has-draft="hasProjectProgressDraft" :customer-has-draft="customerProgress.hasDraft()" @change="handleProgressTrackChange" /><span>进度/说明</span></div>
            </template>
            <div class="progress-note-control">
              <el-input ref="progressNoteInputRef" v-model="statusForm.changeNote" :validate-event="!progressBusy && entryTrack === 'project'" type="textarea" aria-label="进度/说明" :rows="3" maxlength="10000" show-word-limit placeholder="填写项目进度或状态变更说明" />
            </div>
          </el-form-item>
        </AppForm>
        <div v-if="progressDraftSource" class="progress-chat-source">
          已从项目沟通带入项目进度：{{ progressDraftSource.messageCount }} 条消息 · {{ progressDraftSource.senderSummary }}，保存前可编辑
          <el-button link type="primary" :disabled="progressBusy" @click="transferProjectDraftToCustomer">转到客户进度</el-button>
        </div>

      </section>
      <AnnotationCustomerProgress
        v-if="canWrite && activeProgressProject?.id" v-show="entryTrack === 'customer'" ref="customerProgressEntryRef"
        :active="entryTrack === 'customer'" :project-status-label="statusLabel(activeProgressProject?.projectStatus)"
        :form="customerProgress.form" :editing-id="customerProgress.editingId" :draft-source="customerProgress.draftSource"
        :loading="customerProgress.loading" :load-error="customerProgress.loadError" :busy="progressBusy" :saving="progressWriting || progressTrackSwitching"
        :submit-label="progressSubmitLabel" @submit="submitProgressEntry"
        :submit-loading="progressSubmitLoading" :submit-disabled="progressSubmitDisabled"
        @cancel-edit="customerProgress.clearDraft" @retry="customerProgress.reload"
        @transfer="transferCustomerDraftToProject"
      >
        <template #note-label>
          <AnnotationProgressTrackSelect :model-value="entryTrack" :disabled="progressBusy" :project-has-draft="hasProjectProgressDraft" :customer-has-draft="customerProgress.hasDraft()" @change="handleProgressTrackChange" />
        </template>
      </AnnotationCustomerProgress>
      <AnnotationAnnotatorProgress v-if="activeProgressProject?.id" v-show="entryTrack === 'annotator'" ref="annotatorProgressRef" :project-id="activeProgressProject.id" :project-title="`${activeProgressProject.orderNo} · ${activeProgressProject.projectName}`" :active="progressVisible && progressDialogTab === 'progress' && entryTrack === 'annotator'" :editable="canWrite" :project-status-label="statusLabel(activeProgressProject?.projectStatus)">
        <template #history-notice><AnnotationChildProgressNotice show-label :project-id="activeProgressProject.id" :count="activeProgressProject.childProgressCount || 0" :record-keys="activeProgressProject.childProgressKeys || []" :has-children="activeProgressProject.childCount > 0" /></template>
        <template #track><AnnotationProgressTrackSelect :model-value="entryTrack" :disabled="progressBusy" @change="handleProgressTrackChange" /></template>
      </AnnotationAnnotatorProgress>
      <AnnotationChildProgressNotice show-label v-if="activeProgressProject?.id && entryTrack !== 'annotator'" :project-id="activeProgressProject.id" :count="activeProgressProject.childProgressCount || 0" :record-keys="activeProgressProject.childProgressKeys || []" :has-children="activeProgressProject.childCount > 0" />
      <div v-if="entryTrack !== 'annotator'" class="progress-history-header">
        <b>{{ entryTrack === 'project' ? '项目进度记录' : '客户进度记录' }}</b>
        <AnnotationProgressTrackSelect v-if="!canWrite" :model-value="entryTrack" :disabled="progressBusy" @change="handleProgressTrackChange" />
      </div>
      <div v-show="entryTrack === 'project'">
      <el-timeline v-loading="progressLoading" class="progress-timeline progress-timeline--grouped">
        <el-timeline-item v-for="group in progressGroups" :key="group.key" placement="top" class="progress-stage-item" :class="{ 'is-progress-target': selectedProgressStageKey === group.key }">
          <template #dot><span class="progress-stage-dot" /></template>
          <div class="progress-stage-heading">
            <div class="progress-stage-title">
              <b>{{ statusLabel(group.status) }}</b>
              <el-tag v-if="group.isCurrent" size="small" type="primary" effect="plain">当前状态</el-tag>
              <el-button v-if="canWrite" type="primary" link size="small" class="progress-stage-add" :disabled="progressBusy" @click="selectProgressStage(group)">补充进度</el-button>
            </div>
            <div class="progress-stage-meta">
              <span>{{ formatDateTime(group.effectiveOn) }}</span>
              <span v-if="group.synthetic">历史进度归档</span>
              <span v-else-if="group.fromStatus">由“{{ statusLabel(group.fromStatus) }}”变更</span>
              <span v-else>创建项目</span>
              <span>{{ group.changedByName || '系统' }}</span>
            </div>
          </div>
          <div v-if="group.children.length" class="progress-child-list">
            <div
              v-for="child in group.children"
              :key="child.key"
              class="progress-child-item"
              :class="{ 'is-progress-search-target': targetProgressRecordTrack === 'project' && String(child.id) === targetProgressRecordId }"
                  :data-progress-record-id="child.id"
                  data-progress-track="project"
            >
              <span class="progress-child-dot" />
              <div class="progress-child-content">
                <CollapsibleHint><div class="progress-child-note"><ScreenshotText :text="child.isDeleted || child.noteDeleted ? '该条记录已删除' : child.changeNote" /></div></CollapsibleHint>
                <div class="progress-child-meta">
                  <span>{{ formatDateTime(child.effectiveOn) }}</span>
                  <span>{{ child.changedByName || '系统' }}</span>
                  <el-tag size="small" effect="plain">{{ child.kind === 'status-note' ? '变更说明' : '具体进度' }}</el-tag>
                </div>
                <AnnotationProgressRecordActions :project-id="activeProgressProject.id" :record="child" :disabled="progressBusy" @updated="onProgressRecordUpdated" @busy="progressRecordBusy=$event" />
              </div>
            </div>
          </div>
          <div v-else class="progress-stage-empty">暂无具体进度</div>
        </el-timeline-item>
      </el-timeline>
      <el-empty v-if="!progressLoading && !progressGroups.length" description="暂无项目进度记录" :image-size="80" />
      </div>
      <AnnotationCustomerProgressTimeline
        v-show="entryTrack === 'customer'" :rows="customerProgress.rows"
        :loading="customerProgress.loading" :load-error="customerProgress.loadError"
        :can-write="canWrite" :busy="progressBusy" :target-record-id="targetProgressRecordTrack === 'customer' ? targetProgressRecordId : ''"
        @retry="customerProgress.reload" @edit="customerProgress.edit" @delete="openProgressDeleteDialog"
      />
        </el-tab-pane>
        <el-tab-pane label="项目沟通" name="chat">
          <template #label><span>项目沟通</span><el-button v-if="canWrite" link type="primary" style="margin-left:14px" @click.stop="progressDeliveryRef.openDefaults()" @keydown.stop>默认@</el-button></template>
          <div v-if="separateChatOpened" class="project-chat-reuse"><span>该项目会话已在独立窗口打开</span><el-button type="primary" link @click="openProjectChat(activeProgressProject)">切换到会话</el-button></div>
          <ProjectChatPanel
            v-if="activeProgressProject?.id"
            v-show="!separateChatOpened"
            :key="activeProgressProject?.id"
            :project-id="activeProgressProject?.id"
            project-type="annotation"
            :active="progressVisible && progressDialogTab === 'chat' && !separateChatOpened"
            :text-only="true"
            :always-enabled="true"
            :collapsible-filters="true"
            :can-add-to-progress="canWrite"
            @add-to-progress="handleChatMessageToProgress"
            compact
          />
        </el-tab-pane>
      </el-tabs>
      <AnnotationProgressDeliveryDialog ref="progressDeliveryRef" />
      <template #footer>
        <el-button :disabled="!activeProgressProject?.id" @click="progressComparisonRef.open(activeProgressProject)">三进度对比</el-button>
        <el-button v-if="canWrite && progressDialogTab === 'progress'" type="primary" :loading="progressSubmitLoading" :disabled="progressSubmitDisabled" @click="submitProgressEntry">{{ progressSubmitLabel }}</el-button>
        <el-button v-if="progressSearchReturnAvailable" :disabled="progressBusy" @click="returnToProgressSearch">返回检索结果</el-button>
        <el-button :disabled="progressBusy" @click="closeProgressDialog">关闭</el-button>
      </template>
    </DraggableFormDialog>

    <AnnotationProgressComparison ref="progressComparisonRef" />

    <DraggableFormDialog
      v-model="progressDeleteVisible"
      :title="progressDeleteTarget?.track === 'customer' ? '删除客户进度' : '删除具体进度'"
      width="min(560px, calc(100vw - 32px))"
      append-to-body
      :before-close="closeProgressDeleteDialog"
      @closed="resetProgressDeleteDialog"
    >
      <el-alert title="删除后无法恢复；原记录、删除原因和操作人将永久保留在项目操作审计中。" type="warning" :closable="false" show-icon />
      <div v-if="progressDeleteTarget" class="progress-delete-preview">
        <div class="progress-delete-preview__meta">{{ formatDateTime(progressDeleteTarget.effectiveOn) }} · {{ progressDeleteTarget.changedByName || '系统' }}</div>
        <CollapsibleHint><div class="progress-delete-preview__note">{{ progressDeleteTarget.changeNote }}</div></CollapsibleHint>
      </div>
      <AppForm ref="progressDeleteFormRef" :model="progressDeleteForm" :rules="progressDeleteRules" label-width="86px" class="progress-delete-form">
        <el-form-item label="删除原因" prop="reason">
          <el-input v-model="progressDeleteForm.reason" type="textarea" :rows="4" maxlength="500" show-word-limit placeholder="请填写删除该条进度的原因，便于后续追溯" />
        </el-form-item>
      </AppForm>
      <template #footer>
        <el-button :disabled="progressDeleteSubmitting" @click="progressDeleteVisible=false">取消</el-button>
        <el-button type="danger" :loading="progressDeleteSubmitting" @click="confirmProgressDelete">确认删除</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog v-model="dialogVisible" :append-to-body="embedded" class="annotation-editor-dialog" width="min(1080px, calc(100vw - 32px))" top="5vh" :before-close="closeMaterialEditor" @closed="onEditorClosed">
      <template #header>
        <DialogFieldSearchHeader
          ref="fieldSearchRef"
          v-model="fieldSearchKeyword"
          :title="dialogTitle"
          :fetch-suggestions="fetchFieldSuggestions"
          @select="locateDialogField"
          @clear="clearFieldSearch"
        ><template #actions><el-button v-if="!form.id" link type="primary" @click="creationDeliveryRef.openCreationDefaults()">设置默认@</el-button></template><template #tools><ProjectDateAdjustment kind="annotation" :model="form" :disabled="!canWrite || submitLoading" @adjusted="form.id && fetchData()" /><ProjectConsultationLinkBar v-if="form.id && !form.parentProjectId" project-type="annotation" :project-id="form.id" @linked="fetchData()" @unlinked="fetchData()" /></template></DialogFieldSearchHeader>
      </template>
      <div ref="dialogBodyRef" class="editor-body unified-editor-body">
        <el-alert v-if="form.parentProjectId" type="info" :closable="false"><template #title>{{ form.orderLevel === 2 ? '所属子订单' : '所属订单' }}：{{ form.parentOrderNo }} · {{ form.parentProjectName || '' }} <el-button link type="primary" @click="openParent(form)">查看上级订单</el-button></template></el-alert>
        <AnnotationInheritancePanel v-if="supportsGrandchildOrders && form.parentProjectId" :overrides="form.inheritanceOverrides" :custom-fields="visibleProjectCustomFields" v-model="form.restoreInheritance" />
        <el-tabs v-model="editorTab">
          <el-tab-pane label="订单信息" name="form">
        <AppForm :number-scope="form.parentProjectId ? 'annotation_suborder' : 'annotation'" number-field="orderNo" :number-date="form.projectDate || undefined" :number-active="dialogVisible && !form.id" :number-parent="form.parentProjectId || undefined" ref="formRef" :model="form" :rules="rules" label-width="120px">
          <section class="form-section unified-form-section annotation-key-fields unified-key-fields">
            <div class="annotation-key-fields__header unified-section-header"><div><h3>关键必填信息</h3><p>请优先完成以下内容，再补充其余项目资料。</p></div><el-tag type="danger" effect="plain">请完成必填项</el-tag></div>
            <el-row :gutter="16">
              <el-col :xs="24">
                <el-form-item label="项目名称" prop="projectName">
                  <GeneratedProjectNameInput
                    v-model="form.projectName"
                    hint="按「【客户简称-订单日期（年月日共 8 位）-语种方向-项目类型】」生成。订单号未取到时用当天日期，超过 3 个方向时仅列前 3 个并加「等方向」。"
                    @manual-input="nameManuallyEdited=true"
                    @regenerate="generateProjectName"
                  />
                </el-form-item>
              </el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :xs="24"><el-form-item label="项目类型" prop="projectTypes"><el-select v-model="form.projectTypes" multiple clearable collapse-tags collapse-tags-tooltip style="width:100%"><el-option v-for="item in projectTypeOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item></el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="客户经理" prop="clientManagerId"><el-select v-model="form.clientManagerId" filterable clearable style="width:100%"><el-option v-for="item in annotationManagerUsers" :key="item.id" :label="userLabel(item)" :value="item.id" /></el-select><ProjectClientManagerHistory v-if="form.id" project-type="annotation" :project-id="form.id" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="项目经理"><el-select v-model="projectManagerIds" multiple filterable clearable collapse-tags collapse-tags-tooltip style="width:100%"><el-option v-for="item in projectManagerOptions" :key="item.id" :label="userLabel(item)" :value="item.id" /></el-select></el-form-item></el-col>
            </el-row>
            <el-form-item label="具体任务" prop="taskDescription"><AnnotationTaskImages :key="createClearGeneration" ref="taskImagesRef" v-model="form.taskImageUploadIds" :project-id="form.id" :active="dialogVisible" :disabled="submitLoading"><el-input v-model="form.taskDescription" type="textarea" :rows="3" placeholder="请输入具体任务，支持粘贴截图" /></AnnotationTaskImages></el-form-item>
            <el-row :gutter="16" class="project-client-identity-row"><el-col :xs="24" :md="8"><el-form-item label="客户简称" show-sub-client prop="clientShortName" data-field-key="clientShortName">
              <div class="client-autocomplete-field">
                <ExistingClientAutocomplete v-model="form.clientShortName" :fetch-suggestions="fetchClientSuggestions" value-key="client_short_name" placeholder="搜索并选择已有客户简称" clearable :debounce="300" :trigger-on-focus="true" style="width:100%" @select="handleClientSelect" @input="handleClientShortNameInput" @clear="clearSelectedClient">
                  <template #default="{ item }"><div class="client-suggestion"><span>{{ item.client_short_name }} <el-tag v-if="item.sub_client_id" size="small" type="warning">子客户</el-tag></span><span class="client-suggestion__meta">{{ item.client_code }} · {{ item.client_name }}{{ item.parent_client_short_name ? ` · 归属 ${item.parent_client_short_name}` : '' }}</span></div></template>
                </ExistingClientAutocomplete>
              </div>
            <ClientNameGuidance />
</el-form-item></el-col><el-col :xs="24" :md="8"><el-form-item label="客户全称" prop="clientFullName"><ClientFullNameInput existing-only v-model="form.clientFullName" :client-id="form.clientId" include-sub-clients @select="handleClientSelect" /></el-form-item></el-col></el-row>
            <ProjectSubClientFields :project="form" @change="values=>Object.assign(form,values)" />
            <ProjectClientContactFields :active="dialogVisible" v-model:contact-job-title="form.clientContactJobTitle" v-model:contact-department="form.clientContactDepartment" v-model:contact-company="form.clientContactCompany" :client-id="form.clientId" :sub-client-id="form.subClientId" v-model:contact-name="form.contactName" v-model:contact-method="form.clientContactMethod" v-model:contact-description="form.clientContactDescription" v-model:contact-version="form.clientContactVersion" v-model:contacts-visible="form.clientContactsVisible" />
            <el-form-item v-if="form.orderLevel === 2" label="语种方向">
              <div style="width:100%">
                <ReadonlyField :model-value="form.languageItems.map(languageItemLabel).join('、')" source="auto" placeholder="由所属子订单带出" />
                <AnnotationLanguageRegionsEditor v-if="supportsLanguageRegions" v-for="(item,index) in form.languageItems" :key="item.id || index" v-model="item.regions" :label="languageItemLabel(item)" />
              </div>
            </el-form-item>
            <el-form-item v-if="form.orderLevel === 2" label="片区" prop="areaId" :rules="[{required:true,message:'请选择片区',trigger:'change'}]"><AnnotationAreaSelect v-model="form.areaId" @changed="loadAreas" /></el-form-item>
            <el-form-item v-if="form.orderLevel !== 2" label="语种方向" prop="languageItems" class="annotation-language-form-item">
              <div class="annotation-language-panel">
                <div class="section-title-row"><h3>语种方向</h3><div><el-button @click="addLanguage">新增共享语种</el-button><el-button type="primary" plain :disabled="!!form.parentProjectId" @click="addLanguageItem">添加语言项</el-button></div></div>
                <CollapsibleHint><p class="form-hint">{{ form.parentProjectId ? '子订单必须且只能绑定一个语种或语言方向。' : '一个方向不自动生成子订单；两个及以上方向保存后自动补齐对应子订单，已有子订单不会覆盖。' }}</p></CollapsibleHint><div v-for="(item,index) in form.languageItems" :key="index" class="language-item-card" data-dialog-field-search-group>
                  <span class="language-item-heading" data-dialog-field-search-group-title>{{ languageItemLabel(item) || `语言项 ${index + 1}` }}</span>
                  <div class="language-row">
                  <el-select v-model="item.mode" style="width:110px" @change="item.targetLanguageId = ''"><el-option label="单语种" value="single" /><el-option label="翻译方向" value="direction" /></el-select>
                  <el-select v-model="item.sourceLanguageId" filterable placeholder="语种" style="flex:1"><el-option v-for="lang in languages" :key="lang.id" :label="lang.label" :value="lang.id"><span>{{ lang.label }}</span><el-tag v-if="lang.isCustom" size="small" type="warning" class="new-tag">新</el-tag></el-option></el-select>
                  <template v-if="item.mode === 'direction'"><span class="direction-arrow">→</span><el-select v-model="item.targetLanguageId" filterable placeholder="目标语种" style="flex:1"><el-option v-for="lang in languages" :key="lang.id" :label="lang.label" :value="lang.id"><span>{{ lang.label }}</span><el-tag v-if="lang.isCustom" size="small" type="warning" class="new-tag">新</el-tag></el-option></el-select></template>
                  <el-button link type="danger" @click="form.languageItems.splice(index,1)">删除</el-button>
                  </div>
                  <AnnotationLanguageRegionsEditor v-if="supportsLanguageRegions && item.sourceLanguageId" v-model="item.regions" :label="languageItemLabel(item)" />
                </div>
              </div>
            </el-form-item>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="任务派发时间" prop="taskDispatchedAt"><el-date-picker v-model="form.taskDispatchedAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
              <el-col :xs="24" :md="12">
                <el-form-item label="任务提交时间" prop="taskSubmittedAt">
                  <el-checkbox v-model="form.taskSubmittedAtPending" @change="onTaskSubmittedAtPendingChange">待定</el-checkbox>
                  <el-date-picker v-if="!form.taskSubmittedAtPending" v-model="form.taskSubmittedAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" />
                </el-form-item>
              </el-col>
            </el-row>
          </section>

          <section class="form-section unified-form-section">
            <h3>基础与客户</h3>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="订单号"><div class="order-no-field"><ReadonlyField :model-value="form.orderNo" source="auto" placeholder="保存后自动生成" /><el-button v-if="canChangeOrderNo && form.id && form.orderLevel < 2 && !form.childCount" type="primary" plain @click="openOrderNoDialog">修改订单号</el-button></div></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="项目进度" prop="projectStatus"><el-select v-model="form.projectStatus" style="width:100%"><el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="优先次序"><el-select v-model="form.priority" style="width:100%"><el-option v-for="item in priorityOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="状态生效时间"><el-date-picker v-model="form.statusEffectiveOn" type="datetime" format="YYYY-MM-DD HH:mm" value-format="YYYY-MM-DD HH:mm:ss" style="width:100%" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="语言地区"><el-input v-model="form.languageRegion" placeholder="例如：肇庆" /></el-form-item></el-col>
            </el-row>
            <ProjectCustomerRequirements module="annotation" :project="form" @apply="values => Object.assign(form, values)" />
            <el-form-item label="（潜在）需求量"><el-input v-model="form.potentialDemand" type="textarea" :rows="5" placeholder="可填写批次、交付周期、项目周期等完整说明" /></el-form-item>
            <div class="section-title-row section-title-row--compact"><span class="inline-section-label">客户单价</span><el-button type="primary" plain @click="addPriceItem">添加报价</el-button></div>
            <el-empty v-if="!form.priceItems.length" description="暂无客户单价明细" :image-size="70" />
            <div v-for="(item,index) in form.priceItems" :key="index" class="price-card">
              <div class="repeat-title"><span>报价 {{ index + 1 }}</span><el-button link type="danger" @click="form.priceItems.splice(index,1)">删除</el-button></div>
              <el-row :gutter="12">
                <el-col :xs="24" :md="8"><el-form-item label="项目类型" label-width="80px"><el-select v-model="item.projectType" clearable style="width:100%"><el-option v-for="type in selectedProjectTypeOptions" :key="type.value" :label="type.label" :value="type.value" /></el-select></el-form-item></el-col>
                <el-col :xs="24" :md="8"><el-form-item label="语言范围" label-width="80px"><el-select v-model="item.languageKey" clearable style="width:100%"><el-option v-for="language in currentLanguageOptions" :key="language.key" :label="language.label" :value="language.key" /></el-select></el-form-item></el-col>
                <el-col :xs="24"><p v-if="item.amount!=null&&!taxPriceSummary(item.taxPrices)">原单价（税口径未确认）：{{item.amount}}</p><TaxPriceFields v-model="item.taxPrices" :prefix="`priceItems.${index}.taxPrices`" @change="value=>item.amount=taxUnitAmount(value,item.amount)" /></el-col>
              </el-row>
              <el-row :gutter="12">
                <el-col :xs="24" :md="6"><el-form-item label="币种" label-width="60px"><el-select v-model="item.currency" clearable placeholder="￥" style="width:100%"><el-option v-for="option in currencyOptions" :key="option.value" :label="option.symbol" :value="option.value">{{ option.symbol }} {{ option.name }}</el-option></el-select></el-form-item></el-col>
                <el-col :xs="24" :md="6"><el-form-item label="单位" label-width="60px"><el-input v-model="item.unit" placeholder="条/小时/分钟等" /></el-form-item></el-col>
                <el-col :xs="24" :md="12"><el-form-item label="备注" label-width="60px"><el-input v-model="item.remarks" /></el-form-item></el-col>
              </el-row>
            </div>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="客户编号"><ReadonlyField :model-value="form.clientCode" :source="form.clientId ? 'auto' : 'editable'" :placeholder="form.clientId ? '选择客户后自动带出' : '新客户不填则自动生成'" @update:model-value="form.clientCode = $event" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="客户单号/项目标识"><el-input v-model="form.customerOrderNo" /></el-form-item></el-col>
            </el-row>

          </section>

          <section v-if="visibleProjectCustomFields.length" class="form-section unified-form-section">
            <h3>自定义业务字段</h3>
            <el-row :gutter="16"><el-col v-for="field in visibleProjectCustomFields" :key="field.id" :xs="24" :md="12"><el-form-item :label="field.fieldLabel" :prop="['customValues', field.id]" :rules="customFieldRules(field)">
              <el-switch v-if="field.dataType==='boolean'" v-model="form.customValues[field.id]" />
              <el-input-number v-else-if="field.dataType==='number'" v-model="form.customValues[field.id]" style="width:100%" />
              <el-date-picker v-else-if="field.dataType==='date'" v-model="form.customValues[field.id]" value-format="YYYY-MM-DD" style="width:100%" />
              <el-date-picker v-else-if="field.dataType==='datetime'" v-model="form.customValues[field.id]" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" />
              <el-select v-else-if="field.dataType==='single_select'" v-model="form.customValues[field.id]" clearable style="width:100%"><el-option v-for="option in field.options" :key="option.value??option" :label="option.label??option" :value="option.value??option" /></el-select>
              <el-select v-else-if="field.dataType==='multi_select'" v-model="form.customValues[field.id]" multiple clearable style="width:100%"><el-option v-for="option in field.options" :key="option.value??option" :label="option.label??option" :value="option.value??option" /></el-select>
              <el-input v-else v-model="form.customValues[field.id]" :type="field.dataType==='text'?'textarea':'text'" />
            </el-form-item></el-col></el-row>
          </section>

          <section class="form-section unified-form-section">
            <div class="section-title-row"><h3>标注人员安排</h3><div><CustomFieldManager v-if="form.id" table-code="assignment" :project-id="form.id" @changed="loadAssignmentCustomFields" /><el-button type="primary" plain @click="addAssignee">添加人员</el-button></div></div>
            <el-empty v-if="!form.assignees.length" description="暂无标注人员" :image-size="70" />
            <div v-for="(item,index) in form.assignees" :key="index" class="price-card">
              <div class="repeat-title"><span>人员 {{ index + 1 }}</span><el-button link type="danger" @click="form.assignees.splice(index,1)">删除</el-button></div>
              <el-row :gutter="12">
                <el-col :xs="24" :md="8"><el-form-item label="人员" label-width="70px"><el-select v-model="item.personId" filterable style="width:100%"><el-option v-for="person in annotationTalents" :key="person.id" :label="`${person.fullName}${person.resourceCode ? `（${person.resourceCode}）` : ''}`" :value="person.id" /></el-select></el-form-item></el-col>
                <el-col :xs="24" :md="8"><el-form-item label="角色" label-width="70px"><el-select v-model="item.assignmentRole" style="width:100%"><el-option label="标注员" value="annotator" /><el-option label="质检员" value="quality_inspector" /></el-select></el-form-item></el-col>
                <el-col :xs="24" :md="8"><el-form-item label="语种" label-width="70px"><el-select v-model="item.languageItemId" clearable style="width:100%"><el-option v-for="lang in form.languageItems.filter(v=>v.id)" :key="lang.id" :label="languageItemLabel(lang)" :value="lang.id" /></el-select></el-form-item></el-col>
              </el-row><el-row :gutter="12">
                <el-col :xs="24" :md="8"><el-form-item label="安排状态" label-width="80px"><el-select v-model="item.assignmentStatus" style="width:100%"><el-option label="已安排" value="assigned" /><el-option label="进行中" value="in_progress" /><el-option label="已完成" value="completed" /><el-option label="已取消" value="cancelled" /></el-select></el-form-item></el-col>
                <el-col :xs="24" :md="8"><el-form-item label="音频时长" label-width="80px"><el-input-number v-model="item.audioDurationValue" :min="0" :precision="3" style="width:100%" /></el-form-item></el-col>
                <el-col :xs="24" :md="8"><el-form-item label="时长单位" label-width="80px"><el-select v-model="item.audioDurationUnit" clearable style="width:100%"><el-option label="秒" value="second" /><el-option label="分钟" value="minute" /><el-option label="小时" value="hour" /></el-select></el-form-item></el-col>
              </el-row>
              <el-form-item label="质量评分" label-width="80px"><el-input v-model="item.qualityScore" /></el-form-item>
              <el-form-item label="评价备注" label-width="80px"><el-input v-model="item.evaluationNote" /></el-form-item>
              <el-row :gutter="12"><el-col :xs="24" :md="6"><el-form-item label="人员单价" label-width="80px"><el-input-number v-model="item.rate.amount" :min="0" :precision="6" style="width:100%" /></el-form-item></el-col><el-col :xs="24" :md="6"><el-form-item label="币种" label-width="60px"><el-select v-model="item.rate.currency" clearable style="width:100%"><el-option v-for="currency in currencyOptions" :key="currency.value" :label="currency.value" :value="currency.value" /></el-select></el-form-item></el-col><el-col :xs="24" :md="6"><el-form-item label="单位" label-width="60px" :prop="`assignees.${index}.rate.unit`" :rules="[{required:item.rate.amount>0,message:'请选择人员单价的计价单位',trigger:'change'}]"><el-select v-model="item.rate.unit" clearable style="width:100%"><el-option label="条" value="item" /><el-option label="秒" value="second" /><el-option label="分钟" value="minute" /><el-option label="小时" value="hour" /></el-select></el-form-item></el-col><el-col :xs="24" :md="6"><el-form-item label="计价说明" label-width="80px"><el-input v-model="item.rate.remarks" /></el-form-item></el-col></el-row>
              <el-row v-if="assignmentCustomFields.length" :gutter="12"><el-col v-for="field in assignmentCustomFields" :key="field.id" :xs="24" :md="12"><el-form-item :label="field.fieldLabel" label-width="100px" :prop="['assignees', String(index), 'customValues', field.id]" :rules="item.personId ? customFieldRules(field) : []"><el-switch v-if="field.dataType==='boolean'" v-model="item.customValues[field.id]" /><el-input-number v-else-if="field.dataType==='number'" v-model="item.customValues[field.id]" style="width:100%" /><el-select v-else-if="field.dataType.includes('select')" v-model="item.customValues[field.id]" :multiple="field.dataType==='multi_select'" clearable style="width:100%"><el-option v-for="option in field.options" :key="option.value??option" :label="option.label??option" :value="option.value??option" /></el-select><el-input v-else v-model="item.customValues[field.id]" /></el-form-item></el-col></el-row>
            </div>
          </section>

          <section class="form-section unified-form-section">
            <h3>项目资料</h3>
            <el-form-item label="文件路径" prop="projectPath">
              <el-input v-model="form.projectPath" clearable placeholder="请输入文件路径，例如 \\Win-server\项目资料\项目名称" />
            </el-form-item>
            <AnnotationMaterialManager :key="createClearGeneration" ref="materialEditorRef" :project-id="form.id || ''" :active="dialogVisible" :disabled="submitLoading" />
            <el-form-item v-if="form.quotationPath" label="历史报价单路径"><ReadonlyField :model-value="form.quotationPath" source="auto" /></el-form-item>
            <el-form-item v-if="form.contractPath" label="历史合同路径"><ReadonlyField :model-value="form.contractPath" source="auto" /></el-form-item>
            <el-form-item label="标题前缀"><el-input v-model="form.subjectPrefix" maxlength="50" show-word-limit clearable placeholder="可选，例如：紧急、请优先处理" /></el-form-item>
            <el-form-item label="会话标题预览">
              <div class="subject-preview-field">
                <el-input v-model="form.emailSubjectPreview" type="textarea" :rows="3" />
                <div class="subject-preview-toolbar">
                  <span>按“标题前缀、订单号、客户简称、客户单号/标识、项目名称”顺序生成</span>
                  <el-button class="soft-action-button" :icon="MagicStick" @click="generateEmailSubject">生成会话标题</el-button>
                </div>
              </div>
            </el-form-item>
          </section>
          <InternalProjectRolesForm v-model="form.roleAssignments" :role-codes="['project_specialist', 'project_assistant']" />
        </AppForm>
          </el-tab-pane>
          <el-tab-pane v-if="form.orderLevel < (supportsGrandchildOrders ? 2 : 1)" :label="form.orderLevel === 1 ? '三级订单' : '子订单'" name="children" lazy>
            <AnnotationChildOrderPanel v-if="form.id" :parent="form" :editable="canWrite" :revision="childRevision"
              :row-extra-actions="projectRowExtraActions" :start-request-label="() => '资源需求'"
              @create="openChildCreate" @navigate="dialogVisible=false" @start-request="startChildResourceRequest" @extra-command="handleChildProjectExtraAction" />
            <CollapsibleHint v-else><el-alert  title="请先保存订单，再创建子订单。" type="info" :closable="false" /></CollapsibleHint>
          </el-tab-pane>
        </el-tabs>
      </div>
      <AnnotationProgressDeliveryDialog ref="creationDeliveryRef" />
      <template #footer><el-button v-if="!form.id && canWrite" :disabled="submitLoading" type="warning" plain @click="clearNewProject">清空</el-button><el-button :disabled="submitLoading" @click="dialogVisible=false">取消</el-button><el-button type="primary" :loading="submitLoading" @click="handleSubmit(false)">保存</el-button><ConversationAudiencePicker v-model="chatAudience" :disabled="submitLoading" /><el-tooltip content="紧急预告仍需完成本页必填信息；会话将标记为紧急项目预告知。" placement="top"><el-button type="warning" plain :loading="submitLoading" @click="handleSubmit(false,true,true)">（紧急）项目预告知</el-button></el-tooltip>
        <el-button :loading="submitLoading" @click="handleSubmit(false,false,true)">保存并发送会话</el-button>
        </template>
    </DraggableFormDialog>
    <AnnotationChildCreateDialog :language-regions-enabled="supportsLanguageRegions" :inheritance-enabled="supportsGrandchildOrders" :grandchild="effectiveOrderScope === 'grandchild'" v-model="childCreateVisible" :parent="childCreateParent" :single="childCreateSingle" :split="childCreateSplit" :languages="languages" :project-types="projectTypeOptions" :managers="projectManagerOptions" :custom-fields="visibleProjectCustomFields" @created="onChildrenCreated" @areas-changed="loadAreas" />
    <DraggableFormDialog v-model="orderNoDialogVisible" title="修改标注项目订单号" width="min(560px, calc(100vw - 32px))" append-to-body @closed="resetOrderNoForm">
      <el-alert title="订单号修改后，原号码仍会永久保留，不能再次分配给其他项目。" type="warning" :closable="false" show-icon />
      <AppForm ref="orderNoFormRef" :model="orderNoForm" :rules="orderNoRules" label-width="100px" class="order-no-change-form">
        <el-form-item label="当前订单号"><ReadonlyField :model-value="form.orderNo" source="auto" /></el-form-item>
        <el-form-item label="新订单号" prop="newOrderNo"><el-input v-model="orderNoForm.newOrderNo" maxlength="50" show-word-limit placeholder="例如：AP-OLD-2024-001" @blur="normalizeOrderNoInput" /></el-form-item>
        <el-form-item label="修改原因" prop="reason"><el-input v-model="orderNoForm.reason" type="textarea" :rows="4" maxlength="500" show-word-limit placeholder="请说明修改订单号的业务原因" /></el-form-item>
      </AppForm>
      <template #footer><el-button @click="orderNoDialogVisible=false">取消</el-button><el-button type="primary" :loading="orderNoSubmitting" @click="confirmOrderNoChange">确认修改</el-button></template>
    </DraggableFormDialog>
    <AnnotationManagerChangeReasonDialog ref="managerReasonDialog" :users="[...annotationManagerUsers, ...users]" />
    <AnnotationManagerTransferDialog
      v-model="managerTransferVisible"
      :can-transfer="canDirectTransferManager"
      @transferred="handleOrderUpdated"
    />
    <DraggableFormDialog v-model="departmentRosterVisible" title="标注项目部" class="department-roster-dialog" width="min(1000px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close><DepartmentRoster department-name="标注项目部" /><template #footer><el-button @click="departmentRosterVisible=false">关闭</el-button></template></DraggableFormDialog>
    <ResourceRequestEditor v-if="resourceRequestSource" editor-only :source-request="resourceRequestSource" @requests-changed="loadResourceRequestStatuses" @editor-closed="resourceRequestSource=null;loadResourceRequestStatuses()" />
    <ConsultationWorkReportDialog v-if="pendingReportId && !submitLoading" :key="pendingReportId" :project-id="pendingReportId" project-type="annotation" @saved="completeReport" />
  </el-card>
  <AnnotationPairedWorkspace v-if="pairedWorkspaceProject" v-model="pairedWorkspaceVisible" :project="pairedWorkspaceProject" />
  <ProjectStatisticsDialog v-model="statisticsVisible" module="annotation" />
<DraggableFormDialog v-model="projectHelpVisible" title="标注项目帮助" class="basic-project-help-dialog" width="min(1100px,calc(100vw - 32px))" top="5vh" append-to-body><ProjectBasicsHelp module="annotation"/><template #footer><el-button @click="projectHelpVisible=false">关闭</el-button></template></DraggableFormDialog>
</template>

<script setup>
import ProjectSubClientFields from '@/components/common/ProjectSubClientFields.vue'
import ProjectDateAdjustment from '@/components/common/ProjectDateAdjustment.vue'
import { useFilterSession } from '@/composables/useFilterSession'


import { listResultTicket } from '@/utils/listResultCache'
import { getCachedOptions } from '@/utils/optionCache'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
import ProjectBasicsHelp from '@/components/common/ProjectBasicsHelp.vue'
const projectHelpVisible=ref(false)
import ExistingClientAutocomplete from '@/components/common/ExistingClientAutocomplete.vue'
import ConsultationWorkReportDialog from '@/views/client/components/ConsultationWorkReportDialog.vue'
import { useProjectCreationReport } from '@/composables/useProjectCreationReport'
const listRefreshing = ref(false)
import {useProjectDelivery} from '@/composables/useProjectDelivery'
import ConversationAudiencePicker from '@/components/common/ConversationAudiencePicker.vue'
const {sendConversation,chatAudience}=useProjectDelivery('annotation')
import ClientFullNameInput from '@/components/common/ClientFullNameInput.vue'
import ProjectStatisticsDialog from '@/components/common/ProjectStatisticsDialog.vue'
const statisticsVisible=ref(false)
import ProjectClientContactFields from '@/components/common/ProjectClientContactFields.vue'
import ProjectCustomerRequirements from '@/components/common/ProjectCustomerRequirements.vue'
import {emptyProjectContactDetails,projectContactPayload} from '@/utils/projectClientContacts'

import ClientNameGuidance from '@/components/common/ClientNameGuidance.vue'
import {useProjectStatusSync} from '@/composables/useProjectStatusSync'
import TaxPriceFields from '@/components/common/TaxPriceFields.vue'
import {taxPriceForm,taxUnitAmount,taxPriceSummary} from '@/utils/taxPrices'
import { annotationProjectTypeOptions } from '@/utils/annotationCatalog'
import ProjectClientManagerHistory from '@/components/common/ProjectClientManagerHistory.vue'
import { managedProjectFilters } from "@/utils/managedProjectFilters"
import AnnotationProgressComparison from '@/components/annotation/AnnotationProgressComparison.vue'
import AnnotationAnnotatorProgress from '@/components/annotation/AnnotationAnnotatorProgress.vue'
import AnnotationConversationEntry from '@/components/chat/AnnotationConversationEntry.vue'
import DepartmentRoster from '@/components/common/DepartmentRoster.vue'
const departmentRosterVisible=ref(false)
import ProjectExportMenu from '@/components/common/ProjectExportMenu.vue'
import { annotationStatusLabel as statusLabel, annotationStatusType as statusType } from '@/utils/annotationStatus'
const AnnotationPairedWorkspace = defineAsyncComponent(() => import('@/components/annotation/AnnotationPairedWorkspace.vue'))
import {pairedProjectTypes,assessmentStatuses} from '@/utils/annotationPaired'
import { PROJECT_STATUS_OPTIONS } from '@/utils/projectStatus.js'
import AnnotationOrderTable from '@/components/annotation/AnnotationOrderTable.vue'
import AnnotationAreaSelect from '@/components/annotation/AnnotationAreaSelect.vue'
import AnnotationInheritancePanel from '@/components/annotation/AnnotationInheritancePanel.vue'
import AnnotationChildOrderPanel from '@/components/annotation/AnnotationChildOrderPanel.vue'
import AnnotationChildCreateDialog from '@/components/annotation/AnnotationChildCreateDialog.vue'
import { customFieldRules } from '@/utils/annotationCustomFieldRules.js'
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CaretBottom, Check, EditPen, MagicStick } from '@element-plus/icons-vue'
import * as annotationApi from '@/api/annotationProjects'
import { subscribeAnnotationManagersUpdated } from '@/utils/annotationManagerSync'
import * as annotationOpsApi from '@/api/annotationOps'
import * as clientApi from '@/api/clients'
import * as talentApi from '@/api/talents'
import * as userApi from '@/api/users'
import { createProjectLanguage, getProjectLanguages } from '@/api/projectLanguages'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { groupAnnotationProgressRows } from '@/utils/annotationProgress'
import BatchDeleteToolbar from '@/components/common/BatchDeleteToolbar.vue'
import AdvancedFilterPopover from '@/components/common/AdvancedFilterPopover.vue'
import CompactFilterGrid from '@/components/common/CompactFilterGrid.vue'
import ListFilterSelect from '@/components/common/ListFilterSelect.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import ClickableColumnHeader from '@/components/common/ClickableColumnHeader.vue'
import { PROJECT_LIST_COLUMN_WIDTHS } from '@/constants/projectListTable'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import ProjectConsultationLinkBar from '@/components/consultation/ProjectConsultationLinkBar.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import GeneratedProjectNameInput from '@/components/common/GeneratedProjectNameInput.vue'
import AnnotationMaterialManager from '@/components/annotation/AnnotationMaterialManager.vue'
import AnnotationMaterialPopover from '@/components/annotation/AnnotationMaterialPopover.vue'
import PathActionButtons from '@/components/common/PathActionButtons.vue'
import { copyTextToClipboard } from '@/utils/clipboard'

import ProjectListRowActions from '@/components/common/ProjectListRowActions.vue'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import TableExpandButton from '@/components/common/TableExpandButton.vue'
import InternalProjectRolesForm from '@/components/common/InternalProjectRolesForm.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import AnnotationProjectDetailPopover from '@/components/annotation/AnnotationProjectDetailPopover.vue'
import AnnotationProgressSearchDialog from '@/components/annotation/AnnotationProgressSearchDialog.vue'
import AnnotationCustomerProgress from '@/components/annotation/AnnotationCustomerProgress.vue'
import AnnotationProgressTrackSelect from '@/components/annotation/AnnotationProgressTrackSelect.vue'
import AnnotationChildProgressNotice from '@/components/annotation/AnnotationChildProgressNotice.vue'
import '@/components/annotation/annotationProgressHistory.css'
import AnnotationProgressRecordActions from '@/components/annotation/AnnotationProgressRecordActions.vue'
import AnnotationCustomerProgressTimeline from '@/components/annotation/AnnotationCustomerProgressTimeline.vue'
import { useAnnotationCustomerProgress } from '@/composables/useAnnotationCustomerProgress'
import AnnotationProgressDeliveryDialog from '@/components/chat/AnnotationProgressDeliveryDialog.vue'
import AnnotationTaskImages from '@/components/annotation/AnnotationTaskImages.vue'
import { useAnnotationProgressEntryDrafts } from '@/composables/useAnnotationProgressEntryDrafts'
import { focusFormTarget, scrollFormTarget } from '@/utils/formNavigation'
import { appendProgressDraft, progressChatDraft } from '@/utils/annotationCustomerProgress'
import { combineAnnotationProgressDrafts } from '@/utils/annotationProgressDraftTransfer'
import AnnotationProjectArrangementQuickDialog from '@/components/annotation/AnnotationProjectArrangementQuickDialog.vue'
import AnnotationManagerTransferDialog from '@/components/annotation/AnnotationManagerTransferDialog.vue'
import AnnotationManagerSelect from '@/components/annotation/AnnotationManagerSelect.vue'
import AnnotationManagerChangeReasonDialog from '@/components/annotation/AnnotationManagerChangeReasonDialog.vue'
import { managerChanges } from '@/utils/annotationManagerChange'
import AnnotationRegionColumnHeader from '@/components/annotation/AnnotationRegionColumnHeader.vue'
import AnnotationRegionSummary from '@/components/annotation/AnnotationRegionSummary.vue'
import { annotationRegionStorageKey, readAnnotationRegionLevel, saveAnnotationRegionLevel } from '@/utils/annotationRegionDisplay'
import AnnotationLanguageRegionsEditor from '@/components/annotation/AnnotationLanguageRegionsEditor.vue'
import { copyLanguageRegions, normalizeLanguageRegions } from '@/utils/annotationLanguageRegions'
import LanguageTalentReservePopover from '@/components/annotation/LanguageTalentReservePopover.vue'
import CustomFieldManager from '@/components/annotation/CustomFieldManager.vue'
import ProjectChatPanel from '@/components/chat/AnnotationGroupChat.vue'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import { useBatchDelete } from '@/composables/useBatchDelete'
import { useTableColumns } from '@/composables/useTableColumns'
import { useAnnotationCustomFields } from '@/composables/useAnnotationCustomFields'
import ProjectTaskPopover from '@/components/common/ProjectTaskPopover.vue'
import { useFormDraft } from '@/composables/useFormDraft'
import { useProjectChatDock } from '@/composables/useProjectChatDock'
import { useResourceRequestStatuses } from '@/composables/useResourceRequestStatuses'
import { hasPermission, isSuperAdmin } from '@/utils/permission'
import { useMobileViewport } from '@/composables/useMobileViewport'
import { buildEmailSubject, extractSubjectPrefix } from '@/utils/emailSubject'
import { fetchProjectClientSuggestions } from '@/utils/projectClientAutocomplete'


import { businessDateTimeInputValue, formatBusinessDateTimeMinute as formatDateTime } from '@/utils/dateTime'
import { countActiveFilters, createFilterModel, isBlankFilter, resetFilterModel, serializeFieldFilters } from '@/utils/listFieldFilters'
import { isValidAnnotationOrderNo, normalizeAnnotationOrderNo } from '@/utils/annotationOrderNo'

const props = defineProps({ embedded: Boolean, myProjects: Boolean, createOnly: Boolean, editorOnly: Boolean, editorProjectId: String, createRequest: Number, childParentId: String, childOrderScope: {type:String,default:'child'}, progressOnly: Boolean, progressProjectId: String, orderScope: { type: String, default: 'parent' }, conversationPicker: Boolean, pickerActionLabel: {type:String,default:'加入会话'}, pickerJoinedLabel: {type:String,default:'已加入会话'}, joinedProjectIds: { type: Array, default: () => [] }, joiningProjectIds: { type: Array, default: () => [] } })
const {pendingReportId,requireReport,completeReport}=useProjectCreationReport('annotation',{restore:!props.createOnly&&!props.editorOnly&&!props.progressOnly&&!props.conversationPicker})
const emit = defineEmits(['join-conversation', 'open-conversation','progress-closed','open-child-management','close-child-management'])
const { isMobile } = useMobileViewport()
const canWrite = !props.conversationPicker && hasPermission('projects:write')
const canAdjustManagers = !props.conversationPicker && hasPermission(['projects:read', 'projects:write'])
const managerReasonDialog = ref(null), managerEditBaseline = ref(null), annotationManagerUsers = ref([])
const canDirectTransferManager = !props.conversationPicker && isSuperAdmin()
const canManageArrangementPool = !props.conversationPicker && isSuperAdmin()
const canChangeOrderNo = canWrite && hasPermission('projects:order_no:write')
const canViewAccounts = hasPermission(['annotation_accounts:read', 'annotation_accounts:write'])
const childCreateSplit = ref(false)
const childCreateVisible = ref(false), childCreateParent = ref(null), childCreateSingle = ref(false), childRevision = ref(0), editorTab = ref('form')
const parentFilterId = ref(''), parentFilterOptions = ref([])
useFilterSession("views/project/AnnotationProjects.vue", { parentFilterId })

let parentFilterController, parentFilterRequestId = 0
const supportsGrandchildOrders = ref(false), capabilitiesLoaded = ref(false)
const effectiveOrderScope = computed(()=>props.orderScope === 'child' ? (supportsGrandchildOrders.value && (props.embedded ? props.childOrderScope : route.query.orderScope) === 'grandchild' ? 'grandchild' : 'child') : props.orderScope)
const areaOptions=ref([])
const loadAreas=async()=>{if(!supportsGrandchildOrders.value)return;try{areaOptions.value=await annotationApi.getAnnotationAreas()}catch(error){ElMessage.error(error.detail||'片区加载失败')}}
const handleOrderUpdated=async()=>{for(const id of Object.keys(detailCache))delete detailCache[id];await fetchData()}
defineExpose({refresh:handleOrderUpdated})
let stopManagerSync = () => {}
onMounted(() => { stopManagerSync = subscribeAnnotationManagersUpdated(() => { void handleOrderUpdated() }) })
onBeforeUnmount(() => stopManagerSync())
const searchParentFilters = async (keyword = '') => {
  parentFilterController?.abort(); parentFilterController = new AbortController(); const current = ++parentFilterRequestId
  try {
    const config = { signal: parentFilterController.signal }
    const page = await annotationApi.getAnnotationProjectPage({ order_scope: effectiveOrderScope.value === 'grandchild' ? 'child' : 'parent', keyword, limit: 50 }, config)
    if (parentFilterId.value && !page.items.some(item => item.id === parentFilterId.value)) {
      const selected = await annotationApi.getAnnotationProject(parentFilterId.value, config)
      page.items.unshift(selected)
    }
    if (current === parentFilterRequestId) parentFilterOptions.value = page.items
  }
  catch (error) { if (error.code !== 'ERR_CANCELED') ElMessage.error(error.detail || '上级订单加载失败') }
}
const goChildManagement = (id, level = 0) => props.embedded ? emit('open-child-management',{parentProjectId:id||'',orderScope:level===1?'grandchild':'child'}) : router.push({ name: 'AnnotationChildOrders', query: { ...(id ? { parentProjectId: id } : {}), ...(level === 1 ? { orderScope: 'grandchild' } : {}) } })
const openParent = async (row) => { const parent = await annotationApi.getAnnotationProject(row.parentProjectId); await handleEdit(parent,true) }
const openChildCreate = async (parent, single = false, split = false) => {
  try { childCreateParent.value = parent?.id ? await annotationApi.getAnnotationProject(parent.id) : parentFilterId.value ? await annotationApi.getAnnotationProject(parentFilterId.value) : null; if(!supportsGrandchildOrders.value && childCreateParent.value?.orderLevel === 1){ElMessage.info('当前后端尚未启用三级订单');return} childCreateSingle.value = single; childCreateSplit.value = split; childCreateVisible.value = true }
  catch (error) { ElMessage.error(error.detail || '上级订单加载失败') }
}
const onChildrenCreated = async () => {
  childRevision.value++; for (const id of Object.keys(detailCache)) delete detailCache[id]
  if (form.id && form.orderLevel < 2) { const refreshed = await annotationApi.getAnnotationProject(form.id); form.childCount = refreshed.childCount; form.childStatusCounts = refreshed.childStatusCounts }
  await fetchData()
}
const handlePageChange = () => { exitDeleteMode(); fetchData() }
const handlePageSizeChange = () => { exitDeleteMode(); pagination.page = 1; fetchData() }
const route = useRoute()
const router = useRouter()
const { openChat, state: chatDockState } = useProjectChatDock()
const { load: loadResourceRequestStatuses, actionLabel: resourceRequestActionLabel } = useResourceRequestStatuses('annotation')
const ResourceRequestEditor = defineAsyncComponent(() => import('@/views/resource/ResourceRequests.vue'))
const resourceRequestSource = ref(null)
const startResourceRequest = (row) => {
  if (!resourceRequestSource.value) resourceRequestSource.value = { sourceType: 'annotation', sourceProjectId: row.id }
}
const openProjectChat = (row) => {
  const key = openChat({
  projectId: row.id,
  projectType: 'annotation',
  title: row.projectName || '未命名标注项目',
  subtitle: row.orderNo || '',
  })
  if (props.embedded) emit('open-conversation')
  return key
}
const pairedWorkspaceVisible=ref(false),pairedWorkspaceProject=ref(null)
const projectExtraActions = [
  { command: 'project-chat', label: '沟通' },
  { command: 'trial-workspace', label: '试标/试采管理' },
  ...(canViewAccounts ? [{ command: 'account-sheet', label: '进入项目账号表' }] : []),
]
const projectRowExtraActions = (row) => [
  ...((row.pairedWorkspaceAvailable || (row.projectTypes||[]).includes('paired_collection_annotation')) ? [{command:'paired-workspace',label:'双人采标管理'}] : []),
  ...(canManageArrangementPool && !row.arrangementIncluded
    ? [{ command: 'arrangement-add', label: '加入安排', disabled: arrangementMembershipSavingIds.value.has(row.id) }]
    : []),
  ...(canWrite && row.arrangementIncluded
    ? [{ command: 'arrangement-open', label: '安排' }]
    : []),
  ...projectExtraActions,
  ...(canManageArrangementPool && row.arrangementIncluded
    ? [{ command: 'arrangement-remove', label: '移出安排', disabled: arrangementMembershipSavingIds.value.has(row.id) }]
    : []),
]
const handleProjectExtraAction = (command, row) => {
  if(command==='paired-workspace'){pairedWorkspaceProject.value=row;pairedWorkspaceVisible.value=true;return}
  if (command === 'arrangement-add') {
    setArrangementMembership(row, true)
    return
  }
  if (command === 'arrangement-open') {
    openArrangement(row)
    return
  }
  if (command === 'arrangement-remove') {
    setArrangementMembership(row, false)
    return
  }
  if (command === 'project-chat') {
    openProjectChat(row)
    return
  }
  if (command === 'trial-workspace') {
    router.push({ name: 'AnnotationProjectDetails', query: { section: 'trials', projectId: row.id } })
    return
  }
  if (command === 'account-sheet') {
    router.push({ name: 'AnnotationProjectDetails', query: { section: 'accounts', projectId: row.id, view: 'project' } })
  }
}
const startChildResourceRequest = (row) => {
  startResourceRequest(row)
}
const handleChildProjectExtraAction = (command, row) => {
  if (['trial-workspace', 'account-sheet', 'project-chat', 'paired-workspace'].includes(command)) dialogVisible.value = false
  handleProjectExtraAction(command, row)
}
const highlightedProjectId = ref('')
const managerTransferVisible = ref(false)
const projectTypeOptions = annotationProjectTypeOptions
const projectTypeMap = Object.fromEntries(projectTypeOptions.map((item) => [item.value,item.label]))
const statusOptions = PROJECT_STATUS_OPTIONS.annotation
const statusMap = Object.fromEntries(statusOptions.map((item) => [item.value,item.label]))
const priorityOptions = [
  { value:'low', label:'低' },
  { value:'medium', label:'中' },
  { value:'high', label:'高' },
]
const priorityMap = Object.fromEntries(priorityOptions.map((item) => [item.value,item.label]))
const currencyOptions = [
  { value:'CNY', symbol:'￥', name:'人民币' },
  { value:'USD', symbol:'$', name:'美元' },
  { value:'HKD', symbol:'HK$', name:'港币' },
  { value:'EUR', symbol:'€', name:'欧元' },
  { value:'GBP', symbol:'£', name:'英镑' },
]

// 地区层级属于列表展示偏好，切换时不触发业务查询。
const regionPreferenceKey=annotationRegionStorageKey(props.orderScope === 'child' ? 'annotation-child-orders' : 'annotation-details',localStorage.getItem('user_id')||localStorage.getItem('user_name'))
const regionDisplayLevel=ref(readAnnotationRegionLevel(localStorage,regionPreferenceKey))
watch(regionDisplayLevel,value=>saveAnnotationRegionLevel(localStorage,regionPreferenceKey,value))

const staticTableColumns = [
  { key:'orderNo',label:'订单号',width:176 },{ key:'projectName',label:'项目名称',minWidth:PROJECT_LIST_COLUMN_WIDTHS.projectName,clickHint:'点击项目名称查看项目进度' },{ key:'projectTypes',label:'项目类型',width:116 },{ key:'clientManagerName',label:'客户经理',width:112 },{ key:'projectManagerName',label:'项目经理',width:112 },{ key:'taskDescription',label:'具体任务',minWidth:PROJECT_LIST_COLUMN_WIDTHS.longText,clickHint:'点击具体任务查看或编辑完整内容' },{ key:'projectStatus',label:'项目进度',width:PROJECT_LIST_COLUMN_WIDTHS.projectStatus,clickHint:'点击项目进度录入或查看节点' },{ key:'latestCustomerProgressNote',label:'最新客户进度',minWidth:200,clickHint:'点击查看客户进度' },{ key:'latestCustomerProgressEffectiveOn',label:'客户进度时间',width:PROJECT_LIST_COLUMN_WIDTHS.dateTime,type:'datetime' },{ key:'priority',label:'优先次序',width:90 },{ key:'clientShortName',label:'客户简称',width:PROJECT_LIST_COLUMN_WIDTHS.clientShortName,clickHint:'点击客户简称查看关联信息' },
  {key:'subClientShortName',label:'子客户简称',width:150},{ key:'clientCode',label:'客户编号',width:100 },{ key:'clientFullName',label:'客户全称',minWidth:150 },{ key:'subClientContact',label:'子客户/联系人',width:120 },{ key:'customerOrderNo',label:'客户单号/项目标识',width:130 },{ key:'languageItemsDisplay',label:'语言方向',width:126,clickHint:'点击查看语种地区及人才储备' },{ key:'regionSummary',label:'地区（城市/区县/街道）',minWidth:150 },{ key:'potentialDemand',label:'（潜在）需求量',width:120 },{ key:'customerPriceSummary',label:'客户单价',width:128 },{ key:'assigneeSummary',label:'标注人员安排',width:130 },{ key:'taskDispatchedAt',label:'任务派发时间',width:120,type:'datetime' },{ key:'taskSubmittedAt',label:'任务提交时间',width:120,type:'datetime' },{ key:'projectPath',label:'项目路径',minWidth:150 },{ key:'quotationPath',label:'报价单路径',minWidth:150 },{ key:'contractPath',label:'合同路径',minWidth:150 },
]
const { fields:projectCustomFields, load:loadProjectCustomFields } = useAnnotationCustomFields('project')
const mergedProjectFieldLabels = new Set(['项目经理', '跟进状态'])
const visibleProjectCustomFields = computed(()=>projectCustomFields.value.filter((field)=>!mergedProjectFieldLabels.has(field.fieldLabel?.trim())))
const customTableColumns = computed(()=>visibleProjectCustomFields.value.map((field)=>({key:`custom:${field.id}`,label:field.fieldLabel,minWidth:field.dataType==='text'||field.dataType==='url'?160:110,customField:field})))
const tableColumns = computed(()=>[...staticTableColumns,...customTableColumns.value])
// 订单号承担详情入口，固定显示；其余字段继续保留用户自己的配置。
const configurableTableColumns = computed(() => tableColumns.value.filter((column) => column.key !== 'orderNo'))
const legacyDefaultColumns = ['orderNo','projectName','projectTypes','clientManagerName','projectManagerName','taskDescription','projectStatus','priority','clientShortName','languageItemsDisplay','potentialDemand','customerPriceSummary','taskDispatchedAt','taskSubmittedAt']
const defaultColumns = ['orderNo','projectName','taskDescription','projectManagerName','projectStatus','clientShortName','subClientShortName','languageItemsDisplay','regionSummary','taskSubmittedAt']
const selectedDefaultColumns = defaultColumns
const { selectedKeys: visibleColumnKeys, isVisible, reset: resetColumns } = useTableColumns(props.orderScope === 'child' ? 'annotation-child-orders-v1' : 'annotation-details-v6',configurableTableColumns,selectedDefaultColumns,{keyAliases:{areaLabels:'regionSummary',languageRegion:'regionSummary'},legacyDefaultKeys:[defaultColumns.filter(key=>key!=='subClientShortName'),legacyDefaultColumns,['projectName','taskDescription','projectManagerName','projectStatus','clientShortName','languageItemsDisplay','taskSubmittedAt'],['projectName','languageItemsDisplay','projectStatus','projectManagerName','taskSubmittedAt']]})
const visibleTableColumns = computed(() => tableColumns.value.filter((item) => item.key !== 'orderNo' && isVisible(item.key)))

const loading=ref(true), dialogVisible=ref(false), submitLoading=ref(false), advancedVisible=ref(false)
const arrangementVisible=ref(false), arrangementProject=ref(null)
const arrangementMembershipSavingIds=ref(new Set())
const openArrangement=(row)=>{arrangementProject.value=row;arrangementVisible.value=true}
const setArrangementMembership=async(row,included)=>{
  if(!canManageArrangementPool)return
  let membershipNote=null
  if(included){
    try{
      const {value}=await ElMessageBox.prompt('请填写将该项目加入安排池的备注','加入项目安排',{
        confirmButtonText:'加入安排',cancelButtonText:'取消',inputType:'textarea',
        inputPlaceholder:'例如：近期需要优先安排、等待客户确认后执行等',
        inputValue:row.arrangementMembershipNote||'',
        inputValidator:(value)=>{
          const normalized=String(value||'').trim()
          if(!normalized)return '请填写备注'
          return normalized.length<=1000?true:'备注不能超过 1000 字'
        },
      })
      membershipNote=String(value||'').trim()
    }catch{return}
  }
  if(!included){
    try{await ElMessageBox.confirm('移出安排池不会删除历史安排任务，是否继续？','移出项目安排',{type:'warning',confirmButtonText:'移出安排'})}catch{return}
  }
  arrangementMembershipSavingIds.value=new Set([...arrangementMembershipSavingIds.value,row.id])
  try{
    const result=await annotationOpsApi.setProjectArrangementMembership(row.id,{included,membershipNote,expectedUpdatedAt:row.arrangementMembershipUpdatedAt||null})
    row.arrangementIncluded=result.included
    row.arrangementMembershipUpdatedAt=result.updatedAt
    row.arrangementMembershipNote=result.membershipNote
    ElMessage.success(included?'已加入项目安排':'已移出项目安排')
  }catch(error){ElMessage.error(getLocalizedErrorMessage(error,included?'加入项目安排失败':'移出项目安排失败'))}
  finally{const next=new Set(arrangementMembershipSavingIds.value);next.delete(row.id);arrangementMembershipSavingIds.value=next}
}
const listSort=ref('order_no_desc')
const progressSortActive=computed(()=>listSort.value==='latest_progress_desc')
let submitLocked=false
const statusValidating=ref(false), statusSubmitting=ref(false), statusFormRef=ref(), progressEntryPanelRef=ref(), progressNoteInputRef=ref()
const projectEntryDrafts=useAnnotationProgressEntryDrafts()
const {mode:statusEntryMode,form:statusForm,source:progressDraftSource,stageKey:selectedProgressStageKey}=projectEntryDrafts
const hasProjectProgressDraft=computed(()=>projectEntryDrafts.hasDraft('progress')||projectEntryDrafts.hasDraft('status'))
const annotatorProgressRef=ref()
const entryTrack=ref('project'), customerProgressEntryRef=ref(), progressTrackSwitching=ref(false)
const progressDeliveryRef=ref()
const chooseProgressDelivery=()=>progressDeliveryRef.value.request(`${activeProgressProject.value?.orderNo||''} · ${activeProgressProject.value?.projectName||''}`,activeProgressProject.value?.id)
const progressRecordBusy=ref(false)
const progressWriting=computed(()=>statusSubmitting.value || customerProgress.submitting || !!annotatorProgressRef.value?.busy || progressDeleteSubmitting.value || progressRecordBusy.value)
const progressBusy=computed(()=>progressWriting.value || statusValidating.value || customerProgress.validating || progressTrackSwitching.value)
const statusRules={
  projectStatus:[
    {required:true,message:'请选择项目状态',trigger:'change'},
  ],
  effectiveOn:[{required:true,message:'请选择节点时间',trigger:'change'}],
  changeNote:[{validator:(_rule,value,callback)=>{const note=String(value||'').trim();if(!note)return callback(new Error('请填写进度/说明'));const maxLength=10000;return note.length<=maxLength?callback():callback(new Error('进度/说明不能超过 10000 字'))},trigger:['blur','change']}],
}
const progressDeleteVisible=ref(false), progressDeleteSubmitting=ref(false), progressDeleteFormRef=ref(), progressDeleteTarget=ref(null)
const progressDeleteForm=reactive({reason:''})
const progressDeleteRules={
  reason:[{validator:(_rule,value,callback)=>String(value||'').trim()?callback():callback(new Error('请填写删除原因')),trigger:['blur','change']}],
}
const orderNoDialogVisible=ref(false), orderNoSubmitting=ref(false), orderNoFormRef=ref()
const orderNoForm=reactive({newOrderNo:'',reason:''})
const orderNoRules={
  newOrderNo:[
    {required:true,message:'请输入新订单号',trigger:['blur','change']},
    {validator:(_rule,value,callback)=>isValidAnnotationOrderNo(value)?callback():callback(new Error('必须以 AP- 开头，且只能包含字母、数字、点、横线和下划线，最多 50 个字符')),trigger:['blur','change']},
  ],
  reason:[{validator:(_rule,value,callback)=>String(value||'').trim()?callback():callback(new Error('请填写修改原因')),trigger:['blur','change']}],
}
const dialogTitle=ref('新增标注项目'), formRef=ref(), dialogBodyRef=ref(), detailLoadingId=ref(null), projectTableRef=ref(null), progressSearchDialogRef=ref(null)
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,locateDialogFieldByLabel,clearFieldSearch}=useDialogFieldSearch(dialogBodyRef)
const materialEditorRef=ref(),taskImagesRef=ref(),creationDeliveryRef=ref()
const expandedProjectIds = ref([])
const handleProjectExpandChange = (_row, expandedRows) => {
  expandedProjectIds.value = expandedRows.filter((row) => !row.parentProjectId && row.childCount > 0).map((row) => row.id)
}
const toggleProjectExpansion = (row) => {
  if (row.parentProjectId || !row.childCount) return
  projectTableRef.value?.toggleRowExpansion(row, !expandedProjectIds.value.includes(row.id))
}
const tableData=ref([]), clients=ref([]), users=ref([]), languages=ref([]), annotationTalents=ref([]), projectManagerOptions=ref([])
const languageReserveById=reactive({}), languageReserveLoading=ref(false), languageReserveError=ref('')
const projectStatusSavingIds=ref(new Set())
const prioritySavingIds=ref(new Set())
const detailCache=reactive({}), statusHistoryCache=reactive({}), assignmentCustomFields=ref([]), pagination=reactive({page:1,limit:10,total:0})
useFilterSession("views/project/AnnotationProjects.vue", { pagination })

const progressComparisonRef=ref()
const progressVisible=ref(false), progressLoading=ref(false), progressRows=ref([]), activeProgressProject=ref(null), progressDialogTab=ref('progress')
const separateChatOpened = computed(() => chatDockState.windows.some(item => item.projectType === 'annotation' && item.projectId === String(activeProgressProject.value?.id)))
const progressSearchVisible=ref(false), queuedProgressSearchItem=ref(null), progressSearchReturnAvailable=ref(false), returnToSearchAfterProgressClose=ref(false)
const targetProgressRecordId=ref(''), targetProgressRecordTrack=ref('project')
const customerProgress=useAnnotationCustomerProgress({
  beforeSave:chooseProgressDelivery,
  projectId:computed(()=>activeProgressProject.value?.id||''),
  active:computed(()=>progressVisible.value&&progressDialogTab.value==='progress'&&entryTrack.value==='customer'),
  busy:progressBusy,entryRef:customerProgressEntryRef,
  onEdit:()=>{entryTrack.value='customer'},
  onSaved:async()=>{targetProgressRecordId.value='';entryTrack.value='customer';await refreshCustomerProgressSummary()},
})
const progressSubmitLabel=computed(()=>entryTrack.value==='annotator'?'添加标注员情况':entryTrack.value==='customer'?(customerProgress.editingId?'保存客户进度':'添加客户进度'):'保存项目进度')
const progressSubmitLoading=computed(()=>statusSubmitting.value||customerProgress.submitting||!!annotatorProgressRef.value?.busy)
const progressSubmitDisabled=computed(()=>progressBusy.value||(entryTrack.value==='annotator'&&!!annotatorProgressRef.value?.unavailable)||(entryTrack.value==='customer'&&(customerProgress.loading||Boolean(customerProgress.loadError))))
const submitProgressEntry=()=>entryTrack.value==='annotator'?annotatorProgressRef.value?.save():entryTrack.value==='customer'?customerProgress.save():confirmStatusChange()
const progressGroups=computed(()=>groupAnnotationProgressRows(progressRows.value,activeProgressProject.value?.projectStatus))
const {deleteMode,deleting,selectedRows,enterDeleteMode,exitDeleteMode,handleDeleteSelectionChange,confirmBatchDelete}=useBatchDelete({rows:tableData,tableRef:projectTableRef,pagination,deleteRow:(row)=>annotationApi.deleteAnnotationProject(row.id),getLabel:(row)=>row.orderNo||row.projectName,reload:()=>fetchData(),onDeleted:(row)=>{delete detailCache[row.id]},entityName:'标注项目',additionalWarning:'项目资料、报价单、合同及回收站文件也将永久删除。'})
const searchForm=reactive({keyword:'',projectStatus:'',projectType:'',languageId:'',clientManagerId:'',dispatchedRange:[],submittedRange:[],clientSelection:'',assigneePersonId:'',createdRange:[],consultationRange:[],confirmationRange:[]})

let requestController, requestId=0, languageReserveRequestId=0, searchTimer
let autoNameTimer
const nameManuallyEdited=ref(false)

const padDatePart=(value)=>String(value).padStart(2,'0')
const localDateValue=(value=new Date())=>businessDateTimeInputValue(value).slice(0,10)
const today=()=>localDateValue()
const localDateTimeValue=businessDateTimeInputValue

const projectNameDate=()=>{const matched=String(form.orderNo||'').match(/^AP-(\d{2})(\d{2})(\d{2})-\d+$/);return matched?`20${matched[1]}-${matched[2]}-${matched[3]}`:today()}
const supportsRegionFilters=ref(false)

const supportsLanguageRegions=ref(false)
const emptyLanguageItem=()=>({mode:'single',sourceLanguageId:'',targetLanguageId:'',regions:[]})
const emptyForm=()=>({...emptyProjectContactDetails(),areaId:null,orderLevel:0,parentProjectId:null,inheritanceOverrides:null,restoreInheritance:[],id:'',orderNo:'', projectDate:'', projectDateAdjustments:[],projectName:'',projectTypes:[],taskDescription:'',taskImageUploadIds:[],clientId:'',subClientId:'',parentClientShortName:'',subClientShortName:'',subClientName:'',clientShortName:'',clientCode:'',clientFullName:'',managerContact:'',contactName:'',customerOrderNo:'',subjectPrefix:'',emailSubjectPreview:'',projectStatus:'trial_preparation',priority:'medium',statusEffectiveOn:localDateTimeValue(),languageRegion:'',customValues:{},potentialDemand:'',projectPath:'',quotationPath:'',contractPath:'',taskDispatchedAt:'',taskSubmittedAt:'',taskSubmittedAtPending:false,clientManagerId:localStorage.getItem('user_id')||'',languageItems:[emptyLanguageItem()],priceItems:[],assignees:[],roleAssignments:[]})
const form=reactive(emptyForm())
const onTaskSubmittedAtPendingChange=()=>{
  if(form.taskSubmittedAtPending)form.taskSubmittedAt=''
  formRef.value?.clearValidate('taskSubmittedAt')
}
const projectManagerIds=computed({
  get:()=>form.roleAssignments.filter((item)=>(item.roleCode||item.role_code)==='project_manager').map((item)=>item.assigneeId||item.assignee_id).filter(Boolean),
  set:(values)=>{const current=form.roleAssignments.filter((item)=>(item.roleCode||item.role_code)!=='project_manager');const managers=(values||[]).map((assigneeId)=>({roleCode:'project_manager',assigneeId}));form.roleAssignments=[...current,...(managers.length?managers:[{roleCode:'project_manager',assigneeId:null}])]},
})
const {beginDraft,pauseDraft,clearDraft,startFreshDraft}=useFormDraft({namespace:'annotation-project',form,createDefault:emptyForm,formRef,applyDraft:(draft)=>{Object.assign(form,emptyForm(),draft);nameManuallyEdited.value=Boolean(draft.projectName)}})
const showManagerContactInput=computed(() => !form.clientId && Boolean(form.clientShortName?.trim() || form.clientFullName?.trim()))
const requiredTextValidator=(message)=>(_rule,value,callback)=>String(value||'').trim()?callback():callback(new Error(message))
const validateRequiredLanguageItems=(_rule,value,callback)=>{const items=value||[];if(form.parentProjectId&&items.length!==1)return callback(new Error('子订单必须且只能绑定一个语种或语言方向'));if(!items.length)return callback(new Error('请至少添加一个语种方向'));if(items.some((item)=>!item.sourceLanguageId))return callback(new Error('请选择每个语言项的语种'));if(items.some((item)=>item.mode==='direction'&&!item.targetLanguageId))return callback(new Error('请选择完整的语种方向'));callback()}
const rules={
  clientFullName: [{ required: true, validator: requiredTextValidator('请输入客户全称'), trigger: ['blur','change'] }],
  projectName:[{validator:requiredTextValidator('请输入项目名称'),trigger:['blur','change']}],
  projectTypes:[{type:'array',required:true,min:1,message:'请至少选择一个项目类型',trigger:'change'}],
  clientManagerId:[{required:true,message:'请选择客户经理',trigger:'change'}],
  taskDescription:[{validator:(_r,value,cb)=>String(value||'').trim()||form.taskImageUploadIds.length?cb():cb(new Error('请填写具体任务或添加截图')),trigger:['blur','change']}],
  clientShortName:[{ required: true, validator:requiredTextValidator('请在 新咨询管理/客户管理 先输入客户名称，再选择已有客户'),trigger:['blur','change']}],
  languageItems:[{validator:validateRequiredLanguageItems,trigger:'change'}],
  taskDispatchedAt:[{required:true,message:'请选择任务派发时间',trigger:'change'}],
  taskSubmittedAt:[{required:true,validator:(_rule,value,callback)=>form.taskSubmittedAtPending||value?callback():callback(new Error('请选择任务提交时间或勾选待定')),trigger:'change'}],
  projectStatus:[{required:true,message:'请选择项目进度',trigger:'change'}],
}
const filterClientOptions=computed(()=>clients.value.flatMap((client)=>[{value:`client:${client.id}`,label:client.client_short_name||client.client_name},...((client.sub_clients||[]).map((sub)=>({value:`sub:${sub.id}`,label:`${client.client_short_name||client.client_name} / ${sub.client_short_name||sub.client_name}`})))]))
const selectedProjectTypeOptions=computed(()=>projectTypeOptions.filter((item)=>form.projectTypes.includes(item.value)))
const currentLanguageOptions=computed(()=>form.languageItems.filter((item)=>item.sourceLanguageId && (item.mode==='single'||item.targetLanguageId)).map((item)=>({key:`${item.sourceLanguageId}:${item.mode==='direction'?item.targetLanguageId:''}`,label:languageItemLabel(item)})))
const baseAnnotationFilterFields=[
  {key:'orderNo',label:'订单号',type:'text'},{key:'projectName',label:'项目名称',type:'text'},
  {key:'projectTypes',label:'项目类型',type:'select',options:projectTypeOptions},{key:'taskDescription',label:'具体任务',type:'text'},
  {key:'projectStatus',label:'项目进度',type:'select',options:statusOptions,headerWidth:300},{key:'priority',label:'优先次序',type:'select',options:priorityOptions},{key:'clientShortName',label:'客户简称',type:'text'},
  {key:'clientCode',label:'客户编号',type:'text'},{key:'clientFullName',label:'客户全称',type:'text'},
  {key:'contactName',label:'子客户/联系人',type:'text'},{key:'customerOrderNo',label:'客户单号/项目标识',type:'text'},
  {key:'languageItemsDisplay',apiKey:'language_id',label:'语言方向',type:'select',options:()=>languages.value.map((item)=>({label:item.label,value:item.id}))},
  {key:'regionCity',apiKey:'region_city',label:'城市',type:'text'},{key:'regionDistrict',apiKey:'region_district',label:'区县',type:'text'},{key:'regionStreet',apiKey:'region_street',label:'街道',type:'text'},
  {key:'areaIds',label:'原片区',type:'select',options:()=>areaOptions.value.map(item=>({label:item.label,value:item.id}))},{key:'languageRegion',label:'原语言地区',type:'text'},{key:'potentialDemand',label:'（潜在）需求量',type:'text'},
  {key:'hasCustomerPrice',apiKey:'has_customer_price',label:'是否有客户报价',type:'boolean'},
  {key:'customerPriceSummary',apiKey:'customer_price',label:'客户单价',type:'number-range',wide:true,min:0,precision:6},
  {key:'assigneeSummary',apiKey:'assignee_person_id',label:'标注人员安排',type:'select',options:()=>annotationTalents.value.map((item)=>({label:`${item.fullName}${item.resourceCode?`（${item.resourceCode}）`:''}`,value:item.id}))},
  {key:'taskDispatchedAt',label:'任务派发时间',type:'date-range',wide:true},{key:'taskSubmittedAt',label:'任务提交时间',type:'date-range',wide:true},
  {key:'clientManagerName',apiKey:'client_manager_id',label:'客户经理',type:'select',options:()=>annotationManagerUsers.value.map((item)=>({label:userLabel(item),value:item.id}))},
  {key:'projectManagerName',apiKey:'project_manager_id',label:'项目经理',type:'select',options:()=>projectManagerOptions.value.map((item)=>({label:userLabel(item),value:item.id}))},
  {key:'customerConsultationTime',label:'客户咨询时间',type:'date-range',wide:true},{key:'customerConfirmationTime',label:'客户确认时间',type:'date-range',wide:true},
  {key:'latestProgressEffectiveOn',apiKey:'latest_progress_effective_on',label:'最新进度节点日期',type:'date-range',wide:true},
  {key:'createdAt',label:'创建时间',type:'date-range',wide:true},{key:'updatedAt',label:'更新时间',type:'date-range',wide:true},
]
const customFilterDefinition=(field)=>{
  const common={key:`custom:${field.id}`,apiKey:`custom:${field.id}`,label:field.fieldLabel}
  if(field.dataType==='number')return {...common,type:'number-range',wide:true}
  if(['date','datetime'].includes(field.dataType))return {...common,type:'date-range',wide:true}
  if(field.dataType==='boolean')return {...common,type:'boolean'}
  if(['single_select','multi_select'].includes(field.dataType))return {...common,type:'select',options:field.options||[]}
  return {...common,type:'text'}
}
const annotationFilterFields=computed(()=>[
  ...baseAnnotationFilterFields.filter(item => (supportsGrandchildOrders.value || item.key !== 'areaIds') && (supportsRegionFilters.value || !['regionCity','regionDistrict','regionStreet'].includes(item.key))),
  ...visibleProjectCustomFields.value.filter((field)=>field.isActive!==false&&!['image','url'].includes(field.dataType)).map(customFilterDefinition),
])
const regionFilterKeys=['regionCity','regionDistrict','regionStreet','languageRegion','areaIds']
const regionFilterDefinition=computed(()=>({key:'regionSummary',label:'地区',type:'group',headerWidth:320,fields:annotationFilterFields.value.filter(item=>regionFilterKeys.includes(item.key))}))
const annotationAdvancedFilterFields=computed(()=>annotationFilterFields.value.filter((item)=>isMobile.value||!['projectStatus',...regionFilterKeys].includes(item.key)))
Object.assign(searchForm,createFilterModel(baseAnnotationFilterFields),{keyword:''})
useFilterSession("views/project/AnnotationProjects.vue", { searchForm })

const ensureDynamicFilterModel=()=>annotationFilterFields.value.forEach((field)=>{if(!(field.key in searchForm))searchForm[field.key]=createFilterModel([field])[field.key]})
const advancedCount=computed(()=>{ensureDynamicFilterModel();return countActiveFilters(searchForm,annotationAdvancedFilterFields.value)})
const headerFilterDefinition=(key)=>{
  return annotationFilterFields.value.find((item)=>item.key===(key==='areaLabels'?'areaIds':key))||null
}

const userLabel=(item)=>item.full_name||item.fullName||item.username
const textValue=(value)=>value===null||value===undefined||value===''?'-':String(value)
const copyProjectPath = async (row) => {
  const path = String(row.projectPath ?? '').trim()
  if (!path) {
    ElMessage.warning('该订单暂无可用文件路径')
    return
  }
  try {
    const copied = await copyTextToClipboard(path)
    if (!copied) {
      ElMessage.error('复制失败，请手工复制')
      return
    }
    ElMessage.success('项目路径已复制')
  } catch {
    ElMessage.error('复制失败，请手工复制')
  }
}
const customFieldText=(value)=>Array.isArray(value)?value.join('、'):value===true?'是':value===false?'否':textValue(value)
const roleAssignmentIds=(row,roleCode)=>(row.roleAssignments||[]).filter((item)=>(item.roleCode||item.role_code)===roleCode).map((item)=>item.assigneeId||item.assignee_id).filter(Boolean)
const roleAssignmentNames=(row,roleCode)=>(row.roleAssignments||[]).filter((item)=>(item.roleCode||item.role_code)===roleCode).map((item)=>item.assigneeName||item.assignee_name).filter(Boolean)
const roleAssignmentId=(row,roleCode)=>roleAssignmentIds(row,roleCode)[0]||null
const roleAssignmentName=(row,roleCode)=>roleAssignmentNames(row,roleCode).join('、')||'-'
const compactDateTime=(value)=>{if(!value)return '-';const date=new Date(String(value).replace(' ','T'));if(Number.isNaN(date.getTime()))return String(value);const monthDay=`${date.getMonth()+1}/${date.getDate()}`;return date.getFullYear()===new Date().getFullYear()?monthDay:`${date.getFullYear()}/${monthDay}`}
const projectTypesText=(values)=>Array.isArray(values)&&values.length?values.map((value)=>projectTypeMap[value]||value).join('；'):'-'
const priorityLabel=(value)=>priorityMap[value]||'-'
const priorityType=(value)=>({high:'danger',medium:'warning',low:'info'}[value]||'info')
const languageName=(id)=>languages.value.find((item)=>item.id===id)?.label||''
const languageItemLabel=(item)=>item.mode==='direction'?`${languageName(item.sourceLanguageId)}→${languageName(item.targetLanguageId)}`:languageName(item.sourceLanguageId)
const buildGeneratedProjectName=()=>{const labels=form.languageItems.map(languageItemLabel).filter(Boolean);const directionSummary=labels.length>3?`${labels.slice(0,3).join('、')}等方向`:labels.join('、');const typeSummary=form.projectTypes.map((value)=>projectTypeMap[value]||value).join('、');const clientName=form.clientShortName?.trim();if(!clientName&&!directionSummary&&!typeSummary)return '';return `【${[clientName,projectNameDate().replaceAll('-',''),directionSummary,typeSummary].filter(Boolean).join('-')}】`}
const detailRow=(row)=>detailCache[row.id]||row

const buildFilters=()=>{ensureDynamicFilterModel();return {conversation_picker:props.conversationPicker ? '1' : undefined,keyword:searchForm.keyword.trim()||undefined,field_filters:managedProjectFilters(serializeFieldFilters(searchForm,annotationFilterFields.value.filter(item=>item.key!=='areaIds'||isBlankFilter(searchForm.areaIds))), props.myProjects, localStorage.getItem('user_id')),sort:listSort.value,order_scope:effectiveOrderScope.value,area_ids:supportsGrandchildOrders.value && searchForm.areaIds?.length?searchForm.areaIds:undefined,parent_project_id:props.orderScope === 'child' ? (parentFilterId.value || undefined) : undefined}}
const pageLanguageIds=(rows)=>[...new Set((rows||[]).flatMap((row)=>(row.languageItems||[]).flatMap((item)=>[item.sourceLanguageId,item.targetLanguageId])).filter(Boolean))]
const loadPageLanguageReserves=async(rows)=>{const ids=pageLanguageIds(rows);const current=++languageReserveRequestId;languageReserveLoading.value=Boolean(ids.length);languageReserveError.value='';for(const key of Object.keys(languageReserveById))delete languageReserveById[key];if(!ids.length)return;try{const result=await annotationApi.lookupAnnotationLanguageReserves(ids);if(current!==languageReserveRequestId)return;for(const item of result?.items||[])languageReserveById[item.languageId]=item}catch(error){if(current!==languageReserveRequestId)return;languageReserveError.value=error?.detail||'请稍后重试'}finally{if(current===languageReserveRequestId)languageReserveLoading.value=false}}
const fetchData=async()=>{if(props.progressOnly)return;requestController?.abort();requestController=new AbortController();const current=++requestId;loading.value=true;listRefreshing.value=true;const filters=buildFilters();const ticket=listResultTicket('annotation',{skip:(pagination.page-1)*pagination.limit,limit:pagination.limit,...filters});const cached=ticket.read();if(cached){tableData.value=cached.items;pagination.total=cached.total;loading.value=false}try{const page=await annotationApi.getAnnotationProjectPage({skip:(pagination.page-1)*pagination.limit,limit:pagination.limit,...filters},{signal:requestController.signal});if(current!==requestId)return;ticket.write(page);tableData.value=Array.isArray(page?.items)?page.items:[];expandedProjectIds.value=expandedProjectIds.value.filter((id)=>tableData.value.some((row)=>row.id===id && row.childCount>0));pagination.total=page?.total||0;childRevision.value++;void loadPageLanguageReserves(tableData.value)}catch(error){if(current!==requestId||error?.code==='ERR_CANCELED')return;if([401,403].includes(error.response?.status)){tableData.value=[];pagination.total=0}ElMessage.error(error.detail||'网络异常，标注项目列表未刷新，请检查网络后重试')}finally{if(current===requestId){loading.value=false;listRefreshing.value=false}}}
const handleSearch=()=>{exitDeleteMode();clearTimeout(searchTimer);pagination.page=1;fetchData()}
const toggleProgressSort=()=>{listSort.value=progressSortActive.value?'order_no_desc':'latest_progress_desc';handleSearch()}
const handleTextSearch=(value)=>{clearTimeout(searchTimer);if(!value?.trim())return handleSearch();searchTimer=setTimeout(handleSearch,400)}
const updateConfiguredFilter=(key,value)=>{searchForm[key]=value}
const handleConfiguredTextInput=(value)=>handleTextSearch(value)
const clearAdvanced=()=>{resetFilterModel(searchForm,annotationAdvancedFilterFields.value);handleSearch()}
const resetSearch=()=>{searchForm.keyword='';listSort.value='order_no_desc';resetFilterModel(searchForm,annotationFilterFields.value);handleSearch()}
const loadReferenceData=async()=>{const results=await Promise.allSettled([getCachedOptions('annotation-clients',()=>clientApi.getClients({skip:0,limit:500,frequent_first:true})),getCachedOptions('annotation-users',()=>userApi.getUsers({skip:0,limit:500})),getProjectLanguages(),getCachedOptions('annotation-talents',()=>talentApi.getProjectTalentOptions('annotation')),getCachedOptions('annotation-managers',()=>annotationApi.getAnnotationManagerOptions())]);clients.value=results[0].status==='fulfilled'&&Array.isArray(results[0].value)?results[0].value:[];users.value=results[1].status==='fulfilled'&&Array.isArray(results[1].value)?results[1].value:[];languages.value=results[2].status==='fulfilled'?results[2].value:[];annotationTalents.value=results[3].status==='fulfilled'&&Array.isArray(results[3].value)?results[3].value:[];annotationManagerUsers.value=results[4].status==='fulfilled'&&Array.isArray(results[4].value)?results[4].value:[];projectManagerOptions.value=annotationManagerUsers.value}
const loadDetail=async(id,force=false)=>{if(!force&&detailCache[id])return detailCache[id];detailLoadingId.value=id;try{const detail=await annotationApi.getAnnotationProject(id);detailCache[id]=detail;return detail}catch(error){ElMessage.error(error.detail||'加载项目详情失败');return null}finally{detailLoadingId.value=null}}
const resetProgressDialog=()=>{if(props.progressOnly)emit('progress-closed');entryTrack.value='project';customerProgress.reset();const shouldReturn=returnToSearchAfterProgressClose.value;activeProgressProject.value=null;progressRows.value=[];progressDialogTab.value='progress';targetProgressRecordId.value='';progressSearchReturnAvailable.value=false;returnToSearchAfterProgressClose.value=false;projectEntryDrafts.reset();statusFormRef.value?.clearValidate();if(!props.embedded && route.query.tab==='chat'){const query={...route.query};delete query.tab;router.replace({query}).catch(()=>{})}if(shouldReturn){progressSearchDialogRef.value?.preserveNextOpen();progressSearchVisible.value=true}}
const focusProjectProgressEntry=async()=>{await nextTick();const target=progressNoteInputRef.value?.$el;scrollFormTarget(target);focusFormTarget(target)}
const handleProgressStatusSelect=()=>{selectedProgressStageKey.value=''}
const selectProgressStage=async(group)=>{if(progressBusy.value)return;entryTrack.value='project';statusEntryMode.value='progress';selectedProgressStageKey.value=group.key;statusForm.value.projectStatus=group.status;await focusProjectProgressEntry()}
const handleChatMessageToProgress=async(messages)=>{
  if(progressBusy.value)return
  try{
    const draft=progressChatDraft(messages)
    const existing=entryTrack.value==='customer'?customerProgress.getDraft()?.changeNote:projectEntryDrafts.drafts.progress.form.changeNote
    if(String(existing||'').trim()){
      await ElMessageBox.confirm('当前进度线有未保存内容，是否将所选沟通消息追加到草稿？','追加沟通消息',{confirmButtonText:'追加',cancelButtonText:'保留草稿',type:'warning'})
    }
    progressDialogTab.value='progress'
    await nextTick()
    if(entryTrack.value==='customer')await customerProgress.acceptDraft(draft)
    else await acceptProjectChatDraft(draft)
    ElMessage.success(`已带入 ${draft.source.messageCount} 条沟通消息，请确认所属进度线后保存`)
  }catch(error){if(error==='cancel'||error==='close')return;ElMessage.warning(error?.message||'沟通消息带入失败')}
}
const acceptProjectChatDraft=async(draft)=>{
  const target=projectEntryDrafts.drafts.progress
  const note=appendProgressDraft(target.form.changeNote,draft.changeNote)
  if(!projectEntryDrafts.hasDraft('progress')){
    target.form.projectStatus=activeProgressProject.value?.projectStatus||''
    target.form.effectiveOn=draft.effectiveOn
  }
  statusEntryMode.value='progress';statusForm.value.changeNote=note
  const previous=progressDraftSource.value
  progressDraftSource.value=previous&&draft.source?{
    messageCount:previous.messageCount+draft.source.messageCount,
    chatSources:[...(previous.chatSources||[]),...(draft.source.chatSources||[])],
    senderSummary:[...new Set([...previous.senderSummary.split('、'),...draft.source.senderSummary.split('、')])].join('、'),
  }:draft.source||previous
  await nextTick();statusFormRef.value?.clearValidate();await focusProjectProgressEntry()
}
// 下拉选择修改当前内容的归属，完成加载和冲突确认后才一起移动草稿。
const handleProgressTrackChange=async(nextTrack)=>{
  if(nextTrack===entryTrack.value||progressBusy.value)return false
  if(!canWrite || nextTrack==='annotator' || entryTrack.value==='annotator'){targetProgressRecordId.value='';entryTrack.value=nextTrack;return true}
  const previousTrack=entryTrack.value,projectId=activeProgressProject.value?.id,sourceMode=statusEntryMode.value
  const source=previousTrack==='customer'?customerProgress.getDraft():{...statusForm.value,source:progressDraftSource.value}
  const sourceHasDraft=previousTrack==='customer'?customerProgress.hasDraft():projectEntryDrafts.hasDraft(sourceMode)
  progressTrackSwitching.value=true
  try{
    if(customerProgress.editingId&&(previousTrack==='customer'||sourceHasDraft))throw new Error('请先保存或取消客户进度编辑，再切换进度归属')
    if(sourceHasDraft){
      if(nextTrack==='customer')await customerProgress.ensureLoaded()
      const projectDraft=projectEntryDrafts.drafts.progress
      const target=nextTrack==='customer'?customerProgress.getDraft():{...projectDraft.form,source:projectDraft.source}
      const targetHasDraft=nextTrack==='customer'?customerProgress.hasDraft():projectEntryDrafts.hasDraft('progress')
      const combined=combineAnnotationProgressDrafts(targetHasDraft?target:{},source)
      if(targetHasDraft){
        const label=nextTrack==='customer'?'客户进度':'项目进度'
        await ElMessageBox.confirm(`${label}已有草稿，将保留原文并追加当前内容。合并后节点时间使用当前填写的 ${formatDateTime(source.effectiveOn)}。是否继续？`,'进度草稿合并',{confirmButtonText:'追加并切换',cancelButtonText:'取消切换',type:'warning'})
      }
      if(activeProgressProject.value?.id!==projectId||!progressVisible.value)return false
      if(nextTrack==='customer'){
        customerProgress.setDraft(combined)
        projectEntryDrafts.clear(sourceMode,source.projectStatus)
      }else{
        statusEntryMode.value='progress'
        Object.assign(statusForm.value,{changeNote:combined.changeNote,effectiveOn:combined.effectiveOn})
        progressDraftSource.value=combined.source
        customerProgress.clearDraft()
      }
    }
    if(nextTrack==='project')statusEntryMode.value='progress'
    targetProgressRecordId.value='';entryTrack.value=nextTrack
    return true
  }catch(error){
    if(error!=='cancel'&&error!=='close')ElMessage.warning(error?.message||'进度归属切换失败，原草稿已保留')
    return false
  }finally{
    progressTrackSwitching.value=false
    // 切换归属只更新表单与记录，不滚动或抢占输入焦点。
    await nextTick()
  }
}
const transferProjectDraftToCustomer=()=>handleProgressTrackChange('customer')
const transferCustomerDraftToProject=()=>handleProgressTrackChange('project')
const closeProgressDialog=async(done)=>{
  if(progressBusy.value){ElMessage.warning('进度正在保存，请稍候');return false}
  if(hasProjectProgressDraft.value||customerProgress.hasDraft()||annotatorProgressRef.value?.hasDraft()){
    try{await ElMessageBox.confirm('有未保存的进度内容，关闭后将丢失，是否关闭？','未保存的进度',{confirmButtonText:'放弃并关闭',cancelButtonText:'继续填写',type:'warning'})}catch{return false}
  }
  if(typeof done==='function')done();else progressVisible.value=false
  return true
}
const closeProgressDeleteDialog=(done)=>{if(!progressDeleteSubmitting.value)done()}
const refreshCustomerProgressSummary=async()=>{
  const id=activeProgressProject.value?.id
  if(!id)return
  delete detailCache[id];childRevision.value++
  const detail=await loadDetail(id,true)
  if(detail&&activeProgressProject.value?.id===id)activeProgressProject.value=detail
  await fetchData()
}

const locateTargetProgressRecord=async()=>{if(!targetProgressRecordId.value||entryTrack.value!==targetProgressRecordTrack.value)return;await nextTick();const target=document.querySelector(`[data-progress-track="${entryTrack.value}"][data-progress-record-id="${targetProgressRecordId.value}"]`);scrollFormTarget(target)}

// 切换进度类型只恢复表单内容，清除离开输入框时产生的旧校验提示。
watch(entryTrack,async()=>{await nextTick();statusFormRef.value?.clearValidate();customerProgressEntryRef.value?.clearValidate()})
watch(()=>[entryTrack.value,progressDialogTab.value,customerProgress.rows,progressRows.value],()=>{
  if(progressVisible.value&&progressDialogTab.value==='progress')void locateTargetProgressRecord()
})
const openProgress=async(row,targetRecordId='',initialTab='progress',initialTrack='project')=>{
  targetProgressRecordId.value=String(targetRecordId||'');targetProgressRecordTrack.value=initialTrack;progressDialogTab.value=initialTab;entryTrack.value=initialTrack
  activeProgressProject.value=row;progressRows.value=[];projectEntryDrafts.reset(row.projectStatus||'')
  progressVisible.value=true;progressLoading.value=true;await nextTick();customerProgress.clearDraft();statusFormRef.value?.clearValidate()
  try{
    const [detail,history]=await Promise.all([loadDetail(row.id,true),annotationOpsApi.getStatusHistory(row.id)])
    if(activeProgressProject.value?.id!==row.id)return
    if(detail){activeProgressProject.value=detail;projectEntryDrafts.setInitialProjectStatus(detail.projectStatus||row.projectStatus||'')}
    progressRows.value=Array.isArray(history)?history:[];statusHistoryCache[row.id]=progressRows.value
    await locateTargetProgressRecord()
  }catch(error){if(activeProgressProject.value?.id===row.id)ElMessage.error(error?.detail||'进度记录加载失败')}finally{if(activeProgressProject.value?.id===row.id)progressLoading.value=false}
}

const queueProgressSearchContext=(item)=>{queuedProgressSearchItem.value=item;progressSearchVisible.value=false}
const openQueuedProgressContext=()=>{const item=queuedProgressSearchItem.value;if(!item)return;queuedProgressSearchItem.value=null;progressSearchReturnAvailable.value=true;void openProgress({id:item.projectId,orderNo:item.projectOrderNo,projectName:item.projectName,projectStatus:item.projectCurrentStatus},item.id,'progress',item.track||'project')}
const returnToProgressSearch=async()=>{if(await closeProgressDialog()){returnToSearchAfterProgressClose.value=true}}

const loadAssignmentCustomFields=async()=>{assignmentCustomFields.value=form.id?await annotationOpsApi.getCustomFields('assignment',form.id):[]}
const projectRowClass=({row})=>String(row.id)===highlightedProjectId.value?'workbench-target-row':''
const isProjectListRoute=()=>!props.embedded && route.name === (props.orderScope==='child' ? 'AnnotationChildOrders' : 'AnnotationProjectDetails') && (!route.query.section || route.query.section==='projects')
const focusRouteProject=async(editorReady=Promise.resolve())=>{if(!isProjectListRoute())return;const projectId=String(route.query.projectId||'');if(!projectId)return;const detail=await loadDetail(projectId);if(!detail || !isProjectListRoute())return;if(detail.parentProjectId && props.orderScope !== 'child'){await router.replace({name:'AnnotationChildOrders',query:{...route.query,parentProjectId:detail.parentProjectId,...(detail.orderLevel===2?{orderScope:'grandchild'}:{})}});return;}highlightedProjectId.value=projectId;searchForm.keyword=detail.orderNo||'';pagination.page=1;const listPromise=fetchData();if(route.query.tab==='chat'){await listPromise;await openProgress(detail,'','chat')}else if(route.query.openProgress==='1'){await listPromise;await openProgress(detail);const query={...route.query};delete query.openProgress;await router.replace({query})}else if(route.query.openEditor==='1'){await editorReady;await handleEdit(detail,true);const query={...route.query};delete query.openEditor;await router.replace({query})}await Promise.all([listPromise,editorReady])}

const fetchClientSuggestions=fetchProjectClientSuggestions
const handleClientSelect=(client)=>{form.clientId=client.parent_client_id||client.id||'';form.subClientId=client.sub_client_id||'';form.parentClientShortName=client.parent_client_short_name||'';form.subClientName=form.subClientId?client.client_name||'':'';form.clientShortName=client.client_short_name||'';form.clientFullName=client.client_name||'';form.clientCode=client.client_code||'';form.managerContact=client.manager_contact||''}
const handleClientShortNameInput=()=>{const hadSelectedClient=Boolean(form.clientId||form.subClientId);form.clientId='';form.subClientId='';form.parentClientShortName='';form.subClientName='';form.clientCode='';form.managerContact='';if(hadSelectedClient)form.clientFullName=''}
const clearSelectedClient=()=>{form.clientId='';form.subClientId='';form.parentClientShortName='';form.subClientName='';form.clientShortName='';form.clientFullName='';form.clientCode='';form.managerContact=''}
const addLanguageItem=()=>{if(form.parentProjectId)return;form.languageItems.push(emptyLanguageItem())}
const addPriceItem=()=>form.priceItems.push({projectType:'',languageKey:'',amount:null,taxPrices:taxPriceForm(),currency:'',unit:'',remarks:''})
const addAssignee=()=>form.assignees.push({id:null,personId:'',assignmentRole:'annotator',languageItemId:null,audioDurationValue:null,audioDurationUnit:null,customValues:{},assignmentStatus:'assigned',qualityScore:'',evaluationNote:'',rate:{id:null,amount:null,currency:'',unit:'',qualityAmount:null,qualityUnit:null,remarks:''}})
const addLanguage=async()=>{try{const {value}=await ElMessageBox.prompt('请输入要新增的语种或方言名称','新增共享语种',{inputPlaceholder:'例如：粤语',inputValidator:(text)=>!!text?.trim()||'语种名称不能为空'});const created=await createProjectLanguage(value.trim());languages.value.push(created);ElMessage.success('语种已新增并标记为“新”')}catch(error){if(error==='cancel'||error==='close')return;const detail=error?.rawDetail;if(detail?.code==='language_alias_conflict')return ElMessage.warning(detail.message||`请直接选择已有语种“${detail.existing_language_label||detail.canonical_label}”`);ElMessage.error(error.detail||'新增语种失败')}}
const normalizedLanguageItems=()=>form.languageItems.filter((item)=>item.sourceLanguageId).map((item)=>({id:item.id||null,sourceLanguageId:item.sourceLanguageId,targetLanguageId:item.mode==='direction'?(item.targetLanguageId||null):null,...(supportsLanguageRegions.value?{regions:normalizeLanguageRegions(item.regions)}:{})}))
const splitLanguageKey=(key)=>{if(!key)return {sourceLanguageId:null,targetLanguageId:null};const [source,target]=key.split(':');return {sourceLanguageId:source||null,targetLanguageId:target||null}}
const validateLanguageItems=()=>{if(form.parentProjectId&&form.languageItems.length!==1)throw new Error('子订单必须且只能绑定一个语种或语言方向');if(!form.languageItems.length)throw new Error('请至少添加一个语种方向');for(const item of form.languageItems){if(!item.sourceLanguageId)throw new Error('每个语言项都必须选择语种');if(item.mode==='direction'&&!item.targetLanguageId)throw new Error('翻译方向必须选择目标语种');if(item.targetLanguageId===item.sourceLanguageId)throw new Error('语言方向的两个语种不能相同')}const keys=normalizedLanguageItems().map((item)=>`${item.sourceLanguageId}:${item.targetLanguageId||''}`);if(new Set(keys).size!==keys.length)throw new Error('同一语言或语言方向不能重复')}
const validateFormData=()=>{validateLanguageItems();if(!form.taskSubmittedAtPending&&form.taskDispatchedAt&&form.taskSubmittedAt&&new Date(form.taskSubmittedAt)<new Date(form.taskDispatchedAt))throw new Error('任务提交时间不能早于任务派发时间');const languageKeys=new Set(currentLanguageOptions.value.map((item)=>item.key));for(const item of form.priceItems){if(item.projectType&&!form.projectTypes.includes(item.projectType))throw new Error('报价引用了当前项目未选择的项目类型');if(item.languageKey&&!languageKeys.has(item.languageKey))throw new Error('报价引用了当前项目未选择的语言项');if(!item.amount||item.amount<=0)throw new Error('报价金额必须大于零');if(!item.unit?.trim())throw new Error('报价必须填写计价单位')}for(const item of form.assignees){if(!item.personId)throw new Error('每条标注人员安排都必须选择人员')}const keys=form.assignees.map((item)=>`${item.personId}:${item.languageItemId||''}:${item.assignmentRole}`);if(new Set(keys).size!==keys.length)throw new Error('同一人员、语种与角色不能重复安排')}
const buildPayload=()=>{validateFormData();return {...projectContactPayload(form),areaId:form.areaId||null,restoreInheritance:form.restoreInheritance||[],projectName:form.projectName?.trim()||null,projectTypes:form.projectTypes,taskDescription:form.taskDescription?.trim()||null,taskImageUploadIds:form.taskImageUploadIds,clientId:form.clientId||null,subClientId:form.subClientId||null,subClientShortName:form.subClientShortName?.trim()||null,subClientName:form.subClientName?.trim()||null,clientName:form.clientFullName?.trim()||null,clientShortName:form.clientShortName?.trim()||null,clientCode:form.clientCode?.trim()||null,managerContact:form.managerContact?.trim()||null,contactName:form.contactName?.trim()||null,customerOrderNo:form.customerOrderNo?.trim()||null,emailSubjectPreview:form.emailSubjectPreview?.trim()||null,expectedUpdatedAt:form.updatedAt||null,projectStatus:form.projectStatus,priority:form.priority,statusEffectiveOn:form.statusEffectiveOn,languageRegion:form.languageRegion?.trim()||null,customValues:form.customValues||{},potentialDemand:form.potentialDemand?.trim()||null,projectPath:form.projectPath?.trim()||null,quotationPath:form.quotationPath?.trim()||null,contractPath:form.contractPath?.trim()||null,taskDispatchedAt:form.taskDispatchedAt||null,taskSubmittedAt:form.taskSubmittedAtPending?null:(form.taskSubmittedAt||null),clientManagerId:form.clientManagerId||null,roleAssignments:form.roleAssignments,languageItems:normalizedLanguageItems(),priceItems:form.priceItems.map((item)=>({id:item.id||null,projectType:item.projectType||null,...splitLanguageKey(item.languageKey),amount:item.amount,taxPrices:item.taxPrices,currency:item.currency||null,unit:item.unit.trim(),remarks:item.remarks?.trim()||null})),assignees:form.assignees.filter(item=>item.personId).map(item=>({id:item.id||null,personId:item.personId,assignmentRole:item.assignmentRole,languageItemId:item.languageItemId||null,audioDurationValue:item.audioDurationValue,audioDurationUnit:item.audioDurationUnit||null,customValues:item.customValues||{},assignmentStatus:item.assignmentStatus,qualityScore:item.qualityScore?.trim()||null,evaluationNote:item.evaluationNote?.trim()||null,rate:item.rate?.amount>0?{amount:item.rate.amount,currency:item.rate.currency||null,unit:item.rate.unit,remarks:item.rate.remarks?.trim()||null}:null}))}}
const generateProjectName=async()=>{try{validateLanguageItems();const result=await annotationApi.previewAnnotationProjectName({clientShortName:form.clientShortName?.trim()||null,projectTypes:form.projectTypes,languageItems:normalizedLanguageItems(),nameDate:projectNameDate()});form.projectName=result.projectName;nameManuallyEdited.value=false;ElMessage.success('项目名称已生成，仍可手工修改')}catch(error){ElMessage.warning(getLocalizedErrorMessage(error,'无法生成项目名称'))}}
const generateEmailSubject=()=>{form.emailSubjectPreview=buildEmailSubject({...form,managerContact:''}).subject;ElMessage.success('会话标题已生成')}
const assignForm=(detail)=>{const client=clients.value.find((item)=>item.id===detail.clientId);Object.assign(form,emptyForm(),{...detail,taskImageUploadIds:detail.taskImageUploadIds||[],projectName:detail.projectName||'',clientId:detail.clientId||'',subClientId:detail.subClientId||'',clientShortName:detail.clientShortName||'',clientCode:detail.clientCode||'',clientFullName:detail.clientFullName||'',managerContact:detail.managerContact||client?.manager_contact||'',contactName:detail.contactName||'',customerOrderNo:detail.customerOrderNo||'',emailSubjectPreview:detail.emailSubjectPreview||'',statusEffectiveOn:businessDateTimeInputValue(detail.statusEffectiveOn||null)||localDateTimeValue(),languageRegion:detail.languageRegion||'',customValues:detail.customValues||{},potentialDemand:detail.potentialDemand||'',projectPath:detail.projectPath||'',quotationPath:detail.quotationPath||'',contractPath:detail.contractPath||'',taskDispatchedAt:businessDateTimeInputValue(detail.taskDispatchedAt||null)||'',taskSubmittedAt:businessDateTimeInputValue(detail.taskSubmittedAt||null)||'',taskSubmittedAtPending:!detail.taskSubmittedAt,clientManagerId:detail.clientManagerId||'',languageItems:detail.languageItems?.length?detail.languageItems.map((item)=>({id:item.id,mode:item.targetLanguageId?'direction':'single',sourceLanguageId:item.sourceLanguageId,targetLanguageId:item.targetLanguageId||'',regions:copyLanguageRegions(item.regions)})):[emptyLanguageItem()],priceItems:(detail.priceItems||[]).map((item)=>({id:item.id,projectType:item.projectType||'',languageKey:item.sourceLanguageId?`${item.sourceLanguageId}:${item.targetLanguageId||''}`:'',amount:Number(item.amount),taxPrices:taxPriceForm(item.taxPrices),currency:item.currency||'',unit:item.unit||'',remarks:item.remarks||''})),assignees:(detail.assignees||[]).map(item=>({id:item.id,personId:item.personId,assignmentRole:item.assignmentRole||'annotator',languageItemId:item.languageItemId||null,audioDurationValue:item.audioDurationValue===null?null:Number(item.audioDurationValue),audioDurationUnit:item.audioDurationUnit||null,customValues:item.customValues||{},assignmentStatus:item.assignmentStatus||'assigned',qualityScore:item.qualityScore||'',evaluationNote:item.evaluationNote||'',rate:{id:item.rate?.id||null,amount:item.rate?.amount==null?null:Number(item.rate.amount),currency:item.rate?.currency||'',unit:item.rate?.unit||'',qualityAmount:item.rate?.qualityAmount==null?null:Number(item.rate.qualityAmount),qualityUnit:item.rate?.qualityUnit||'',remarks:item.rate?.remarks||''}}))});form.subjectPrefix=(extractSubjectPrefix(detail.emailSubjectPreview,{...form,managerContact:''})||extractSubjectPrefix(detail.emailSubjectPreview,form));nameManuallyEdited.value=!!detail.projectName}
const resetEditorScroll=async()=>{await nextTick();dialogBodyRef.value?.parentElement?.scrollTo({top:0,behavior:'auto'})}
const createClearGeneration=ref(0)
const clearNewProject=async()=>{
  if(form.id||submitLoading.value||submitLocked)return
  try{await ElMessageBox.confirm('清空当前新增内容、暂存项目资料及草稿，恢复新增时的默认值。是否继续？','清空新增项目',{type:'warning',confirmButtonText:'清空',cancelButtonText:'取消',closeOnClickModal:false})}catch{return}
  if(form.id||submitLoading.value||submitLocked)return
  clearDraft();clearTimeout(autoNameTimer)
  resetForm();editorTab.value='form';managerEditBaseline.value=null
  annotationApi.resetAnnotationProjectIdempotency()
  createClearGeneration.value++
  await resetEditorScroll()
  formRef.value?.clearValidate()
  startFreshDraft('create')
  ElMessage.success('已清空当前新增内容及草稿')
}
const handleAdd=async()=>{editorTab.value='form';dialogTitle.value='新增标注项目';resetForm();annotationApi.resetAnnotationProjectIdempotency();nameManuallyEdited.value=false;await beginDraft('create');dialogVisible.value=true;await resetEditorScroll()}
const handleEdit=async(row,useProvidedDetail=false)=>{editorTab.value='form';const detail=useProvidedDetail?row:await loadDetail(row.id,true);if(!detail)return;dialogTitle.value=`项目编辑 · ${detail.orderNo}`;assignForm(detail);managerEditBaseline.value=JSON.parse(JSON.stringify(detail));await loadAssignmentCustomFields();dialogVisible.value=true;await resetEditorScroll();await beginDraft(`edit:${detail.id}`)}
const resetOrderNoForm=()=>{Object.assign(orderNoForm,{newOrderNo:'',reason:''});orderNoFormRef.value?.clearValidate()}
const normalizeOrderNoInput=()=>{orderNoForm.newOrderNo=normalizeAnnotationOrderNo(orderNoForm.newOrderNo)}
const openOrderNoDialog=()=>{resetOrderNoForm();orderNoDialogVisible.value=true}
const confirmOrderNoChange=async()=>{normalizeOrderNoInput();const valid=await orderNoFormRef.value?.validate().catch(()=>false);if(!valid)return;if(orderNoForm.newOrderNo===form.orderNo)return ElMessage.warning('新订单号不能与当前订单号相同');if (orderNoSubmitting.value) return
  orderNoSubmitting.value=true;try{const updated=await annotationApi.updateAnnotationProjectOrderNo(form.id,{newOrderNo:orderNoForm.newOrderNo,reason:orderNoForm.reason.trim(),expectedUpdatedAt:form.updatedAt||null});form.orderNo=updated.orderNo;form.emailSubjectPreview=updated.emailSubjectPreview||'';form.updatedAt=updated.updatedAt;dialogTitle.value=`项目编辑 · ${updated.orderNo}`;const row=tableData.value.find((item)=>item.id===updated.id);if(row)Object.assign(row,updated);detailCache[updated.id]=updated;orderNoDialogVisible.value=false;ElMessage.success('订单号已修改并记录审计')}catch(error){
        await orderNoFormRef.value?.applyServerErrors(error)
ElMessage.error(getLocalizedErrorMessage(error,'订单号修改失败'))}finally{orderNoSubmitting.value=false}}
const scrollEditorToTop=async()=>{await nextTick();if(await formRef.value?.locateFirstError?.())return;dialogBodyRef.value?.parentElement?.scrollTo({top:0,behavior:'smooth'})}
const handleSubmit=async(sendAfterSave=false,emergency=false,sendChat=false)=>{if(submitLocked)return;editorTab.value='form';await nextTick();submitLocked=true;const valid=await formRef.value?.validate().catch(()=>false);if(!valid){submitLocked=false;return}submitLoading.value=true;let projectSaved=false;try{if(!materialEditorRef.value?.validate()){await locateDialogFieldByLabel('项目资料');return}if(!taskImagesRef.value?.validate()){await locateDialogFieldByLabel('具体任务');ElMessage.warning('请等待截图上传完成或处理失败的截图');return}const payload={...buildPayload(),materialChanges:materialEditorRef.value.changes()};if(!form.id){const delivery=await creationDeliveryRef.value.request(form.projectName,'','creation');if(!delivery)return;payload.chatDelivery=delivery}if((form.id&&managerEditBaseline.value)||!form.id){const baseline=form.id?managerEditBaseline.value:{clientManagerId:localStorage.getItem('user_id')||'',roleAssignments:payload.roleAssignments};const changes=managerChanges(baseline,payload);if(changes.some(item=>item.requiresReason)){const reason=await managerReasonDialog.value.request({orderNo:form.orderNo,changes});if(reason===null)return;payload.managerChangeReason=reason}}const wasNew=!form.id;let saved=form.id?await annotationApi.updateAnnotationProject(form.id,payload):await annotationApi.createAnnotationProject({...payload,project_date_window_order_no:form.orderNo});projectSaved=true;if(wasNew)requireReport(saved);for(const id of Object.keys(detailCache))delete detailCache[id];materialEditorRef.value?.saved();form.id=saved.id;form.updatedAt=saved.updatedAt;delete detailCache[saved.id];if(saved?.id)detailCache[saved.id]=saved;ElMessage.success(`${wasNew?'标注项目已创建':'标注项目已更新'}${saved.autoCreatedChildCount?`，自动生成 ${saved.autoCreatedChildCount} 个子订单`:''}`);clearDraft();dialogVisible.value=false;if(sendChat||sendAfterSave)await sendConversation(saved?.id||form.id,emergency);await fetchData()}catch(error){
        await formRef.value?.applyServerErrors(error)
ElMessage.error(projectSaved?'项目已保存，但后续操作失败，请刷新列表确认。'+getLocalizedErrorMessage(error,''):getLocalizedErrorMessage(error,'保存失败'))}finally{submitLoading.value=false;submitLocked=false}}
const setProjectStatusSaving=(id,saving)=>{const next=new Set(projectStatusSavingIds.value);if(saving)next.add(id);else next.delete(id);projectStatusSavingIds.value=next}
const confirmStatusChange=async()=>{
  if(progressBusy.value)return
  const project=activeProgressProject.value;if(!project)return
  const targetStage=selectedProgressStageKey.value
  const progressOnly=Boolean(targetStage)||statusForm.value.projectStatus===project.projectStatus,selectedStatus=statusForm.value.projectStatus
  statusValidating.value=true
  try{
    if(!await statusFormRef.value?.validate().catch(()=>false))return
    const chatDelivery=await chooseProgressDelivery();if(!chatDelivery)return
    statusSubmitting.value=true;statusValidating.value=false;setProjectStatusSaving(project.id,true)
    const updated=await annotationApi.updateAnnotationProjectStatus(project.id,{
      ...statusForm.value,effectiveOn:statusForm.value.effectiveOn.replace(' ','T')+'+08:00',changeNote:statusForm.value.changeNote.trim(),progressOnly,chatDelivery,chatSources:progressDraftSource.value?.chatSources||[],
    })
    const row=tableData.value.find((item)=>item.id===project.id);if(row)Object.assign(row,updated)
    activeProgressProject.value=updated;detailCache[project.id]=updated;targetProgressRecordId.value='';entryTrack.value='project'
    projectEntryDrafts.clear('progress',progressOnly?selectedStatus:updated.projectStatus)
    if(progressOnly&&targetStage)selectedProgressStageKey.value=targetStage
    if(!progressOnly&&!projectEntryDrafts.hasDraft('progress'))projectEntryDrafts.setInitialProjectStatus(updated.projectStatus)
    await nextTick();statusFormRef.value?.clearValidate();ElMessage.success(progressOnly?'具体进度已添加':'项目状态已更新')
    try{
      const history=await annotationOpsApi.getStatusHistory(project.id)
      progressRows.value=Array.isArray(history)?history:[];statusHistoryCache[project.id]=progressRows.value
      await fetchData()
    }catch{ElMessage.warning('项目进度已保存，刷新失败，请重新打开记录')}
  }catch(error){statusValidating.value=true;statusSubmitting.value=false;await statusFormRef.value?.applyServerErrors(error);ElMessage.error(error?.detail||(progressOnly?'添加具体进度失败':'项目状态更新失败'))}
  finally{statusValidating.value=false;statusSubmitting.value=false;setProjectStatusSaving(project.id,false)}
}
const resetProgressDeleteDialog=()=>{progressDeleteTarget.value=null;progressDeleteForm.reason='';progressDeleteFormRef.value?.clearValidate()}
const onProgressRecordUpdated=async rows=>{const id=activeProgressProject.value?.id;if(!id)return;progressRows.value=Array.isArray(rows)?rows:[];statusHistoryCache[id]=progressRows.value;delete detailCache[id];await fetchData()}
const openProgressDeleteDialog=(row)=>{progressDeleteTarget.value=row;progressDeleteForm.reason='';progressDeleteVisible.value=true;nextTick(()=>progressDeleteFormRef.value?.clearValidate())}
const confirmProgressDelete=async()=>{
  const target=progressDeleteTarget.value,project=activeProgressProject.value
  if(!target||!project||progressBusy.value)return
  if(!await progressDeleteFormRef.value?.validate().catch(()=>false))return
  progressDeleteSubmitting.value=true
  try{
    const payload={reason:progressDeleteForm.reason.trim(),expectedUpdatedAt:target.updatedAt||null}
    if(target.track==='customer'){
      await annotationOpsApi.deleteCustomerProgress(target.id,payload)
      progressDeleteVisible.value=false
      await customerProgress.reload();await refreshCustomerProgressSummary()
    }else{
      const history=await annotationOpsApi.deleteStatusHistoryProgress(target.id,payload)
      progressRows.value=Array.isArray(history)?history:[];statusHistoryCache[project.id]=progressRows.value
      delete detailCache[project.id];progressDeleteVisible.value=false;await fetchData()
    }
    ElMessage.success('进度已删除，操作记录已留存')
  }catch(error){await progressDeleteFormRef.value?.applyServerErrors(error);ElMessage.error(getLocalizedErrorMessage(error,'进度删除失败'))}
  finally{progressDeleteSubmitting.value=false}
}

const setPrioritySaving=(id,saving)=>{const next=new Set(prioritySavingIds.value);if(saving)next.add(id);else next.delete(id);prioritySavingIds.value=next}
const updatePriority=async(row,priority)=>{if(!priority||priority===row.priority)return;setPrioritySaving(row.id,true);try{const updated=await annotationApi.updateAnnotationProjectPriority(row.id,priority);Object.assign(row,updated);detailCache[row.id]=updated;ElMessage.success('优先次序已更新');await handleOrderUpdated()}catch(error){ElMessage.error(error?.detail||'优先次序更新失败')}finally{setPrioritySaving(row.id,false)}}

const resetForm=()=>{Object.assign(form,emptyForm());assignmentCustomFields.value=[];nameManuallyEdited.value=false;formRef.value?.clearValidate();clearFieldSearch()}
const onEditorClosed=()=>{pauseDraft();resetForm()}
const closeMaterialEditor=(done)=>{if(submitLoading.value){ElMessage.warning('项目正在保存，请稍候');return}done()}


watch(()=>[form.clientShortName,[...form.projectTypes],form.languageItems.map((item)=>`${item.mode}:${item.sourceLanguageId}:${item.targetLanguageId}`).join('|')],()=>{clearTimeout(autoNameTimer);if(nameManuallyEdited.value||!dialogVisible.value)return;autoNameTimer=setTimeout(()=>{form.projectName=buildGeneratedProjectName()},300)},{deep:true})

const openStandaloneEditor=async()=>{try{if(props.editorOnly){if(props.editorProjectId)await handleEdit({id:props.editorProjectId})}else await handleAdd()}catch(error){ElMessage.error(error?.detail||error?.message||'打开项目编辑失败')}}
const createEditorReady=ref(false)
watch(()=>props.createRequest,()=>{if((props.createOnly||props.editorOnly)&&createEditorReady.value&&canWrite&&!dialogVisible.value)void openStandaloneEditor()})
onMounted(async()=>{if((props.createOnly||props.editorOnly)&&canWrite){createEditorReady.value=true;void openStandaloneEditor()}if(props.progressOnly){if(props.progressProjectId)await openProgress({id:props.progressProjectId});return}try{const capabilities=await annotationApi.getAnnotationListCapabilities();supportsGrandchildOrders.value=capabilities.grandchildOrders;supportsLanguageRegions.value=capabilities.languageRegions;supportsRegionFilters.value=capabilities.regionFilters}catch{supportsGrandchildOrders.value=false}finally{capabilitiesLoaded.value=true}parentFilterId.value=props.embedded?(props.childParentId||''):String(route.query.parentProjectId||'');if(props.orderScope==='child')void searchParentFilters();const editorReady=Promise.all([loadReferenceData(),loadAreas(),loadProjectCustomFields(),loadResourceRequestStatuses()]);if(props.createOnly||props.editorOnly){await editorReady;return}if(!props.embedded && !props.conversationPicker && route.query.projectId){await focusRouteProject(editorReady);return}await Promise.all([fetchData(),editorReady])})
watch(()=>[route.query.projectId,route.query.openEditor,route.query.openProgress,route.query.tab],([projectId,openEditor,openProgress,tab],[previousProjectId,previousOpenEditor,previousOpenProgress,previousTab])=>{if(!props.embedded&&!props.conversationPicker&&projectId&&(projectId!==previousProjectId||(openEditor==='1'&&previousOpenEditor!=='1')||(openProgress==='1'&&previousOpenProgress!=='1')||(tab==='chat'&&previousTab!=='chat')))void focusRouteProject()})
watch(()=>[route.query.parentProjectId,route.query.orderScope],([id])=>{if(props.embedded)return;parentFilterId.value=String(id||'');if(props.orderScope==='child'){void searchParentFilters();handleSearch()}})
async function syncChatProgress(event){
  const id=event.detail?.projectId;if(!id)return
  delete detailCache[id];delete statusHistoryCache[id]
  for(const row of tableData.value)if(row.childCount)delete detailCache[row.id]
  if(progressVisible.value&&activeProgressProject.value?.childCount){const parentId=activeProgressProject.value.id;delete detailCache[parentId];try{const fresh=await loadDetail(parentId);if(activeProgressProject.value?.id===parentId&&fresh)Object.assign(activeProgressProject.value,{childProgressCount:fresh.childProgressCount||0,childProgressKeys:fresh.childProgressKeys||[]})}catch{}}
  try{if(progressVisible.value&&activeProgressProject.value?.id===id){if(event.detail.track==='annotator')await annotatorProgressRef.value?.reload();else if(event.detail.track==='customer')await customerProgress.reload();else progressRows.value=await annotationOpsApi.getStatusHistory(id)}await fetchData()}catch{ /* 已保存的进度在下次打开或刷新时继续加载。 */ }
}
onMounted(()=>window.addEventListener('annotation-chat-progress-saved',syncChatProgress))
onBeforeUnmount(()=>window.removeEventListener('annotation-chat-progress-saved',syncChatProgress))
onBeforeUnmount(()=>{parentFilterController?.abort();clearTimeout(searchTimer);clearTimeout(autoNameTimer);requestController?.abort();languageReserveRequestId+=1})
useProjectStatusSync('annotation',tableData,{onChanged:()=>{if(!loading.value&&!dialogVisible.value)void fetchData()}})
watch(dialogVisible,visible=>{if(visible)chatAudience.value=[]})
</script>

<style scoped>
.language-item-card { width:100%; min-width:0; margin-bottom:12px; padding-bottom:4px; border-bottom:1px solid var(--el-border-color-lighter); }
.language-item-heading { display:block; margin-bottom:6px; font-size:13px; color:var(--el-text-color-secondary); }
@media(max-width:600px) { .language-item-card .language-row { flex-wrap:wrap; } .language-item-card .language-row > .el-select { min-width:140px; } }

/* 查询与分页固定在可视区域，长列表和展开的子订单只在表格内部滚动。 */
.annotation-card :deep(> .el-card__body) {
  container-type: inline-size;
}
.annotation-table {
  flex: 1 1 0;
  min-height: 0;
}
:deep(.workbench-target-row > td.el-table__cell) { background: var(--el-color-primary-light-9) !important; }
.client-autocomplete-field{width:100%}.client-autocomplete-hint{margin-top:4px;color:var(--el-text-color-secondary);font-size:12px;line-height:1.4}.client-suggestion{display:flex;flex-direction:column;min-width:0;padding:4px 0;line-height:1.45}.client-suggestion__meta{overflow:hidden;color:var(--el-text-color-secondary);font-size:12px;text-overflow:ellipsis;white-space:nowrap}
.status-timeline{padding-left:6px}.history-note{margin-left:8px;color:var(--el-text-color-secondary)}
.project-progress-link{height:auto;padding:0}
.annotation-progress-tabs{min-height:360px}.annotation-progress-tabs :deep(.el-tab-pane){padding-top:4px}
.progress-switch-label{font-weight:600;color:var(--el-text-color-primary)!important}.progress-track-switch{display:flex;align-items:center;gap:12px;margin-bottom:16px;flex-wrap:wrap}.progress-track-switch>span{font-size:12px;color:var(--el-text-color-secondary)}.customer-progress-summary-link{display:block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.progress-dialog-heading{display:flex;min-width:0;align-items:baseline;gap:16px;padding-right:36px}.progress-dialog-title{flex:none;color:var(--el-text-color-primary);font-size:18px;font-weight:600}.progress-dialog-project{display:flex;min-width:0;align-items:baseline;gap:10px;color:var(--el-text-color-secondary);font-size:12px}.progress-dialog-project__item{display:inline-flex;min-width:0;align-items:baseline;gap:5px;cursor:text;user-select:text}.progress-dialog-project__item--name{flex:1}.progress-dialog-project__label{flex:none;color:var(--el-text-color-placeholder)}.progress-dialog-project__order-no{color:var(--el-color-primary);font-variant-numeric:tabular-nums}.progress-dialog-project__name{min-width:0;overflow:hidden;color:var(--el-text-color-regular);font-weight:500;text-overflow:ellipsis;white-space:nowrap}.progress-dialog-project__separator{width:1px;height:12px;flex:none;background:var(--el-border-color)}.progress-entry-panel{padding:12px 14px 4px;border:1px solid var(--el-color-primary-light-7);border-radius:8px;background:var(--el-color-primary-light-9);scroll-margin-top:16px}.progress-entry-panel__header{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:10px}.progress-entry-panel__title{min-width:0;color:var(--el-text-color-primary);font-weight:600;white-space:nowrap}.progress-entry-panel__selection{color:var(--el-color-primary)}.progress-entry-mode{display:flex;flex:none;align-items:center;gap:8px}.progress-entry-mode__label{color:var(--el-text-color-secondary);font-size:12px}.progress-entry-form :deep(.el-form-item){margin-bottom:10px}.progress-entry-form :deep(.el-form-item__label){padding-right:10px}.progress-status-hint{width:100%;margin-top:3px;color:var(--el-text-color-secondary);font-size:11px;line-height:1.35}.progress-note-control{display:flex;width:100%;align-items:flex-end;gap:10px}.progress-note-control .el-textarea{min-width:0;flex:1}.progress-note-control .el-button{flex:none}.progress-timeline{padding:4px 0 0 8px}.progress-stage-item{padding-bottom:24px}.progress-stage-item.is-progress-target .progress-stage-heading{margin-left:-8px;padding-left:8px;border-radius:6px;background:var(--el-color-primary-light-9)}.progress-stage-dot{display:block;width:16px;height:16px;border:3px solid var(--el-color-primary-light-5);border-radius:50%;background:var(--el-color-primary)}.progress-stage-heading{padding:1px 0 10px;transition:background-color .15s ease}.progress-stage-title{display:flex;align-items:center;gap:8px;font-size:16px;line-height:1.5}.progress-stage-add{margin-left:auto}.progress-stage-meta,.progress-child-meta{display:flex;align-items:center;gap:8px;flex-wrap:wrap;color:var(--el-text-color-secondary);font-size:12px}.progress-stage-meta{margin-top:4px}.progress-child-list{margin:2px 0 0 10px;padding-left:20px;border-left:1px dashed var(--el-border-color)}.progress-child-item{position:relative;padding:8px 0 8px 8px;border-radius:6px;transition:background-color .2s ease,box-shadow .2s ease}.progress-child-item.is-progress-search-target{margin-left:-8px;padding-left:16px;background:var(--el-color-warning-light-9);box-shadow:inset 3px 0 0 var(--el-color-warning)}.progress-child-dot{position:absolute;top:15px;left:-25px;width:8px;height:8px;border:2px solid var(--el-color-primary-light-5);border-radius:50%;background:#fff}.progress-child-note{color:var(--el-text-color-primary);line-height:1.6;white-space:pre-wrap;word-break:break-word}.progress-child-meta{margin-top:5px}.progress-stage-empty{margin:2px 0 0 18px;color:var(--el-text-color-placeholder);font-size:12px}
.progress-child-delete{margin-left:auto}.progress-delete-preview{margin-top:14px;padding:10px 12px;border:1px solid var(--el-border-color-lighter);border-radius:6px;background:var(--el-fill-color-light)}.progress-delete-preview__meta{color:var(--el-text-color-secondary);font-size:12px}.progress-delete-preview__note{margin-top:6px;max-height:120px;overflow-y:auto;color:var(--el-text-color-primary);line-height:1.6;white-space:pre-wrap;word-break:break-word}.progress-delete-form{margin-top:18px}
.progress-chat-source{margin:-2px 0 10px;padding:7px 10px;border:1px solid var(--el-color-primary-light-7);border-radius:6px;color:var(--el-color-primary-dark-2);background:rgba(255,255,255,.72);font-size:12px;line-height:1.5}
.inline-manager-select{width:100%}.order-no-field{display:flex;width:100%;align-items:center;gap:8px}.order-no-field>:first-child{min-width:0;flex:1}.order-no-change-form{margin-top:18px}
.annotation-row-actions{display:inline-grid;grid-template-columns:16px 56px;align-items:center;justify-content:center;gap:4px;width:78px;white-space:nowrap}
.arrangement-status-slot{display:inline-flex;align-items:center;justify-content:center;width:16px;height:24px}
.arrangement-included-indicator{color:var(--el-color-success);font-size:16px}
.card-header,.advanced-header,.section-title-row,.language-row,.repeat-title,.order-cell{display:flex;align-items:center}.card-header,.advanced-header,.section-title-row,.repeat-title{justify-content:space-between}.order-cell{min-width:0;gap:4px}.order-cell :deep(.el-popover__reference-wrapper){flex:1;min-width:0}.order-no-link{display:block;width:100%;height:auto;min-width:0;padding:0;overflow:hidden;text-align:left;text-overflow:ellipsis;white-space:nowrap}.filter-count{display:inline-flex;min-width:18px;height:18px;margin-left:5px;padding:0 5px;align-items:center;justify-content:center;border-radius:9px;color:#fff;background:var(--el-color-primary);font-size:11px}.advanced-panel{max-height:min(560px,calc(100vh - 120px));overflow-y:auto}.advanced-header{margin-bottom:12px;font-weight:600}.section-title-row{margin-bottom:12px}.section-title-row h3{margin:0}.section-title-row--compact{margin-top:4px}.inline-section-label{color:var(--el-text-color-primary);font-size:14px;font-weight:600}.language-row{gap:10px;margin-bottom:10px}.direction-arrow{color:var(--el-color-primary);font-size:20px;font-weight:700}.new-tag{float:right;margin-left:8px}.price-card{margin-bottom:12px;padding:12px 12px 0;border:1px solid var(--el-border-color-lighter);border-radius:6px;background:var(--el-fill-color-light)}.repeat-title{margin-bottom:8px;font-weight:600}.pre-wrap{white-space:pre-wrap;word-break:break-word}.price-detail-list>div+div{margin-top:4px}.assignee-detail-item+.assignee-detail-item{margin-top:8px;padding-top:8px;border-top:1px dashed var(--el-border-color-lighter)}.assignee-detail-item .el-tag{margin-left:8px}.detail-secondary{color:var(--el-text-color-secondary);font-size:12px}.assignee-detail-item>.detail-secondary{display:flex;gap:16px;margin-top:4px}.client-source-tip{margin:-4px 0 16px}.project-name-cell{display:block;white-space:normal;word-break:break-word;line-height:1.5}.compact-datetime{display:inline-block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;cursor:help}.action-buttons{display:inline-flex;align-items:center;flex-wrap:nowrap;white-space:nowrap}.status-switch-tag.el-tag{display:inline-flex;align-items:center;gap:4px;flex-wrap:nowrap;max-width:100%;cursor:pointer;user-select:none;vertical-align:middle;transition:opacity .15s ease}.status-switch-tag :deep(.el-tag__content){display:inline-flex;align-items:center;gap:4px;flex-wrap:nowrap;white-space:nowrap;line-height:1}.status-switch-text{line-height:1}.status-switch-caret{width:10px;height:10px;flex-shrink:0;margin:0;font-size:10px}.status-switch-tag:hover{opacity:.85}.status-switch-tag.is-updating{pointer-events:none;opacity:.55}.status-option-row{display:inline-flex;align-items:center;gap:8px;width:100%}.status-current-icon{color:var(--el-color-primary)}.subject-preview-field{width:100%;min-width:0}.subject-preview-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:8px;color:var(--el-text-color-secondary);font-size:12px;line-height:1.5}.subject-preview-toolbar .el-button{flex:none}.soft-action-button{--el-button-bg-color:var(--el-color-primary-light-9);--el-button-border-color:var(--el-color-primary-light-7);--el-button-text-color:var(--el-color-primary-dark-2);--el-button-hover-bg-color:var(--el-color-primary-light-8);--el-button-hover-border-color:var(--el-color-primary-light-5);--el-button-hover-text-color:var(--el-color-primary);flex:none;font-weight:500}
.annotation-language-form-item :deep(.el-form-item__content),.annotation-language-panel{width:100%}.annotation-language-panel .section-title-row h3{font-size:15px}
.annotation-language-reserve-cell{display:flex;align-items:baseline;flex-wrap:wrap;line-height:1.45}.language-item-separator{color:var(--el-text-color-secondary)}
.progress-entry-actions{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:2px 0 10px}
.progress-entry-actions>.el-button{margin-left:auto;flex:none}
.progress-draft-indicator{display:inline-block;margin-left:6px;font-size:10px;opacity:.8}
.progress-current-status{color:var(--el-text-color-secondary);font-size:12px}
@media(max-width:768px){.progress-entry-actions .progress-entry-mode{flex-wrap:wrap;justify-content:flex-start;gap:8px}.progress-entry-actions>.el-button{align-self:flex-end}}
@media(max-width:768px){.annotation-table :deep(.el-table-fixed-column--left),.annotation-table :deep(.el-table-fixed-column--right){position:static!important;z-index:auto!important;right:auto!important;left:auto!important}.progress-dialog-heading{align-items:flex-start;flex-direction:column;gap:5px}.progress-dialog-project{width:100%;align-items:flex-start;flex-direction:column;gap:3px}.progress-dialog-project__separator{display:none}.progress-dialog-project__name{white-space:normal;word-break:break-word}.progress-entry-panel__header{align-items:flex-start;flex-direction:column}.progress-entry-mode{width:100%;justify-content:space-between}.progress-note-control{align-items:stretch;flex-direction:column}.progress-note-control .el-button{align-self:flex-end}}

/* 与笔译列表一致：序号下方放置展开按钮，原生展开列仅承载展开内容。 */
.annotation-index-cell { display: inline-flex; flex-direction: column; align-items: center; justify-content: center; min-height: 40px; line-height: 20px; }
.annotation-table :deep(.annotation-expand-column) { padding: 0 !important; border-right: 0 !important; }
.annotation-table :deep(.annotation-expand-column .cell) { display: none; padding: 0; }

/* 编号独占首行，辅助入口在第二行；避免按钮相互挤压导致编号逐字换行。 */
.annotation-table.project-detail-list-table .order-cell { display: flex; flex-direction: column; align-items: stretch; gap: 4px; }
.annotation-table.project-detail-list-table .order-no-link { display: block; width: 100%; overflow: hidden; overflow-wrap: normal; white-space: nowrap; text-overflow: ellipsis; height: 20px; min-height: 20px; line-height: 20px; }
.order-cell-secondary { display: flex; align-items: center; gap: 6px; }
.order-cell-secondary .annotation-copy-path { width: 22px; min-width: 22px; }
.order-cell-secondary .el-button { margin-left: 0; height: 24px; min-height: 24px; padding: 0; font-size: 12px; }
.annotation-language-summary { min-height: 24px; display: flex; width: 100%; min-width: 0; height: auto; justify-content: flex-start; padding: 0; }
.annotation-language-summary :deep(>span) { display: flex; width: 100%; min-width: 0; align-items: center; gap: 5px; }
.annotation-language-primary { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.annotation-language-count { flex-shrink: 0; padding: 0 5px; border-radius: 8px; background: var(--el-color-primary-light-9); line-height: 18px; font-size: 12px; }
.annotation-language-list { max-height: min(400px, calc(100vh - 160px)); overflow-y: auto; }
.annotation-language-list-item + .annotation-language-list-item { margin-top: 10px; }
.card-header { flex-wrap: wrap; gap: 12px; }
.header-actions { flex-wrap: wrap; justify-content: flex-end; }
.header-actions > .el-button { margin-left: 0; }
</style>

<style>
.annotation-languages-popover,.annotation-advanced-popover,.annotation-detail-popover,.annotation-client-popover,.annotation-language-reserve-popover{max-width:calc(100vw - 32px)!important}.annotation-advanced-popover{max-height:calc(100vh - 32px);overflow:hidden}.annotation-advanced-popover .advanced-panel{max-height:calc(100vh - 64px);overflow-y:auto}.annotation-detail-popover{display:flex;max-height:calc(100vh - 32px);flex-direction:column;overflow:hidden}.annotation-detail-popover .detail-content{flex:1;min-height:0;overflow-y:auto}.annotation-detail-popover .el-descriptions__content,.annotation-client-popover .el-descriptions__content,.annotation-language-reserve-popover .el-descriptions__content{white-space:normal;word-break:break-word}.annotation-progress-dialog{display:flex;max-height:90vh;flex-direction:column;overflow:hidden}.annotation-progress-dialog .el-dialog__header,.annotation-progress-dialog .el-dialog__footer{flex:none}.annotation-progress-dialog .el-dialog__body{flex:1;min-height:0;overflow-y:auto}.annotation-progress-dialog .el-dialog__footer{border-top:1px solid var(--el-border-color-lighter);background:var(--el-fill-color-light);box-shadow:0 -3px 10px rgba(0,0,0,.04)}.annotation-editor-dialog{display:flex;max-height:90vh;flex-direction:column;overflow:hidden}.annotation-editor-dialog .el-dialog__header,.annotation-editor-dialog .el-dialog__footer{flex:0 0 auto}.annotation-editor-dialog .el-dialog__body{flex:1;min-height:0;overflow-y:auto;padding-top:12px}.annotation-editor-dialog .el-dialog__footer{border-top:1px solid var(--el-border-color-lighter);background:var(--el-fill-color-light);box-shadow:0 -3px 10px rgba(0,0,0,.04)}
</style>

<style scoped>
.order-cell-progress-read{display:flex;justify-content:flex-start;min-height:0;margin-top:4px;margin-bottom:-9.5px}
.order-cell-progress-read :deep(.child-progress-notice){font-size:8px;line-height:12px;height:12px;min-height:12px}

/* 手机端：订单卡片在表格区域滚动，标题栏与查询栏纵向排布。 */
@media (max-width: 768px) {
  .annotation-card { height: auto; min-height: 0; }
  .annotation-card :deep(> .el-card__header) { padding: 8px 10px; }
  .annotation-card :deep(> .el-card__body) { padding: 8px 10px; }
  .annotation-card :deep(> .el-card__body > .search-form) { padding: 8px; }
  .annotation-card .card-header { align-items: flex-start; gap: 8px; }
  .annotation-card .card-header > span { flex: 1 0 100%; font-size: 16px; font-weight: 600; }
  .annotation-card .header-actions { justify-content: flex-start; gap: 6px; width: 100%; }
  .annotation-card .header-actions :deep(.el-button) { padding: 5px 9px; font-size: 12px; }
  .annotation-card .project-list-search-form { flex-direction: column; align-items: stretch; gap: 8px; }
  .annotation-card .project-list-primary-filters { flex: none; flex-direction: column; gap: 8px; width: 100%; }
  .annotation-card .project-list-primary-filters > .el-form-item { flex: none; }
  .annotation-card .project-list-keyword-filter,
  .annotation-card .project-list-status-filter,
  .annotation-card .project-list-parent-filter { width: 100%; max-width: 100%; margin-right: 0; }
  .annotation-card .project-list-keyword-filter :deep(.el-form-item__content) { flex: 1; min-width: 0; }
  .annotation-card .project-list-search-actions { width: 100%; margin-right: 0; }
  .annotation-card .project-list-search-actions :deep(.el-form-item__content) { flex-wrap: wrap; gap: 6px; }
  .annotation-card .annotation-table { flex: none; min-height: 0; margin-top: 8px; }
  .annotation-card :deep(> .el-card__body > .pagination) { justify-content: center; margin-top: 12px; }
  .annotation-card :deep(.order-cell) { flex-direction: column; align-items: stretch; gap: 4px; }
  .annotation-card :deep(.order-no-link) { height: 22px; line-height: 22px; font-size: 15px; font-weight: 600; }
  .annotation-card :deep(.annotation-row-actions) { width: auto; grid-template-columns: 16px auto; }
}
</style>

<style scoped>.unified-progress-note-label{display:flex;flex-direction:column;gap:6px}</style>

<style>.basic-project-help-dialog.el-dialog{display:flex;flex-direction:column;height:min(820px,90vh);max-height:90vh;overflow:hidden}.basic-project-help-dialog>.el-dialog__body{display:flex;flex:1;min-height:0;overflow:hidden}.basic-project-help-dialog>.el-dialog__body>.project-operation-help{flex:1;min-width:0}.basic-project-help-dialog>.el-dialog__header,.basic-project-help-dialog>.el-dialog__footer{flex:none}</style>
