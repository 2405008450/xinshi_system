<template>
  <el-card class="common-page-card interpretation-card compact-list-card" :class="{'viewport-list-card':!props.embedded}">
    <template #header>
      <div class="card-header">
        <span>口译项目管理</span>
        <div class="header-actions">
          <el-button v-if="!deleteMode" @click="interpretationSettingsVisible=true">口译设置</el-button>
          <el-button v-if="!deleteMode" @click="statisticsVisible=true">数据统计</el-button>
          <ProjectExportMenu v-if="!deleteMode" module="interpretation" :build-filters="buildFilters" />
          <TableColumnSettings settings-key="interpretation-projects"
            v-model="visibleColumnKeys"
            :columns="tableColumns"
            :column-count="2"
            hint="序号和操作列固定显示；订单号属于可配置业务字段。"
            @reset="resetColumns"
          />
          <BatchDeleteToolbar
            v-if="canWrite"
            :active="deleteMode"
            :selected-count="selectedRows.length"
            :loading="deleting"
            @enter="enterDeleteMode"
            @exit="exitDeleteMode"
            @confirm="confirmBatchDelete"
          />
          <el-button v-if="canWrite && !deleteMode" type="primary" @click="handleAdd">新增口译项目</el-button>
        </div>
      </div>
    </template>

    <el-alert v-if="talentToAdd" :title="`待加入译员：${translatorOptionLabel(talentToAdd)}。搜索项目后点击编辑，将带入译员安排；保存后生效。`" type="info" :closable="false" show-icon />
    <AppForm data-auto-draft="off" :inline="true" :model="searchForm" class="search-form project-list-search-form">
      <div class="project-list-primary-filters">
        <el-form-item label="关键词" class="project-list-keyword-filter">
          <el-input
            v-model="searchForm.keyword"
            placeholder="订单号、项目名称、客户名称或客户单号"
            clearable
            @input="handleTextSearch"
            @keyup.enter="handleSearch"
          />
        </el-form-item>
        <el-form-item label="项目状态" class="project-list-status-filter">
          <ListFilterSelect v-model="searchForm.projectStatus" collapse-tags :max-collapse-tags="1" clearable placeholder="全部" @change="handleSearch">
            <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </ListFilterSelect>
        </el-form-item>
      </div>
      <el-form-item class="project-list-search-actions">
        <el-button type="primary" @click="handleSearch">查询</el-button>
        <el-button @click="resetSearch">重置</el-button>
        <AdvancedFilterPopover
          v-model:visible="advancedVisible"
          :count="advancedCount"
          popper-class="interpretation-advanced-popover"
          @clear="clearAdvanced"
          @reset="resetSearch"
        >
          <CompactFilterGrid
            :fields="interpretationAdvancedFilterFields"
            :model="searchForm"
            @update="updateConfiguredFilter"
            @text-input="handleConfiguredTextInput"
            @change="handleSearch"
            @enter="handleSearch"
          />
        </AdvancedFilterPopover>
      </el-form-item>
    </AppForm>

    <div class="list-table-region" :class="{'viewport-list-table':!props.embedded}">
    <el-table :height="props.embedded ? undefined : '100%'" ref="projectTableRef" :data="tableData" v-loading="loading" row-key="id" :row-class-name="projectRowClass" border class="interpretation-table project-detail-list-table" @selection-change="handleDeleteSelectionChange">
<OrderedTableColumns settings-key="interpretation-projects">
      <el-table-column v-if="deleteMode" type="selection" width="48" fixed="left" />
      <el-table-column label="序号" :width="PROJECT_LIST_COLUMN_WIDTHS.index" align="center" fixed="left">
        <template #default="{ $index }">{{ (pagination.page - 1) * pagination.limit + $index + 1 }}</template>
      </el-table-column>
      <el-table-column column-key="orderNo" v-if="isVisible('orderNo')" label="订单号" :width="PROJECT_LIST_COLUMN_WIDTHS.orderNo" fixed="left">
        <template #header>
          <ConfiguredColumnHeaderFilter :definition="headerFilterDefinition('orderNo')" :model-value="searchForm.orderNo" @update:model-value="searchForm.orderNo = $event" @text-input="handleConfiguredTextInput" @change="handleSearch" @enter="handleSearch" @clear="handleSearch">
            <template #label><ClickableColumnHeader label="订单号" hint="点击订单号查看口译项目管理" /></template>
          </ConfiguredColumnHeaderFilter>
        </template>
        <template #default="{ row }">
          <div class="order-cell">
            <el-popover
              trigger="click"
              placement="left"
              :width="760"
              title="口译项目管理"
              popper-class="interpretation-detail-popover"
              @show="loadDetail(row.id)"
              @hide="cancelInlineDetailEdit"
            >
              <template #reference>
                <el-button type="primary" link class="order-no-link business-clickable-cell" :title="row.orderNo" @click.stop>{{ row.orderNo }}</el-button>
              </template>
              <InterpretationProjectDetailContent :row="detailRow(row)" :editable="canWrite && !deleteMode" :loading="detailLoadingId === row.id" :save-field="(field, value) => saveDetailTextField(row, field, value)" @conflict="loadDetail(row.id, true)" />
            </el-popover>
            <PathActionButtons @open="openProjectPath(row)" @copy="copyProjectPath(row)" />
          </div>
        </template>
      </el-table-column>
      <el-table-column
        v-for="column in visibleTableColumns"
        :key="column.key"
        :prop="column.key"
        :label="column.label"
        show-sub-client
        :width="column.width"
        :min-width="column.minWidth"
        :show-overflow-tooltip="!['projectName', 'projectStatus', 'currentClientManager', 'taskDescription'].includes(column.key)"
      >
        <template #header>
          <ConfiguredColumnHeaderFilter v-if="headerFilterDefinition(column.key)" :definition="headerFilterDefinition(column.key)" :model-value="searchForm[headerFilterDefinition(column.key).key]" @update:model-value="searchForm[headerFilterDefinition(column.key).key] = $event" @text-input="handleConfiguredTextInput" @change="handleSearch" @enter="handleSearch" @clear="handleSearch">
            <template #label><ClickableColumnHeader v-if="column.clickHint" :label="column.label" :hint="column.clickHint" /><span v-else>{{ column.label }}</span></template>
          </ConfiguredColumnHeaderFilter>
          <template v-else><ClickableColumnHeader v-if="column.clickHint" :label="column.label" :hint="column.clickHint" /><span v-else>{{ column.label }}</span></template>
        </template>
        <template #default="{ row }">
          <ProjectClientManagerCell
            v-if="column.key === 'currentClientManager'"
            :row="row" project-type="interpretation"
            :editable="canWrite && !deleteMode"
            @saved="updated => onManagerSaved(row, updated)"
          />
          <el-button
            v-else-if="column.key === 'projectStatus'"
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
              <span class="status-switch-text">{{ statusLabel(row.projectStatus,row.assignedInterpreterCount ?? row.interpreterAssignments?.length) }}</span>
              <el-icon class="status-switch-caret"><EditPen /></el-icon>
            </el-tag>
          </el-button>
          <ProjectTaskPopover v-else-if="column.key==='taskDescription'" :row="row" module="interpretation"
            :editable="canWrite&&!deleteMode" @saved="updated=>onTaskSaved(row,updated)" />
          <el-popover
            v-else-if="column.key === 'clientShortName' && row.clientShortName"
            trigger="click"
            placement="left"
            :width="420"
            title="客户关联信息"
            popper-class="interpretation-client-popover"
          >
            <template #reference>
              <el-button type="primary" link class="business-clickable-cell" @click.stop>{{ row.parentClientShortName || row.clientShortName }}</el-button>
            </template>
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="子客户/联系人">{{ textValue(row.subClientContact) }}</el-descriptions-item>
              <el-descriptions-item label="客户单号/项目标识">{{ textValue(row.customerOrderNo) }}</el-descriptions-item>
            </el-descriptions>
          </el-popover>
          <template v-else-if="column.key === 'assignedInterpretersDisplay'">
            <el-button v-if="canWrite && !deleteMode" type="primary" link class="business-clickable-cell" @click.stop="handleEdit(row, false, 'interpreters')">{{ assignedInterpreterNames(row) }}</el-button>
            <span v-else>{{ assignedInterpreterNames(row) }}</span>
          </template>
          <el-button v-else-if="column.key === 'projectName'" type="primary" link class="project-name-ellipsis" :title="textValue(row.projectName)" @click.stop="openProgress(row)">{{ textValue(row.projectName) }}</el-button>
          <span v-else>{{ tableCellText(row, column.key) }}</span>
        </template>
      </el-table-column>
      <el-table-column v-if="!deleteMode" label="操作" :width="PROJECT_LIST_COLUMN_WIDTHS.actions" fixed="right" align="center">
        <template #default="{ row }">
          <ProjectListRowActions
            :editable="canWrite" :show-start-request="canWrite" :conversation-project="{module:'interpretation',id:row.id}"
            :start-request-label="resourceRequestActionLabel(row.id)"
            @edit="handleEdit(row)"
            @start-request="startResourceRequest(row)"
          />
        </template>
      </el-table-column>
    </OrderedTableColumns>
</el-table>
    </div>

    <el-pagination
      v-model:current-page="pagination.page"
      v-model:page-size="pagination.limit"
      :total="pagination.total"
      :page-sizes="[10, 20, 50]"
      layout="total, sizes, prev, pager, next, jumper"
      class="pagination"
      @size-change="handlePageSizeChange"
      @current-change="handlePageChange"
    />

    <PartialCancellationReasonDialog data-auto-draft="off" ref="partialCancellationRef"/>
    <DraggableFormDialog v-model="progressVisible" width="min(760px, calc(100vw - 32px))" top="5vh" class="interpretation-progress-dialog" @closed="resetProgressDialog">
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
      <section v-if="canWrite" ref="progressEntryPanelRef" class="progress-entry-panel">
        <div class="progress-entry-panel__header">
          <div class="progress-entry-panel__title">
            项目进度
            <span v-if="statusForm.projectStatus" class="progress-entry-panel__selection">· {{ statusLabel(statusForm.projectStatus) }}</span>
          </div>
          <div class="progress-entry-mode">
            <span class="progress-entry-mode__label">记录类型</span>
            <el-radio-group v-model="statusEntryMode" :disabled="statusSubmitting" size="small" @change="handleStatusEntryModeChange">
              <el-radio-button value="progress">补充进度</el-radio-button>
              <el-radio-button value="status">切换状态</el-radio-button>
            </el-radio-group>
          </div>
        </div>
        <AppForm ref="statusFormRef" :model="statusForm" :rules="statusRules" :disabled="statusSubmitting" label-width="76px" size="small" class="progress-entry-form">
          <el-row :gutter="14">
            <el-col :xs="24" :sm="12">
              <el-form-item label="项目状态" prop="projectStatus">
                <el-select v-model="statusForm.projectStatus" :loading="statusEntryMode === 'progress' && progressLoading" style="width:100%" @change="handleProgressStatusSelect">
                  <el-option v-for="item in availableEntryStatusOptions" :key="item.value" :label="item.label" :value="item.value"  />
                </el-select>
                <div v-if="selectedProgressStageKey" class="progress-status-hint">正在补充所选流程节点，不改变当前状态；重新选择下拉状态可切换状态。</div>
                <div v-else class="progress-status-hint">状态不变时追加进度，选择新状态时一并更新项目状态。</div>
              </el-form-item>
            </el-col>
            <el-col :xs="24" :sm="12">
              <el-form-item label="节点时间" prop="effectiveOn">
                <el-date-picker v-model="statusForm.effectiveOn" type="datetime" format="YYYY-MM-DD HH:mm" value-format="YYYY-MM-DD HH:mm:ss" style="width:100%" :show-now="true" :show-confirm="true" :show-footer="true" />
              </el-form-item>
            </el-col>
          </el-row>
          <el-form-item label="进度/说明" prop="changeNote" class="progress-note-item">
            <div class="progress-note-control">
              <el-input ref="progressNoteInputRef" v-model="statusForm.changeNote" :disabled="statusSubmitting" type="textarea" :autosize="{ minRows: 2, maxRows: 4 }" :maxlength="statusEntryMode === 'progress' ? 10000 : 500" show-word-limit :placeholder="statusEntryMode === 'progress' ? '填写该时间节点的具体进展' : '填写本次项目状态变化的原因或说明'" />
            </div>
          </el-form-item>
        </AppForm>
      </section>
      <el-divider content-position="left">项目进度记录</el-divider>
      <el-timeline v-loading="progressLoading" class="progress-timeline progress-timeline--grouped">
        <el-timeline-item v-for="group in progressGroups" :key="group.key" placement="top" class="progress-stage-item" :class="{ 'is-progress-target': selectedProgressStageKey === group.key }">
          <template #dot><span class="progress-stage-dot" /></template>
          <div class="progress-stage-heading">
            <div class="progress-stage-title">
              <b>{{ statusLabel(group.status) }}</b>
              <el-tag v-if="group.isCurrent" size="small" type="primary" effect="plain">当前状态</el-tag>
              <el-button v-if="canWrite" type="primary" link size="small" class="progress-stage-add" @click="selectProgressStage(group)">补充进度</el-button>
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
            <div v-for="child in group.children" :key="child.key" class="progress-child-item">
              <span class="progress-child-dot" />
              <div class="progress-child-content">
                <div class="progress-child-note"><ScreenshotText :text="child.changeNote" /></div>
                <div class="progress-child-meta">
                  <span>{{ formatDateTime(child.effectiveOn) }}</span>
                  <span>{{ child.changedByName || '系统' }}</span>
                  <el-tag size="small" effect="plain">{{ child.kind === 'status-note' ? '变更说明' : '具体进度' }}</el-tag>
                </div>
              </div>
            </div>
          </div>
          <div v-else class="progress-stage-empty">暂无具体进度</div>
        </el-timeline-item>
      </el-timeline>
      <el-empty v-if="!progressLoading && !progressGroups.length" description="暂无项目进度记录" :image-size="80" />
      <template #footer><el-button :disabled="statusSubmitting" @click="progressVisible = false">关闭</el-button><el-button v-if="canWrite" type="primary" :loading="statusSubmitting" @click="confirmStatusChange">{{ statusEntryMode === 'progress' ? '添加具体进度' : '确认切换状态' }}</el-button></template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="dialogVisible"
      class="interpretation-editor-dialog"
      width="min(1080px, calc(100vw - 32px))"
      top="5vh"
      @closed="onEditorClosed"
    >
      <template #header>
        <DialogFieldSearchHeader
          ref="fieldSearchRef"
          v-model="fieldSearchKeyword"
          :title="dialogTitle"
          :fetch-suggestions="fetchFieldSuggestions"
          @select="locateDialogField"
          @clear="clearFieldSearch"
        ><template #tools><ProjectDateAdjustment kind="interpretation" :model="form" :disabled="!canWrite || submitLoading" @adjusted="form.id && fetchData()" /><ProjectConsultationLinkBar v-if="form.id" project-type="interpretation" :project-id="form.id" @linked="fetchData()" @unlinked="fetchData()" /></template></DialogFieldSearchHeader>
      </template>
      <template #header-meta><el-button link @click="formRef?.openNumberHistory()">编号删除记录</el-button></template>
      <div ref="dialogBodyRef" class="editor-body unified-editor-body">
        <AppForm :show-number-actions="false" number-scope="interpretation" number-field="orderNo" :number-date="form.projectDate || undefined" :number-active="dialogVisible && !form.id"  ref="formRef" :model="form" :rules="rules" label-width="120px">
          <el-tabs v-model="editorTab">
            <el-tab-pane label="项目信息" name="project">
              <div class="interpretation-tab-actions"><el-button v-if="canWrite" type="warning" plain :disabled="submitLoading || contractBusy || tabClearing" @click="clearEditorTab('project')">清空项目信息</el-button></div>
          <section class="form-section unified-form-section interpretation-key-fields unified-key-fields">
            <div class="interpretation-key-fields__header unified-section-header">
              <div><h3>关键必填信息</h3><p>请优先完成以下内容，再补充其余项目资料。</p></div>
              <el-tag type="danger" effect="plain">请完成必填项</el-tag>
            </div>
            <el-row :gutter="16">
              <el-col :xs="24">
                <el-form-item label="项目名称" prop="projectName">
                  <GeneratedProjectNameInput
                    v-model="form.projectName"
                    hint="填齐后，按「预定时间 + 城市 + 口译方向 + 项目子类型 + 项目」生成。"
                    :loading="nameLoading"
                    @manual-input="handleProjectNameInput"
                    @regenerate="generateProjectName"
                  />
                </el-form-item>
              </el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12">
                <el-form-item label="项目子类型" prop="projectTypes" data-dialog-field-search-aliases="项目类型">
                  <div class="interpretation-type-field">
                    <el-select v-model="form.projectTypes" multiple clearable collapse-tags collapse-tags-tooltip style="flex: 1; min-width: 0">
                      <el-option v-if="form.projectTypes.includes('escort')" label="陪同口译（历史类型）" value="escort" disabled />
                      <el-option v-for="item in projectTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
                    </el-select>
                    <InterpretationTypeHelp />
                  </div>
                </el-form-item>
              </el-col>
            </el-row>
            <el-row :gutter="16" class="project-client-identity-row"><el-col :xs="24" :md="8"><el-form-item label="客户简称" show-sub-client prop="clientShortName" data-field-key="clientShortName">
                  <div class="client-autocomplete-field">
                    <ExistingClientAutocomplete
                      v-model="form.clientShortName"
                      :fetch-suggestions="fetchClientSuggestions"
                      value-key="client_short_name"
                      clearable
                      :debounce="300"
                      :trigger-on-focus="true"
                      style="width: 100%"
                      @select="handleClientSelect"
                      @input="handleClientShortNameInput"
                      @clear="clearSelectedClient"
                    >
                      <template #default="{ item }">
                        <div class="client-suggestion">
                          <span>{{ item.client_short_name }} <el-tag v-if="item.sub_client_id" size="small" type="warning">子客户</el-tag></span>
                          <span class="client-suggestion__meta">{{ item.client_code }} · {{ item.client_name }}{{ item.parent_client_short_name ? ` · 归属 ${item.parent_client_short_name}` : '' }}</span>
                        </div>
                      </template>
                    </ExistingClientAutocomplete>
                  </div>
                <ClientNameGuidance />
</el-form-item></el-col><el-col :xs="24" :md="8"><el-form-item label="客户全称" prop="clientFullName"><ClientFullNameInput existing-only v-model="form.clientFullName" :client-id="form.clientId" include-sub-clients @select="handleClientSelect" /></el-form-item></el-col></el-row>
            <ProjectSubClientFields :project="form" @change="values=>Object.assign(form,values)" :active="dialogVisible" />
            <ProjectClientContactFields :active="dialogVisible" v-model:contact-job-title="form.clientContactJobTitle" v-model:contact-department="form.clientContactDepartment" v-model:contact-company="form.clientContactCompany" :client-id="form.clientId" :sub-client-id="form.secondSubClientId || form.subClientId" v-model:contact-name="form.contactName" v-model:contact-method="form.clientContactMethod" v-model:contact-description="form.clientContactDescription" v-model:contact-version="form.clientContactVersion" v-model:contacts-visible="form.clientContactsVisible" />
            <el-form-item label="领域/行业/产品" prop="interpretationDomain" data-dialog-field-search-aliases="口译领域 领域 行业 产品"><el-input v-model="form.interpretationDomain" type="textarea" :autosize="{minRows:1,maxRows:4}" placeholder="请输入领域/行业/产品，如商务、医疗、法律等" /></el-form-item>
            <el-form-item label="项目路径" prop="filePath"><PathInput v-model="form.filePath" placeholder="请输入项目路径" @open="openPathValue(form.filePath)" @copy="copyPathValue(form.filePath)" /></el-form-item>
            <div class="interpretation-task-remarks">
              <div class="interpretation-project-notes">
                <el-form-item label="工作内容" prop="taskDescription" label-position="top" label-width="auto">
                <el-input v-model="form.taskDescription" type="textarea" :autosize="{ minRows: 3, maxRows: 5 }" placeholder="请输入工作内容，可填写详细的工作内容和要求" resize="vertical" />
              </el-form-item>
                <el-form-item label="客户要求" prop="interpreterSpecialRequirements" label-position="top" label-width="auto">
                <el-input v-model="form.interpreterSpecialRequirements" type="textarea" :autosize="{ minRows: 3, maxRows: 5 }" placeholder="请输入客户要求（选填）" resize="vertical" />
              </el-form-item>
                <el-form-item label="补充说明" prop="remarks" label-position="top" label-width="auto">
                <ProjectSupplementInput v-model="form.remarks" :autosize="{ minRows: 3, maxRows: 5 }" placeholder="请输入补充说明（选填）" resize="vertical" />
              </el-form-item>
                <ProjectCustomerRequirements class="interpretation-requirement-actions" module="interpretation" :project="form" @apply="values => Object.assign(form, values)" />
              </div>
              <el-form-item class="demand-release-field" label="需求发布" prop="socialPostRequest" label-position="top" label-width="auto">
                <div class="demand-release-editor">
                  <el-input v-model="form.socialPostRequest" type="textarea" :rows="16" resize="vertical" placeholder="填齐项目名称、时间、地点、方向人数、领域和工作内容，阅读提示后生成，可继续编辑" @input="demandReleaseManuallyEdited=true" />
                  <el-button type="primary" plain :loading="demandReleaseLoading" @click="generateDemandRelease(false)">{{form.socialPostRequest?'重新生成':'生成需求发布'}}</el-button>
                </div>
              </el-form-item>
            </div>
            <h3>价格与付款</h3>
            <el-form-item label="价格与付款">
              <InterpretationFinanceEditor :pending="form.id ? null : form.financeDraft" @update:pending="form.financeDraft=$event" :target-id="form.id"
                :project="form.id ? undefined : financeProject" :can-write="canWrite" :defer-save="!form.id" />
            </el-form-item>
            <div class="section-title-row"><h3>时间地点方向</h3><el-button type="primary" plain @click="addTimeRange">增加时间段</el-button></div>
            <div v-for="(item, index) in form.timeRanges" :key="index" class="repeat-card" data-dialog-field-search-group :data-dialog-field-search-group-title="`时间段 ${index + 1}`">
              <div class="repeat-title">时间段 {{ index + 1 }}<el-button v-if="form.timeRanges.length > 1" link type="danger" @click="form.timeRanges.splice(index, 1)">删除</el-button></div>
              <el-row :gutter="12">
                <el-col :xs="24" :md="12"><el-form-item label="预定开始" :prop="`timeRanges.${index}.scheduledStart`" :rules="requiredScheduledStartRule"><el-date-picker v-model="item.scheduledStart" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width: 100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
                <el-col :xs="24" :md="12"><el-form-item label="预定结束" :prop="`timeRanges.${index}.scheduledEnd`" :rules="requiredScheduledEndRule"><el-date-picker v-model="item.scheduledEnd" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width: 100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
                <el-col :xs="24" :md="12"><el-form-item label="实际开始"><el-date-picker v-model="item.actualStart" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width: 100%" clearable format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
                <el-col :xs="24" :md="12"><el-form-item label="实际结束"><el-date-picker v-model="item.actualEnd" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width: 100%" clearable format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
              </el-row>
              <el-form-item label="项目地点" :prop="`timeRanges.${index}.locationDetails`" :rules="[{validator:validateLocations,trigger:'change'}]" class="composite-required-item">
                <div class="location-panel">
                  <div class="location-panel__header"><el-button type="primary" plain :icon="Plus" @click="item.locationDetails.push(emptyInterpretationLocation())">增加地点</el-button></div>
                  <el-row :gutter="12" class="location-list">
                    <el-col v-for="(location, locationIndex) in item.locationDetails" :key="locationIndex" :xs="24" :md="24">
                      <div class="location-item">
                        <div class="location-item__header"><span>地点 {{ locationIndex + 1 }}</span><el-button v-if="item.locationDetails.length > 1" link type="danger" @click="item.locationDetails.splice(locationIndex,1)">删除</el-button></div>
                        <div class="location-address-fields" data-dialog-field-search-group :data-dialog-field-search-group-title="`时间段 ${index + 1} 地点 ${locationIndex + 1}`">
                          <div data-dialog-field-search-label="国家省份"><label>国家省份</label><el-input v-model="location.countryProvince" :aria-label="`时间段 ${index + 1} 地点 ${locationIndex + 1} 国家省份`" maxlength="200" placeholder="如：中国广东省" clearable /></div>
                          <div data-dialog-field-search-label="城市"><label>城市</label><el-input v-model="location.city" :aria-label="`时间段 ${index + 1} 地点 ${locationIndex + 1} 城市`" maxlength="200" placeholder="如：深圳市" clearable /></div>
                          <div data-dialog-field-search-label="详细地址"><label>详细地址</label><el-input v-model="location.address" :aria-label="`时间段 ${index + 1} 地点 ${locationIndex + 1} 详细地址`" maxlength="2000" placeholder="填写区县、街道、楼栋等详细地址" clearable /></div>
                        </div>
                      </div>
                    </el-col>
                  </el-row>
                </div>
              </el-form-item>
              <el-form-item label="口译方向" :prop="`timeRanges.${index}.languageDirections`" :rules="[{validator:validateLanguageDirections,trigger:'change'}]" class="composite-required-item">
                <InterpretationDirectionEditor v-model="item.languageDirections" :show-title="false" :languages="selectableLanguages" :required-total="groupDirectionTotal(item)" @manage-languages="openLanguageManager" @create-language="addLanguage" />
              </el-form-item>
            </div>
            <el-form-item label="标题前缀">
              <el-input v-model="form.subjectPrefix" maxlength="50" show-word-limit clearable placeholder="可选，例如：紧急、请优先处理" />
            </el-form-item>
            <el-form-item label="邮件主题预览">
              <div class="subject-preview-field">
                <el-input v-model="form.emailSubjectPreview" type="textarea" :rows="3" />
                <div class="subject-preview-toolbar">
                  <span>按“标题前缀、订单号、客户简称、客户单号/标识、项目名称”顺序生成</span>
                  <el-button class="soft-action-button" :icon="MagicStick" @click="generateEmailSubject">生成邮件主题</el-button>
                </div>
              </div>
            </el-form-item>
          </section>

          <section class="form-section unified-form-section">
            <h3>基础与客户</h3>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="订单号"><ReadonlyField :model-value="form.orderNo" source="auto" placeholder="保存后自动生成" /></el-form-item></el-col>
              <el-col :xs="24" :md="12">
                <el-form-item label="项目状态" prop="projectStatus">
                  <el-select v-model="form.projectStatus" style="width: 100%" @change="handleEditorStatusSelect"><template #label>{{ statusLabel(form.projectStatus) }}</template><el-option v-for="item in editorStatusOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select>
                </el-form-item>
              </el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="客户预算"><el-input v-model="form.customerBudget" placeholder="可填写金额、计价单位及差旅说明" /></el-form-item></el-col>
              <el-col :xs="24" :md="12">
                <ProjectClientManagerField v-model="form.clientManagerId" v-model:reason="form.clientManagerChangeReason" :baseline-id="clientManagerBaseline" :baseline-name="form.currentClientManager || (form.id ? '未登记' : '')" :project-id="form.id" project-type="interpretation" />
              </el-col>
            </el-row>
            <el-form-item v-if="form.id&&form.projectStatus!==projectStatusBaseline" label="状态变更原因" prop="statusChangeReason" :rules="[{required:true,message:'请填写状态变更原因',trigger:'blur'}]"><el-input v-model="form.statusChangeReason" type="textarea" :rows="2" maxlength="10000" placeholder="填写原因，随本次状态通知发送" /></el-form-item>
            <el-form-item label="价格与付款">
              <InterpretationFinanceEditor :pending="form.id ? null : form.financeDraft" @update:pending="form.financeDraft=$event" :target-id="form.id"
                :project="form.id ? undefined : financeProject" :can-write="canWrite" :defer-save="!form.id" />
            </el-form-item>

            <el-row :gutter="16">
              <el-col :xs="24" :md="8"><el-form-item label="客户编号"><ReadonlyField :model-value="form.clientCode" :source="form.clientId ? 'auto' : 'editable'" :placeholder="form.clientId ? '选择客户后自动带出' : '新客户不填则自动生成'" @update:model-value="form.clientCode = $event" /></el-form-item></el-col>
              <el-col :xs="24" :md="8"><el-form-item label="客户领域"><ReadonlyField :model-value="form.clientDomain" source="auto" placeholder="选择客户后自动带出" /></el-form-item></el-col>
              <el-col :xs="24" :md="8"><el-form-item label="客户单号/标识"><el-input v-model="form.customerOrderNo" /></el-form-item></el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="客户咨询时间"><el-date-picker v-model="form.customerConsultationTime" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width: 100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="客户确认时间"><el-date-picker v-model="form.customerConfirmationTime" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width: 100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
            </el-row>
          </section>



          <section class="form-section unified-form-section">
            <h3>扩展信息</h3>
            <el-form-item label="报价单路径"><PathInput v-model="form.quotationPath" @open="openPathValue(form.quotationPath)" @copy="copyPathValue(form.quotationPath)" /></el-form-item>
            <ProjectContractFields v-if="dialogVisible" module="interpretation" :client-id="form.clientId" :project-id="form.id"
              v-model:path="form.contractPath" v-model:files="form.contractFiles" :disabled="submitLoading"
              @uploading-change="contractBusy = $event" />
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="客户对信实评价"><el-select v-model="form.clientRating" clearable style="width: 100%"><el-option v-for="rating in ratingOptions" :key="rating.value" :label="rating.label" :value="rating.value" /></el-select></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="评价备注"><el-input v-model="form.clientRatingNote" /></el-form-item></el-col>
            </el-row>
          </section>
          <InternalProjectRolesForm v-if="dialogVisible" v-model="form.roleAssignments" />
            </el-tab-pane>
            <el-tab-pane label="译员要求与安排" name="interpreters">
              <div class="interpretation-tab-actions"><el-button v-if="canWrite" type="warning" plain :disabled="submitLoading || contractBusy || tabClearing" @click="clearEditorTab('interpreters')">清空译员要求与安排</el-button></div>
              <div class="interpreter-workspace">
                <section class="form-section interpreter-workspace__region" data-dialog-field-search-group data-dialog-field-search-group-title="译员要求">
                  <h3>译员要求</h3>
                  <el-form-item label="口译方向" data-dialog-field-search-aliases="项目信息同步口译方向"><ReadonlyField :model-value="requirementDirectionsText" source="auto" tooltip="从项目信息实时同步，请在项目信息中修改口译方向" placeholder="请先在项目信息填写口译方向" /></el-form-item>
<el-row :gutter="16">
              <el-col :xs="24" :md="24"><el-form-item label="译员性别"><el-select v-model="form.requiredInterpreterGender" clearable placeholder="不限" style="width: 100%"><el-option label="不限" value="不限" /><el-option label="男" value="男" /><el-option label="女" value="女" /></el-select></el-form-item></el-col>
              <el-col :xs="24" :md="24"><el-form-item label="口译水平"><el-select v-model="form.requiredInterpretationLevel" clearable placeholder="请选择" style="width: 100%"><el-option label="初级" value="初级" /><el-option label="中级" value="中级" /><el-option label="高级" value="高级" /></el-select></el-form-item></el-col>
            </el-row>
            <div class="interpreter-requirement-group">
              <div class="requirement-group-title">形象与着装要求</div>
              <el-row :gutter="16">
                <el-col :xs="24" :md="24"><el-form-item label="译员身高"><el-input v-model="form.interpreterHeightRequirement" /></el-form-item></el-col>
                <el-col :xs="24" :md="24"><el-form-item label="译员相貌"><el-input v-model="form.interpreterAppearanceRequirement" /></el-form-item></el-col>
                <el-col :xs="24" :md="24"><el-form-item label="着装要求"><el-input v-model="form.interpreterDressRequirement" /></el-form-item></el-col>
              </el-row>
            </div>
                  <details ref="additionalRequirementsRef" class="additional-interpreter-requirements" data-dialog-field-search-group data-dialog-field-search-group-title="其他译员要求">
                    <summary>其他译员要求（带车、证件、资料、面试等）</summary>
                  <el-form-item v-for="field in interpreterRequirementFields" :key="field.key" :label="field.label" :prop="`interpreterRequirements.${field.key}`"><el-input v-model="form.interpreterRequirements[field.key]" type="textarea" :autosize="{minRows:1,maxRows:4}" maxlength="5000" :placeholder="field.placeholder" /></el-form-item>
                  </details>
                            </section>
                <section class="form-section interpreter-workspace__region" data-unsaved-field="interpreterAssignments" data-unsaved-label="译员安排" data-dialog-field-search-group data-dialog-field-search-group-title="译员安排">
                  <h3>译员安排</h3>
<div v-for="(item, index) in form.interpreterAssignments" :key="interpreterRowKey(item)" class="repeat-card">
              <div class="repeat-title"><span class="interpreter-assignment-heading">译员 {{ index + 1 }}<el-form-item class="interpreter-selection-field" :prop="`interpreterAssignments.${index}.clientSelected`" label-width="0" :data-dialog-field-search-label="`译员 ${index+1} 客户选定`"><el-checkbox v-model="item.clientSelected">客户选定</el-checkbox></el-form-item></span><el-button link type="danger" @click="removeInterpreter(item)">删除</el-button></div>
              <el-row :gutter="12">
                <el-col :span="24">
                  <el-form-item label="译员" :prop="`interpreterAssignments.${index}.translatorId`">
                    <InterpreterTalentSelect
                      v-model="item.translatorId"
                      :selected-label="item.translatorLabel || translatorLabels.get(item.translatorId)"
                      @select="person => { item.translatorLabel = person.id ? translatorOptionLabel(person) : ''; item.resumePath = person.resumePath ?? person.resume_path ?? '' }"
                    />
                  </el-form-item>
                </el-col>
                <el-col v-if="item.translatorId" :span="24"><ChatTalentText :text="`[查看译员情况](talent://${item.translatorId})`"/></el-col>
                <el-col :span="24"><InterpreterArrangementFields :model-value="item" @update:model-value="Object.assign(item,$event)" :directions="arrangementDirections" :prefix="`interpreterAssignments.${index}`" @open-path="openPathValue" @copy-path="copyPathValue"/></el-col>
              </el-row>
            </div>
            <el-button class="interpreter-add-button" :icon="Plus" @click="addInterpreter">增加译员</el-button>
            <InterpreterCostSummary :totals="allInterpreterPricingTotals" title="全部译员费用合计" amount-label="合计" description="各译员费用小计相加；小计已含加班费，此处不重复加计。" />
                          </section>
              </div>
            </el-tab-pane>
          </el-tabs>
        </AppForm>
      </div>
      <template #footer>
        <el-button v-if="!form.id && canWrite" :disabled="submitLoading || contractBusy" type="warning" plain @click="clearNewProject">清空</el-button>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitLoading" :disabled="contractBusy" @click="handleSubmit(false)">保存</el-button>
        <el-button v-if="!form.id" :loading="submitLoading" :disabled="contractBusy" @click="handleSubmit(true)">保存并发送邮件</el-button>
        <el-tooltip v-if="!form.id" content="紧急预告仍需完成本页必填信息；邮件将标记为紧急项目预告知。" placement="top"><el-button type="warning" plain :loading="submitLoading" :disabled="contractBusy" @click="handleSubmit(true,true)">（紧急）项目预告知</el-button></el-tooltip>
        <ConversationAudiencePicker v-model="chatAudience" :disabled="submitLoading" />
        <el-button v-if="!form.id" :loading="submitLoading" :disabled="contractBusy" @click="handleSubmit(false,false,true)">保存并发送会话</el-button>
        <el-button v-if="!form.id" :loading="submitLoading" :disabled="contractBusy" @click="handleSubmit(true,false,true)">保存并发送会话和邮件</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="languageManagerVisible"
      title="管理口译语种"
      class="language-manager-dialog"
      width="min(760px, calc(100vw - 32px))"
      top="8vh"
      append-to-body
    >
      <CollapsibleHint><div class="language-manager-hint">
        系统预置语种只读；自定义语种可以重命名或停用。停用不会影响历史项目，但不会再出现在新项目的可选项中。
      </div></CollapsibleHint>
      <el-table :data="languages" v-loading="languageManagerLoading" border max-height="480">
        <el-table-column prop="label" label="语种名称" min-width="220">
          <template #default="{ row }">
            <span>{{ row.label }}</span>
            <el-tag v-if="row.isCustom" size="small" type="warning" class="language-type-tag">新</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="110" align="center">
          <template #default="{ row }">{{ row.isCustom ? '用户新增' : '系统预置' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }"><el-tag :type="row.isActive === false ? 'info' : 'success'">{{ row.isActive === false ? '已停用' : '启用中' }}</el-tag></template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right" align="center">
          <template #default="{ row }">
            <template v-if="row.isCustom">
              <el-button link type="primary" @click="renameLanguage(row)">重命名</el-button>
              <el-button v-if="row.isActive !== false" link type="danger" @click="toggleLanguage(row, false)">停用</el-button>
              <el-button v-else link type="success" @click="toggleLanguage(row, true)">重新启用</el-button>
            </template>
            <span v-else class="readonly-language">只读</span>
          </template>
        </el-table-column>
      </el-table>
      <template #footer><el-button @click="languageManagerVisible = false">关闭</el-button></template>
    </DraggableFormDialog>
    <BusinessMailComposer
      v-model="mailComposerVisible"
      project-type="interpretation"
      :project-id="mailProjectId"
      :consultation-id="mailConsultationId"
      :send-project-chat="mailAlsoChat"
      :project-chat-audience="mailChatAudience"
      :emergency-notice="emergencyNotice"
      :status-change-id="mailStatusChangeId"
    />
    <ConsultationWorkReportDialog v-if="pendingReportId && !submitLoading" :key="pendingReportId" :project-id="pendingReportId" project-type="interpretation" @saved="completeReport" />
  </el-card>
  <ResourceRequestEditor v-if="resourceRequestSource" editor-only :source-request="resourceRequestSource" @requests-changed="loadResourceRequestStatuses" @editor-closed="resourceRequestSource=null;loadResourceRequestStatuses()" />
  <DemandReleaseNoticeDialog v-model="demandNoticeVisible" @confirm="generateDemandRelease(demandNoticeAutomatic,true)" />
  <InterpretationSettingsDialog v-model="interpretationSettingsVisible" :can-write="canWrite" />
  <ProjectStatisticsDialog v-model="statisticsVisible" module="interpretation" /><InterpretationProgressDialog ref="interpretationProgressRef" @saved="fetchData"/>
</template>

<script setup>
import ProjectSupplementInput from '@/components/common/ProjectSupplementInput.vue'
import ProjectContractFields from '@/components/common/ProjectContractFields.vue'
import ProjectSubClientFields from '@/components/common/ProjectSubClientFields.vue'
import { projectSubClientFields, projectSubClientPayload } from '@/utils/projectSubClientPayload'
import ProjectDateAdjustment from '@/components/common/ProjectDateAdjustment.vue'
import { useFilterSession } from '@/composables/useFilterSession'


import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import InterpretationProgressDialog from '@/components/interpretation/InterpretationProgressDialog.vue'
const interpretationProgressRef=ref()
import ExistingClientAutocomplete from '@/components/common/ExistingClientAutocomplete.vue'
import DemandReleaseNoticeDialog from './DemandReleaseNoticeDialog.vue'
import InterpretationSettingsDialog from './InterpretationSettingsDialog.vue'
const interpretationSettingsVisible=ref(false)

import {interpreterRequirementFields,emptyInterpreterRequirements,interpreterRequirementDirections} from '@/utils/interpreterRequirements'

import {generateInterpretationDemandRelease} from '@/api/interpretationProjects'
import {createRequestUuid} from '@/utils/idempotency'

import {emptyInterpretationLocation,interpretationLocationText,normalizeInterpretationLocations,interpretationLocationPayload} from '@/utils/interpretationLocations'

import ConsultationWorkReportDialog from '@/views/client/components/ConsultationWorkReportDialog.vue'
import { useProjectCreationReport } from '@/composables/useProjectCreationReport'

import {useProjectDelivery} from '@/composables/useProjectDelivery'
import ConversationAudiencePicker from '@/components/common/ConversationAudiencePicker.vue'
const {mailAlsoChat,emergencyNotice,chatAudience,mailChatAudience,prepareDelivery,sendConversation}=useProjectDelivery('interpretation')
import ClientFullNameInput from '@/components/common/ClientFullNameInput.vue'
import ProjectStatisticsDialog from '@/components/common/ProjectStatisticsDialog.vue'
const statisticsVisible=ref(false)
import ProjectClientContactFields from '@/components/common/ProjectClientContactFields.vue'
import ProjectCustomerRequirements from '@/components/common/ProjectCustomerRequirements.vue'
import {emptyProjectContactDetails,projectContactPayload} from '@/utils/projectClientContacts'

import ClientNameGuidance from '@/components/common/ClientNameGuidance.vue'
import {useProjectStatusSync} from '@/composables/useProjectStatusSync'
import ProjectClientManagerField from '@/components/common/ProjectClientManagerField.vue'
import {projectClientManagerPayload} from '@/utils/projectClientManagerPayload'
import ProjectClientManagerCell from '@/components/common/ProjectClientManagerCell.vue'
const clientManagerBaseline = ref(localStorage.getItem('user_id') || '')
const projectStatusBaseline=ref('initial_follow_up')
import OrderedTableColumns from '@/components/common/OrderedTableColumns.vue'
const props=defineProps({embedded:Boolean,myProjects:Boolean,talentToAdd:Object})
const emit=defineEmits(['saved'])
import { managedProjectFilters } from "@/utils/managedProjectFilters"
import InterpretationProjectDetailContent from '@/components/project/InterpretationProjectDetailContent.vue'
import InterpretationTypeHelp from '@/components/interpretation/InterpretationTypeHelp.vue'
import { projectTypeOptions, ratingOptions, statusLabel, statusType, textValue, internalRolesText, arrayText, formatRange, timeRangesText, projectTypesText, ratingText, interpreterRatingsText } from '@/utils/interpretationProjectDetail'
import ProjectExportMenu from '@/components/common/ProjectExportMenu.vue'
import {businessDateTimeInputValue} from '@/utils/dateTime'
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { EditPen, MagicStick, Plus } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as projectApi from '@/api/interpretationProjects'
import * as clientApi from '@/api/clients'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { getTalentIdentityOptions } from '@/api/talents'
import InterpreterTalentSelect from './InterpreterTalentSelect.vue'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import PartialCancellationReasonDialog from '@/components/common/PartialCancellationReasonDialog.vue'
import ChatTalentText from '@/components/chat/ChatTalentText.vue'
import {clearInterpretationTab} from '@/utils/interpretationTabClear'
import {interpreterPricingForm,interpreterPricingPayload,interpreterAssignmentsTotals} from '@/utils/interpreterPricing'
import {taxPricePayload,taxPriceForm} from '@/utils/taxPrices'
import InterpreterCostSummary from '@/components/interpretation/InterpreterCostSummary.vue'
import InterpreterArrangementFields from './InterpreterArrangementFields.vue'
import {interpretationDraftComparison, restoreInterpreterAssignments, restoreProjectStatus} from '@/utils/interpretationDraft'
import {parseBusinessDateTime} from '@/utils/deadlineDisplay'
import ClickableColumnHeader from '@/components/common/ClickableColumnHeader.vue'
import BatchDeleteToolbar from '@/components/common/BatchDeleteToolbar.vue'
import AdvancedFilterPopover from '@/components/common/AdvancedFilterPopover.vue'
import CompactFilterGrid from '@/components/common/CompactFilterGrid.vue'
import ListFilterSelect from '@/components/common/ListFilterSelect.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import { PROJECT_LIST_COLUMN_WIDTHS } from '@/constants/projectListTable'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import ProjectConsultationLinkBar from '@/components/consultation/ProjectConsultationLinkBar.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import GeneratedProjectNameInput from '@/components/common/GeneratedProjectNameInput.vue'
import PathActionButtons from '@/components/common/PathActionButtons.vue'
import PathInput from '@/components/common/PathInput.vue'
import ProjectListRowActions from '@/components/common/ProjectListRowActions.vue'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import BusinessMailComposer from '@/components/common/BusinessMailComposer.vue'
import InternalProjectRolesForm from '@/components/common/InternalProjectRolesForm.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import InterpretationDirectionEditor from './components/InterpretationDirectionEditor.vue'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import { useBatchDelete } from '@/composables/useBatchDelete'
import { useTableColumns } from '@/composables/useTableColumns'
import ProjectTaskPopover from '@/components/common/ProjectTaskPopover.vue'
import { useFormDraft } from '@/composables/useFormDraft'
import InterpretationFinanceEditor from '@/components/common/LazyInterpretationFinanceEditor.vue'
import { useResourceRequestStatuses } from '@/composables/useResourceRequestStatuses'
import { notifyEmailSubjectGenerated, extractSubjectPrefix } from '@/utils/emailSubject'
import { hasPermission } from '@/utils/permission'
import { fetchProjectClientSuggestions } from '@/utils/projectClientAutocomplete'
import { copyTextToClipboard } from '@/utils/clipboard'
import { launchOpenPath } from '@/utils/openPath'
import { createIdempotencyKey } from '@/utils/idempotency'
import { formatBusinessDateTimeMinute as formatDateTime } from '@/utils/dateTime'
import { countActiveFilters, createFilterModel, isBlankFilter, resetFilterModel, serializeFieldFilters } from '@/utils/listFieldFilters'
import { groupProjectProgressRows } from '@/utils/annotationProgress'

const canWrite = hasPermission('projects:write')
const {pendingReportId,requireReport,afterReportSaved,completeReport}=useProjectCreationReport('interpretation')
const mailComposerVisible = ref(false)
function openSavedProjectMail() {
  mailProjectId.value = form.id
  mailConsultationId.value = form.consultationId || ''
  mailComposerVisible.value = true
}
const mailProjectId = ref('')
const mailConsultationId = ref('')
const mailStatusChangeId = ref('')
const loading = ref(true)
const submitLoading = ref(false)
let submitLocked = false
const projectCreateIdempotencyKey = ref('')
const projectStatusSavingIds = ref(new Set())
const progressVisible = ref(false)
const progressLoading = ref(false)
const statusSubmitting = ref(false)
const activeProgressProject = ref(null)
const progressRows = ref([])
const partialCancellationRef=ref(null),editorStatusPrevious=ref('initial_follow_up'),progressStatusPrevious=ref('')
const statusFormRef = ref(null)
const progressEntryPanelRef = ref(null)
const progressNoteInputRef = ref(null)
const statusEntryMode = ref('progress')
const selectedProgressStageKey = ref('')
const statusForm = reactive({ projectStatus: '', effectiveOn: '', changeNote: '',cancellationDetails:null })
const nameLoading = ref(false)
const nameManuallyEdited = ref(false)
const demandNoticeVisible=ref(false)
let demandNoticeAutomatic=false,demandNoticeAutoShown=false
const demandReleaseManuallyEdited=ref(false), demandReleaseLoading=ref(false)
let demandReleaseTimer, demandReleaseController, demandReleaseSequence=0
const dialogVisible = ref(false)
const editorTab = ref('project')
const languageManagerVisible = ref(false)
const languageManagerLoading = ref(false)
const dialogTitle = ref('新增口译项目')
const formRef = ref(null)
const route = useRoute()
const router = useRouter()
const { load: loadResourceRequestStatuses, actionLabel: resourceRequestActionLabel } = useResourceRequestStatuses('interpretation')
const ResourceRequestEditor=defineAsyncComponent(()=>import('@/views/resource/ResourceRequests.vue'))
const resourceRequestSource=ref(null)
const startResourceRequest = (row) => {
  if (!row.languageDirectionCountsComplete) {
    ElMessage.warning('该项目的语言方向人数尚未补齐，请先编辑项目后再发起需求')
    return
  }
  if(!resourceRequestSource.value)resourceRequestSource.value={sourceType:'interpretation',sourceProjectId:row.id}
}
const highlightedProjectId = ref('')
const dialogBodyRef = ref(null)
const {
  fieldSearchRef,
  fieldSearchKeyword,
  fetchFieldSuggestions,
  locateDialogField,
  locateDialogFieldByLabel,
  clearFieldSearch,
} = useDialogFieldSearch(dialogBodyRef)
const tableData = ref([])
const projectTableRef = ref(null)
const clients = ref([])
const translators = ref([])
const translatorLabels = computed(() => new Map(translators.value.map(person => [person.id, translatorOptionLabel(person)])))
const interpreterRowKeys = new WeakMap()
let nextInterpreterRowKey = 0
function interpreterRowKey(row) {
  if (!interpreterRowKeys.has(row)) interpreterRowKeys.set(row, ++nextInterpreterRowKey)
  return interpreterRowKeys.get(row)
}
const languages = ref([])
const filterClientOptions = computed(() => clients.value.flatMap((client) => [
  { value: `client:${client.id}`, label: client.client_short_name || client.client_name },
  ...((client.sub_clients || []).map((sub) => ({
    value: `sub:${sub.id}`,
    label: `${client.client_short_name || client.client_name} / ${sub.client_short_name || sub.client_name}`,
  }))),
]))
const detailCache = reactive({})
const detailLoadingId = ref(null)
const advancedVisible = ref(false)
let searchTimer = null
let autoNameTimer = null
let requestController = null
let requestId = 0
let namePreviewRequestId = 0


const projectTypeMap = Object.fromEntries(projectTypeOptions.map((item) => [item.value, item.label]))
const statusOptions = [
  { value: 'initial_follow_up', label: '初步跟进中' },
  { value: 'client_contract_signed', label: '客户合同签署' },
  { value: 'interpreter_contract_signed', label: '译员合同签署' },
  { value: 'both_contracts_signed', label: '客户+译员合同签署' },
  { value: 'client_interpreter_connected', label: '客户与译员对接' },
  { value: 'candidates_provided', label: '已提供人选' },
    { value: 'candidates_added', label: '人选增加' },
    { value: 'candidates_adjusted', label: '人选调整' },
  { value: 'client_selected', label: '客户已定人选' },
  { value: 'client_changed', label: '客户改变人选' },
  { value: 'client_cancelled', label: '客户取消人选' },
  { value: 'client_added', label: '客户增加人选' },
  { value: 'client_reduced', label: '客户减少人数' },
  { value: 'client_mixed', label: '客户增减人选' },
  { value: 'deal_pending_execution', label: '已成交待执行' },
  { value: 'in_progress', label: '进行中' },
  { value: 'cancelled', label: '已取消' },
  { value: 'partially_cancelled', label: '已部分取消' },
  { value: 'ended', label: '已结束' },
  { value: 'settled', label: '已结款' },
]
const statusMap = Object.fromEntries(statusOptions.map((item) => [item.value, item.label]))
const candidateStatuses=new Set(['client_contract_signed','interpreter_contract_signed','both_contracts_signed','candidates_provided','candidates_added','candidates_adjusted','client_selected','client_changed','client_cancelled','client_added','client_reduced','client_mixed'])
const editorStatusOptions=computed(()=>statusOptions.filter(item=>!candidateStatuses.has(item.value)||item.value===form.projectStatus))
const progressGroups = computed(() => groupProjectProgressRows(progressRows.value, activeProgressProject.value?.projectStatus))
const progressStatusOptions = computed(() => {
  const reached = new Set(progressGroups.value.map((group) => group.status))
  if (activeProgressProject.value?.projectStatus) reached.add(activeProgressProject.value.projectStatus)
  return statusOptions.filter((item) => reached.has(item.value))
})
const availableEntryStatusOptions = computed(() => statusEntryMode.value === 'progress' ? progressStatusOptions.value : statusOptions.filter(item => !candidateStatuses.has(item.value)))
const statusRules = {
  projectStatus: [
    { required: true, message: '请选择项目状态', trigger: 'change' },
  ],
  effectiveOn: [{ required: true, message: '请选择节点时间', trigger: 'change' }],
  changeNote: [{ validator: (_rule, value, callback) => {
    const note = String(value || '').trim()
    if (!note) return callback(new Error('请填写进度/说明'))
    const maxLength = 10000
    return note.length <= maxLength ? callback() : callback(new Error(`进度/说明不能超过 ${maxLength} 字`))
  }, trigger: ['blur', 'change'] }],
}

const ratingMap = Object.fromEntries(ratingOptions.map((item) => [item.value, item.label]))

const tableColumns = [
  { key: 'orderNo', label: '订单号', width: PROJECT_LIST_COLUMN_WIDTHS.orderNo },
  { key: 'projectName', label: '项目名称', minWidth: PROJECT_LIST_COLUMN_WIDTHS.projectName },
  { key: 'projectTypes', label: '项目子类型', width: 130 },
  { key: 'taskDescription', label: '工作内容', minWidth: PROJECT_LIST_COLUMN_WIDTHS.longText },
  { key: 'currentClientManager', label: '客户经理', width: 116, clickHint: '查看调整记录，有编辑权限时可调整本项目的客户经理' },
  { key: 'projectStatus', label: '项目状态', width: PROJECT_LIST_COLUMN_WIDTHS.projectStatus },
  { key: 'clientShortName', label: '客户简称', width: PROJECT_LIST_COLUMN_WIDTHS.clientNamePath, clickHint: '点击客户简称查看关联信息' },
  { key: 'clientCode', label: '客户编号', width: 96 },
  { key: 'clientFullName', label: '客户全称', minWidth: 150 },
  { key: 'clientDomain', label: '客户领域', width: 110 },
  { key: 'managerContact', label: '客户联系方式', width: 140 },
  { key: 'subClientContact', label: '子客户/联系人', width: 120 },
  { key: 'customerOrderNo', label: '客户单号/项目标识', width: 135 },
  { key: 'timeRanges', label: '项目时间', minWidth: 180 },
  { key: 'locations', label: '项目地点', width: 130 },
  { key: 'languageDirectionsDisplay', label: '口译方向', width: PROJECT_LIST_COLUMN_WIDTHS.languageDirection },
  { key: 'customerBudget', label: '客户预算', width: 108 },
  { key: 'customerConsultationTime', label: '客户咨询时间', width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
  { key: 'customerConfirmationTime', label: '客户确认时间', width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
  { key: 'interpretationDomain', label: '领域/行业/产品', minWidth: 120 },
  { key: 'requiredInterpreterCount', label: '总需求人数', width: 96 },
  { key: 'requiredInterpreterGender', label: '译员性别', width: 88 },
  { key: 'requiredInterpretationLevel', label: '口译水平', width: 88 },
  { key: 'interpreterSpecialRequirements', label: '客户要求', minWidth: 140 },
  { key: 'interpreterHeightRequirement', label: '译员身高', width: 100 },
  { key: 'interpreterAppearanceRequirement', label: '译员相貌', width: 100 },
  { key: 'interpreterDressRequirement', label: '着装要求', width: 110 },
  { key: 'assignedInterpretersDisplay', label: '译员安排', minWidth: 140, clickHint: '点击译员姓名进入译员安排与评价' },
  { key: 'translatorCodes', label: '译员编号', width: 104 },
  { key: 'filePath', label: '项目文件路径', minWidth: 160 },
  { key: 'quotationPath', label: '报价单路径', minWidth: 160 },
  { key: 'contractPath', label: '合同路径', minWidth: 160 },
  { key: 'clientRating', label: '客户对信实评价', width: 124 },
  { key: 'clientRatingNote', label: '评价备注', minWidth: 150 },
  { key: 'interpreterAssignments', label: '客户对译员评价', minWidth: 160 },
  { key: 'remarks', label: '备注', minWidth: 160 },
  { key: 'emailSubjectPreview', label: '邮件主题预览', minWidth: 180 },
  { key: 'socialPostRequest', label: '需求发布', minWidth: 140 },
  { key: 'createdAt', label: '创建时间', width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
  { key: 'updatedAt', label: '更新时间', width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
]
const defaultColumns = [
  'orderNo', 'projectName', 'taskDescription', 'currentClientManager', 'projectStatus', 'clientShortName',
  'languageDirectionsDisplay', 'customerBudget', 'assignedInterpretersDisplay',
]
const { selectedKeys: visibleColumnKeys, isVisible, reset: resetColumns } = useTableColumns(
  'interpretation-details-v5', tableColumns, defaultColumns, {keyAliases:{subClientShortName:'clientShortName'}}
)
const visibleTableColumns = computed(() => tableColumns.filter((item) => item.key !== 'orderNo' && isVisible(item.key)))

const pagination = reactive({ page: 1, limit: 10, total: 0 })
useFilterSession("views/project/interpretation/InterpretationProjectDetails.vue", { pagination })

const {
  deleteMode,
  deleting,
  selectedRows,
  enterDeleteMode,
  exitDeleteMode,
  handleDeleteSelectionChange,
  confirmBatchDelete,
} = useBatchDelete({
  rows: tableData,
  tableRef: projectTableRef,
  pagination,
  deleteRow: (row) => projectApi.deleteInterpretationProject(row.id),
  getLabel: (row) => row.orderNo || row.projectName,
  reload: () => fetchData(),
  onDeleted: (row) => { delete detailCache[row.id] },
  entityName: '口译项目',
})
const searchForm = reactive({
  keyword: '', projectStatus: '', projectType: '', scheduledDateRange: [], translatorId: '', clientSelection: '', languageId: '',
})

const interpretationFilterFields = [
  { key: 'orderNo', label: '订单号', type: 'text' },
  { key: 'projectName', label: '项目名称', type: 'text' },
  { key: 'projectTypes', label: '项目子类型', type: 'select', options: projectTypeOptions },
  { key: 'taskDescription', label: '工作内容', type: 'text' },
  { key: 'currentClientManager', label: '客户经理', type: 'text' },
  { key: 'projectStatus', label: '项目状态', type: 'select', options: statusOptions },
  { key: 'clientShortName', label: '客户简称', type: 'text' },
  { key: 'clientCode', label: '客户编号', type: 'text' },
  { key: 'clientFullName', label: '客户全称', type: 'text' },
  { key: 'clientDomain', label: '客户领域', type: 'text' },
  { key: 'managerContact', label: '客户联系方式', type: 'text' },
  { key: 'contactName', label: '联系人', type: 'text' },
  { key: 'customerOrderNo', label: '客户单号', type: 'text' },
  { key: 'scheduledDateRange', apiKey: 'scheduled_date', label: '预定日期', type: 'date-range', wide: true },
  { key: 'locations', label: '口译地点', type: 'text' },
  { key: 'languageDirectionsDisplay', apiKey: 'language_id', label: '口译方向', type: 'select', options: () => languages.value.map((item) => ({ label: item.label, value: item.id })) },
  { key: 'customerBudget', label: '客户预算', type: 'text' },
  { key: 'customerConsultationTime', label: '客户咨询时间', type: 'date-range', wide: true },
  { key: 'customerConfirmationTime', label: '客户确认时间', type: 'date-range', wide: true },
  { key: 'interpretationDomain', label: '领域/行业/产品', type: 'text' },
  { key: 'requiredInterpreterCount', label: '总需求人数', type: 'number-range', wide: true, min: 0 },
  { key: 'requiredInterpreterGender', label: '译员性别要求', type: 'text' },
  { key: 'requiredInterpretationLevel', label: '口译级别要求', type: 'text' },
  { key: 'interpreterSpecialRequirements', label: '客户要求', type: 'text' },
  { key: 'interpreterHeightRequirement', label: '身高要求', type: 'text' },
  { key: 'interpreterAppearanceRequirement', label: '形象要求', type: 'text' },
  { key: 'interpreterDressRequirement', label: '着装要求', type: 'text' },
  { key: 'assignedInterpretersDisplay', apiKey: 'translator_id', label: '译员安排', type: 'select', options: () => translators.value.map((item) => ({ label: translatorOptionLabel(item), value: item.id })) },
  { key: 'translatorCodes', label: '译员编号', type: 'text' },
  { key: 'clientRating', label: '客户评分', type: 'select', options: ratingOptions },
  { key: 'clientRatingNote', label: '评分说明', type: 'text' },
  { key: 'remarks', label: '备注', type: 'text' },
  { key: 'createdAt', label: '创建时间', type: 'date-range', wide: true },
  { key: 'updatedAt', label: '更新时间', type: 'date-range', wide: true },
]
Object.assign(searchForm, createFilterModel(interpretationFilterFields), { keyword: '' })
useFilterSession("views/project/interpretation/InterpretationProjectDetails.vue", { searchForm })

const interpretationAdvancedFilterFields = interpretationFilterFields.filter((item) => item.key !== 'projectStatus')
const advancedCount = computed(() => countActiveFilters(searchForm, interpretationAdvancedFilterFields))
const interpretationHeaderFieldMap = {
  timeRanges: 'scheduledDateRange',
  subClientContact: 'contactName',
}
const headerFilterDefinition = (key) => {
  const fieldKey = interpretationHeaderFieldMap[key] || key
  return interpretationFilterFields.find((item) => item.key === fieldKey) || null
}

const emptyTimeRange = () => ({ scheduledStart: '', scheduledEnd: '', actualStart: '', actualEnd: '', locations:[''], locationDetails:[emptyInterpretationLocation()], languageDirections:[emptyLanguageDirection()] })
const emptyLanguageDirection = () => ({ languageIds: ['', ''], requiredCount: null })
const defaultForm = () => ({
  ...emptyProjectContactDetails(),
  id: '', orderNo: '', projectDate:'', projectDateAdjustments:[], projectName: '', socialPostRequest:'', demandReleaseKey:createRequestUuid(), projectTypes: [], taskDescription: '',
  financeDraft: null,
  clientId: '', ...projectSubClientFields(),
  clientShortName: '', clientFullName: '', clientCode: '',
  cancellationDetails:null,statusChangeReason:'',clientDomain: '', currentClientManager: '', clientManagerId: localStorage.getItem('user_id') || '', clientManagerChangeReason: '', managerContact: '', contactName: '', customerOrderNo: '', projectStatus: 'initial_follow_up',
  locations: [''], customerBudget: '', customerConsultationTime: '', customerConfirmationTime: '',
  requiredInterpreterGender: '', requiredInterpretationLevel: '', interpreterRequirements:emptyInterpreterRequirements(),
  interpreterSpecialRequirements: '', interpreterHeightRequirement: '',
  interpreterAppearanceRequirement: '', interpreterDressRequirement: '',
  interpretationDomain: '', filePath: '', quotationPath: '', contractPath: '', contractFiles: [],
  clientRating: '', clientRatingNote: '', remarks: '', subjectPrefix: '', emailSubjectPreview: '',
  timeRanges: [emptyTimeRange()], languageDirections: [emptyLanguageDirection()], interpreterAssignments: [], roleAssignments: [],
})
const normalizeScheduleRanges = (ranges, locations=[], directions=[]) => (ranges?.length?ranges:[{...emptyTimeRange(),locationDetails:null,locations:locations.length?locations:['']}]).map(item=>({
  ...item, locations:item.locations?.length?[...item.locations]:(locations.length?[...locations]:['']),
  locationDetails:normalizeInterpretationLocations(item.locationDetails,item.locations?.length?item.locations:locations),
  languageDirections:(item.languageDirections?.length?item.languageDirections:directions.length?directions:[emptyLanguageDirection()]).map(direction=>({languageIds:[...(direction.languageIds?.length?direction.languageIds:[direction.sourceLanguageId||'',direction.targetLanguageId||''])],requiredCount:direction.requiredCount??null})),
}))
const contractBusy = ref(false)
const tabClearing=ref(false)
const form = reactive(defaultForm())
const additionalRequirementsRef=ref(null)
const allInterpreterPricingTotals=computed(()=>interpreterAssignmentsTotals(form.interpreterAssignments))
const arrangementDirections=computed(()=>form.languageDirections.filter(direction=>direction.languageIds?.length>=2&&direction.languageIds.every(Boolean)).map(direction=>({languageIds:direction.languageIds,label:direction.languageIds.map(id=>languages.value.find(language=>language.id===id)?.label||'').filter(Boolean).join(' ↔ ')})))
const requirementDirectionsText=computed(()=>interpreterRequirementDirections(form.languageDirections,languages.value))
const groupDirectionTotal = item => item.languageDirections.reduce((total,direction)=>total+(Number(direction.requiredCount)||0),0)
const syncScheduleSummary = () => {
  form.locations=[...new Set(form.timeRanges.flatMap(item=>normalizeInterpretationLocations(item.locationDetails,item.locations||[]).map(interpretationLocationText)).map(value=>value.trim()).filter(Boolean))]
  const directions=new Map()
  for(const item of form.timeRanges.flatMap(item=>item.languageDirections||[])){
    const key=[...item.languageIds].sort().join(':');const prior=directions.get(key)
    if(!prior)directions.set(key,{languageIds:[...item.languageIds],requiredCount:item.requiredCount})
    else if(Number(item.requiredCount)>Number(prior.requiredCount))prior.requiredCount=item.requiredCount
  }
  form.languageDirections=[...directions.values()]
}
watch(()=>form.timeRanges,syncScheduleSummary,{deep:true,flush:'sync'})
const financeProject = computed(() => {
  const labels = new Map(languages.value.map(item => [item.id, item.label]))
  const directions = form.languageDirections
    .map(item => item.languageIds.map(id => labels.get(id)))
    .filter(items => items.length >= 2 && items.every(Boolean))
    .map(items => ({label: items.join(' ↔ ')}))
  return {
    clientId: form.clientId, subClientId: form.subClientId, clientShortName: form.clientShortName, clientFullName: form.clientFullName, orderNo: form.orderNo,
    projectName: form.projectName, projectStatus: form.projectStatus, directions,
  }
})
let interpreterDraftBaseline=[]
const { beginDraft, pauseDraft, clearDraft, startFreshDraft } = useFormDraft({
  namespace: 'interpretation-project',
  form,
  createDefault: defaultForm,
  formRef,
  draftComparison: interpretationDraftComparison,
  canRestoreCloud: () => !submitLocked && !contractBusy.value,
  captureContext:()=>({
    interpreterAssignmentsBaseline: interpreterDraftBaseline,
    projectStatusBaseline: projectStatusBaseline.value,
  }),
  applyDraft: (draft,key,{initial,record}) => {
    if (key.startsWith('edit:')) {
      if (!Array.isArray(draft.contractFiles)) draft.contractFiles = initial.contractFiles
      restoreProjectStatus(draft, initial, record, candidateStatuses)
      draft.interpreterAssignments = restoreInterpreterAssignments(
        draft.interpreterAssignments,initial.interpreterAssignments,record.context?.interpreterAssignmentsBaseline,
        Boolean(draft.updatedAt&&initial.updatedAt&&parseBusinessDateTime(draft.updatedAt)?.getTime()<parseBusinessDateTime(initial.updatedAt)?.getTime()))
    }
    Object.assign(form, defaultForm(), draft, {interpreterRequirements:{...emptyInterpreterRequirements(),...(draft.interpreterRequirements||{})},timeRanges:normalizeScheduleRanges(draft.timeRanges,draft.locations,draft.languageDirections)})
    editorStatusPrevious.value = form.projectStatus
    syncScheduleSummary()
    nameManuallyEdited.value = Boolean(draft.projectName)
    demandReleaseManuallyEdited.value=Boolean(draft.socialPostRequest)
  },
})
const showManagerContactInput = computed(() => (
  !form.clientId
  && Boolean(form.clientShortName?.trim() || form.clientFullName?.trim())
))
const directionRequiredTotal = computed(() => form.languageDirections.reduce(
  (total, item) => total + (Number.isInteger(item.requiredCount) && item.requiredCount > 0 ? item.requiredCount : 0),
  0,
))
const requiredTextValidator = (message) => (_rule, value, callback) => {
  if (!String(value || '').trim()) return callback(new Error(message))
  callback()
}
const validateLocations = (_rule, value, callback) => {
  if (!(value || []).some((item) => (typeof item === 'object' && item ? interpretationLocationText(item) : String(item || '').trim()))) return callback(new Error('请至少填写一个地点'))
  callback()
}
const validateLanguageDirections = (_rule, value, callback) => {
  const directions = value || []
  if (!directions.length) return callback(new Error('请至少添加一个口译方向'))
  if (directions.some((item) => item.languageIds.length < 2 || item.languageIds.length > 5 || item.languageIds.some((id) => !id))) return callback(new Error('每个口译方向必须完整选择 2 至 5 个语种'))
  if (directions.some((item) => !Number.isInteger(item.requiredCount) || item.requiredCount < 1)) return callback(new Error('请填写每个口译方向的需求人数'))
  if (directions.some(item=>new Set(item.languageIds).size!==item.languageIds.length)) return callback(new Error('同一口译方向内的语种不能重复'))
  const keys=directions.map(item=>[...item.languageIds].sort().join(':'))
  if(new Set(keys).size!==keys.length)return callback(new Error('同一时间段内的双向口译方向不能重复'))
  callback()
}
const requiredScheduledStartRule = [{ required: true, message: '请选择预定开始时间', trigger: 'change' }]
const requiredScheduledEndRule = [{ required: true, message: '请选择预定结束时间', trigger: 'change' }]
const rules = {
  clientFullName: [{ required: true, validator: requiredTextValidator('请输入客户全称'), trigger: ['blur','change'] }],
  projectName: [{ validator: requiredTextValidator('请输入项目名称'), trigger: ['blur', 'change'] }],
  projectTypes: [{ type: 'array', required: true, min: 1, message: '请至少选择一个项目子类型', trigger: 'change' }],
  interpretationDomain: [{required:true,validator:requiredTextValidator('请输入领域/行业/产品'),trigger:['blur','change']}],
  filePath: [{required:true,validator:requiredTextValidator('请输入项目路径'),trigger:['blur','change']}],
  taskDescription: [{ validator: requiredTextValidator('请输入工作内容'), trigger: ['blur', 'change'] }],
  clientShortName: [{ required: true, validator: requiredTextValidator('请在 新咨询管理/客户管理 先输入客户名称，再选择已有客户'), trigger: ['blur', 'change'] }],
  locations: [{ validator: validateLocations, trigger: 'change' }],
  languageDirections: [{ validator: validateLanguageDirections, trigger: 'change' }],
  projectStatus: [{ required: true, message: '请选择项目状态', trigger: 'change' }],
}

const selectedLanguageIds = computed(() => new Set(
  form.languageDirections.flatMap((item) => item.languageIds).filter(Boolean)
))
const selectableLanguages = computed(() => languages.value.filter(
  (item) => item.isActive !== false || selectedLanguageIds.value.has(item.id)
))

const assignedInterpreterNames = row => row.assignedInterpretersDisplay || (row.interpreterAssignments || []).map(item=>item.translatorName).filter(Boolean).join('；') || '待安排'
const tableCellText = (row, key) => {
  if (key === 'projectTypes') return projectTypesText(row)
  if (key === 'timeRanges') return timeRangesText(row.timeRanges)
  if (key === 'locations') return arrayText(row.locations, '、')
  if (key === 'customerConsultationTime' || key === 'customerConfirmationTime' || key === 'createdAt' || key === 'updatedAt') {
    return formatDateTime(row[key])
  }
  if (key === 'clientRating') return ratingText(row.clientRating, null)
  if (key === 'interpreterAssignments') return interpreterRatingsText(row.interpreterAssignments)
  return textValue(row[key])
}
const translatorOptionLabel = (item) => {
  const name = item.fullName || item.translator_name || item.translatorName
  const code = item.resourceCode || item.translator_code || item.translatorCode
  const level = item.interpretation_level || item.interpretationLevel || item.translatorInterpretationLevel
  return `${name || item.id}${code ? `（${code}）` : ''}${level ? ` · ${level}` : ''}${item.isHistorical ? ' · 已安排' : ''}`
}

const buildFilters = () => {
  return {
    keyword: searchForm.keyword.trim() || undefined,
    field_filters: managedProjectFilters(serializeFieldFilters(searchForm, interpretationFilterFields), props.myProjects, localStorage.getItem('user_id')),
  }
}
const fetchData = async () => {
  requestController?.abort()
  requestController = new AbortController()
  const currentId = ++requestId
  loading.value = true
  const filters = buildFilters()
  try {
    const page = await projectApi.getInterpretationProjectPage(
      { skip: (pagination.page - 1) * pagination.limit, limit: pagination.limit, ...filters },
      { signal: requestController.signal },
    )
    if (currentId !== requestId) return
    tableData.value = Array.isArray(page?.items) ? page.items : []
    pagination.total = page?.total || 0
  } catch (error) {
    if (currentId !== requestId || error?.code === 'ERR_CANCELED') return
    ElMessage.error(error.detail || '网络异常，口译项目列表未刷新，请检查网络后重试')
  } finally {
    if (currentId === requestId) loading.value = false
  }
}
const handleSearch = () => { exitDeleteMode(); clearTimeout(searchTimer); pagination.page = 1; fetchData() }
const handlePageChange = () => { exitDeleteMode(); fetchData() }
const handlePageSizeChange = () => { exitDeleteMode(); pagination.page = 1; fetchData() }
const handleTextSearch = (value) => {
  clearTimeout(searchTimer)
  if (!value?.trim()) return handleSearch()
  searchTimer = setTimeout(handleSearch, 400)
}
const updateConfiguredFilter = (key, value) => { searchForm[key] = value }
const handleConfiguredTextInput = (value) => handleTextSearch(value)
const resetSearch = () => { searchForm.keyword = ''; resetFilterModel(searchForm, interpretationFilterFields); handleSearch() }
const clearAdvanced = () => { resetFilterModel(searchForm, interpretationAdvancedFilterFields); handleSearch() }

const loadReferenceData = async () => {
  await Promise.allSettled([
    clientApi.getClients({ skip: 0, limit: 500, frequent_first: true })
      .then(rows => { clients.value = Array.isArray(rows) ? rows : [] }),
    projectApi.getInterpretationLanguages({ include_inactive: true })
      .then(rows => { languages.value = Array.isArray(rows) ? rows : [] }),
  ])
}
const loadTranslatorFilters = async () => {
  const rows = await getTalentIdentityOptions({ limit: 500 })
  if (Array.isArray(rows)) {
    translators.value = [...new Map([...translators.value, ...rows].map(person => [person.id, person])).values()]
  }
}
const loadDetail = async (id, force = false) => {
  if (!id) return null
  if (!force && detailCache[id]) return detailCache[id]
  detailLoadingId.value = id
  try {
    const detail = await projectApi.getInterpretationProject(id)
    detailCache[id] = detail
    return detail
  } catch (error) {
    ElMessage.error(error.detail || '加载项目详情失败')
    return null
  } finally {
    detailLoadingId.value = null
  }
}
const onTaskSaved=(row,updated)=>{Object.assign(row,updated);detailCache[row.id]=updated}
const detailRow = (row) => detailCache[row.id] || row
const cancelInlineDetailEdit = () => window.dispatchEvent(new CustomEvent('business-inline-text-edit', { detail: 'popover-hidden' }))
const saveDetailTextField = async (row, field, value) => {
  const current = detailRow(row)
  const updated = await projectApi.updateInterpretationProjectTextField(row.id, field, value, current.updatedAt)
  detailCache[row.id] = updated
  Object.assign(row, updated)
  if (Object.values(buildFilters()).some(Boolean)) void fetchData()
  return updated
}
const onManagerSaved = (row, updated) => {
  Object.assign(row, updated)
  detailCache[row.id] = updated
  if (Object.values(buildFilters()).some(Boolean)) void fetchData()
}
const projectRowClass = ({ row }) => String(row.id) === highlightedProjectId.value ? 'workbench-target-row' : ''
const focusRouteProject = async (editorReady = Promise.resolve()) => {
  const projectId = String(route.query.projectId || '')
  if (!projectId) return
  const detail = await loadDetail(projectId)
  if (!detail) return
  highlightedProjectId.value = projectId
  searchForm.keyword = detail.orderNo || ''
  pagination.page = 1
  const listPromise = fetchData()
  if (route.query.openEditor === '1') {
    await editorReady
    await handleEdit(detail, true)
    const query = { ...route.query }
    delete query.openEditor
    await router.replace({ query })
  }
  await Promise.all([listPromise, editorReady])
}

const fetchClientSuggestions = fetchProjectClientSuggestions
const handleClientSelect = (client) => {
  form.clientId = client.parent_client_id || client.id || ''
  Object.assign(form, projectSubClientFields({
    subClientId: client.sub_client_id, parentClientShortName: client.parent_client_short_name,
  }))
  form.clientShortName = client.client_short_name || ''
  form.clientFullName = client.client_name || ''
  form.clientCode = client.client_code || ''
  form.clientDomain = client.client_domain || ''
  // 客户选择不覆盖项目客户经理。
  form.managerContact = client.manager_contact || ''
}
const handleClientShortNameInput = () => {
  const hadSelectedClient = Boolean(form.clientId || form.subClientId)
  form.clientId = ''
  Object.assign(form, projectSubClientFields())
  form.clientCode = ''
  form.clientDomain = ''

  form.managerContact = ''
  if (hadSelectedClient) form.clientFullName = ''
}
const clearSelectedClient = () => {
  form.clientId = ''
  Object.assign(form, projectSubClientFields())
  form.clientShortName = ''
  form.clientFullName = ''
  form.clientCode = ''
  form.clientDomain = ''

  form.managerContact = ''
}
const addTimeRange = () => form.timeRanges.push(emptyTimeRange())
const addInterpreter = () => form.interpreterAssignments.push({ translatorId: '', clientSelected:false, languageIds:[],rates:[],contractPath:'', customerRating: '', assignmentNote:'', evaluationNote: '' })
function removeInterpreter(item) {
  const index = form.interpreterAssignments.indexOf(item)
  if (index >= 0) form.interpreterAssignments.splice(index, 1)
}
const sortLanguages = () => languages.value.sort((a, b) => (
  Number(a.isActive === false) - Number(b.isActive === false)
  || Number(a.isCustom) - Number(b.isCustom)
  || a.label.localeCompare(b.label, 'zh-CN')
))
const replaceLanguage = (updated) => {
  const index = languages.value.findIndex((item) => item.id === updated.id)
  if (index >= 0) languages.value.splice(index, 1, updated)
  else languages.value.push(updated)
  sortLanguages()
}
const openLanguageManager = async () => {
  languageManagerVisible.value = true
  languageManagerLoading.value = true
  try {
    languages.value = await projectApi.getInterpretationLanguages({ include_inactive: true })
    sortLanguages()
  } catch (error) {
    ElMessage.error(error.detail || '加载语种目录失败')
  } finally {
    languageManagerLoading.value = false
  }
}
const addLanguage = async () => {
  try {
    const { value } = await ElMessageBox.prompt('请输入要新增的语种或方言名称', '新增口译语种', {
      inputPlaceholder: '例如：粤语', inputValidator: (text) => !!text?.trim() || '语种名称不能为空',
    })
    const created = await projectApi.createInterpretationLanguage(value.trim())
    replaceLanguage(created)
    ElMessage.success('语种已新增')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error.detail || '新增语种失败')
  }
}
const renameLanguage = async (language) => {
  try {
    const { value } = await ElMessageBox.prompt('修改后，所有引用该语种的项目都会显示新名称。', '重命名语种', {
      inputValue: language.label,
      inputPlaceholder: '请输入语种或方言名称',
      inputValidator: (text) => !!text?.trim() || '语种名称不能为空',
      confirmButtonText: '保存',
    })
    const updated = await projectApi.updateInterpretationLanguage(language.id, { label: value.trim() })
    replaceLanguage(updated)
    ElMessage.success('语种名称已更新')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error.detail || '修改语种失败')
  }
}
const toggleLanguage = async (language, isActive) => {
  try {
    if (!isActive) {
      await ElMessageBox.confirm(
        `停用“${language.label}”后，新项目将无法选择该语种，历史项目不受影响。确定继续吗？`,
        '停用语种',
        { type: 'warning', confirmButtonText: '确定停用' }
      )
    }
    const updated = await projectApi.updateInterpretationLanguage(language.id, { isActive })
    replaceLanguage(updated)
    ElMessage.success(isActive ? '语种已重新启用' : '语种已停用')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error.detail || '更新语种状态失败')
  }
}

// 名称预览和需求发布会在监听器中读取排期，不能回写监听源或订阅译员报价。
const normalizedSchedulePayload = () => ({
  timeRanges: form.timeRanges.filter((item) => item.scheduledStart || item.scheduledEnd).map((item) => ({
    scheduledStart: item.scheduledStart,
    scheduledEnd: item.scheduledEnd,
    actualStart: item.actualStart || null,
    actualEnd: item.actualEnd || null,
    locations:interpretationLocationPayload(item.locationDetails).map(interpretationLocationText),
    locationDetails:interpretationLocationPayload(item.locationDetails),
    languageDirections:item.languageDirections.map(direction=>({languageIds:direction.languageIds,requiredCount:direction.requiredCount})),
  })),
  languageDirections: form.languageDirections.filter((item) => item.languageIds.some(Boolean) || item.requiredCount).map((item) => ({
    languageIds: item.languageIds,
    requiredCount: item.requiredCount,
  })),
})
const normalizedNestedPayload = () => ({
  ...normalizedSchedulePayload(),
  interpreterAssignments: form.interpreterAssignments.filter((item) => item.translatorId).map((item) => ({
    translatorId: item.translatorId,
    clientSelected:Boolean(item.clientSelected),
    languageIds:item.languageIds||[],...interpreterPricingPayload(item),contractPath:item.contractPath||null,
    customerRating: item.customerRating || null,
    assignmentNote: item.assignmentNote?.trim() || null,
    evaluationNote: item.evaluationNote?.trim() || null,
  })),
})
const validateNested = (nested) => {
  if (form.timeRanges.some((item) => (item.scheduledStart || item.scheduledEnd) && (!item.scheduledStart || !item.scheduledEnd))) throw new Error('每个时间段必须同时填写预定开始和预定结束')
  if (nested.timeRanges.some((item) => new Date(item.scheduledEnd) < new Date(item.scheduledStart))) throw new Error('预定结束时间不能早于预定开始时间')
  if (form.languageDirections.some((item) => (item.languageIds.some(Boolean) || item.requiredCount) && (item.languageIds.length < 2 || item.languageIds.length > 5 || item.languageIds.some((id) => !id)))) throw new Error('每个口译方向必须完整选择 2 至 5 个语种')
  if (nested.languageDirections.some((item) => !Number.isInteger(item.requiredCount) || item.requiredCount < 1)) throw new Error('每个口译方向都必须填写大于等于 1 的需求人数')
  if (nested.languageDirections.some((item) => new Set(item.languageIds).size !== item.languageIds.length)) throw new Error('同一口译方向内的语种不能重复')
  const directionKeys = nested.languageDirections.map((item) => [...item.languageIds].sort().join(':'))
  if (new Set(directionKeys).size !== directionKeys.length) throw new Error('同一双向口译方向不能重复')
  const translatorIds = nested.interpreterAssignments.map((item) => item.translatorId)
  if (new Set(translatorIds).size !== translatorIds.length) throw new Error('同一译员不能重复安排')
}
const projectNamePayload = () => {
  const nested = normalizedSchedulePayload()
  return {
    projectTypes: form.projectTypes,
    locations: form.locations.filter((item) => item?.trim()).map((item) => item.trim()),
    timeRanges: nested.timeRanges,
    languageDirections: nested.languageDirections,
  }
}
const hasCompleteProjectNameSource = (payload) => (
  payload.projectTypes.length > 0
  && payload.locations.length > 0
  && payload.timeRanges.length > 0
  && payload.languageDirections.length > 0
  && payload.timeRanges.every((item) => item.scheduledStart && item.scheduledEnd)
  && payload.languageDirections.every((item) => item.languageIds.length >= 2 && item.languageIds.every(Boolean))
)
const previewProjectName = async ({ automatic = false } = {}) => {
  const payload = projectNamePayload()
  if (automatic && !hasCompleteProjectNameSource(payload)) return
  const currentRequestId = ++namePreviewRequestId
  if (!automatic) nameLoading.value = true
  try {
    const result = await projectApi.previewInterpretationProjectName(payload)
    if (currentRequestId !== namePreviewRequestId || (automatic && nameManuallyEdited.value)) return
    form.projectName = result.projectName
    nameManuallyEdited.value = false
    if (!automatic) ElMessage.success('项目名称已重新生成，仍可手工修改')
  } catch (error) {
    if (!automatic) ElMessage.warning(getLocalizedErrorMessage(error, '无法生成项目名称'))
  } finally {
    if (!automatic) nameLoading.value = false
  }
}
const demandReleasePayload = () => ({...projectNamePayload(),requestKey:form.id||form.demandReleaseKey,
  projectName:form.projectName?.trim(),interpretationDomain:form.interpretationDomain?.trim(),taskDescription:form.taskDescription?.trim()})
const canGenerateDemandRelease = payload => hasCompleteProjectNameSource(payload)
  && payload.projectName && payload.interpretationDomain && payload.taskDescription
  && payload.timeRanges.every(item=>item.scheduledStart&&item.scheduledEnd&&item.languageDirections.every(direction=>direction.requiredCount>0))
async function generateDemandRelease(automatic=false,confirmed=false){
  if(automatic&&demandReleaseManuallyEdited.value)return
  const payload=demandReleasePayload()
  if(!canGenerateDemandRelease(payload)){
    if(!automatic){ElMessage.warning('请先填写项目名称、时间、地点、口译方向及人数、领域/行业/产品和工作内容');await locateDialogFieldByLabel(!payload.taskDescription?'工作内容':!payload.interpretationDomain?'领域/行业/产品':'项目名称')}
    return
  }
  if(!confirmed){
    if(automatic&&demandNoticeAutoShown)return
    demandNoticeAutomatic=automatic;demandNoticeAutoShown=true;demandNoticeVisible.value=true
    return
  }
  if(!dialogVisible.value)return
  demandReleaseController?.abort();const controller=demandReleaseController=new AbortController();const sequence=++demandReleaseSequence
  const signature=JSON.stringify(payload),initialContent=form.socialPostRequest;demandReleaseLoading.value=true
  try{
    const result=await generateInterpretationDemandRelease(payload,{signal:controller.signal})
    if(sequence!==demandReleaseSequence||signature!==JSON.stringify(demandReleasePayload())||form.socialPostRequest!==initialContent||(automatic&&demandReleaseManuallyEdited.value))return
    form.socialPostRequest=result.content
    demandReleaseManuallyEdited.value=false
  }catch(error){if(!controller.signal.aborted&&!automatic)ElMessage.error(getLocalizedErrorMessage(error,'生成需求发布失败'))}
  finally{if(sequence===demandReleaseSequence)demandReleaseLoading.value=false}
}
watch(()=>JSON.stringify(demandReleasePayload()),()=>{
  clearTimeout(demandReleaseTimer)
  if(dialogVisible.value&&!demandReleaseManuallyEdited.value)demandReleaseTimer=setTimeout(()=>generateDemandRelease(true),400)
})
const generateProjectName = () => previewProjectName()
const generateEmailSubject = () => notifyEmailSubjectGenerated(form, ElMessage, {includeManagerContact:false})
const handleProjectNameInput = () => {
  nameManuallyEdited.value = true
  namePreviewRequestId += 1
}

const buildPayload = () => {
  const nested = normalizedNestedPayload()
  validateNested(nested)
  return {
    cancellationDetails:form.cancellationDetails,
    statusChangeReason:form.projectStatus!==projectStatusBaseline.value?form.statusChangeReason?.trim()||null:null,
    ...projectContactPayload(form),
    ...(!form.id && form.financeDraft ? { financeDraft: form.financeDraft } : {}),
    ...projectClientManagerPayload(form, clientManagerBaseline.value, !form.id),
    projectName: form.projectName?.trim() || null,
    projectTypes: form.projectTypes,
    taskDescription: form.taskDescription?.trim() || null,
    socialPostRequest: form.socialPostRequest?.trim() || null,

    clientId: form.clientId || null,
    ...projectSubClientPayload(form),
    clientName: form.clientFullName?.trim() || null,
    clientShortName: form.clientShortName?.trim() || null,
    clientCode: form.clientCode?.trim() || null,
    contactName: form.contactName?.trim() || null,
    customerOrderNo: form.customerOrderNo?.trim() || null,
    projectStatus: form.projectStatus,
    locations: form.locations.filter((item) => item?.trim()).map((item) => item.trim()),
    customerBudget: form.customerBudget?.trim() || null,
    requiredInterpreterGender: form.requiredInterpreterGender || null,
    requiredInterpretationLevel: form.requiredInterpretationLevel || null,
    interpreterSpecialRequirements: form.interpreterSpecialRequirements?.trim() || null,
    interpreterHeightRequirement: form.interpreterHeightRequirement?.trim() || null,
    interpreterAppearanceRequirement: form.interpreterAppearanceRequirement?.trim() || null,
    interpreterDressRequirement: form.interpreterDressRequirement?.trim() || null,
    interpreterRequirements:{...form.interpreterRequirements},
    customerConsultationTime: form.customerConsultationTime || null,
    customerConfirmationTime: form.customerConfirmationTime || null,
    interpretationDomain: form.interpretationDomain?.trim() || null,
    filePath: form.filePath?.trim() || null,
    quotationPath: form.quotationPath?.trim() || null,
    contractPath: form.contractPath?.trim() || null,
    contractFiles: form.contractFiles,
    clientRating: form.clientRating || null,
    clientRatingNote: form.clientRatingNote?.trim() || null,
    remarks: form.remarks?.trim() || null,
    emailSubjectPreview: form.emailSubjectPreview?.trim() || null,
    expectedUpdatedAt: form.updatedAt || null,
    roleAssignments: form.roleAssignments,
    ...nested,
  }
}
const assignForm = (detail) => {
  projectStatusBaseline.value=detail.projectStatus||'initial_follow_up'
  const client = clients.value.find((item) => item.id === detail.clientId)
  const knownTranslatorIds = new Set(translators.value.map((item) => item.id))
  for (const item of detail.interpreterAssignments || []) {
    if (!knownTranslatorIds.has(item.translatorId)) {
      translators.value.push({
        id: item.translatorId,
        fullName: item.translatorName,
        resourceCode: item.translatorCode,
        interpretationLevel: item.translatorInterpretationLevel,
        isHistorical: true,
      })
      knownTranslatorIds.add(item.translatorId)
    }
  }
  Object.assign(form, defaultForm(), {
    ...detail,
    contractPath: detail.contractPath || '', contractFiles: [...(detail.contractFiles || [])],
    projectName: detail.projectName || '',
    clientId: detail.clientId || '', ...projectSubClientFields(detail),
    clientShortName: detail.clientShortName || '', clientFullName: detail.clientFullName || '', clientCode: detail.clientCode || '',
    clientDomain: detail.clientDomain || '',
    currentClientManager: detail.currentClientManager || '',
    clientManagerId: detail.clientManagerId || '', clientManagerChangeReason: '',
    managerContact: detail.managerContact || client?.manager_contact || '',
    requiredInterpreterGender: detail.requiredInterpreterGender || '',
    requiredInterpretationLevel: detail.requiredInterpretationLevel || '',
    interpreterSpecialRequirements: detail.interpreterSpecialRequirements || '',
    interpreterHeightRequirement: detail.interpreterHeightRequirement || '',
    interpreterAppearanceRequirement: detail.interpreterAppearanceRequirement || '',
    interpreterDressRequirement: detail.interpreterDressRequirement || '',
    interpreterRequirements:{...emptyInterpreterRequirements(),...(detail.interpreterRequirements||{})},
    locations: detail.locations?.length ? detail.locations.slice() : [''],
    customerConsultationTime: detail.customerConsultationTime || '', customerConfirmationTime: detail.customerConfirmationTime || '',
    timeRanges: normalizeScheduleRanges(detail.timeRanges,detail.locations,detail.languageDirections),
    languageDirections: detail.languageDirections?.length
      ? detail.languageDirections.map((item) => ({ languageIds: item.languageIds?.length ? item.languageIds : [item.sourceLanguageId, item.targetLanguageId], requiredCount: item.requiredCount ?? null }))
      : [emptyLanguageDirection()],
    interpreterAssignments: (detail.interpreterAssignments || []).map(item => ({
      translatorId: item.translatorId,
      clientSelected:Boolean(item.clientSelected),
      translatorLabel: translatorOptionLabel(item),
      cancellationIssues:item.cancellationIssues||[],
      languageIds:item.languageIds||[],...interpreterPricingForm(item),contractPath:item.contractPath||'',
      customerRating: item.customerRating || '',
      assignmentNote: item.assignmentNote || '',
      evaluationNote: item.evaluationNote || '',
    })),
    roleAssignments: detail.roleAssignments || [],
  })
  syncScheduleSummary()
  form.subjectPrefix = extractSubjectPrefix(detail.emailSubjectPreview, form, {includeManagerContact:false}) || extractSubjectPrefix(detail.emailSubjectPreview, form)
  nameManuallyEdited.value = Boolean(detail.projectName)
  demandReleaseManuallyEdited.value=Boolean(detail.socialPostRequest)
}
const resetEditorScroll = async () => { await nextTick(); dialogBodyRef.value?.parentElement?.scrollTo({ top: 0, behavior: 'auto' }) }
const clearEditorTab = async (tab) => {
  if(!canWrite||submitLoading.value||contractBusy.value||submitLocked||tabClearing.value)return
  if(dialogBodyRef.value?.querySelector('[data-screenshot-uploading="true"]')){ElMessage.warning('请等待截图上传完成后再清空');return}
  const recordId=form.id, title=tab==='project'?'项目信息':'译员要求与安排'
  tabClearing.value=true
  try{
    const note=tab==='project'?'清空当前页的项目资料、时间地点方向、合同附件及未保存的价格草稿；订单编号、项目状态和客户经理保留。已单独保存的价格与付款不受影响。':'清空当前页的译员要求及全部译员安排（含单价、加班费和合同路径）。'
    try{await ElMessageBox.confirm(note+'另一选项卡内容保留，点击保存后才生效。是否继续？','清空'+title,{type:'warning',confirmButtonText:'清空本页',cancelButtonText:'取消',closeOnClickModal:false})}catch{return}
    if(!canWrite||!dialogVisible.value||form.id!==recordId||submitLoading.value||contractBusy.value||submitLocked)return
    if(dialogBodyRef.value?.querySelector('[data-screenshot-uploading="true"]')){ElMessage.warning('请等待截图上传完成后再清空');return}
    if(tab==='project'){
      clearTimeout(autoNameTimer);namePreviewRequestId++;nameLoading.value=false
      clearTimeout(demandReleaseTimer);demandReleaseSequence++;demandReleaseController?.abort();demandReleaseLoading.value=false;demandNoticeVisible.value=false
      nameManuallyEdited.value=true;demandReleaseManuallyEdited.value=true
    }
    clearInterpretationTab(form,tab,defaultForm())
    await nextTick()
    if(tab==='project'){clearTimeout(autoNameTimer);clearTimeout(demandReleaseTimer)}
    formRef.value?.clearValidate();clearFieldSearch()
    await resetEditorScroll()
    ElMessage.success('已清空'+title+'，保存后生效')
  }finally{tabClearing.value=false}
}
const clearNewProject = async () => {
  if(form.id||submitLoading.value||submitLocked)return
  try{await ElMessageBox.confirm('清空当前新增内容及草稿，恢复新增时的默认值。是否继续？','清空新增项目',{type:'warning',confirmButtonText:'清空',cancelButtonText:'取消',closeOnClickModal:false})}catch{return}
  if(form.id||submitLoading.value||submitLocked)return
  clearDraft()
  clearTimeout(autoNameTimer);namePreviewRequestId++;nameLoading.value=false
  resetForm()
  clientManagerBaseline.value=localStorage.getItem('user_id')||''
  projectCreateIdempotencyKey.value=createIdempotencyKey()
  await resetEditorScroll()
  formRef.value?.clearValidate()
  startFreshDraft('create')
  ElMessage.success('已清空当前新增内容及草稿')
}
const handleAdd = async () => { dialogTitle.value = '新增口译项目'; resetForm(); editorTab.value = 'project'; clientManagerBaseline.value=localStorage.getItem('user_id')||''; projectCreateIdempotencyKey.value = createIdempotencyKey(); await beginDraft('create'); dialogVisible.value = true; await resetEditorScroll() }
const handleEdit = async (row, useProvidedDetail = false, initialTab = 'project') => {
  const detail = useProvidedDetail ? row : await loadDetail(row.id, true)
  if (!detail) return
  dialogTitle.value = `编辑口译项目 · ${detail.orderNo}`
  assignForm(detail)
  editorStatusPrevious.value=form.projectStatus
  interpreterDraftBaseline=JSON.parse(JSON.stringify(form.interpreterAssignments))
  clientManagerBaseline.value = detail.clientManagerId || ''
  dialogVisible.value = true
  await nextTick()
  editorTab.value = initialTab
  await resetEditorScroll()
  await beginDraft(`edit:${detail.id}`)
  editorStatusPrevious.value=form.projectStatus
  if(canWrite && props.talentToAdd?.id){
    const person=props.talentToAdd
    const exists=form.interpreterAssignments.some(item=>String(item.translatorId)===String(person.id))
    if(!exists)form.interpreterAssignments.push({translatorId:person.id,translatorLabel:translatorOptionLabel(person),clientSelected:false,languageIds:[],rates:[],contractPath:'',customerRating:'',assignmentNote:'',evaluationNote:''})
    editorTab.value='interpreters'
    if(exists)ElMessage.info('该译员已在本项目安排中，无需重复添加')
  }
}
const handleSubmit = async (sendAfterSave = false, emergency = false, sendChat = false) => {
  if (submitLocked) return
  submitLocked = true
  try {
    if (cancellationStatuses.has(form.projectStatus) && projectStatusBaseline.value !== form.projectStatus && !form.cancellationDetails) {
      const note = await requestCancellationReason(form, form.interpreterAssignments)
      if (note == null) return
      form.statusChangeReason = note
    }
    const valid = await formRef.value?.validate().catch(errors => {
      // AppForm 已负责切换页签和聚焦，让用户知道为什么没有提交。
      const message = Object.values(errors || {}).flat().find(issue => issue?.message)?.message
      if (!message) throw errors
      ElMessage.warning(`未保存：${message}`)
      return false
    })
    if (!valid || contractBusy.value) return
    submitLoading.value = true
    const payload = buildPayload()
    const wasNew = !form.id
    const saved = form.id
      ? await projectApi.updateInterpretationProject(form.id, payload)
      : await projectApi.createInterpretationProject({...payload,project_date_window_order_no:form.orderNo}, projectCreateIdempotencyKey.value)
    if (wasNew) requireReport(saved)
    // 完整编辑可能同时更新联系人详情。
    Object.keys(detailCache).forEach(id => { delete detailCache[id] })
    if (saved?.id) detailCache[saved.id] = saved
    ElMessage.success(form.id ? '口译项目已更新' : '口译项目已创建')
    emit('saved',saved)
    clearDraft()
    dialogVisible.value = false
    prepareDelivery(emergency,wasNew&&sendChat)
    if(!wasNew || (sendChat&&!sendAfterSave))await sendConversation(saved?.id||form.id,emergency,wasNew?'':saved?.updatedAt||'',wasNew?null:saved?.statusChangeId)
    if (sendAfterSave) {
      const savedId = saved?.id || form.id
      const consultationId = saved?.consultationId || form.consultationId || ''
      afterReportSaved(() => {
        mailProjectId.value = savedId
        mailConsultationId.value = consultationId
        mailStatusChangeId.value = wasNew?'':saved?.statusChangeId||''
        mailComposerVisible.value = true
      })
    }
    await Promise.all([fetchData(), loadReferenceData()])
  } catch (error) {
    await formRef.value?.applyServerErrors(error)
    const message = getLocalizedErrorMessage(error, '保存失败')
    ElMessage.error(message)
    if (message.includes('时间')) dialogBodyRef.value?.scrollTo({ top: 0, behavior: 'smooth' })
  } finally {
    submitLoading.value = false
    submitLocked = false
  }
}
const setProjectStatusSaving = (id, saving) => {
  const next = new Set(projectStatusSavingIds.value)
  if (saving) next.add(id)
  else next.delete(id)
  projectStatusSavingIds.value = next
}
const padDatePart = (value) => String(value).padStart(2, '0')
const localDateTimeValue = (value = new Date()) => businessDateTimeInputValue(value)
const resetProgressDialog = () => {
  activeProgressProject.value = null
  progressRows.value = []
  selectedProgressStageKey.value = ''
  statusEntryMode.value = 'progress'
  Object.assign(statusForm, { projectStatus: '', effectiveOn: '', changeNote: '',cancellationDetails:null })
  statusFormRef.value?.clearValidate()
}
const cancellationStatuses=new Set(['cancelled','partially_cancelled'])
const requestCancellationReason=async(target,interpreters)=>{const note=await partialCancellationRef.value.open(target.changeNote??target.statusChangeReason??'',{status:target.projectStatus,interpreters,details:target.cancellationDetails});if(note==null)return null;target.cancellationDetails=partialCancellationRef.value.getDetails();return note}
const handleEditorStatusSelect = async (status) => {
  const previous=editorStatusPrevious.value
  if(cancellationStatuses.has(status)&&projectStatusBaseline.value!==status){const note=await requestCancellationReason(form,form.interpreterAssignments);if(note==null){form.projectStatus=previous;return}form.statusChangeReason=note}
  else form.cancellationDetails=null
  editorStatusPrevious.value=form.projectStatus
}
const handleProgressStatusSelect = async (status) => {
  const previous=progressStatusPrevious.value
  if(cancellationStatuses.has(status)&&activeProgressProject.value?.projectStatus!==status){const note=await requestCancellationReason(statusForm,activeProgressProject.value?.interpreterAssignments||[]);if(note==null){statusForm.projectStatus=previous;return}statusForm.changeNote=note}
  else statusForm.cancellationDetails=null
  selectedProgressStageKey.value = ''
  progressStatusPrevious.value=statusForm.projectStatus
}
const selectProgressStage = async (group) => {
  statusEntryMode.value = 'progress'
  selectedProgressStageKey.value = group.key
  progressStatusPrevious.value=group.status
  Object.assign(statusForm, { projectStatus: group.status, effectiveOn: localDateTimeValue(), changeNote: '',cancellationDetails:null })
  statusFormRef.value?.clearValidate()
  await nextTick()
  progressEntryPanelRef.value?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  progressNoteInputRef.value?.focus?.()
}
const loadProgressHistory = async (projectId) => {
  const history = await projectApi.getInterpretationProjectStatusHistory(projectId)
  progressRows.value = Array.isArray(history) ? history : []
}
const openProgress = async (row) => interpretationProgressRef.value.open(row.id)
const confirmStatusChange = async () => {
  const project = activeProgressProject.value
  if (!project || statusSubmitting.value) return
  if(cancellationStatuses.has(statusForm.projectStatus)&&project.projectStatus!==statusForm.projectStatus&&!selectedProgressStageKey.value&&!statusForm.cancellationDetails){const note=await requestCancellationReason(statusForm,project.interpreterAssignments||[]);if(note==null)return;statusForm.changeNote=note}
  if (statusSubmitting.value) return
  statusSubmitting.value = true
  let progressOnly = statusEntryMode.value === 'progress'
  try {
    if (!await statusFormRef.value?.validate().catch(() => false)) return
    if (!progressVisible.value || activeProgressProject.value?.id !== project.id) return
    progressOnly = statusEntryMode.value === 'progress' || Boolean(selectedProgressStageKey.value) || statusForm.projectStatus === project.projectStatus
    const selectedStatus = statusForm.projectStatus
    setProjectStatusSaving(project.id, true)
    const updated = await projectApi.updateInterpretationProjectStatus(project.id, {
      ...statusForm,
      effectiveOn:statusForm.effectiveOn.replace(' ','T')+'+08:00',
      changeNote: statusForm.changeNote.trim(),
      progressOnly,
    })
    const row = tableData.value.find((item) => item.id === project.id)
    if (row) Object.assign(row, updated)
    activeProgressProject.value = updated
    detailCache[project.id] = updated
    await loadProgressHistory(project.id)
    statusForm.projectStatus = progressOnly ? selectedStatus : updated.projectStatus
    progressStatusPrevious.value=statusForm.projectStatus
    statusForm.changeNote = '';statusForm.cancellationDetails=null
    await nextTick()
    statusFormRef.value?.clearValidate()
    ElMessage.success(progressOnly ? '具体进度已添加' : '项目状态已更新')
    if(!progressOnly&&updated.statusChangeId)await sendConversation(updated.id,false,updated.updatedAt||'',updated.statusChangeId)
    if (!progressOnly && (isBlankFilter(searchForm.projectStatus) || (searchForm.projectStatus?.length && !searchForm.projectStatus.includes(updated.projectStatus)))) await fetchData()
  } catch (error) {
    await statusFormRef.value?.applyServerErrors(error)
    ElMessage.error(error?.detail || (progressOnly ? '添加具体进度失败' : '项目状态更新失败'))
  } finally {
    statusSubmitting.value = false
    setProjectStatusSaving(project.id, false)
  }
}
const resetForm = () => { Object.assign(form, defaultForm());editorStatusPrevious.value=form.projectStatus; nameManuallyEdited.value = false; demandReleaseManuallyEdited.value=false; demandReleaseSequence++;demandReleaseController?.abort();demandReleaseLoading.value=false;clearTimeout(demandReleaseTimer); formRef.value?.clearValidate(); clearFieldSearch() }
const onEditorClosed = () => { pauseDraft(); resetForm() }

watch(
  () => [form.projectTypes, form.locations, form.timeRanges, form.languageDirections],
  () => {
    clearTimeout(autoNameTimer)
    if (nameManuallyEdited.value || !dialogVisible.value) return
    autoNameTimer = setTimeout(() => previewProjectName({ automatic: true }), 400)
  },
  { deep: true },
)

const openPathValue = (path) => {
  if (!path?.trim()) return ElMessage.warning('暂无可打开的路径')
  if (!launchOpenPath(path.trim())) ElMessage.error('该路径不在企业允许的网络目录中，已阻止打开')
}
const copyPathValue = async (path) => {
  if (!path?.trim()) return ElMessage.warning('暂无可复制的路径')
  try {
    const copied = await copyTextToClipboard(path.trim())
    if (!copied) return ElMessage.error('复制失败，请手工复制')
    ElMessage.success('路径已复制')
  } catch {
    ElMessage.error('复制失败，请手工复制')
  }
}
const projectPath = async (row) => (await loadDetail(row.id))?.filePath || ''
const openProjectPath = async (row) => openPathValue(await projectPath(row))
const copyProjectPath = async (row) => copyPathValue(await projectPath(row))

onMounted(async () => {
  const editorReady = loadReferenceData()
  void loadResourceRequestStatuses()
  if (!props.embedded && route.query.projectId) {
    await focusRouteProject(editorReady)
  } else {
    await fetchData()
  }
  void loadTranslatorFilters().catch(() => {})
})
watch(
  () => [route.query.projectId, route.query.openEditor],
  ([projectId, openEditor], [previousProjectId, previousOpenEditor]) => {
    if (!props.embedded && projectId && (projectId !== previousProjectId || (openEditor === '1' && previousOpenEditor !== '1'))) {
      void focusRouteProject()
    }
  }
)
onBeforeUnmount(() => { clearTimeout(demandReleaseTimer);demandReleaseController?.abort();clearTimeout(searchTimer); clearTimeout(autoNameTimer); requestController?.abort() })
useProjectStatusSync('interpretation',tableData,{onChanged:()=>{if(!loading.value&&!deleting.value&&!dialogVisible.value)void fetchData()}})
watch(dialogVisible,visible=>{if(!visible){demandNoticeVisible.value=false;demandNoticeAutoShown=false;clearTimeout(demandReleaseTimer);demandReleaseSequence++;demandReleaseController?.abort();demandReleaseLoading.value=false}if(visible){chatAudience.value=[];editorTab.value='project';if(additionalRequirementsRef.value)additionalRequirementsRef.value.open=false}})
</script>

<style scoped>
:deep(.workbench-target-row > td.el-table__cell) { background: var(--el-color-primary-light-9) !important; }
.client-autocomplete-field { width: 100%; }
.client-autocomplete-hint { margin-top: 4px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.4; }
.client-suggestion { display: flex; flex-direction: column; min-width: 0; padding: 4px 0; line-height: 1.45; }
.client-suggestion__meta { overflow: hidden; color: var(--el-text-color-secondary); font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }
.card-header, .advanced-header, .section-title-row, .repeat-title, .order-cell { display: flex; align-items: center; }
.card-header, .advanced-header, .section-title-row, .repeat-title { justify-content: space-between; }
.filter-count { display: inline-flex; min-width: 18px; height: 18px; margin-left: 5px; padding: 0 5px; align-items: center; justify-content: center; border-radius: 9px; color: #fff; background: var(--el-color-primary); font-size: 11px; }
.advanced-panel { max-height: min(560px, calc(100vh - 120px)); overflow-y: auto; }
.advanced-header { margin-bottom: 12px; font-weight: 600; }
.order-cell { min-width: 0; gap: 4px; }
.order-cell :deep(.el-popover__reference-wrapper) { flex: 1; min-width: 0; }
.order-cell :deep(.path-action-buttons) { width: 40px; min-width: 40px; }
.order-cell :deep(.path-action-buttons .el-button) { width: 19px; height: 22px; }
.order-no-link { display: block; width: 100%; height: auto; min-width: 0; padding: 0; overflow: hidden; text-align: left; text-overflow: ellipsis; white-space: nowrap; }
.editor-body { min-height: 0; }
.form-section h4 { margin: 0; font-size: 15px; }
.composite-required-item :deep(.el-form-item__content), .direction-panel { width: 100%; }
.composite-required-item .location-panel { width: 100%; margin-top: 0; }
.section-title-row { margin-bottom: 12px; }
.section-title-row h3 { margin-bottom: 0; }
.repeat-card { margin-bottom: 12px; padding: 12px 12px 0; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; background: var(--el-fill-color-light); }
.location-panel { margin: 4px 0 18px; padding: 14px; border: 1px solid var(--el-border-color-lighter); border-radius: 8px; background: var(--el-fill-color-light); }
.location-panel__header, .location-item__header { display: flex; align-items: center; justify-content: space-between; }
.location-panel__header { gap: 16px; margin-bottom: 12px; }
.location-panel__hint { margin-top: 4px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.4; }
.location-list { margin-bottom: -12px; }
.location-list .el-col { margin-bottom: 12px; }
.location-item { height: 100%; padding: 10px 12px 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; background: var(--el-fill-color-blank); }
.location-item__header { min-height: 28px; margin-bottom: 6px; color: var(--el-text-color-regular); font-size: 13px; font-weight: 600; }
.interpreter-requirement-group { margin: 4px 0 16px; padding: 14px 14px 0; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; background: var(--el-fill-color-light); }
.requirement-group-title { margin-bottom: 12px; color: var(--el-text-color-regular); font-weight: 600; }
.repeat-title { margin-bottom: 8px; color: var(--el-text-color-regular); font-weight: 600; }
.project-progress-link { height: auto; padding: 0; }
.progress-dialog-heading { display: flex; min-width: 0; align-items: baseline; gap: 16px; padding-right: 36px; }
.progress-dialog-title { flex: none; color: var(--el-text-color-primary); font-size: 18px; font-weight: 600; }
.progress-dialog-project { display: flex; min-width: 0; align-items: baseline; gap: 10px; color: var(--el-text-color-secondary); font-size: 12px; }
.progress-dialog-project__item { display: inline-flex; min-width: 0; align-items: baseline; gap: 5px; cursor: text; user-select: text; }
.progress-dialog-project__item--name { flex: 1; }
.progress-dialog-project__label { flex: none; color: var(--el-text-color-placeholder); }
.progress-dialog-project__order-no { color: var(--el-color-primary); font-variant-numeric: tabular-nums; }
.progress-dialog-project__name { min-width: 0; overflow: hidden; color: var(--el-text-color-regular); font-weight: 500; text-overflow: ellipsis; white-space: nowrap; }
.progress-dialog-project__separator { width: 1px; height: 12px; flex: none; background: var(--el-border-color); }
.progress-entry-panel { padding: 12px 14px 4px; border: 1px solid var(--el-color-primary-light-7); border-radius: 8px; background: var(--el-color-primary-light-9); scroll-margin-top: 16px; }
.progress-entry-panel__header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 10px; }
.progress-entry-panel__title { min-width: 0; color: var(--el-text-color-primary); font-weight: 600; white-space: nowrap; }
.progress-entry-panel__selection { color: var(--el-color-primary); }
.progress-entry-mode { display: flex; flex: none; align-items: center; gap: 8px; }
.progress-entry-mode__label { color: var(--el-text-color-secondary); font-size: 12px; }
.progress-entry-form :deep(.el-form-item) { margin-bottom: 10px; }
.progress-status-hint { width: 100%; margin-top: 3px; color: var(--el-text-color-secondary); font-size: 11px; line-height: 1.35; }
.progress-note-control { display: flex; width: 100%; align-items: flex-end; gap: 10px; }
.progress-note-control .el-textarea { min-width: 0; flex: 1; }
.progress-note-control .el-button { flex: none; }
.progress-timeline { padding: 4px 0 0 8px; }
.progress-stage-item { padding-bottom: 24px; }
.progress-stage-item.is-progress-target .progress-stage-heading { margin-left: -8px; padding-left: 8px; border-radius: 6px; background: var(--el-color-primary-light-9); }
.progress-stage-dot { display: block; width: 16px; height: 16px; border: 3px solid var(--el-color-primary-light-5); border-radius: 50%; background: var(--el-color-primary); }
.progress-stage-heading { padding: 1px 0 10px; transition: background-color .15s ease; }
.progress-stage-title { display: flex; align-items: center; gap: 8px; font-size: 16px; line-height: 1.5; }
.progress-stage-add { margin-left: auto; }
.progress-stage-meta, .progress-child-meta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; color: var(--el-text-color-secondary); font-size: 12px; }
.progress-stage-meta { margin-top: 4px; }
.progress-child-list { margin: 2px 0 0 10px; padding-left: 20px; border-left: 1px dashed var(--el-border-color); }
.progress-child-item { position: relative; padding: 8px 0 8px 8px; }
.progress-child-dot { position: absolute; top: 15px; left: -25px; width: 8px; height: 8px; border: 2px solid var(--el-color-primary-light-5); border-radius: 50%; background: #fff; }
.progress-child-note { color: var(--el-text-color-primary); line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.progress-child-meta { margin-top: 5px; }
.progress-stage-empty { margin: 2px 0 0 18px; color: var(--el-text-color-placeholder); font-size: 12px; }
.status-switch-tag.el-tag { display: inline-flex; min-width: 92px; max-width: 100%; align-items: center; justify-content: center; gap: 4px; flex-wrap: nowrap; cursor: pointer; user-select: none; vertical-align: middle; transition: opacity .15s ease; }
.status-switch-tag :deep(.el-tag__content) { display: inline-flex; width: 100%; align-items: center; justify-content: center; gap: 4px; flex-wrap: nowrap; white-space: nowrap; line-height: 1; }
.status-switch-text { line-height: 1; }
.status-switch-caret { width: 10px; height: 10px; flex-shrink: 0; margin: 0; font-size: 10px; }
.status-switch-tag:hover { opacity: .85; }
.status-switch-tag.is-updating { pointer-events: none; opacity: .55; }
.status-option-row { display: inline-flex; width: 100%; align-items: center; gap: 8px; }
.status-current-icon { color: var(--el-color-primary); }
.soft-action-button { --el-button-bg-color: var(--el-color-primary-light-9); --el-button-border-color: var(--el-color-primary-light-7); --el-button-text-color: var(--el-color-primary-dark-2); --el-button-hover-bg-color: var(--el-color-primary-light-8); --el-button-hover-border-color: var(--el-color-primary-light-5); --el-button-hover-text-color: var(--el-color-primary); flex: none; font-weight: 500; }
.subject-preview-field { width: 100%; min-width: 0; }
.subject-preview-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 8px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.5; }
.subject-preview-toolbar .el-button { flex: none; }
.interpreter-add-button { width: 100%; margin-top: 4px; border-style: dashed; color: var(--el-color-primary); background: var(--el-color-primary-light-9); }
.interpreter-add-button:hover { border-style: dashed; background: var(--el-color-primary-light-8); }
.new-language-tag { float: right; margin-left: 8px; }
.language-type-tag { margin-left: 8px; }
.language-manager-hint { margin-bottom: 14px; padding: 10px 12px; border-radius: 6px; color: var(--el-text-color-regular); background: var(--el-fill-color-light); line-height: 1.6; }
.readonly-language { color: var(--el-text-color-secondary); }
.remarks-form-item :deep(textarea) { min-height: 120px; }
:deep(.path-input) { display: flex; width: 100%; gap: 8px; }
:deep(.path-input .el-input) { flex: 1; }
</style>

<style>
.interpretation-advanced-popover, .interpretation-detail-popover, .interpretation-client-popover { max-width: calc(100vw - 32px) !important; }
.interpretation-client-popover .el-descriptions__content { white-space: normal; word-break: break-word; overflow-wrap: anywhere; }
.interpretation-detail-popover .detail-content { max-height: min(560px, calc(100vh - 120px)); overflow-y: auto; }
.interpretation-detail-popover .el-descriptions__content { white-space: normal; word-break: break-word; overflow-wrap: anywhere; }
.interpretation-detail-popover .remarks-detail { min-height: 88px; white-space: pre-wrap; }
.interpretation-editor-dialog { display: flex; max-height: 90vh; flex-direction: column; overflow: hidden; }
.interpretation-editor-dialog .el-dialog__header,
.interpretation-editor-dialog .el-dialog__footer { flex: 0 0 auto; }
.interpretation-editor-dialog .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; padding-top: 12px; }
.interpretation-editor-dialog .el-dialog__footer { border-top: 1px solid var(--el-border-color-lighter); background: var(--el-fill-color-light); box-shadow: 0 -3px 10px rgba(0, 0, 0, 0.04); }
.interpretation-progress-dialog { display: flex; max-height: 90vh; flex-direction: column; overflow: hidden; }
.interpretation-progress-dialog .el-dialog__header,
.interpretation-progress-dialog .el-dialog__footer { flex: none; }
.interpretation-progress-dialog .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; }
.interpretation-progress-dialog .el-dialog__footer { border-top: 1px solid var(--el-border-color-lighter); background: var(--el-fill-color-light); box-shadow: 0 -3px 10px rgba(0, 0, 0, 0.04); }
.language-manager-dialog { display: flex; max-height: 84vh; flex-direction: column; overflow: hidden; }
.language-manager-dialog .el-dialog__header,
.language-manager-dialog .el-dialog__footer { flex: 0 0 auto; }
.language-manager-dialog .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; }
@media (max-width: 768px) {
  .interpretation-card .search-form > .el-form-item { display: flex; width: 100%; margin-right: 0; }
  .interpretation-card .search-form .el-input, .interpretation-card .search-form .el-select { width: 100% !important; }
  .location-panel__header { align-items: flex-start; flex-direction: column; }
  .location-panel__header .el-button { width: 100%; }
  .progress-dialog-heading { align-items: flex-start; flex-direction: column; gap: 5px; }
  .progress-dialog-project { width: 100%; align-items: flex-start; flex-direction: column; gap: 3px; }
  .progress-dialog-project__separator { display: none; }
  .progress-dialog-project__name { white-space: normal; word-break: break-word; }
  .progress-entry-panel__header { align-items: flex-start; flex-direction: column; }
  .progress-entry-mode { width: 100%; justify-content: space-between; }
  .progress-note-control { align-items: stretch; flex-direction: column; }
  .progress-note-control .el-button { align-self: flex-end; }
}
</style>

<style scoped>
.interpretation-type-field { display: flex; align-items: center; gap: 12px; width: 100%; }
.interpretation-task-remarks { display:grid; grid-template-columns:minmax(0,2fr) minmax(0,3fr); gap:24px; align-items:start; margin-bottom:24px; }
.interpretation-project-notes,.demand-release-field { min-width:0; }
.interpretation-project-notes > .el-form-item { margin-bottom:18px; }
.interpretation-requirement-actions { display:flex; flex-wrap:wrap; gap:8px; padding-top:4px; }
.interpretation-requirement-actions :deep(.el-button) { margin-left:0; max-width:100%; }
.demand-release-field { margin-bottom:0; }
.demand-release-editor { width:100%; display:flex; flex-direction:column; gap:12px; }
.demand-release-editor :deep(.el-textarea__inner) { min-height:400px; }
.demand-release-editor > .el-button { align-self:flex-end; }
@media (max-width:1000px) {
  .interpretation-task-remarks { grid-template-columns:minmax(0,1fr); gap:20px; }
  .demand-release-editor :deep(.el-textarea__inner) { min-height:280px; }
}
</style>

<style scoped>
.location-address-fields { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr) minmax(0,2fr); gap:12px; }
.location-address-fields > div { min-width:0; }
.location-address-fields label { display:block; margin-bottom:6px; font-size:13px; color:var(--el-text-color-regular); }
@media (max-width:768px) { .location-address-fields { grid-template-columns:minmax(0,1fr); } }
</style>

<style scoped>
.interpreter-workspace { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:16px; align-items:start; }
.interpreter-workspace__region { min-width:0; margin-bottom:0; }
@media(max-width:1000px) { .interpreter-workspace { grid-template-columns:minmax(0,1fr); } }
</style>

<style scoped>.interpreter-assignment-heading{display:inline-flex;align-items:center;gap:14px;flex-wrap:wrap}.interpreter-assignment-heading .el-checkbox{height:auto}</style>

<style scoped>.interpreter-evaluation-note{width:100%;margin:10px 0}.interpreter-evaluation-note summary{cursor:pointer;color:var(--el-color-primary);margin-bottom:10px}</style>

<style scoped>.additional-interpreter-requirements{margin:12px 0}.additional-interpreter-requirements>summary{cursor:pointer;color:var(--el-color-primary);margin-bottom:14px;line-height:1.6}</style>
<style scoped>.interpreter-selection-field{display:inline-flex;margin-bottom:0}</style>

<style scoped>
.interpretation-tab-actions{display:flex;justify-content:flex-end;margin:0 0 12px;flex-wrap:wrap;gap:8px}
</style>
