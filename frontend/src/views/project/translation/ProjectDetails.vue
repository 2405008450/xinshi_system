<template>
  <el-card class="common-page-card compact-list-card" :class="{'translation-editor-only':props.editorOnly, 'viewport-list-card':!props.editorOnly && !props.embedded}">
    <template v-if="!arrangementMode && !props.editorOnly" #header>
      <div class="card-header">
        <span>{{ props.research ? '非中英项目研究' : arrangementMode ? '项目安排' : '笔译项目管理' }}</span>
        <div v-if="!arrangementMode" class="header-actions">
          <el-button
            :type="defaultExpandSubOrders ? 'primary' : 'default'"
            :plain="defaultExpandSubOrders"
            :aria-pressed="defaultExpandSubOrders"
            title="展开或收起当前页子订单；进入模块时默认收起"
            @click="toggleDefaultSubOrderExpansion"
          >子订单：{{ defaultExpandSubOrders ? '展开' : '收起' }}</el-button>
          <el-button v-if="!deleteMode" @click="subClientQueryVisible = true">子客户查询</el-button>
          <el-button v-if="!deleteMode" @click="statisticsVisible=true">数据统计</el-button>
          <ProjectExportMenu v-if="!deleteMode" module="translation" :build-filters="buildFilterParams" :sort="sortMode" />
          <TableColumnSettings :settings-key="props.research ? 'translation-research' : 'translation-projects'"
            v-model="visibleColumnKeys"
            v-model:secondary-model-value="visibleSubOrderColumnKeys"
            title="笔译项目字段"
            secondary-title="子订单字段"
            secondary-hint="子订单号作为详情入口固定显示；操作列固定保留。"
            :columns="tableColumns"
            :secondary-columns="subOrderTableColumns"
            :column-count="2"
            :secondary-column-count="2"
            @reset="resetColumns"
            @reset-secondary="resetSubOrderColumns"
          />
          <BatchDeleteToolbar
            v-if="canWriteProjects && !props.research"
            :active="deleteMode"
            :selected-count="selectedRows.length"
            :loading="deleting"
            @enter="enterDeleteMode"
            @exit="exitDeleteMode"
            @confirm="confirmBatchDelete"
          ><template #management-actions><el-button :disabled="deleting" @click="orderDeletionHistoryVisible=true">订单删除记录</el-button></template></BatchDeleteToolbar>
          <el-button v-if="canWriteProjects && !deleteMode && !props.research" type="primary" :loading="preparingNewProject" @click="handleAdd">新增项目</el-button>
        </div>
      </div>
    </template>

    <ProjectArrangementLayout v-if="!props.editorOnly" v-model="arrangementPeople" :enabled="arrangementMode" :can-write="canWriteProjects">
    <ArrangementFilterToolbar v-if="arrangementMode" v-model:excluded="excludedArrangementStatuses" v-model:reception="searchForm.customerReceptionTime" v-model:deadline="searchForm.customerDeadlineTime" v-model:column-keys="arrangementColumnKeys" :statuses="projectStatusOptions" :columns="arrangementColumns" @reset-columns="resetArrangementColumns" @search="handleSearch" />
    <AppForm data-auto-draft="off" :inline="true" :model="searchForm" class="search-form project-list-search-form">
      <div class="project-list-primary-filters">
        <el-form-item label="关键词" class="project-list-keyword-filter">
          <el-input v-model="searchForm.keyword" placeholder="母/子订单号、派稿单号、项目名称、文件名称、客户名称或客户单号" clearable @input="handleTextSearch" @keyup.enter="handleSearch" />
        </el-form-item>
        <el-form-item label="项目状态" class="project-list-status-filter">
          <ListFilterSelect v-model="searchForm.projectStatus" collapse-tags :max-collapse-tags="1" placeholder="全部" clearable @change="handleSearch">
            <el-option v-for="item in projectStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </ListFilterSelect>
        </el-form-item>
      </div>
      <el-form-item class="project-list-search-actions">
        <el-button type="primary" @click="handleSearch">查询</el-button>
        <el-button @click="resetSearch">重置</el-button>
        <ProjectStatusExclusionControl v-if="!arrangementMode" :model-value="excludedArrangementStatuses" :statuses="projectStatusOptions" @update:model-value="updateExcludedStatuses" />
        <AdvancedFilterPopover v-model:visible="advancedVisible" :count="advancedFilterCount" popper-class="translation-advanced-filter-popover" @clear="clearAdvancedFilters" @reset="resetSearch">
          <CompactFilterGrid
            :fields="translationAdvancedFilterFields"
            :model="searchForm"
            @update="updateConfiguredFilter"
            @text-input="handleConfiguredTextInput"
            @change="handleSearch"
            @enter="handleSearch"
          />
        </AdvancedFilterPopover>
      </el-form-item>
    </AppForm>

    <p v-if="props.research" class="research-scope-hint">自动显示含非中英方向的项目（包括子订单）。中译英、英译中方向排除；多方向项目含任一其他方向即纳入。</p>

    <div class="list-table-region" :class="{'viewport-list-table':!props.embedded}">
    <span v-if="listRefreshing" role="status">更新中…</span>
    <ProjectArrangementTable v-if="arrangementMode" :projects="tableData" :columns="visibleArrangementColumns" :people="arrangementPeople" :can-write="canWriteProjects && !deleteMode" :loading="loading" :offset="(pagination.page-1)*pagination.limit" :format-returns="formatTranslatorReturnTimes" :status-label="getStatusLabel" @changed="fetchData()">
      <template #header="{column}"><TranslationProjectColumnHeader :column="column" :context="projectFieldContext" /></template>
      <template #field="{row,column}"><TranslationProjectFieldCell :row="row" :column="column" :context="projectFieldContext" /></template>
    </ProjectArrangementTable>
    <el-table v-else :height="props.embedded ? undefined : '100%'"
      ref="projectTableRef"
      class="project-table project-detail-list-table"
      :data="tableData"
      v-loading="loading"
      row-key="id"
      :row-class-name="projectRowClass"
      border
      :expand-row-keys="expandedProjectRowKeys"
      @expand-change="handleProjectExpandChange"
      @selection-change="handleDeleteSelectionChange"
      @row-contextmenu="openArrangementHistory"
    >
<OrderedTableColumns :settings-key="props.research ? 'translation-research' : 'translation-projects'">
      <el-table-column v-if="deleteMode" type="selection" width="48" fixed="left" />
      <el-table-column
        type="expand"
        width="1"
        class-name="project-expand-column"
        label-class-name="project-expand-column"
      >
        <template #default="{ row }">
          <div class="sub-order-panel" v-loading="row.subOrdersLoading">
            <el-alert v-if="row.subOrdersError" type="error" :closable="false" :title="row.subOrdersError"><el-button link @click="ensureListSubOrders(row)">重试</el-button></el-alert>
            <div class="sub-order-panel__header">
              <div class="sub-order-panel__meta">
                <span>子订单列表</span>
                <el-tag v-if="hasSubOrderListFilter()" size="small" type="info">
                  匹配 {{ getSubOrderCount(row) }} / 共 {{ getTotalSubOrderCount(row) }} 条
                </el-tag>
                <el-tag v-else size="small" type="info">共 {{ getTotalSubOrderCount(row) }} 条</el-tag>
                <el-tag v-if="hasMoreSubOrders(row)" size="small" type="warning">当前仅显示前 {{ SUB_ORDER_PREVIEW_LIMIT }} 条</el-tag>
              </div>
              <div class="sub-order-panel__actions">
                <el-button v-if="canWriteProjects" type="primary" plain @click="openBatchDialog(row)">
                  按数量批量新增<span class="sub-order-action-note">（暂不用）</span>
                </el-button>
                <el-button v-if="canWriteProjects" type="primary" plain @click="openBatchDialog(row, 'directory')">
                  从文件夹选择<span class="sub-order-action-note">（暂不用）</span>
                </el-button>
                <el-button v-if="getTotalSubOrderCount(row) > 0" type="primary" plain @click="goToSubOrderManagement(row)">子订单管理</el-button>
              </div>
            </div>
            <el-table class="sub-order-table" data-main-table-tools="off" :data="getVisibleSubOrders(row)" row-key="id" :tree-props="{children:'previewChildren'}" default-expand-all :indent="18" max-height="400" border size="small">
              <el-table-column type="index" label="序号" width="64" fixed="left" />
<OrderedTableColumns settings-key="translation-projects" section="secondary">
              <el-table-column label="子订单号" min-width="250">
                <template #header><ClickableColumnHeader label="子订单号" hint="点击子订单号查看详情" /></template>
                <template #default="{ row: subRow }">
                  <div class="sub-order-identity">
                  <BusinessDetailPopover :row="subRow" title="子订单详情" :items="subOrderDetailItems(row, subRow)" :status-label="getStatusLabel" :status-type="getStatusType">
                    <template #reference>
                      <el-button type="primary" link class="sub-order-no-link business-clickable-cell" :title="`${subRow.subOrderNo}（点击查看详情）`" @click.stop>
                        {{ subRow.subOrderNo || '-' }}
                      </el-button>
                    </template>
                  </BusinessDetailPopover>
                  <span class="sub-order-level">{{ subRow.previewLevel }}级 · {{ subRow.previewKind }}</span>
                  </div>
                </template>
              </el-table-column>
              <el-table-column column-key="subProjectName" v-if="isSubOrderColumnVisible('subProjectName')" min-width="220">
                <template #header>
                  <div class="sub-order-name-header">
                    <span>文件名称</span>
                    <el-button
                      v-if="canWriteProjects"
                      type="primary"
                      link
                      size="small"
                      :icon="Check"
                      :loading="expandedInlineSaving"
                      :disabled="getExpandedInlinePendingCount(row.id) === 0"
                      title="保存全部文件名称"
                      @click="saveAllInlineNames('expanded', row.id)"
                    >保存全部{{ getExpandedInlinePendingCount(row.id) ? `（${getExpandedInlinePendingCount(row.id)}）` : '' }}</el-button>
                  </div>
                </template>
                <template #default="{ row: subRow }">
                  <InlineSubProjectName
                    :allow-missing-extension="!!subRow.folderInfo" :sub-order-id="subRow.id"
                    :model-value="subRow.subProjectName"
                    :editable="canWriteProjects"
                    @pending-change="handleInlinePendingChange('expanded', subRow, $event)"
                    @saved="handleInlineSubOrderSaved(subRow, $event, 'expanded')"
                  />
                </template>
              </el-table-column>
              <el-table-column v-if="canReadProjectFiles && isCertificateClient(row)" label="文件类型二级" min-width="208">
                <template #default="{row:child}"><span v-if="isSummaryChild(child,row)">—</span><OrderCertificateField v-else :row="child" :disabled="!canWriteProjects || deleteMode" /></template>
              </el-table-column>
              <el-table-column column-key="status" v-if="isSubOrderColumnVisible('status')" prop="status" label="状态" min-width="120">
                <template #default="{ row: subRow }">
                  <el-tag :type="getStatusType(subRow.status)" size="small">{{ getStatusLabel(subRow.status) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column column-key="languagePair" :formatter="child=>certificateDirection(child.languagePair,isCertificateClient(row))" v-if="isSubOrderColumnVisible('languagePair')" prop="languagePair" label="翻译方向" min-width="120" />
              <el-table-column column-key="wordCountMatrix" v-if="isSubOrderColumnVisible('wordCountMatrix')" label="工作量统计" width="200" min-width="180">
                <template #header><ClickableColumnHeader label="工作量统计" hint="点击查看子订单工作量统计" /></template>
                <template #default="{ row: subRow }">
                  <div class="word-count-list-cell">
                    <WordCountMatrixPopover v-model="subRow.wordCountMatrix" entity-type="suborder" :entity-id="subRow.id"
                      :bank-order="canRecount && isCertificateClient(row) && !deleteMode && !isSummaryChild(subRow,row) ? subRow : null" title="子订单工作量统计" @saved="fetchData">
                      <template #reference>
                        <el-button
                          type="primary"
                          link
                          class="word-count-compact-link business-clickable-cell"
                          :title="getWordCountListSummary(subRow).title"
                        >
                          <span class="compact-cell-value">
                            <span class="compact-cell-value__primary">{{ getWordCountListSummary(subRow).primary }}</span>
                            <span
                              v-if="getWordCountListSummary(subRow).extraCount"
                              class="compact-cell-value__count"
                            >+{{ getWordCountListSummary(subRow).extraCount }}</span>
                          </span>
                        </el-button>
                      </template>
                    </WordCountMatrixPopover>
                    <el-button v-if="canRecount && !deleteMode && !subRow.pageSplit" link type="primary" @click.stop="recount(row,subRow)">重新提取工作量</el-button>
                    <OrderWordCountSource :order="subRow" compact />
                  </div>
                </template>
              </el-table-column>
              <el-table-column column-key="assignedTranslators" v-if="isSubOrderColumnVisible('assignedTranslators')" label="已分配译员" min-width="120">
                <template #default="{ row: subRow }">
                  <AssignedTranslatorCell v-model:expanded="expandedTranslators[subRow.id]" :row="subRow" />
                </template>
              </el-table-column>
              <el-table-column column-key="translatorReturnTime" v-if="isSubOrderColumnVisible('translatorReturnTime')" label="译员回稿时间" min-width="222">
                <template #header><ClickableColumnHeader label="译员回稿时间" hint="点击回稿时间编辑译员任务完成情况及价格" /></template>
                <template #default="{ row: subRow }">
                  <TranslatorCompletionPopover
                    v-model:expanded="expandedTranslators[subRow.id]"
                    paired
                    :translators="subRow.assignedTranslators"
                    :load="subRow.listProjection ? async () => (await getSubOrder(subRow.id)).assignedTranslators || [] : null"
                    :status="subRow.status"
                    :editable="canWriteProjects"
                    :save="(completions) => saveSubOrderTranslatorCompletions(subRow, completions)"
                  />
                </template>
              </el-table-column>
              <el-table-column label="情况分析" width="120" fixed="right" align="center">
                <template #default="{row:subRow}"><el-button link type="primary" @click="researchProject={...subRow,orderNo:subRow.subOrderNo,sourceFileName:subRow.subProjectName,researchEntityType:'suborder'}">情况分析</el-button></template>
              </el-table-column>
              <el-table-column label="操作" width="88" fixed="right" align="center">
                <template #default="{ row: subRow }">
                  <PrimaryEditButton v-if="canWriteProjects" @click="openSubOrderEditorFromList(row, subRow)" />
                </template>
              </el-table-column>
            </OrderedTableColumns>
</el-table>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="序号" :width="PROJECT_LIST_COLUMN_WIDTHS.indexExpandable" align="center">
        <template #default="{ row, $index }">
          <div class="index-cell">
            <span>{{ (pagination.page - 1) * pagination.limit + $index + 1 }}</span>
            <TableExpandButton
              v-if="getSubOrderCount(row)"
              :expanded="isProjectExpanded(row)"
              :count="getSubOrderCount(row)"
              expand-label="展开子订单"
              collapse-label="收起子订单"
              @click="toggleProjectExpansion(row)"
            />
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
        :show-overflow-tooltip="column.key !== 'sourceFileName' && column.showOverflowTooltip !== false"
        :class-name="getSortColumnClass(column.key)"
        :label-class-name="getSortColumnClass(column.key)"
      >
        <template #header><TranslationProjectColumnHeader :column="column" :context="projectFieldContext" /></template>
        <template #default="{ row }"><TranslationProjectFieldCell :row="row" :column="column" :context="projectFieldContext" /></template>
      </el-table-column>
      <el-table-column v-if="props.research" label="情况分析" width="120" fixed="right" align="center">
        <template #default="{ row }"><el-button link type="primary" @click="researchProject=row">情况分析</el-button></template>
      </el-table-column>
      <el-table-column v-if="!deleteMode" label="操作" :width="PROJECT_LIST_COLUMN_WIDTHS.actions" fixed="right" align="center">
        <template #default="{ row }">
          <ProjectListRowActions
            :editable="canWriteProjects" :show-start-request="canWriteProjects" :conversation-project="{module:'translation',id:row.id}"
            :start-request-label="resourceRequestActionLabel(row.id)"
            @edit="handleEdit(row)"
            :extra-actions="projectExtraActions"
            @extra-command="handleProjectExtraAction($event, row)"
            @start-request="startResourceRequest(row)"
          />
        </template>
      </el-table-column>
    </OrderedTableColumns>
</el-table>

    </div>

    <el-pagination
      :key="paginationViewKey"
      data-auto-draft="off"
      v-model:current-page="pagination.page"
      v-model:page-size="pagination.limit"
      :total="pagination.total"
      :page-sizes="[10, 20, 50]"
      :layout="pagination.total > pagination.limit ? 'slot, sizes, prev, pager, next, jumper' : 'slot, sizes, prev, pager, next'"
      @size-change="handlePageSizeChange"
      @current-change="handlePageChange"
    ><span class="project-pagination-summary">共 {{ pagination.total }} 个母订单</span></el-pagination>
    </ProjectArrangementLayout>

    <DraggableFormDialog v-model="arrangementHistoryVisible" class="arrangement-history-dialog" :title="`项目安排 · ${arrangementHistoryProject?.orderNo || ''}`" width="min(1120px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close>
      <ArrangementPlanPanel v-if="arrangementHistoryVisible && arrangementHistoryProject" :project-id="arrangementHistoryProject.id" :can-write="canWriteProjects" @changed="fetchData()" />
      <template #footer><el-button @click="arrangementHistoryVisible=false">关闭</el-button></template>
    </DraggableFormDialog>
    <CustomerQuotationDialog v-model="quotationVisible" :draft="form.quotationDraft" :draft-project="quotationDocumentProject" defer-save @update:draft="applyQuotationDraft" />
    <DeferredWindow :active="statementVisible"><CustomerStatementDialog :client-context="statementContext" :billing-month="statementContext?.month" settlement-scope="standard" @saved="onStatementRequiredSaved" v-model="statementVisible" /></DeferredWindow>
    <DraggableFormDialog
      v-model="dialogVisible"
      class="project-editor-dialog"
      :data-auto-draft="form.id ? undefined : 'off'"
      append-to-body
      :z-index="props.editorZIndex"
      width="min(1160px, calc(100vw - 32px))"
      top="5vh"
      @closed="onProjectDialogClosed"
    >
      <template #header>
        <div class="project-editor-header">
          <DialogFieldSearchHeader
            ref="fieldSearchRef"
            v-model="fieldSearchKeyword"
            :title="dialogTitle"
            :fetch-suggestions="fetchFieldSuggestions"
            @select="locateDialogField"
            @clear="clearFieldSearch"
          >
            <template v-if="form.id" #actions>
              <span class="project-editor-identity" @mousedown.stop>{{ form.orderNo }} · {{ form.projectName }}</span>
            </template>
          <template #tools><ProjectDateAdjustment kind="translation" :model="form" :disabled="!canWriteProjects || submitLoading" @adjusted="form.id && fetchData()" /><ProjectConsultationLinkBar v-if="form.id" project-type="translation" :project-id="form.id" @linked="fetchData()" @unlinked="fetchData()" /></template></DialogFieldSearchHeader>
          <div class="project-editor-header__actions" @mousedown.stop>
            <ProjectShortNotes :project-id="form.id" :project-updated-at="form.updatedAt" :can-write="canWriteProjects" :disabled="submitLoading" @saved="onSimpleRequirementSaved" />
          </div>
        </div>
      </template>
      <div ref="editorBodyRef" class="editor-body" @pointerdown.capture="guardFirstClient"
        @click.capture="guardFirstClient" @beforeinput.capture="guardFirstClient" @keydown.capture="guardFirstClient">
        <AppForm :key="createClearGeneration" number-scope="translation" number-field="orderNo" :number-date="form.projectDate || undefined" :number-active="dialogVisible && !form.id"  ref="formRef" :model="form" :rules="rules" :disabled="!canWriteProjects" :saved-sync-enabled="!!form.id" data-auto-draft="off" label-width="120px">
          <template #number-actions>
            <el-button v-if="!form.id && canWriteProjects" :disabled="submitLoading || contractBusy" link type="warning" title="清空当前新增内容及草稿，不影响已保存项目" @click="clearNewProject">清空</el-button>
            <el-button v-if="!form.id && canWriteProjects" :disabled="submitLoading || contractBusy" link type="primary" title="目前只支持复用母订单（无论是否包含子订单）的信息。" @click="reuseProjectVisible=true">复用项目信息</el-button>
          </template>
          <MotherSplitReviewNotice :review="form.motherSplitReview" @edit="editMotherAfterSplit" />
          <el-alert v-if="form.pendingOriginalFileSplit" type="warning" :closable="false" show-icon title="原文件已保留为 .001，本次新增从 .002 开始">
            原文件“{{ form.pendingOriginalFileSplit }}”及其资料已加入待建子订单，将随母订单保存。请在“新增母订单”核对并重新命名上级订单，使用不带扩展名或后缀的汇总名称。
          </el-alert>
          <el-checkbox v-if="form.motherSplitReview?.required && projectDialogTab==='basic'" v-model="form.motherSplitReviewed">已核对并调整母订单名称及上述项目内容，随本次保存确认</el-checkbox>
          <TranslationClientRow v-if="!form.id" v-model:short-name="form.clientShortName" v-model:full-name="form.clientName"
            :client-id="form.clientId" :fetch-parent-client-suggestions="fetchParentClientSuggestions"
            @select="handleClientSelect" @input="handleClientShortNameInput" @clear="clearSelectedClient" />
          <el-tabs v-model="projectDialogTab" class="editor-tabs project-editor-tabs" :before-leave="contractReady">
            <el-tab-pane v-for="motherTab in motherOrderTabs" :key="motherTab.name" :label="motherTab.label" :name="motherTab.name" :disabled="motherTab.disabled">
              <template #label><span :title="motherTab.name === 'parentchildren' && form.id ? batchChildOrderHint : undefined">{{ motherTab.label }}</span></template>
              <div v-if="motherTab.name === (projectDialogTab === 'parentchildren' ? 'parentchildren' : 'basic')">
              <template v-if="motherTab.name === 'parentchildren'">
                <FolderExtractionOptions v-model="form.fileExtractionMode" v-model:count-options="fileCountOptions" :disabled="submitLoading" />
                <div class="folder-creation-intro">
                  <CollapsibleHint v-if="form.id" title="从项目文件夹创建订单：填写提示">
                    <div class="folder-creation-intro__text">
                      <span>选择提取内容 → 读取本地或 UNC 文件夹 → 核对预览和统计 → 按目录导入</span>
                      <small>确认导入会立即创建子订单，母订单名称和原文路径取自根文件夹。系统自动打开“子订单管理”，请核对各文件的我司统计，补填无法提取的数值。</small>
                    </div>
                  </CollapsibleHint>
                  <CollapsibleHint v-else title="从项目文件夹创建订单：填写提示">
                    <div class="folder-creation-intro__text"><span>读取根路径 → 自动提取目录与文件名 → 完善信息 → 保存登记</span><small>子订单名称从路径自动提取，无需重复填写；点击保存后才正式登记。发送前需完成子订单工作量汇总，紧急预告可跳过汇总。</small></div>
                  </CollapsibleHint>
                  <el-button v-if="canWriteProjects" type="primary" :disabled="!!form.id && !canBatchAddChildOrders" @click="openBatchDialog(form,'unc')">读取路径</el-button>
                </div>
                <el-alert v-if="form.id" :title="batchChildOrderHint" type="info" :closable="false" show-icon />
                <DraftFolderRecount v-if="!form.id && form.pendingFolderImport" :form="form" :options="fileCountOptions"
                  :certificate="!!contactFileTypeDefault" :disabled="submitLoading || !canWriteProjectFiles || !form.originalStoragePath || pendingFolderPathComparison?.nameMismatch"
                  @updated="pendingReviewedKey=''" />
                <FolderRootComparison v-if="pendingFolderPathComparison" :comparison="pendingFolderPathComparison" />
              </template>
              <CollapsibleHint v-if="!form.id && motherTab.name === 'basic'"><el-alert  title="本选项卡仅用于新增母订单和母订单有多个翻译方向、自动生成子订单的情况。如在新增母订单的过程中需要补充子订单，请填写完本选项卡内容后，再到“补充子订单”选项卡补充。" type="info" :closable="false" show-icon class="sub-order-alert" /></CollapsibleHint>
              <div class="form-section">
                <div class="project-key-fields unified-form-section unified-key-fields">
                  <div class="project-key-fields__header unified-section-header">
                    <div>
                      <h3>关键必填信息</h3>
                      <p>请优先完成以下内容，再补充其余项目资料。</p>
                    </div>
                    <el-tag type="danger" effect="plain">请完成必填项</el-tag>
                  </div>
                  <FolderExtractionOptions v-if="!form.id && motherTab.name === 'basic' && canReadProjectFiles"
                    v-model="form.fileExtractionMode" v-model:count-options="fileCountOptions" single :disabled="!canWriteProjectFiles || submitLoading" />
                  <el-row :gutter="16">
                    <el-col v-if="!form.id && motherTab.name === 'basic' && canReadProjectFiles" :xs="24" :md="12">
                      <el-form-item label="原文路径" prop="originalStoragePath" data-field-key="originalStoragePath">
                        <el-input v-model="form.originalStoragePath" clearable :disabled="!canWriteProjectFiles || form.pageSplit?.role === 'source'"
                          placeholder="填写本地或 UNC 的文件或文件夹完整路径" @change="onSourceEdited" />
                        <SingleSourceExtraction v-if="dialogVisible" :ref="setSingleSourceRef" :certificate="!!contactFileTypeDefault && !summaryMother" @certificate="applyMotherCertificate" :path="form.originalStoragePath"
                          :current-certificate="motherCounterCertificate" @bank-variant="setMotherBankVariant"
                          :extraction-mode="form.fileExtractionMode" :count-options="fileCountOptions"
                          :company-counts="form.wordCountMatrix?.company"
                          :folder-imported="!!form.pendingFolderImport"
                          :disabled="!canWriteProjectFiles || !canWriteProjects || submitLoading || form.pageSplit?.role === 'source'"
                          :can-apply-counts="canApplySingleSourceCounts"
                          @image-report="singleImageReport = $event"
                          @file-name="form.sourceFileName = $event" @counts="applySingleSourceCounts" />
                      </el-form-item>
                    </el-col>
                    <el-col :xs="24" :md="!form.id && motherTab.name === 'basic' && canReadProjectFiles ? 12 : 24">
                      <el-form-item label="项目名称" prop="sourceFileName" data-field-key="sourceFileName" data-dialog-field-search-aliases="文件名称,原文文件名">
                        <ReadonlyField
                          v-if="motherTab.name === 'parentchildren' || form.pageSplit?.role === 'source'"
                          :model-value="form.id || form.pendingFolderImport ? form.sourceFileName : ''"
                          source="auto"
                          placeholder="读取路径后自动填写"
                          tooltip="从读取的路径自动提取"
                        />
                        <el-input
                          v-else
                          v-model="form.sourceFileName"
                          clearable
                          maxlength="255"
                          show-word-limit
                          :placeholder="parentOrderNameAllowed ? '母订单项目名称可不带扩展名' : '每个订单只填一个真实文件名，必须保留扩展名'"
                        />
                        <CollapsibleHint><div class="project-name-hint">{{ motherTab.name === 'parentchildren' ? '不能在此处直接登记文件名。请点击右上角的「读取路径」，通过路径获取多个文件或多级文件夹及其中的文件。' : !form.id ? '可手动填入真实文件名（含扩展名），或从左侧原文路径提取。' : '从文件夹创建母子订单时，母订单取根文件夹名，子订单取对应的文件或文件夹名。' }}</div></CollapsibleHint>
                      </el-form-item>
                    </el-col>
                  </el-row>
                  <TranslationClientRow v-if="form.id" v-model:short-name="form.clientShortName" v-model:full-name="form.clientName"
                    :client-id="form.clientId" :fetch-parent-client-suggestions="fetchParentClientSuggestions"
                    @select="handleClientSelect" @input="handleClientShortNameInput" @clear="clearSelectedClient" />
<ProjectSubClientFields :project="form" @change="values=>Object.assign(form,values)" :active="dialogVisible" />
<ProjectClientContactFields :key="contactFormRevision" v-model:contact-edits="form.clientContactEdits" :active="dialogVisible" v-model:contact-job-title="form.clientContactJobTitle" v-model:contact-department="form.clientContactDepartment" v-model:contact-company="form.clientContactCompany" :client-id="form.clientId" :sub-client-id="form.secondSubClientId || form.subClientId" v-model:contact-name="form.contactName" v-model:contact-method="form.clientContactMethod" v-model:contact-description="form.clientContactDescription" v-model:contact-version="form.clientContactVersion" v-model:contacts-visible="form.clientContactsVisible">
  <template v-if="contactFileTypeDefault && projectFilesTabRef" #afterName>
    <TranslationContactFileTypes :summary="summaryMother || !!splitMother" :project-id="form.id" v-model="projectFilesTabRef.fileTypes" :default-type="contactFileTypeDefault"
      :disabled="!!splitMother || !canWriteProjectFiles || projectFilesTabRef.fileLoading || !!projectFilesTabRef.fileLoadError || submitLoading" />
    <el-col v-if="splitMother?.certificate" :xs="24" :md="8">
      <el-form-item label="文件类型二级" data-dialog-field-search-aliases="银行流水版本 原单剩余" data-field-key="projectFileTypeLevel2">
        <OrderCertificateField :row="splitMother" :disabled="!canWriteProjects || !canWriteProjectFiles || submitLoading" />
        <small>仅对应原单剩余页，选版及核实后立即保存。</small>
      </el-form-item>
    </el-col>
  </template>
</ProjectClientContactFields>

                  <div class="project-direction-fields">
                    <el-form-item label="项目子类型" prop="serviceContent" data-dialog-field-search-aliases="服务内容 项目类型" data-field-key="serviceContent">
                      <TranslationServiceContentSelect v-model="form.serviceContent" />
                      <TranslationProjectTypeHint />
                      <OrderFieldHint :order="form" field="serviceContent" />
                    </el-form-item>
                    <el-form-item label="翻译方向" prop="languagePair" data-field-key="languagePair">
                        <div class="language-pair-history-row"><LanguagePairSelect :certificate-client="isCertificateClient(form)" allow-quick-input v-model="form.languagePair" :hint-reset-key="dialogVisible"><template #hint><CollapsibleHint><p>选择多个方向，保存时按方向自动拆分为一级子订单；已有文件子订单的，拆分为其下的二级子订单。项目子类型中的校对、盖章、润色、审核不作为拆单方向。</p></CollapsibleHint></template></LanguagePairSelect><el-button v-if="canWriteProjects" :disabled="!form.clientId" :title="form.clientId?'从同客户历史项目同步翻译方向':'请先选择已登记客户'" @click="directionHistoryVisible=true">同客户历史项目</el-button></div>
                      <OrderFieldHint :order="form" field="languagePair" />
                    </el-form-item>
                  </div>
                  <el-row :gutter="16">
                    <el-col :xs="24">
                      <el-form-item label="工作量统计" :prop="motherTab.name === 'parentchildren' ? undefined : 'wordCountMatrix'" data-field-key="wordCountSummary">
                        <div v-if="motherTab.name === 'parentchildren' && (form.id || !isDirectionOnlySplit(form))">
                          <div>此处暂不填写。请先填写子订单的我司统计或客户统计，再汇总至母订单；完成汇总后才能正式发送邮件或会话。</div>
                          <div>{{ form.wordCountMatrixSource === 'suborder_aggregate' ? formatWordCountSummary(form) : '尚未汇总子订单工作量' }}</div>
                          <OrderWordCountSource :order="form" />
                          <el-button type="primary" plain @click="goToSubOrderManagement(form)">打开子订单管理（填写工作量并汇总）</el-button>
                        </div>
                        <div v-else class="word-count-summary">
                          <div>
                            <span>{{ formatWordCountSummary(form) }}</span>
                            <EmbeddedImageReport v-if="!form.id && motherTab.name === 'basic'" :report="singleImageReport" />
                          </div>
                          <OrderWordCountSource :order="form" />
                          <WordCountMatrixPopover
                            :source-path="canReadProjectFiles ? form.originalStoragePath : undefined"
                            :source-is-summary="summaryMother"
                            :can-sync-source-path="canRecount" @update:source-path="form.originalStoragePath = $event"
                            :ref="setProjectWordCountRef" :certificate-client="!form.id && !!contactFileTypeDefault && !summaryMother" @certificate="applyMotherCertificate"
                            :bank-order="form.id && canRecount && contactFileTypeDefault && !summaryMother && !splitMother ? form : null"
                            @clear-split="clearMotherSplit"
                            :current-certificate="motherCounterCertificate" @bank-variant="setMotherBankVariant"
                            :model-value="form.wordCountMatrix"
                            @update:model-value="setProjectWordCountMatrix"
                            v-model:pending-draft="form.wordCountPendingDraft"
                            draft-scope="translation-project"
                            entity-type="project"
                            :entity-id="form.id"
                            title="项目工作量统计"
                            @saved="handleProjectWordCountSaved"
                          >
                            <template #reference><el-button type="primary" link>展开工作量统计</el-button></template>
                          </WordCountMatrixPopover>
                          <el-button v-if="!form.id && isDirectionOnlySplit(form)" type="primary" link
                            @click="goToSubOrderManagement(form)">查看方向子订单</el-button>
                        </div>
                        <WordCountDeadlineHint v-if="dialogVisible" :project-id="form.id" :matrix="form.wordCountMatrix"
                          :received-at="form.customerReceptionTime" :manager-id="form.clientManagerId" />
                      </el-form-item>
                      <div class="project-finance-controls">
                        <div class="project-finance-actions">
                          <el-form-item label="价格与付款"><el-button type="primary" plain @click="openCustomerFinance(form)">价格与付款</el-button>
                            <CollapsibleHint><div class="form-tip">单价填写期限与工作量统计相同。打开价格与付款可查看截止日、逾期提示和记录。</div></CollapsibleHint>
                          </el-form-item>
                        </div>
                        <div class="project-client-documents">
                          <el-form-item label="客户类型" prop="customerType"><el-select v-model="form.customerType" clearable placeholder="请选择客户类型" @clear="form.customerType=null;applyDocumentDefaults()" @change="applyDocumentDefaults"><el-option v-for="item in customerTypes" :key="item" :label="item" :value="item" /></el-select></el-form-item>
                        </div>

                      </div>
                    </el-col>
                  </el-row>
                  <el-row :gutter="16">
                    <el-col :xs="24" :md="12"><el-form-item label="客户接单时间" prop="customerReceptionTime" data-field-key="customerReceptionTime"><el-date-picker v-model="form.customerReceptionTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" style="width: 100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
                    <el-col :xs="24" :md="12"><el-form-item label="客户交稿时间" prop="customerDeadlineTime" data-field-key="customerDeadlineTime"><el-date-picker v-model="form.customerDeadlineTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" style="width: 100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /><OrderFieldHint :order="form" field="customerDeadlineTime" /></el-form-item></el-col>
                  </el-row>
                  <el-row v-if="canReadProjectFiles && (form.id || motherTab.name !== 'basic')" :gutter="16" justify="end">
                    <el-col :xs="24" :md="12"><el-form-item label="原文路径" prop="originalStoragePath" data-field-key="originalStoragePath"><el-input v-model="form.originalStoragePath" clearable :disabled="!canWriteProjectFiles || projectFilesTabRef?.fileLoading || !!projectFilesTabRef?.fileLoadError" placeholder="与项目文件中的原文路径同步" @change="onSourceEdited" /></el-form-item></el-col>
                  </el-row>
                <ProjectCustomerRequirements module="translation" :project="form" @apply="values => Object.assign(form, values)" />
                <el-form-item label="客户专业要求" prop="customerRequirementProfessional" data-field-key="customerRequirementProfessional">
                  <el-input v-model="form.customerRequirementProfessional" type="textarea" :rows="2" placeholder="请输入客户专业要求；如确无要求，可填写无" />
                <OrderFieldHint :order="form" field="customerRequirementProfessional" /></el-form-item>
                <el-form-item label="客户特殊要求" prop="customerRequirementSpecial" data-field-key="customerRequirementSpecial">
                  <el-input v-model="form.customerRequirementSpecial" type="textarea" :rows="2" placeholder="请输入客户特殊要求；如确无要求，可填写无" />
                <OrderFieldHint :order="form" field="customerRequirementSpecial" /></el-form-item>
                <el-form-item label="补充说明" prop="remarks" class="project-supplementary-notes" data-field-key="remarks" data-dialog-field-search-aliases="备注 项目备注">
                  <ProjectSupplementInput v-model="form.remarks" :rows="3" placeholder="请输入补充说明（选填）" />
                <OrderFieldHint :order="form" field="remarks" /></el-form-item>
                </div>
                <el-collapse v-model="projectBasicExpandedSections" class="project-basic-collapse">
                  <el-collapse-item name="project">
                    <template #title>
                      <div class="project-basic-collapse__title">
                        <span>项目与客户</span>
                        <span class="project-basic-collapse__hint">订单、项目名称、客户及服务信息</span>
                      </div>
                    </template>
                    <div class="project-basic-collapse__body">
                      <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="订单号"><ReadonlyField :model-value="form.orderNo" source="auto" placeholder="保存后自动生成" /></el-form-item></el-col>
                  <el-col :xs="24" :md="12"><el-form-item label="状态" prop="projectStatus" data-field-key="projectStatus"><el-select v-model="form.projectStatus" clearable style="width: 100%"><el-option v-for="item in projectStatusOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select><OrderFieldHint :order="form" field="status" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12">
                    <el-form-item label="标题前缀">
                      <el-select
                        v-model="form.subjectPrefix"
                        filterable
                        allow-create
                        default-first-option
                        clearable
                        placeholder="可直接选择常用前缀，也可自行输入"
                        style="width: 100%"
                      >
                        <el-option v-for="item in COMMON_SUBJECT_PREFIX_OPTIONS" :key="item" :label="item" :value="item" />
                      </el-select>
                    </el-form-item>
                  </el-col>
                  <el-col :xs="24" :md="12">
                    <el-form-item label="任务类型" data-field-key="taskType">
                      <el-select
                        v-model="form.taskType"
                        filterable
                        allow-create
                        clearable
                        placeholder="成交项目自动取自咨询类型，也可手工补录"
                        style="width: 100%"
                      >
                        <el-option v-for="item in taskTypeOptions" :key="item" :label="item" :value="item" />
                      </el-select>
                    </el-form-item>
                  </el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24">
                    <el-form-item label="邮件主题预览" data-field-key="emailSubjectPreview">
                      <div class="subject-preview-field">
                        <el-input v-model="form.emailSubjectPreview" type="textarea" :rows="2" />
                        <div class="subject-preview-toolbar">
                          <span>按“标题前缀、订单号、客户简称、翻译方向、交稿时间、批次”顺序生成，不使用文件名或客户单号。</span>
                          <el-button class="soft-action-button" :icon="MagicStick" @click="generateEmailSubject">生成邮件主题</el-button>
                        </div>
                      </div>
                    </el-form-item>
                  </el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="客户编号" data-field-key="clientCode"><ReadonlyField :model-value="form.clientCode" source="auto" :placeholder="form.clientId ? '选择客户后自动带出' : '保存后自动生成'" /></el-form-item></el-col>
                  <el-col :xs="24" :md="12"><el-form-item label="子客户编号" data-field-key="subClientCode"><ReadonlyField :model-value="form.subClientCode" source="auto" placeholder="选择子客户后自动带出" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="客户单号" data-field-key="customerOrderNo"><el-input v-model="form.customerOrderNo" placeholder="客户公司内部用于记录该外包项目的单号" /></el-form-item></el-col>
                  <el-col :xs="24" :md="12"><el-form-item label="文本类型" data-field-key="fileTypeSecondary"><el-input v-model="form.fileTypeSecondary" /><OrderFieldHint :order="form" field="fileTypeSecondary" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><ProjectClientManagerField v-model="form.clientManagerId" v-model:reason="form.clientManagerChangeReason" :baseline-id="clientManagerBaseline" :baseline-name="form.clientManagerId ? form.clientManager : (form.id ? '未登记' : '')" :project-id="form.id" project-type="translation" /></el-col>
                </el-row>
                    </div>
                  </el-collapse-item>

                  <el-collapse-item name="business">
                    <template #title>
                      <div class="project-basic-collapse__title">
                        <span>项目商务信息</span>
                        <span class="project-basic-collapse__hint">合同、报价单及客户要求</span>
                      </div>
                    </template>
                    <div class="project-basic-collapse__body">
                      <el-row :gutter="16">
                  <el-col :xs="24" :md="12">
                    <el-form-item label="合同类型" data-field-key="projectContractType">
                      <el-input v-model="form.projectContractType" clearable placeholder="请输入项目合同类型" />
                    </el-form-item>
                  </el-col>
                  <el-col :xs="24" :md="12">
                    <el-form-item label="合同状态" data-field-key="projectContractStatus">
                      <el-input v-model="form.projectContractStatus" clearable placeholder="请输入项目合同状态" />
                    </el-form-item>
                  </el-col>
                </el-row>
                <ProjectContractFields v-if="dialogVisible" :key="contactFormRevision" module="translation" :client-id="form.clientId"
                  :project-id="form.id" v-model:path="form.contractPath" v-model:files="form.contractFiles"
                  :inherit-default="form.clientId !== contractDefaultsFor" @defaults-loaded="contractDefaultsFor = $event"
                  :disabled="submitLoading || !canWriteProjects" @uploading-change="contractBusy = $event" />
                <el-row v-if="form.quotationRequired" :gutter="16">
                  <el-col :xs="24" :md="8">
                    <el-form-item label="报价单状态" data-field-key="quotationStatus">
                      <el-input v-model="form.quotationStatus" clearable placeholder="请输入状态" />
                    </el-form-item>
                  </el-col>
                  <el-col :xs="24" :md="16">
                    <el-form-item label="报价单路径" data-field-key="quotationPath">
                      <el-input v-model="form.quotationPath" clearable placeholder="如 \\win-server\项目报价单" />
                    </el-form-item>
                  </el-col>
                </el-row>
                    </div>
                  </el-collapse-item>

                  <el-collapse-item name="roles">
                    <template #title><div class="project-basic-collapse__title">内部协作角色</div></template>
                    <div class="project-basic-collapse__body">
                      <el-row :gutter="16">
                        <el-col
                          v-for="role in projectRoleFieldConfigs"
                          :key="role.roleCode"
                          :xs="24"
                          :md="8"
                        >
                          <el-form-item :label="role.label" :data-field-key="role.fieldKey">
                            <el-select
                              v-model="form[role.formKey]"
                              filterable
                              clearable
                              :placeholder="`未绑定时进入${role.label}角色池`"
                              style="width: 100%"
                              :loading="projectRoleOptionsLoading"
                            >
                              <el-option
                                v-for="user in projectRoleCandidateOptions[role.roleCode] || []"
                                :key="user.id"
                                :label="user.is_on_leave ? `${user.full_name || user.username}（${user.assignment_disabled_reason || '请假中'}）` : (user.full_name || user.username)"
                                :value="user.id"
                                :disabled="user.is_on_leave && String(user.id) !== String(form[role.formKey])"
                              />
                            </el-select>
                          </el-form-item>
                        </el-col>
                      </el-row>
                    </div>
                  </el-collapse-item>
                  <el-collapse-item name="execution">
                    <template #title>
                      <div class="project-basic-collapse__title">
                        <span>项目执行信息</span>
                        <span class="project-basic-collapse__hint">负责人、优先级、时间及确认信息</span>
                      </div>
                    </template>
                    <div class="project-basic-collapse__body">
                      <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="优先级" data-field-key="priority"><el-select v-model="form.priority" clearable style="width: 100%"><el-option v-for="item in priorityOptions" :key="item" :label="item" :value="item" /></el-select></el-form-item></el-col>
                </el-row>

                <el-row :gutter="16">
                  <el-col :xs="24"><el-form-item label="客户反馈" data-field-key="clientFeedback"><el-input v-model="form.clientFeedback" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24">
                    <el-form-item label="已分配译员">
                      <ReadonlyField :model-value="formatAssignedTranslators(form.assignedTranslators, form.translatorName)" source="auto" placeholder="由“稿件安排”模块统一维护" />
                    </el-form-item>
                  </el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24">
                    <el-form-item label="译员回稿时间">
                      <TranslatorCompletionPopover
                        show-names
                        :translators="form.assignedTranslators"
                        :status="form.projectStatus"
                        :editable="canWriteProjects"
                        :save="(completions) => saveProjectTranslatorCompletions(form, completions)"
                      />
                    </el-form-item>
                  </el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="发客户时间" data-field-key="sentToClientTime"><el-date-picker v-model="form.sentToClientTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" style="width: 100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
                  <el-col :xs="24" :md="12"><el-form-item label="PM确认人" data-field-key="pmConfirmedBy"><el-select v-model="form.pmConfirmedBy" filterable clearable placeholder="请选择PM确认人" style="width: 100%"><el-option v-for="manager in projectManagerOptions" :key="manager.id" :label="manager.full_name || manager.username" :value="manager.id" /></el-select></el-form-item></el-col>
                </el-row>
                      <el-row :gutter="16">
                  <el-col :xs="24"><el-form-item label="大项目经理确认"><ReadonlyField :model-value="form.majorProjectManagerConfirmation" source="auto" placeholder="由“稿件安排”的确认安排操作自动记录" /></el-form-item></el-col>
                      </el-row>
                    </div>
                  </el-collapse-item>
                </el-collapse>
              </div>
              </div>
            </el-tab-pane>



            <el-tab-pane label="补充子订单" name="suborders" lazy>
              <div>
                <CollapsibleHint v-if="dialogTitle === '新增项目'"><el-alert  title="本选项卡仅用于在当前“新增项目”窗口创建母订单后，为该母订单补充新增子订单。" type="info" :closable="false" show-icon class="sub-order-alert" /></CollapsibleHint>
                <div class="section-header">
                  <div class="section-title">子订单管理</div>
                  <div class="section-actions">
                    <el-button v-if="canWriteProjects" type="primary" @click="openCreateSubOrderDialog">小量新增</el-button>
                    <el-button v-if="canWriteProjects" @click="openBatchDialog(form, 'quantity')">按数量批量新增</el-button>
                    <el-button v-if="canWriteProjects" @click="openBatchDialog(form, 'filenames')">按文件名导入</el-button>
                    <el-button v-if="editorChildRows.length > 0" @click="goToSubOrderManagement(form)">子订单管理</el-button>
                  </div>
                </div>

                <el-alert v-if="form.id && supplementRows.length < currentProjectSubOrders.length"
                  title="本次按目录导入的子订单已保存，请点击“子订单管理”核对文件和工作量。"
                  type="info" :closable="false" show-icon class="sub-order-alert" />
                <el-alert
                  v-if="form.id && hasMoreSubOrders({ subOrders: supplementRows })"
                  title="当前仅展示前 10 条子订单，更多数据请进入独立子订单管理页查看和操作。"
                  type="warning"
                  :closable="false"
                  show-icon
                  class="sub-order-alert"
                />

                <el-table class="sub-order-table" :data="form.id ? getVisibleSubOrders({ subOrders: supplementRows }) : editorChildRows" border size="small">
<OrderedTableColumns settings-key="translation-projects" section="secondary">
                  <el-table-column prop="subOrderNo" label="子订单号" min-width="180" />
                  <el-table-column min-width="220">
                    <template #header>
                      <div class="sub-order-name-header">
                        <span>文件名称</span>
                        <el-button
                          v-if="canWriteProjects && !!form.id"
                          type="primary"
                          link
                          size="small"
                          :icon="Check"
                          :loading="editorInlineSaving"
                          :disabled="editorInlinePendingCount === 0"
                          title="保存全部文件名称"
                          @click="saveAllInlineNames('editor')"
                        >保存全部{{ editorInlinePendingCount ? `（${editorInlinePendingCount}）` : '' }}</el-button>
                      </div>
                    </template>
                    <template #default="{ row }">
                      <InlineSubProjectName
                        :allow-missing-extension="!!row.folderInfo" :sub-order-id="row.id"
                        :model-value="row.subProjectName"
                        :editable="canWriteProjects && !!form.id"
                        @pending-change="handleInlinePendingChange('editor', row, $event)"
                        @saved="handleInlineSubOrderSaved(row, $event, 'editor')"
                      />
                    </template>
                  </el-table-column>
                  <el-table-column v-if="contactFileTypeDefault" label="文件类型二级" min-width="208">
                    <template #default="{row}">
                      <span v-if="isSummaryChild(row)">—</span>
                      <OrderCertificateField v-else-if="form.id" :row="row" :disabled="!canWriteProjects"/>
                      <CertificateField v-else-if="!row.folderInfo && !row.wordCountCopyBaseline"
                        :model-value="row.certificate" @update:model-value="setPendingCertificate(row,$event)" />
                      <span v-else>{{ row.certificate?.category || '—' }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column prop="languagePair" :formatter="row=>certificateDirection(row.languagePair,isCertificateClient(form))" label="翻译方向" min-width="120" />
                  <el-table-column label="工作量统计" width="132" min-width="120">
                    <template #header><ClickableColumnHeader label="工作量统计" hint="点击查看子订单工作量统计" /></template>
                    <template #default="{ row }">
                      <div class="word-count-list-cell">
                        <WordCountMatrixPopover v-if="form.id" v-model="row.wordCountMatrix" entity-type="suborder" :entity-id="row.id"
                          :bank-order="canRecount && contactFileTypeDefault && !isSummaryChild(row) ? row : null" title="子订单工作量统计" @saved="handleChildWordCountSaved">
                          <template #reference>
                            <el-button type="primary" link class="word-count-compact-link business-clickable-cell" :title="getWordCountListSummary(row).title">
                              <span class="compact-cell-value">
                                <span class="compact-cell-value__primary">{{ getWordCountListSummary(row).primary }}</span>
                                <span v-if="getWordCountListSummary(row).extraCount" class="compact-cell-value__count">
                                  +{{ getWordCountListSummary(row).extraCount }}
                                </span>
                              </span>
                            </el-button>
                          </template>
                        </WordCountMatrixPopover><el-button v-else link type="primary" @click="goToSubOrderManagement(form)">{{ getWordCountListSummary(row).primary }}</el-button>
                        <OrderWordCountSource v-if="form.id" :order="row" />
                      </div>
                    </template>
                  </el-table-column>
                  <el-table-column prop="status" label="状态" min-width="120">
                    <template #default="{ row }">
                      <el-tag :type="getStatusType(row.status)" size="small">{{ getStatusLabel(row.status) }}</el-tag>
                    </template>
                  </el-table-column>
                  <el-table-column label="详情" width="100" fixed="right">
                    <template #default="{ row }">
                      <BusinessDetailPopover :row="row" title="子订单详情" :items="subOrderDetailItems(form,row)" :status-label="getStatusLabel" :status-type="getStatusType" />
                    </template>
                  </el-table-column>
                  <el-table-column label="操作" width="88" fixed="right" align="center">
                    <template #default="{ row }">
                      <TableActionButton v-if="canWriteProjects" action="edit" @click="!form.id && row.wordCountCopyBaseline ? goToSubOrderManagement(form) : handleEditSubOrder(row)" />
                      <TableActionButton v-if="canWriteProjects" action="delete" @click="handleDeleteSubOrder(row)" />
                    </template>
                  </el-table-column>
                </OrderedTableColumns>
</el-table>
              </div>
            </el-tab-pane>

            <el-tab-pane v-if="form.id" label="AI 翻译平台" name="ai-platform" lazy>
              <TranslationAiSyncPanel :key="form.id" v-if="projectDialogTab === 'ai-platform'" :project-id="form.id" :can-write="canWriteProjects" @changed="fetchData" />
            </el-tab-pane>
            <el-tab-pane v-if="canReadProjectFiles" label="项目文件" name="files">
              <ProjectFilesTab
                v-if="dialogVisible"
                :key="form.id || 'draft'"
                ref="projectFilesTabRef"
                :summary="summaryMother"
                :split-source="!!splitMother"
                :contact-file-type-default="contactFileTypeDefault"
                :project-id="form.id"
                :order-no="form.orderNo"
                v-model:source-file-name="form.sourceFileName"
                v-model:source-path="form.originalStoragePath"
                @source-edited="onSourceEdited"
                v-model:draft="form.filePathDraft"
                :source-file-name-editable="canWriteProjects"
                :allow-multiple-files="canWriteProjects"
                :existing-sub-orders="currentProjectSubOrders"
                :selected-files="form.selectedSourceFiles"
                @files-selected="form.selectedSourceFiles = $event"
                :manual-source-extraction="!form.id"
                entity-type="project"
                :active="projectDialogTab === 'files'"
                :show-save-action="false"
                :allow-draft="true"
                v-model:reference-file-path-one="form.referenceFilePathOne"
                @status-change="handleProjectFileStatusChange"
              />
            </el-tab-pane>
            <el-tab-pane label="进度跟踪（暂停使用）" name="progress">
              <div class="progress-grid">
                <div
                  v-for="item in progressFieldConfigs"
                  :key="item.key"
                  class="progress-card"
                  :data-field-key="item.key"
                  :data-dialog-field-search-label="item.label"
                >
                  <div class="progress-card__header">
                    <span>{{ item.label }}</span>
                    <strong>{{ formatProgressDisplay(form[item.key]) }}</strong>
                  </div>
                  <el-slider
                    v-model="form[item.key]"
                    :min="0"
                    :max="100"
                    :marks="progressMarks"
                    show-input
                    input-size="small"
                  />
                </div>
              </div>
            </el-tab-pane>
          </el-tabs>
        </AppForm>
      </div>
      <template #footer>
        <span v-if="creationProgress" role="status">{{ creationProgress }}</span>
        <el-alert v-if="conversationError" :title="conversationError" type="error" :closable="false" show-icon />
        <el-button v-if="conversationError" type="primary" :loading="submitLoading" @click="retrySavedConversation">重试发送会话（无需再次保存）</el-button>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button v-if="canWriteProjects && form.id" @click="openSavedProjectMail">预览已保存项目邮件</el-button>
        <el-button v-if="canWriteProjects && !form.id" :loading="submitLoading && syncAfterSave" :disabled="submitLoading || contractBusy" @click="saveAndOpenAiSync">保存并同步到 AI 平台</el-button>
        <el-button v-if="canWriteProjects" type="primary" :loading="submitLoading && submitAction === 'save'" :disabled="submitLoading || contractBusy" @click="handleSubmit(false)">保存</el-button>
        <el-button v-if="canWriteProjects" :loading="submitLoading && submitAction === 'mail'" :disabled="submitLoading || contractBusy" @click="handleSubmit(true)">保存并发送邮件{{ deliveryMailCount ? `（${deliveryMailCount}次）` : '' }}</el-button>
        <el-tooltip v-if="projectDialogTab === 'parentchildren'" content="须完成本页其余必填项：项目名称、客户全称与简称、联系人、项目子类型、翻译方向、客户类型、对账单选项、接单与交稿时间、原文路径、专业及特殊要求（无要求填“无”）。仅可跳过子订单工作量统计与汇总。" placement="top">
          <span class="emergency-notice-hint">预告知：其余必填项须完成，可跳过工作量统计与汇总</span>
        </el-tooltip>
        <ConversationAudiencePicker v-model="chatAudience" :disabled="submitLoading" />
        <el-button v-if="canWriteProjects" :loading="submitLoading && submitAction === 'emergency'" :disabled="submitLoading || contractBusy" type="warning" plain @click="handleSubmit(true,true,true)">（紧急）项目预告知（会话和邮件）</el-button>
        <el-button v-if="canWriteProjects" :loading="submitLoading && submitAction === 'chatMail'" :disabled="submitLoading || contractBusy" @click="handleSubmit(true,false,true)">保存并发送会话和邮件{{ deliveryCountsLabel }}</el-button>
        <el-button v-if="canWriteProjects" :loading="submitLoading && submitAction === 'chat'" :disabled="submitLoading || contractBusy" @click="handleSubmit(false,false,true)">保存并发送会话{{ deliveryChatCount ? `（${deliveryChatCount}次）` : '' }}</el-button>

      </template>
    </DraggableFormDialog>

    <ReuseTranslationProjectDialog v-model="reuseProjectVisible" :applying="reuseProjectLoading" @reuse="reuseProjectInformation" />
    <CustomerDirectionHistoryDialog v-model="directionHistoryVisible" :client-id="form.clientId || ''" :client-name="form.clientShortName || form.clientName || ''" :project-id="form.id || ''" @apply="applyHistoricalDirections" />
    <DeferredWindow :active="statisticsVisible"><TranslationStatisticsDialog v-model="statisticsVisible" /></DeferredWindow>
    <TranslationSubClientQueryDialog v-if="subClientQueryVisible" :can-open-directory="canReadClients"
      @close="subClientQueryVisible = false" @open-directory="openSubClientDirectory" />
    <BusinessNumberDeletionHistory v-model="orderDeletionHistoryVisible" kind="translation" />
    <RecountOrdersDialog ref="recountDialog" @saved="fetchData" />
    <PendingSubOrderManager v-model="pendingSubOrderManagerVisible" :form="form" @confirmed="confirmPendingSubOrders" />
    <DraggableFormDialog v-model="subOrderManagerVisible" class="project-suborder-manager-dialog" title="子订单管理" width="min(1600px, calc(100vw - 32px))" top="3vh" append-to-body destroy-on-close @closed="handleSubOrderManagerClosed">
      <SubOrderManagement v-if="subOrderManagerVisible" :key="subOrderManagerProjectId" :project-id="subOrderManagerProjectId"
        embedded :after-folder-import="showingFolderImport" @import-loaded="handleImportedOrdersLoaded" @edit-mother="editMotherAfterSplit" />
    </DraggableFormDialog>
    <DraggableFormDialog v-model="subOrderDialogVisible" append-to-body class="suborder-editor-dialog" :title="subOrderDialogTitle" width="min(1040px, calc(100vw - 32px))" top="5vh" @closed="()=>{resetSubOrderForm();if(props.editorOnly&&props.editorOrderNo?.includes('.'))emit('editor-closed')}">
      <template #header><DialogFieldSearchHeader ref="subFieldSearchRef" v-model="subFieldSearchKeyword" :title="subOrderDialogTitle" :fetch-suggestions="subFetchFieldSuggestions" @select="subLocateDialogField" @clear="subClearFieldSearch" /></template>
      <template v-if="subOrderDialogTitle === '小量新增'" #usage><SmallOrderCreateHint /></template>
      <div ref="subOrderEditorBodyRef" class="editor-body">
        <AppForm :data-draft-scope="form.id || projectCreateIdempotencyKey || form.orderNo" number-scope="translation_suborder" number-field="subOrderNo" :number-active="subOrderDialogVisible && !subOrderForm.id && !!form.id" :number-parent="form.id || undefined" :saved-sync-enabled="!!form.id" ref="subOrderFormRef" :model="subOrderForm" :rules="subOrderRules" label-width="120px">
          <el-tabs v-model="subOrderDialogTab" class="editor-tabs">
            <el-tab-pane label="基础信息" name="basic">
              <div class="form-section">
                <OrderWordCountSource :order="subOrderForm" />
                <WordCountMatrixForm v-if="subOrderDialogVisible" :certificate-client="!!contactFileTypeDefault && !isSummaryChild(subOrderForm)" v-model:certificate="subOrderForm.certificate" v-model="subOrderForm.wordCountMatrix"
                  entity-type="suborder" :entity-id="form.id ? subOrderForm.id : undefined"
                  :confirm-hint="form.id ? '点击“保存”后生成核实记录。' : '保存子订单后，还需保存母订单才会生成核实记录。'"
                  :source-path="subOrderForm.networkFilePath || ''" @update:source-path="subOrderForm.networkFilePath = $event"
                  :default-source-path="!subOrderForm.id ? form.originalStoragePath || form.networkFilePath : undefined"
                  :inherited-path="inheritedSourcePath(subOrderForm, editorChildRows, form.originalStoragePath || form.networkFilePath)"
                  :disabled="['source', 'child'].includes(subOrderForm.pageSplit?.role)"
                  v-model:file-name="subOrderForm.subProjectName"
                  :source-is-summary="isSummaryChild(subOrderForm)" :aggregated="subOrderForm.wordCountMatrixSource === 'suborder_aggregate'" />
                <OriginalProjectInformation :value="subOrderForm.originalProjectInformation" />
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="母订单号"><ReadonlyField :model-value="form.orderNo" source="auto" /></el-form-item></el-col>
                  <el-col :xs="24" :md="12"><el-form-item label="子订单号"><ReadonlyField :model-value="subOrderForm.subOrderNo" source="auto" placeholder="保存后自动生成" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="文件名称" prop="subProjectName"><ReadonlyField v-if="['source', 'child'].includes(subOrderForm.pageSplit?.role)" :model-value="subOrderForm.subProjectName" source="auto" tooltip="撤销拆页后可修改文件名称" /><el-input v-else v-model="subOrderForm.subProjectName" /></el-form-item></el-col>
                  <el-col :xs="24" :md="12"><el-form-item label="状态"><el-select v-model="subOrderForm.status" clearable style="width: 100%"><el-option v-for="item in projectStatusOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select><OrderFieldHint :order="subOrderForm" field="status" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="文本类型"><el-input v-model="subOrderForm.fileTypeSecondary" /><OrderFieldHint :order="subOrderForm" field="fileTypeSecondary" /></el-form-item></el-col>
                  <el-col :xs="24" :md="12"><el-form-item label="翻译方向"><LanguagePairSelect :certificate-client="isCertificateClient(form)" allow-quick-input :hint-reset-key="subOrderDialogVisible" allow-proofreading v-model="subOrderForm.languagePair" :single="(subOrderForm.subOrderNo || '').split('.').length > 5" :show-hint="false" /><CollapsibleHint><div class="form-tip">文件订单多选方向后生成下级子订单，共用原文路径。文件夹保留原层级。</div></CollapsibleHint><OrderFieldHint :order="subOrderForm" field="languagePair" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="优先级"><el-select v-model="subOrderForm.priority" clearable style="width: 100%"><el-option v-for="item in priorityOptions" :key="item" :label="item" :value="item" /></el-select></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24" :md="12"><el-form-item label="客户交稿时间"><el-date-picker v-model="subOrderForm.customerDeadlineTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" style="width: 100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /><OrderFieldHint :order="subOrderForm" field="customerDeadlineTime" /></el-form-item></el-col>
                  <el-col :xs="24" :md="12"><el-form-item label="发客户时间"><el-date-picker v-model="subOrderForm.sentToClientTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" style="width: 100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24"><el-form-item label="客户反馈"><el-input v-model="subOrderForm.clientFeedback" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24"><OrderInheritedExtras :model="subOrderForm" /></el-col>
                </el-row>
              </div>
            </el-tab-pane>

            <el-tab-pane label="分配与预估（暂停使用）" name="assignment">
              <div class="form-section">
                <el-row :gutter="16">
                  <el-col :xs="24"><el-form-item label="已分配译员"><ReadonlyField :model-value="formatAssignedTranslators(subOrderForm.assignedTranslators, subOrderForm.translatorName)" source="auto" placeholder="请在“稿件安排”模块中分配译员" /></el-form-item></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24">
                    <el-form-item label="译员回稿时间">
                      <TranslatorCompletionPopover
                        show-names
                        :translators="subOrderForm.assignedTranslators"
                        :status="subOrderForm.status"
                        :editable="canWriteProjects"
                        placement="bottom-start"
                        :save="(completions) => saveSubOrderTranslatorCompletions(subOrderForm, completions)"
                      />
                    </el-form-item>
                  </el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24"><CollapsibleHint><el-alert title="新的译员分配统一由“稿件安排”维护；历史单译员字段仅用于兼容旧数据。" type="info" :closable="false" show-icon /></CollapsibleHint></el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24">
                      <el-form-item label="价格与付款"><el-button type="primary" plain @click="openCustomerFinance(subOrderForm)">价格与付款</el-button></el-form-item>
                  </el-col>
                </el-row>
                <el-row :gutter="16">
                  <el-col :xs="24"><el-form-item label="文件路径"><el-input v-model="subOrderForm.networkFilePath" type="textarea" :rows="3" @change="remindSourceRecount" /></el-form-item></el-col>
                </el-row>
              </div>
            </el-tab-pane>

            <el-tab-pane label="进度跟踪（暂停使用）" name="progress">
              <div class="progress-grid">
                <div v-for="item in subOrderProgressFieldConfigs" :key="item.key" class="progress-card">
                  <div class="progress-card__header">
                    <span>{{ item.label }}</span>
                    <strong>{{ formatProgressDisplay(subOrderForm[item.key]) }}</strong>
                  </div>
                  <el-slider
                    v-model="subOrderForm[item.key]"
                    :min="0"
                    :max="100"
                    :marks="progressMarks"
                    show-input
                    input-size="small"
                  />
                </div>
              </div>
            </el-tab-pane>
          </el-tabs>
        </AppForm>
      </div>
      <template #footer>
        <el-button @click="subOrderDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSubmitSubOrder">保存</el-button>
      </template>
    </DraggableFormDialog>

    <SubOrderBatchCreateDialog
      v-model:extraction-mode="form.fileExtractionMode"
      v-model:count-options="fileCountOptions"
      v-model="batchDialogVisible"
      :project="batchTargetProject"

      :existing-names="batchExistingNames"
      :initial-mode="batchDialogMode"
      :folder-only="(!batchTargetProject.id || projectDialogTab === 'parentchildren') && ['unc', 'localfiles'].includes(batchDialogMode)"
      @created="handleBatchCreated"
    />

    <BusinessMailComposer
      v-model="mailComposerVisible"
      project-type="translation"
      :project-id="mailProjectId"
      :consultation-id="mailConsultationId"
      :send-translation-chat="mailAlsoChat"
      :translation-chat-audience="chatAudience"
      @sent="onDeliveryMailSent"
    />

    <TranslationProjectProgressDialog v-model="unifiedProgressVisible" :project="unifiedProgressProject" :can-write="canWriteProjects && !deleteMode" @saved="onUnifiedProgressSaved" />
    <TranslationCustomerFinance ref="customerFinanceEditorRef" editor-only @document-requirements-saved="onFinanceDocumentRequirementsSaved" />
    <ConsultationWorkReportDialog v-if="pendingProjectReportId && !submitLoading" :key="pendingProjectReportId" :translation-project-id="pendingProjectReportId" @saved="onProjectReportSaved" />
  </el-card>
  <TranslationAiSyncDialog v-model="aiSyncVisible" :project-id="aiSyncProjectId" :can-write="canWriteProjects" @changed="fetchData" />
  <TranslationResearchDialog :project="researchProject" :can-write="canWriteProjects" @close="researchProject=null" />
</template>

<script setup>
import ProjectSupplementInput from '@/components/common/ProjectSupplementInput.vue'
import { createUuid } from '@/utils/uuid'
import ProjectSubClientFields from '@/components/common/ProjectSubClientFields.vue'
import { projectSubClientPayload } from '@/utils/projectSubClientPayload'
import { projectClientManagerPayload } from '@/utils/projectClientManagerPayload'
import ProjectDateAdjustment from '@/components/common/ProjectDateAdjustment.vue'
import { useFilterSession } from '@/composables/useFilterSession'


import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { TRANSLATION_SERVICE_CONTENT_OPTIONS } from '@/utils/translationServiceContent'
import TranslationServiceContentSelect from './components/TranslationServiceContentSelect.vue'
import TranslationProjectTypeHint from './components/TranslationProjectTypeHint.vue'
import TranslationProjectProgressDialog from '@/components/common/TranslationProjectProgressDialog.vue'
import { listResultTicket } from '@/utils/listResultCache'
const listRefreshing = ref(false)
import {applyFolderRootPath,restoreFolderRootPath,compareFolderRoot,syncDraftFolderPath,inheritedSourcePath} from '@/utils/translationFolderPaths'
import {remindSourceRecount} from '@/utils/sourcePathReminder'
import {hasActualWordCounts} from '@/utils/translationChildSubmission'
import FolderRootComparison from './components/FolderRootComparison.vue'
import ConversationAudiencePicker from '@/components/common/ConversationAudiencePicker.vue'
import BusinessNumberDeletionHistory from '@/components/common/BusinessNumberDeletionHistory.vue'
const orderDeletionHistoryVisible=ref(false)
import deliveryApi from '@/api'
import CustomerDirectionHistoryDialog from './components/CustomerDirectionHistoryDialog.vue'
import TranslationStatisticsDialog from './components/TranslationStatisticsDialog.vue'
import TranslationSubClientQueryDialog from './components/TranslationSubClientQueryDialog.vue'
import PendingSubOrderManager from './components/PendingSubOrderManager.vue'
import EmbeddedImageReport from '@/components/common/EmbeddedImageReport.vue'
import TranslationClientRow from './components/TranslationClientRow.vue'
import ProjectContractFields from '@/components/common/ProjectContractFields.vue'
import DraftFolderRecount from './components/DraftFolderRecount.vue'
import SingleSourceExtraction from './components/SingleSourceExtraction.vue'
import {pendingFolderRows,pendingChildRows,missingChildStatistics,normalizeInitialChildDetails,pendingCertificateCounts,isDirectionOnlySplit,aggregatePendingStatistics} from '@/utils/translationChildSubmission'
import {pendingFileOrderTab,prepareMotherOrderCreation} from '@/utils/translationMotherOrderCreation'
import OrderFieldHint from './components/OrderFieldHint.vue'
import ProjectCustomerRequirements from '@/components/common/ProjectCustomerRequirements.vue'
import OrderInheritedExtras from './components/OrderInheritedExtras.vue'
import SubOrderManagement from './SubOrderManagement.vue'
import ProjectClientContactFields from '@/components/common/ProjectClientContactFields.vue'
import TranslationContactFileTypes from './components/TranslationContactFileTypes.vue'
import {emptyProjectContactDetails,translationContactPayload} from '@/utils/projectClientContacts'
import {paymentConfirmationForm} from '@/utils/paymentConfirmation'
import {getStatementPreference as getClientStatementPreference} from '@/api/customerStatements'
import {linkSavedCollection} from '@/utils/savedDataRegistry'
import {translationSubOrderPreview} from '@/utils/translationSubOrderPreview'
import {useProjectStatusSync} from '@/composables/useProjectStatusSync'
import { translationFileNameError } from '@/utils/translationFileName'
import ProjectShortNotes from './components/ProjectShortNotes.vue'
import {businessDateTimeInputValue} from '@/utils/dateTime'
import ProjectClientManagerField from '@/components/common/ProjectClientManagerField.vue'
import ProjectClientManagerHistory from '@/components/common/ProjectClientManagerHistory.vue'
const clientManagerBaseline = ref(localStorage.getItem('user_id') || '')
import OrderedTableColumns from '@/components/common/OrderedTableColumns.vue'
import ProjectArrangementLayout from './components/ProjectArrangementLayout.vue'
import ProjectArrangementTable from './components/ProjectArrangementTable.vue'
import ArrangementPlanPanel from './components/ArrangementPlanPanel.vue'
import TranslationProjectFieldCell from './components/TranslationProjectFieldCell.vue'
import TranslationAiSyncDialog from './components/TranslationAiSyncDialog.vue'
import TranslationAiSyncPanel from './components/TranslationAiSyncPanel.vue'
import TranslationProjectColumnHeader from './components/TranslationProjectColumnHeader.vue'
import ArrangementFilterToolbar from './components/ArrangementFilterToolbar.vue'
import {DEFAULT_ARRANGEMENT_EXCLUSIONS,withArrangementExclusions} from '@/utils/arrangementFilters'
const props=defineProps({embedded:Boolean,myProjects:Boolean,arrangement:Boolean,research:Boolean,editorOnly:Boolean,editorProjectId:String,editorOrderNo:String,editorZIndex:Number})
const emit=defineEmits(['editor-closed'])
import { managedProjectFilters } from "@/utils/managedProjectFilters"

import { withCertificateDetails, translationProjectDetailItems, translationSubOrderDetailItems, formatAssignedTranslators, formatTranslatorReturnTimes, formatTranslatorCompletionRemarks } from '@/utils/translationProjectDetail'
import ProjectExportMenu from '@/components/common/ProjectExportMenu.vue'
import TranslationResearchDialog from './components/TranslationResearchDialog.vue'
const researchProject=ref(null)
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
const arrangementMode = computed(() => props.arrangement)
const arrangementPeople = ref([])
const excludedArrangementStatuses=ref(props.arrangement?[...DEFAULT_ARRANGEMENT_EXCLUSIONS]:[])
useFilterSession(props.research ? "translation-research" : "views/project/translation/ProjectDetails.vue", { excludedArrangementStatuses })

import ProjectStatusExclusionControl from './components/ProjectStatusExclusionControl.vue'
const arrangementHistoryVisible=ref(false),arrangementHistoryProject=ref(null)
function openArrangementHistory(row,_column,event){if(normalizeStatus(row.projectStatus)!=='arranged')return;event.preventDefault();arrangementHistoryProject.value=row;arrangementHistoryVisible.value=true}
function openArrangementFromStatus(event,row){if(normalizeStatus(row.projectStatus)!=='arranged')return;event.stopPropagation();openArrangementHistory(row,null,event)}
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import ConsultationWorkReportDialog from '@/views/client/components/ConsultationWorkReportDialog.vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Check, MagicStick } from '@element-plus/icons-vue'
import { getProjectPage, getProjectListChildren, getProject, createWithRecovery, findCreatedProject, updateProject, updateProjectTextField, deleteProject } from '@/api/projects'
import { getProjectFilesByProject } from '@/api/projectFiles'
import { createSubOrder, deleteSubOrder, getSubOrdersByProject, getSubOrder, updateSubOrder } from '@/api/subOrders'
import { getProjectEditorOptionsAPI } from '@/api/workflow'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import LanguagePairSelect from '@/components/LanguagePairSelect.vue'
import InlineSubProjectName from './components/InlineSubProjectName.vue'
import SubOrderBatchCreateDialog from './components/SubOrderBatchCreateDialog.vue'
import FolderExtractionOptions from './components/FolderExtractionOptions.vue'
import WordCountMatrixForm from '@/components/common/WordCountMatrixForm.vue'
import OrderWordCountSource from '@/components/common/OrderWordCountSource.vue'
import MotherSplitReviewNotice from './components/MotherSplitReviewNotice.vue'
import SmallOrderCreateHint from './components/SmallOrderCreateHint.vue'
import { preservePendingMotherFile } from '@/utils/translationSmallCreate'
import OriginalProjectInformation from './components/OriginalProjectInformation.vue'
import ReuseTranslationProjectDialog from './components/ReuseTranslationProjectDialog.vue'
import {reusableTranslationValues} from '@/utils/translationProjectReuse'
import {notifyFinanceDirection} from '@/utils/financeDirectionSync'
import {deferredPublicComponent} from '@/components/common/deferredPublicComponent.js'
const TranslationCustomerFinance=deferredPublicComponent(()=>import('./CustomerFinance.vue'),['openForForm','persistForForm','openOrderPricing'],['persistForForm'])
import {projectFinanceFields} from '@/utils/projectFinanceFields'
import { hasPermission } from '@/utils/permission'
import { useClientContactAccess } from '@/composables/useClientContactAccess'
import { getClients } from '@/api/clients'
import BusinessDetailPopover from '@/components/common/BusinessDetailPopover.vue'
import AdvancedFilterPopover from '@/components/common/AdvancedFilterPopover.vue'
import CompactFilterGrid from '@/components/common/CompactFilterGrid.vue'
import ListFilterSelect from '@/components/common/ListFilterSelect.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import BusinessMailComposer from '@/components/common/BusinessMailComposer.vue'
import BatchDeleteToolbar from '@/components/common/BatchDeleteToolbar.vue'
import ClickableColumnHeader from '@/components/common/ClickableColumnHeader.vue'
import { PROJECT_LIST_COLUMN_WIDTHS } from '@/constants/projectListTable'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import ProjectConsultationLinkBar from '@/components/consultation/ProjectConsultationLinkBar.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import PrimaryEditButton from '@/components/common/PrimaryEditButton.vue'
import ProjectListRowActions from '@/components/common/ProjectListRowActions.vue'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import WordCountMatrixPopover from '@/components/common/WordCountMatrixPopover.vue'
import WordCountDeadlineHint from './components/WordCountDeadlineHint.vue'
import TableExpandButton from '@/components/common/TableExpandButton.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import TranslatorCompletionPopover from './components/TranslatorCompletionPopover.vue'
import AssignedTranslatorCell from './components/AssignedTranslatorCell.vue'
import { getAssignedTranslatorSummary } from '@/utils/translatorAssignmentDetails'
import { useTableColumns } from '@/composables/useTableColumns'
import { useBatchDelete } from '@/composables/useBatchDelete'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import { useFormDraft } from '@/composables/useFormDraft'
import { useResourceRequestStatuses } from '@/composables/useResourceRequestStatuses'
import { createEmptyWordCountMatrix, formatWordCountMatrix, getWordCountMatrixListSummary, isWordCountRegionLocked, normalizeWordCountMatrix } from '@/utils/wordCountMatrix'
import CertificateField from '@/components/common/CertificateField.vue'
import { applyOrderCertificate, onOrderCertificateSaved, readCertificateRows, certificateDraft } from '@/utils/orderCertificateSync'
import OrderCertificateField from '@/components/common/OrderCertificateField.vue'
import { certificateDirection, identitySplit, isCertificateClient, savedCertificate, withoutIdentitySplit } from '@/utils/translationCertificate'
import { isFolderSummaryOrder, recountParentNumbers } from '@/utils/translationFileCounts'
import { getLanguagePairSummary } from '@/utils/languagePair'
import { COMMON_SUBJECT_PREFIX_OPTIONS } from '@/utils/emailSubject'
import { buildTranslationEmailSubject, extractTranslationSubjectPrefix, stripTranslationManagerContact } from '@/utils/translationEmailSubject'
import { copyTextToClipboard } from '@/utils/clipboard'
import { launchOpenPath } from '@/utils/openPath'
import { resolvePreferredProjectPath } from '@/utils/projectPath'
import { getProjectStatusOptions, filterTranslationSubOrdersByStatus, normalizeProjectStatus } from '@/utils/projectStatus'
import { CUSTOMER_TYPES } from '@/utils/customerTypes'
import { getTranslationClientDetailItems } from '@/utils/translationClientLabels'
import { translationCreationKeys } from '@/utils/translationCreation'
import {
  formatBusinessDateTime as formatDateTime,
} from '@/utils/deadlineDisplay'

import { countActiveFilters, createFilterModel, isBlankFilter, resetFilterModel, serializeFieldFilters } from '@/utils/listFieldFilters'
import {
  DEFAULT_TRANSLATION_PROJECT_SORT,
  TRANSLATION_PROJECT_TIME_SORT_MODES,
  getTranslationProjectTimeSortMode,
  getTranslationProjectSortDirection,
  getTranslationProjectTimeSortTitle,
  getTranslationSubOrderEarliestReturnTime,
  isTranslationProjectTimeSortActive,
  nextTranslationProjectTimeSortMode,
} from '@/utils/translationProjectTimeSort'


import ProjectFilesTab from './components/ProjectFilesTab.vue'
import {withoutBusinessNumbers} from '@/utils/businessNumberLeases'
import {draftStringify} from '@/utils/autoDraftStore'
import {useProjectChatDock} from '@/composables/useProjectChatDock'
import CustomerQuotationDialog from '@/components/common/CustomerQuotationDialog.vue'
import CustomerStatementDialog from '@/components/common/CustomerStatementDialog.vue'
import DeferredWindow from '@/components/common/DeferredWindow.js'
import {customerStatementContext} from '@/utils/customerStatementContext'
import {applyStatementRequirementResult} from '@/utils/statementRequirementSync'
const SUB_ORDER_PREVIEW_LIMIT = 10
const canWriteProjects = hasPermission('projects:write')
// 客户联系方式的部门范围同为销售部、客户部、行政与财务部，包含兼任部门。
const { canViewClientContacts } = useClientContactAccess()
const canOpenRowPricing = computed(() => canWriteProjects && (
  canViewClientContacts.value || localStorage.getItem('user_name')?.toLowerCase() === 'williamzhao'
))
const projectExtraActions = computed(() => [
  ...(canOpenRowPricing.value ? [{ command: 'pricing', label: '价格与付款' }] : []),
  { command: 'ai-sync', label: 'AI 翻译平台' }
])
function handleProjectExtraAction(command, row) {
  if (command === 'ai-sync') return openAiSync(row)
  if (command === 'pricing' && canOpenRowPricing.value && row.id) {
    return customerFinanceEditorRef.value?.openOrderPricing({ id: row.id, rootId: row.id })
  }
}
const canReadClients = hasPermission('clients:read')
const canReadProjectFiles = hasPermission('project_files:read')
const canWriteProjectFiles = hasPermission('project_files:write')
const mailComposerVisible = ref(false)
function openSavedProjectMail() {
  mailProjectId.value = form.id
  mailConsultationId.value = form.consultationId || ''
  mailComposerVisible.value = true
}

const pendingProjectReportId = ref('')
const skippedPendingProjectReportIds = new Set()
const mailAfterProjectReport = ref(false)
async function restorePendingProjectReports() {
  try {
    const rows = await deliveryApi.get('/projects/translation/work-report/pending')
    const next = (rows || []).find(row => row?.id && !skippedPendingProjectReportIds.has(String(row.id)))
    pendingProjectReportId.value = next?.id || ''
  } catch (error) { ElMessage.error(getLocalizedErrorMessage(error, '待填写工作报告加载失败，请刷新页面重试')) }
}
async function onProjectReportSaved(payload = {}) {
  const currentId = String(pendingProjectReportId.value || '')
  if (currentId && (payload?.result?.completed || payload?.dismissed)) skippedPendingProjectReportIds.add(currentId)
  pendingProjectReportId.value = ''
  if (payload?.deferred) {
    mailAfterProjectReport.value = false
    if (props.editorOnly && !dialogVisible.value && !mailComposerVisible.value) emit('editor-closed')
    return
  }
  if (mailAfterProjectReport.value) { mailAfterProjectReport.value = false; mailComposerVisible.value = true }
  if (!props.editorOnly) await restorePendingProjectReports()
  if (props.editorOnly && !dialogVisible.value && !mailComposerVisible.value) emit('editor-closed')
}
function preventPendingReportUnload(event) { if (pendingProjectReportId.value) { event.preventDefault(); event.returnValue = '' } }
onBeforeRouteLeave(() => {
  if (!pendingProjectReportId.value) return true
  ElMessage.warning('请先填写并保存笔译客户来稿工作报告')
  return false
})
const mailAlsoChat=ref(false),chatAudience=ref([])
const deliveryMailCount=ref(0),deliveryChatCount=ref(0)
const deliveryCountsLabel=computed(()=>deliveryMailCount.value||deliveryChatCount.value?`（邮件${deliveryMailCount.value}次，会话${deliveryChatCount.value}次）`:'')
async function loadDeliveryCounts(){if(!form.id){deliveryMailCount.value=0;deliveryChatCount.value=0;return}try{const result=await deliveryApi.get(`/translation-delivery/${form.id}/counts`);deliveryMailCount.value=result.mail_count||0;deliveryChatCount.value=result.chat_count||0}catch{}}
async function onDeliveryMailSent(){await loadDeliveryCounts()}
const conversationError=ref(''),pendingConversation=ref(null)
async function sendProjectConversation(projectId){
 if(pendingConversation.value?.projectId!==projectId)pendingConversation.value={projectId,requestKey:createUuid(),audience:[...chatAudience.value]}
 const attempt=pendingConversation.value
 const result=await deliveryApi.post(`/translation-delivery/${projectId}/chat`,{request_key:attempt.requestKey,extra_audience:attempt.audience},{timeout:120000})
 if(!result.room_id)throw new Error('未收到生成的会话编号，请重试确认发送结果')
 pendingConversation.value=null
 deliveryMailCount.value=result.mail_count||0;deliveryChatCount.value=result.chat_count||0
 conversationError.value=''
 if(result.warnings?.length)ElMessage.warning('会话已发送；'+result.warnings.join('；'))
 else ElMessage.success('项目会话已发送')
 try{useProjectChatDock().openChat({projectId:result.room_id,projectType:'discussion',title:`${form.orderNo} · ${form.projectName}`,syncSidebar:true,deletionProtected:true})}catch{ElMessage.warning('会话已发送，可在笔译项目会话目录查看')}
}
async function retrySavedConversation(){
 if(submitLoading.value||!pendingConversation.value)return
 submitLoading.value=true
 try{await sendProjectConversation(pendingConversation.value.projectId);clearDraft();dialogVisible.value=false}
 catch(error){conversationError.value='项目已保存，会话尚未确认发送：'+getLocalizedErrorMessage(error,'请重试发送会话')}
 finally{submitLoading.value=false}
}

const mailProjectId = ref('')
const mailConsultationId = ref('')
const router = useRouter()
const route = useRoute()
const { load: loadResourceRequestStatuses, actionLabel: resourceRequestActionLabel } = useResourceRequestStatuses('translation')
const startResourceRequest = (row) => router.push({ name: 'ResourceRequests', query: { sourceType: 'translation', sourceProjectId: row.id } })
const highlightedProjectId = ref('')
const projectDialogTab = ref('basic')
const folderCreationFlow=ref(false)
const batchChildOrderHint = '批量新增子订单仅适用于只有一级母订单的项目（即只有母订单，下面没有子订单）；已有子订单的项目不能使用此选项卡。'
const canBatchAddChildOrders = computed(() => currentProjectSubOrders.value.length === 0)
const motherOrderTabs=computed(()=>[{name:'basic',label:form.id?'编辑母订单':'新增母订单'},{name:'parentchildren',label:form.id?'批量新增子订单':'新增母子订单',disabled:!!form.id&&!canBatchAddChildOrders.value}])
watch(projectDialogTab,tab=>{if(tab==='parentchildren'&&!form.id)folderCreationFlow.value=true})
const projectBasicExpandedSections = ref(['project', 'business', 'execution'])
const subOrderDialogTab = ref('basic')
const projectStatusOptions = getProjectStatusOptions('translation')
const priorityOptions = ['低', '中', '高', '紧急']
const serviceContentOptions = TRANSLATION_SERVICE_CONTENT_OPTIONS
const projectRoleFieldConfigs = [
  { roleCode: 'project_specialist', label: '项目专员', formKey: 'projectSpecialistId', fieldKey: 'projectSpecialistId' },
  { roleCode: 'project_assistant', label: '项目助理', formKey: 'projectAssistantId', fieldKey: 'projectAssistantId' },
  { roleCode: 'layout_specialist', label: '排版专员', formKey: 'layoutSpecialistId', fieldKey: 'layoutSpecialistId' }
]
const progressFieldConfigs = [
  { key: 'translatorDeliveryProgress', label: '译员交付进度' },
  { key: 'preReviewQcProgress', label: '审校前 QC' },
  { key: 'review1Progress', label: '审校 1' },
  { key: 'review2Progress', label: '审校 2' },
  { key: 'postReviewQcProgress', label: '审校后 QC' },
  { key: 'layoutProgress', label: '排版进度' },
  { key: 'consolidationProgress', label: '整合进度' }
]
const taskTypeOptions = [
  '笔译项目',
  '口译项目',
  '招聘项目',
  '标注项目',
  '配音项目',
  '字幕项目',
  '公证项目',
  '认证项目',
  '其他项目',
]
const subOrderProgressFieldConfigs = [
  ...progressFieldConfigs,
  { key: 'reviewProgress', label: '审核进度（旧字段）' }
]
const progressFieldSet = new Set(subOrderProgressFieldConfigs.map((item) => item.key))
const progressMarks = { 0: '0%', 50: '50%', 100: '100%' }
const aiSyncVisible = ref(false), aiSyncProjectId = ref(''), syncAfterSave = ref(false)
const openAiSync = row => { aiSyncProjectId.value = String(row.id); aiSyncVisible.value = true }
const saveAndOpenAiSync = async () => {
  syncAfterSave.value = true
  try { await handleSubmit(false) } finally { syncAfterSave.value = false }
}
const projectDetailItems = translationProjectDetailItems
const certificateDetails = withCertificateDetails(translationSubOrderDetailItems)
const subOrderDetailItems = (project, child) => canReadProjectFiles && isCertificateClient(project) &&
  !isSummaryChild(child,project) ? certificateDetails : translationSubOrderDetailItems
const quotationVisible=ref(false),statementVisible=ref(false),quotationDraftDirty=ref(false),documentNotesDirty=ref(false)
const statementContext=ref(null)
function openProjectStatement(){
  const context=customerStatementContext(form)
  if(!context){ElMessage.warning('请先选择或保存客户，并确认订单号所属月份');return}
  statementContext.value=context;statementVisible.value=true
}
const quotationDocumentProject=computed(()=>({...form,id:form.id||'',clientShortName:form.subClientShortName||form.clientShortName}))
let statementDefaultSequence=0
async function applyDocumentDefaults(){
  form.quotationRequired=false
  if(form.statementRequiredExplicit)return
  const seq=++statementDefaultSequence,id=form.clientId
  const fullyPaid=()=>{const value=paymentConfirmationForm(form.paymentConfirmation);return value.isPaid&&(value.paymentOption==='full'||value.fullPaymentSource==='details'&&value.fullMatchStatus==='matched')}
  const fallback=()=>!fullyPaid()&&form.customerType!=='个人客户'
  if(!id){form.statementRequired=fallback();return}
  try{const preference=await getClientStatementPreference(id);if(seq!==statementDefaultSequence||form.clientId!==id||form.statementRequiredExplicit)return;const choice=preference.statement_default||'unknown';form.statementRequired=!fullyPaid()&&(choice==='unknown'?fallback():choice==='required')}catch{if(seq===statementDefaultSequence&&!form.statementRequiredExplicit)form.statementRequired=fallback()}
}
function applyQuotationDraft(value){form.quotationDraft=value;quotationDraftDirty.value=true}
const customerTypes = CUSTOMER_TYPES
const createEmptyProjectForm = () => ({...emptyProjectContactDetails(),fileExtractionMode:"full",selectedSourceFiles: [], pendingOriginalFileSplit:null, motherSplitReviewed:false, motherSplitReview:null, pendingFolderImport:null, folderRootPathVersion:0, folderRoot:false, simpleRequirementWordCountMatrix:{}, pendingSubOrderDetails:{}, pendingSubOrderDefaults:{}, childFieldDifferences:{}, createWithSubOrders: false, filePathDraft: null, wordCountPendingDraft: null, paymentConfirmation: null, statementRequired: true, statementRequiredExplicit: false, quotationDraft: null, documentNotes:{quotation:'',statement:'',invoice:''}, originalStoragePath: '', customerType: null, id: '', orderNo: '', projectDate:'', projectDateAdjustments:[], projectName: '', sourceFileName: '', initialSubOrderNamesText: '', subjectPrefix: '', emailSubjectPreview: '', serviceContent: '', taskType: '笔译项目', consultationId: '', clientId: '', subClientId: '', secondSubClientId: '', secondSubClientShortName: '', contactName: '', clientName: '', clientShortName: '', clientCode: '', subClientName: '', subClientShortName: '', subClientCode: '', customerOrderNo: '', clientManager: '', clientManagerId: localStorage.getItem('user_id') || '', clientManagerChangeReason: '', managerContact: '', fileTypeSecondary: '', projectContractType: '', projectContractStatus: '', contractPath: '', contractFiles: [], quotationRequired: false, quotationStatus: '', quotationPath: '', customerRequirementProfessional: '', customerRequirementSpecial: '', languagePair: '', priority: '', wordCountMatrix: createEmptyWordCountMatrix(), customerChargeItems: [], wordCountMatrixSource: 'project', wordCountByDirection: [], wordCountSubOrderCount: 0, projectStatus: 'confirmed', projectManagerId: '', projectManagerName: '', projectSpecialistId: '', projectAssistantId: '', layoutSpecialistId: '', customerReceptionTime: '', customerDeadlineTime: '', sentToClientTime: '', clientFeedback: '', remarks: '', pmConfirmedBy: '', majorProjectManagerConfirmation: '', translatorId: '', translatorName: '', assignedTranslators: [], translatorAssignmentTime: '', translatorDeliveryProgress: 0, preReviewQcProgress: 0, review1Progress: 0, review2Progress: 0, postReviewQcProgress: 0, layoutProgress: 0, consolidationProgress: 0, referenceFilePathOne: '' })
const createEmptySubOrderForm = () => ({ certificate:undefined, serviceContent:'', customerRequirementProfessional:'', customerRequirementSpecial:'', inheritedFields:[], childFieldDifferences:{}, id: '', parentProjectId: '', subOrderNo: '', subProjectName: '', fileTypeSecondary: '', languagePair: '', priority: '', wordCountMatrix: createEmptyWordCountMatrix(), wordCountMatrixSource: 'suborder', wordCountByDirection: [], wordCountParentOrderNo: null, wordCountMatchesParent: false, customerChargeItems: [], customerDeadlineTime: '', sentToClientTime: '', clientFeedback: '', translatorId: '', translatorName: '', assignedTranslators: [], translatorAssignmentTime: '', status: 'pending_confirmation', translatorDeliveryProgress: 0, preReviewQcProgress: 0, reviewProgress: 0, review1Progress: 0, review2Progress: 0, postReviewQcProgress: 0, layoutProgress: 0, consolidationProgress: 0, networkFilePath: '', remarks: '' })
const loading = ref(false)
const directionHistoryVisible=ref(false)
function applyHistoricalDirections(value){
 if(!dialogVisible.value||value.clientId!==form.clientId||value.projectId!==(form.id||''))return
 form.languagePair=value.languagePair
 pendingReviewedKey.value=''
 formRef.value?.clearValidate('languagePair')
 ElMessage.success('已带入翻译方向，可继续增减；保存当前项目后生效')
}
const statisticsVisible=ref(false)
const subClientQueryVisible = ref(false)
async function openSubClientDirectory(keyword) {
  const failure = await router.push({ name: 'Clients', query: {
    section: 'sub-clients', ...(keyword ? { sub_client_keyword: keyword } : {}),
  } })
  if (!failure) subClientQueryVisible.value = false
}
const submitLoading = ref(false)
const contractBusy = ref(false)
function contractReady() {
  if (!contractBusy.value) return true
  ElMessage.warning('客户合同正在加载或上传，请完成后再操作')
  return false
}
const submitAction = ref('')
let submitLocked = false
const projectCreateIdempotencyKey = ref('')
const creationProgress = ref('')
const pendingCreationKey = ref('')
function resetCreationKeys(context) {
  const { key, pending } = translationCreationKeys(context)
  projectCreateIdempotencyKey.value = key
  pendingCreationKey.value = pending
}
const clearedCreateFingerprint=ref('')
const createClearGeneration=ref(0)
const createContentFingerprint=()=>draftStringify(withoutBusinessNumbers(form,{...form},true))
const dialogVisible = ref(false)
const subOrderDialogVisible = ref(false)
const batchDialogVisible = ref(false)
const fileCountOptions = ref({})
const singleImageReport = ref(null)
const singleSourceRef = ref(null)
const setSingleSourceRef = component => { singleSourceRef.value = component }
const batchDialogMode = ref('quantity')
const batchTargetProject = ref({})
const batchTargetSubOrders = ref([])
const expandedInlineChanges = ref(new Map())
const editorInlineChanges = ref(new Map())
const expandedInlineSaving = ref(false)
const editorInlineSaving = ref(false)
const dialogTitle = ref('新增项目')
const subOrderDialogTitle = ref('小量新增')
const formRef = ref(null)
const editorBodyRef = ref(null)
const {
  fieldSearchRef,
  fieldSearchKeyword,
  fetchFieldSuggestions,
  locateDialogField,
  locateDialogFieldByLabel,
  clearFieldSearch,
} = useDialogFieldSearch(editorBodyRef)

let clientPromptOpen = false
function needsClientFirst() {
  return dialogVisible.value && !form.id && canWriteProjects && !form.clientShortName?.trim()
}
async function remindClientFirst(){
  if(clientPromptOpen)return
  clientPromptOpen=true
  try{
    await ElMessageBox.alert('请先填写客户简称，从下拉列表中选择客户后再填写其他信息。','请先填写客户简称',{
      type:'warning', confirmButtonText:'去填写',closeOnClickModal:false,
    }).catch(()=>{})
    if(needsClientFirst())await locateDialogFieldByLabel('客户简称')
  }finally{clientPromptOpen=false}
}
function guardFirstClient(event){
  if(!needsClientFirst())return
  const target=event.target
  if(!target.closest('.project-editor-tabs, [data-field-key="clientName"]'))return
  if(target.closest('[role="tab"],summary,.collapsible-hint, a[href]'))return
  if(!target.closest('input,textarea,select,button,[contenteditable="true"],.el-input,.el-select,.el-radio,.el-checkbox,.el-switch,[role="button"]'))return
  if(event.type==='keydown' && (['Tab','Escape','Shift','Control','Alt','Meta'].includes(event.key) || event.ctrlKey || event.metaKey))return
  event.preventDefault()
  event.stopPropagation()
  void remindClientFirst()
}
const subOrderFormRef = ref(null)
const subOrderEditorBodyRef=ref(null)
const {fieldSearchRef:subFieldSearchRef,fieldSearchKeyword:subFieldSearchKeyword,fetchFieldSuggestions:subFetchFieldSuggestions,locateDialogField:subLocateDialogField,clearFieldSearch:subClearFieldSearch}=useDialogFieldSearch(subOrderEditorBodyRef)
const projectTableRef = ref(null)
const projectFilesTabRef = ref(null)
const projectWordCountRef = ref(null)
const setProjectWordCountRef=component=>{projectWordCountRef.value=component}
const tableData = ref([])
const projectStatusSavingIds = ref(new Set())
const expandedProjectIds = ref([])
const expandedProjectRowKeys = computed(() => expandedProjectIds.value)
// 首次进入只展示数量；展开是本次页面内的显式操作，不恢复上次的明细加载。
const defaultExpandSubOrders = ref(false)
const currentProjectSubOrders = ref([])
// 只在本次编辑的“补充子订单”中隐藏刚导入的行，校验和工作量汇总仍使用完整列表。
const importedOrderIds = ref(new Set())
const supplementRows = computed(() => currentProjectSubOrders.value.filter(row => !importedOrderIds.value.has(row.id)))
watch(() => currentProjectSubOrders.value.length, count => {
  if (form.id && count > 0 && projectDialogTab.value === 'parentchildren') projectDialogTab.value = 'basic'
})
const createWithSubOrders = computed({ get: () => form.createWithSubOrders, set: value => { form.createWithSubOrders = value } })
const parentOrderNameAllowed = computed(() => !form.id && !['parentchildren','suborders'].includes(projectDialogTab.value) ? false : form.folderRoot || createWithSubOrders.value || currentProjectSubOrders.value.length > 0 || Number(form.wordCountSubOrderCount || 0) > 0)
const batchExistingNames = computed(() => batchTargetSubOrders.value.map((item) => item.subProjectName).filter(Boolean))
const getExpandedInlinePendingCount = (projectId) => [...expandedInlineChanges.value.values()]
  .filter((change) => String(change.row?.parentProjectId) === String(projectId))
  .length
const editorInlinePendingCount = computed(() => editorInlineChanges.value.size)
const projectManagerOptions = ref([])
const projectRoleCandidateOptions = reactive(Object.fromEntries(projectRoleFieldConfigs.map((role) => [role.roleCode, []])))
const projectRoleOptionsLoading = ref(false)
const projectRoleOptionsLoaded = ref(false)
const pagination = reactive({ page: 1, limit: 10, total: 0 })
const paginationViewKey = ref(0)
let syncingPagination = false, paginationSyncVersion = 0
function syncPagination(page, total) {
  const version = ++paginationSyncVersion
  syncingPagination = true
  if (pagination.page !== page) paginationViewKey.value++
  pagination.page = page
  pagination.total = total
  nextTick(() => { if (version === paginationSyncVersion) syncingPagination = false })
}
useFilterSession(props.research ? "translation-research" : "views/project/translation/ProjectDetails.vue", { pagination })

const DEFAULT_SORT_MODE = DEFAULT_TRANSLATION_PROJECT_SORT
const sortMode = ref(DEFAULT_SORT_MODE)
const TIME_SORT_MODES = TRANSLATION_PROJECT_TIME_SORT_MODES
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
  deleteRow: (row) => deleteProject(row.id),
  getLabel: (row) => row.orderNo || row.projectName,
  reload: () => fetchData(),
  entityName: '笔译项目',
})
const searchForm = reactive({
  keyword: '', projectStatus: '', taskType: '', serviceContent: '', priority: '',
  projectManagerId: '', customerDeadlineRange: [], createdRange: [],
})

const advancedVisible = ref(false)
const translationFilterFields = [
  { key: 'orderNo', label: '订单号', type: 'text' },
  { key: 'sourceFileName', label: '项目名称', type: 'text' },
  { key: 'serviceContent', label: '项目子类型', type: 'select', options: serviceContentOptions },
  { key: 'taskType', label: '任务类型', type: 'select', options: taskTypeOptions },
  { key: 'clientShortName', label: '客户简称', type: 'text' },
  { key: 'clientName', label: '客户全称', type: 'text' },
  { key: 'subClientShortName', label: '子客户简称', type: 'text' },
  { key: 'subClientName', label: '子客户全称', type: 'text' },
  { key: 'clientCode', label: '客户编号', type: 'text' },
  { key: 'subClientCode', label: '子客户编号', type: 'text' },
  { key: 'customerOrderNo', label: '客户单号', type: 'text' },
  { key: 'projectManagerId', label: '项目经理', type: 'select', options: () => projectManagerOptions.value.map((item) => ({ label: item.full_name || item.username, value: item.id })) },
  { key: 'projectSpecialistId', apiKey: 'project_specialist_id', label: '项目专员', type: 'select', options: () => projectManagerOptions.value.map((item) => ({ label: item.full_name || item.username, value: item.id })) },
  { key: 'projectAssistantId', apiKey: 'project_assistant_id', label: '项目助理', type: 'select', options: () => projectManagerOptions.value.map((item) => ({ label: item.full_name || item.username, value: item.id })) },
  { key: 'layoutSpecialistId', apiKey: 'layout_specialist_id', label: '排版专员', type: 'select', options: () => projectManagerOptions.value.map((item) => ({ label: item.full_name || item.username, value: item.id })) },
  { key: 'clientManager', label: '客户经理', type: 'text' },
  { key: 'contactName', label: '客户联系人', type: 'text' },
  { key: 'projectStatus', label: '项目状态', type: 'select', options: projectStatusOptions },
  { key: 'fileTypeSecondary', label: '文本类型', type: 'text' },
  { key: 'projectFileTranslationDomainLevel1', label: '翻译文本领域一级', type: 'text' },
  { key: 'projectFileTranslationDomainLevel2', label: '翻译文本领域二级', type: 'text' },
  { key: 'projectFileTypeLevel1', label: '文件类型一级', type: 'text' },
  { key: 'projectFileTypeLevel2', label: '文件类型二级', type: 'text' },
  { key: 'projectFileFormat', label: '文件格式', type: 'text' },
  { key: 'projectFileAttributeLevel1', label: '文件属性一级', type: 'text' },
  { key: 'projectFileAttributeLevel2', label: '文件属性二级', type: 'text' },
  { key: 'projectFileAttributeLevel3', label: '文件属性三级', type: 'text' },
  { key: 'projectFileDifficulty', label: '文件难度', type: 'text' },
  { key: 'projectContractType', label: '合同类型', type: 'text' },
  { key: 'projectContractStatus', label: '合同状态', type: 'text' },
  { key: 'quotationRequired', label: '需提供报价单', type: 'boolean' },
  { key: 'quotationStatus', label: '报价单状态', type: 'text' },
  { key: 'customerRequirementProfessional', label: '客户专业要求', type: 'text' },
  { key: 'customerRequirementSpecial', label: '客户特殊要求', type: 'text' },
  { key: 'remarks', label: '备注', type: 'text' },
  { key: 'languagePair', label: '翻译方向', type: 'text', autocomplete: 'language-pair', headerWidth: 420, placeholder: '输入中英、中译英等简称，选择方向' },
  { key: 'priority', label: '优先级', type: 'select', options: priorityOptions },
  { key: 'wordCountDimension', apiKey: 'word_count_dimension', label: '工作量统计口径', type: 'select', options: [{value:'company',label:'我司统计'},{value:'customer',label:'客户统计'},{value:'preliminary',label:'预统计（不用以计算费用）'},{value:'translator_estimate',label:'译员预估'}] },
  { key: 'wordCountMetricType', apiKey: 'word_count_metric_type', label: '工作量统计指标', type: 'select', options: [{value:'words',label:'字数'},{value:'characters_no_spaces',label:'字符数（不计空格）'},{value:'cjk_chars_korean_words',label:'中文字符和朝鲜语单词'},{value:'foreign_words',label:'外文字数'},{value:'documents',label:'份数'},{value:'pages',label:'页数'}] },
  { key: 'wordCountMatrix', apiKey: 'word_count', label: '工作量统计', type: 'number-range', wide: true, min: 0 },
  { key: 'customerReceptionTime', label: props.arrangement?'客户来稿时间':'客户接单时间', type: 'date-range', wide: true },
  { key: 'customerDeadlineTime', label: props.arrangement?'客户回稿时间':'客户交稿时间', type: 'date-range', wide: true },
  { key: 'translatorReturnTime', label: '译员回稿时间', type: 'date-range', wide: true },
  { key: 'sentToClientTime', label: '发客户时间', type: 'date-range', wide: true },
  { key: 'pmConfirmedBy', label: 'PM确认人', type: 'select', options: () => projectManagerOptions.value.map((item) => ({ label: item.full_name || item.username, value: item.id })) },
  { key: 'majorProjectManagerConfirmation', label: '大项目经理确认', type: 'text' },
  { key: 'assignedTranslators', apiKey: 'translator_name', label: '已分配译员', type: 'text' },
  { key: 'translatorAssigned', apiKey: 'translator_assigned', label: '译员分配情况', type: 'boolean', options: [{label:'已分配',value:true},{label:'未分配',value:false}] },
  { key: 'translatorAssignmentTime', label: '译员分配时间', type: 'date-range', wide: true },
  ...progressFieldConfigs.map((item) => ({ ...item, type: 'number-range', wide: true, min: 0, max: 100 })),
  { key: 'clientFeedback', label: '客户反馈', type: 'text' },
  { key: 'createdAt', label: '创建时间', type: 'date-range', wide: true },
  { key: 'updatedAt', label: '更新时间', type: 'date-range', wide: true },
]
Object.assign(searchForm, createFilterModel(translationFilterFields), { keyword: '' })
useFilterSession(props.research ? "translation-research" : "views/project/translation/ProjectDetails.vue", { searchForm })

const translationAdvancedFilterFields = translationFilterFields.filter((item) => item.key !== 'projectStatus')
const advancedFilterCount = computed(() => countActiveFilters(searchForm, translationAdvancedFilterFields))
const translationHeaderFieldMap = {
  projectManagerName: 'projectManagerId',
  projectSpecialistName: 'projectSpecialistId',
  projectAssistantName: 'projectAssistantId',
  layoutSpecialistName: 'layoutSpecialistId',
}
const headerFilterDefinition = (columnKey) => {
  if(columnKey==='assignedTranslators')return {key:'translatorAssignmentGroup',label:'已分配译员',type:'group',fields:translationFilterFields.filter(item=>['translatorAssigned','assignedTranslators'].includes(item.key))}
  const fieldKey = translationHeaderFieldMap[columnKey] || columnKey
  return translationFilterFields.find((item) => item.key === fieldKey) || null
}
const tableColumnOverrides = {
  aiSync: { width: 104, showOverflowTooltip: false, clickHint: '点击打开 AI 翻译平台' },
  orderNo: { width: PROJECT_LIST_COLUMN_WIDTHS.orderNo, showOverflowTooltip: false, clickHint: '点击订单号查看笔译项目管理' },
  sourceFileName: { minWidth: 180 },
  serviceContent: { width: 100 },
  taskType: { width: 108 },
  clientShortName: { width: PROJECT_LIST_COLUMN_WIDTHS.clientShortName },
  subClientShortName: { width: 104 },
  clientCode: { width: 96 },
  subClientCode: { width: 112 },
  customerOrderNo: { width: 120 },
  projectManagerName: { width: PROJECT_LIST_COLUMN_WIDTHS.personName },
  clientManager: { width: PROJECT_LIST_COLUMN_WIDTHS.personName },
  contactName: { width: 120 },
  projectStatus: { label: '项目状态', width: PROJECT_LIST_COLUMN_WIDTHS.projectStatus, showOverflowTooltip: false },
  fileTypeSecondary: { width: 108 },
  projectFileTranslationDomainLevel1: { minWidth: 150 },
  projectFileTranslationDomainLevel2: { minWidth: 150 },
  projectFileTypeLevel1: { minWidth: 140 },
  projectFileTypeLevel2: { minWidth: 140 },
  projectFileFormat: { width: 96 },
  projectFileAttributeLevel1: { minWidth: 150 },
  projectFileAttributeLevel2: { minWidth: 150 },
  projectFileAttributeLevel3: { minWidth: 150 },
  projectFileDifficulty: { width: 90 },
  projectContractType: { width: 130 },
  projectContractStatus: { width: 110 },
  quotationRequired: { width: 108 },
  statementRequired: { width: PROJECT_LIST_COLUMN_WIDTHS.booleanFlag },
  quotationStatus: { width: 110 },
  quotationPath: { minWidth: 200 },
  customerRequirementProfessional: { minWidth: 200 },
  customerRequirementSpecial: { minWidth: 200 },
  remarks: { minWidth: 180 },
  languagePair: { width: 104, showOverflowTooltip: false },
  priority: { width: 80 },
  wordCountMatrix: { label: '工作量统计', width: PROJECT_LIST_COLUMN_WIDTHS.workload, showOverflowTooltip: false, clickHint: '点击查看项目工作量统计' },
  customerReceptionTime: { width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
  customerDeadlineTime: { width: PROJECT_LIST_COLUMN_WIDTHS.deadlineTime, showOverflowTooltip: false },
  sentToClientTime: { width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
  clientFeedback: { minWidth: 180 },
  majorProjectManagerConfirmation: { width: 140 },
  assignedTranslators: { width: 112, showOverflowTooltip: false },
  translatorReturnTime: { width: PROJECT_LIST_COLUMN_WIDTHS.deadlineTime },
  translatorAssignmentTime: { width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
  translatorDeliveryProgress: { width: 104 },
  preReviewQcProgress: { width: 96 },
  review1Progress: { width: 84 },
  review2Progress: { width: 84 },
  postReviewQcProgress: { width: 96 },
  layoutProgress: { width: 90 },
  consolidationProgress: { width: 90 },
  createdBy: { width: 100 },
  createdAt: { width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
  updatedAt: { width: PROJECT_LIST_COLUMN_WIDTHS.dateTime },
}
const tableColumns = [...projectDetailItems, { key: 'aiSync', label: 'AI 平台' }].filter((item) => item.key !== 'translatorCompletionRemarks').map((item) => {
  const override = tableColumnOverrides[item.key] || {}
  return {
    ...item,
    ...(override.width ? {} : { minWidth: 140 }),
    showOverflowTooltip: true,
    ...override,
  }
})
const expandedTranslators = reactive({})
const subOrderTableColumns = [
  { key: 'subProjectName', label: '文件名称' },
  { key: 'languagePair', label: '翻译方向' },
  { key: 'wordCountMatrix', label: '工作量统计' },
  { key: 'assignedTranslators', label: '已分配译员' },
  { key: 'translatorReturnTime', label: '译员回稿时间' },
  { key: 'status', label: '状态' },
]
const subOrderDefaultColumnKeys = subOrderTableColumns.map((column) => column.key)
const legacySubOrderDefaultColumnKeys = subOrderDefaultColumnKeys.filter((key) => key !== 'assignedTranslators')
const legacyTranslationDefaultColumnKeys = ['orderNo', 'projectName', 'clientShortName', 'projectManagerName', 'assignedTranslators', 'projectStatus', 'languagePair', 'wordCountMatrix', 'customerDeadlineTime']
const legacyTranslationDefaultColumnKeysWithReturnTime = [...legacyTranslationDefaultColumnKeys]
legacyTranslationDefaultColumnKeysWithReturnTime.splice(5, 0, 'translatorReturnTime')
const previousTranslationDefaultColumnKeys = legacyTranslationDefaultColumnKeysWithReturnTime.filter((key) => key !== 'assignedTranslators')
const previousTranslationDisplayKeys = previousTranslationDefaultColumnKeys
  .filter((key) => key !== 'projectManagerName')
  .map((key) => key === 'projectName' ? 'sourceFileName' : key)
const previousTranslationFullDefaultKeys=[...previousTranslationDisplayKeys,'assignedTranslators']
const translationDefaultColumnKeys=[...previousTranslationFullDefaultKeys,'statementRequired']
const researchDefaultColumnKeys=['orderNo','clientShortName','sourceFileName','serviceContent','projectManagerName','projectStatus','languagePair','wordCountMatrix','assignedTranslators']
const { selectedKeys: visibleColumnKeys, isVisible: isColumnVisible, reset: resetColumns } = useTableColumns(
  props.research ? 'translation-research-v1' : 'translation-details-v4',
  tableColumns,
  props.research ? researchDefaultColumnKeys : translationDefaultColumnKeys,
  {
    keyAliases: { projectName: 'sourceFileName' },
    legacyDefaultKeys: [previousTranslationFullDefaultKeys,previousTranslationDisplayKeys,legacyTranslationDefaultColumnKeys, legacyTranslationDefaultColumnKeysWithReturnTime, previousTranslationDefaultColumnKeys],
  }
)
const {
  selectedKeys: visibleSubOrderColumnKeys,
  isVisible: isSubOrderColumnVisible,
  reset: resetSubOrderColumns,
} = useTableColumns(
  'translation-details-sub-orders-v1',
  subOrderTableColumns,
  subOrderDefaultColumnKeys,
  { legacyDefaultKeys: [legacySubOrderDefaultColumnKeys], defaultsVersion: 'assigned-translators' },
)
const visibleTableColumns = computed(() => tableColumns.filter((column) => isColumnVisible(column.key)))
const arrangementColumns=tableColumns.map(column=>({...column,label:column.key==='customerReceptionTime'?'客户来稿时间':column.key==='customerDeadlineTime'?'客户回稿时间':column.label}))
const arrangementDefaultColumnKeys=['orderNo','sourceFileName','clientShortName','projectStatus','languagePair','translatorReturnTime','customerDeadlineTime','assignedTranslators']
const {selectedKeys:arrangementColumnKeys,reset:resetArrangementColumns}=useTableColumns('translation-arrangements-v1',arrangementColumns,arrangementDefaultColumnKeys,{legacyDefaultKeys:[arrangementDefaultColumnKeys.filter(key=>key!=='assignedTranslators'),arrangementDefaultColumnKeys.filter(key=>!['assignedTranslators','customerDeadlineTime'].includes(key))]})
const visibleArrangementColumns=computed(()=>arrangementColumns.filter(column=>arrangementColumnKeys.value.includes(column.key)))
const listFields = computed(() => {
  const fields = new Set(['clientShortName', ...(arrangementMode.value ? arrangementColumnKeys.value : visibleColumnKeys.value)])
  if (fields.has('projectFileTypeLevel2') || fields.has('wordCountMatrix')) {
    fields.add('sourceFileName')
    fields.add('projectName')
  }
  return [...fields].sort().join(',')
})
watch(listFields, () => { if (!props.editorOnly) void fetchData() })
watch(()=>arrangementMode.value?arrangementColumnKeys.value:visibleColumnKeys.value, (keys) => {
  const activeColumnKey = Object.keys(TIME_SORT_MODES)
    .find((key) => isTranslationProjectTimeSortActive(sortMode.value,key))
  if (activeColumnKey && !keys.includes(activeColumnKey)) {
    sortMode.value = DEFAULT_SORT_MODE
    handleSortChange()
  }
})
const form = reactive(createEmptyProjectForm())
// 两种新增页签切换时会重新挂载商务信息，不能重新填入用户已主动移除的合同。
const contractDefaultsFor = ref('')
watch(() => form.clientId, client => {
  if (contractDefaultsFor.value !== client) contractDefaultsFor.value = ''
})
function onSourceEdited(path) {
  if (form.id || form.pendingFolderImport || hasActualWordCounts(form.wordCountMatrix)) {
    remindSourceRecount(path, !!form.pendingFolderImport || currentProjectSubOrders.value.length > 0)
  }
}
watch(() => form.originalStoragePath, () => syncDraftFolderPath(form))
const contactFormRevision = ref(0)
const contactFileTypeDefault = computed(() =>
  canReadProjectFiles && form.clientShortName?.trim() === '凯琛留学教育' ? '证件类' : ''
)
// 拆页后原单剩余部分独立计价。原文件的证件属性仍留作撤销时恢复。
const splitMother = computed(() => contactFileTypeDefault.value && form.id && form.pageSplit?.role === 'source'
  ? { id:form.id, rootId:form.id, pageSplit:form.pageSplit, certificate:form.pageSplit.certificate }
  : null)
const motherCertificate = ref(null)
let motherCertificateSource
const motherCounterCertificate = computed(() => {
  if (summaryMother.value || splitMother.value) return null
  const tab = projectFilesTabRef.value
  if (!contactFileTypeDefault.value || !canWriteProjectFiles || !tab || tab.fileLoading || tab.fileLoadError || submitLoading.value) return null
  if (!form.id && identitySplit(tab.fileTypes.certificate)) return tab.fileTypes.certificate
  if (tab.fileTypes.first !== '证件类' || tab.fileTypes.second !== '银行流水') return null
  return {...tab.fileTypes.certificate, category:'银行流水',variant:tab.fileTypes.variant}
})
function setMotherBankVariant(variant) {
  const tab = projectFilesTabRef.value
  if (motherCounterCertificate.value?.category === '银行流水') tab.fileTypes = {...tab.fileTypes, variant}
}
function clearMotherSplit() {
  const tab = projectFilesTabRef.value
  if (!identitySplit(tab?.fileTypes?.certificate)) return
  tab.fileTypes = { ...tab.fileTypes, certificate:withoutIdentitySplit(tab.fileTypes.certificate) }
}
function applyMotherCertificate(value, sourceKey) {
  if (summaryMother.value || splitMother.value) return
  const tab = projectFilesTabRef.value
  if (!value || !contactFileTypeDefault.value || !tab || !canWriteProjectFiles || tab.fileTypes.first !== '证件类') return
  const split = identitySplit(value)
  if (split?.file_name && !form.id && !form.sourceFileName?.trim()) form.sourceFileName = split.file_name
  const variant = motherCertificateSource === sourceKey ? tab.fileTypes.variant : (motherCertificateSource ? null : value.variant)
  motherCertificateSource = sourceKey
  motherCertificate.value = value
  tab.fileTypes = {first:'证件类', second:value.category, variant, certificate:value}
}
// 简称匹配后即可统计，同一客户随后补齐 ID 时要保留已经识别出的证件类型。
watch([dialogVisible, contactFileTypeDefault, () => form.originalStoragePath], () => {
  const tab = projectFilesTabRef.value
  if (motherCertificate.value && !form.id && tab?.fileTypes.second === motherCertificate.value.category)
    tab.fileTypes = {first:contactFileTypeDefault.value, second:''}
  else clearMotherSplit()
  motherCertificate.value = null
  motherCertificateSource = undefined
})
watch(() => form.sourceFileName, name => {
  const tab = projectFilesTabRef.value
  const current = tab?.fileTypes?.certificate
  const split = identitySplit(current)
  if (split && name?.trim().toLowerCase() !== split.file_name?.trim().toLowerCase()) {
    clearMotherSplit()
  }
})
function onStatementRequiredSaved(data){
  if(String(data.id)===String(form.id))applyStatementRequirementResult(form,data)
  const row=tableData.value.find(item=>String(item.id)===String(data.id))
  if(row)applyStatementRequirementResult(row,data)
}
const onSimpleRequirementSaved = (data) => {
  if (String(data.item.project_id) !== String(form.id)) return
  form.projectStatus = data.project_status
  form.updatedAt = data.project_updated_at
  if (data.changed_fields?.includes('customer_deadline_time')) form.customerDeadlineTime = businessDateTimeInputValue(data.customer_deadline_time || null)
  const listed = tableData.value.find(row => String(row.id) === String(form.id))
  if (listed) Object.assign(listed, { projectStatus: data.project_status, updatedAt: data.project_updated_at })
  if(data.word_count_matrix){
    const countValues={wordCountMatrix:data.word_count_matrix,wordCountMatrixSource:data.word_count_matrix_source,wordCountSubOrderCount:data.word_count_sub_order_count,simpleRequirementWordCountMatrix:data.simple_requirement_word_count_matrix||{}}
    Object.assign(form,countValues)
    if(listed)Object.assign(listed,countValues)
  }
  if (listed && data.changed_fields?.includes('customer_deadline_time')) listed.customerDeadlineTime = data.customer_deadline_time || ''
}
watch(()=>[form.customerType,form.clientShortName],([type,name],previous=[])=>{if(type==='个人客户'&&String(name||'').trim()&&(!form.contactName||form.contactName===previous[1]||previous[0]!=='个人客户'))form.contactName=String(name).trim()},{flush:'sync'})
const { beginDraft, pauseDraft, clearDraft, startFreshDraft, persistDraft } = useFormDraft({
  namespace: 'translation-project',
  requireUserId: true,
  createDraftVersion: 'translation-create-account-v2',
  retentionMs: null,
  draftComparison: ({ orderNo, ...values }) => values,
  validateDraft: (draft,key) => draft.ownerId === localStorage.getItem('user_id') && (key === 'create' ? !draft.form?.id : String(draft.form?.id || '') === String(key).slice(5)),
  canRestoreCloud:()=>!submitLocked && !contractBusy.value && (!pendingCreationKey.value || pendingCreationKey.value !== projectCreateIdempotencyKey.value),
  captureContext:()=>({tab:projectDialogTab.value,folderCreationFlow:folderCreationFlow.value,
    contractDefaultsFor:form.id ? undefined : contractDefaultsFor.value,
    creationKey:!form.id && pendingCreationKey.value === projectCreateIdempotencyKey.value ? pendingCreationKey.value : undefined,
    pendingCreation:!form.id && pendingCreationKey.value === projectCreateIdempotencyKey.value}),
  restoreContext:(context,key)=>{folderCreationFlow.value=Boolean(context.folderCreationFlow);if(String(key).startsWith('edit:'))projectDialogTab.value='basic';else if(['basic','parentchildren','suborders','files','progress'].includes(context.tab))projectDialogTab.value=context.tab},
  form,
  createDefault: createEmptyProjectForm,
  formRef,
  applyDraft: (draft, key, context) => {
    // 编辑草稿只恢复同一订单的录入内容，订单身份始终来自当前详情接口。
    if (String(key).startsWith('edit:')) {
      if (!form.id || String(form.id) !== String(key).slice(5) || String(draft.id || '') !== String(form.id)) return
      // 旧版编辑草稿没有合同字段，保留同一客户刚读取的合同资料。
      const contracts = draft.clientId === form.clientId
        ? { contractPath: form.contractPath, contractFiles: form.contractFiles } : {}
      draft = { ...contracts, ...draft, id: form.id, orderNo: form.orderNo, updatedAt: form.updatedAt }
    }
    draft={...draft,motherSplitReview:form.motherSplitReview}
    if(form.motherSplitReview?.required && draft.sourceFileName===form.motherSplitReview.originalName){draft.sourceFileName=form.sourceFileName;draft.projectName=form.projectName}
    // 新增草稿只恢复录入内容，不能把旧记录 ID 恢复成编辑态。
    if (key === 'create') {
      contractDefaultsFor.value = context?.contractDefaultsFor || ''
      resetCreationKeys(context)
      draft = { ...draft, id: '', orderNo: form.orderNo, updatedAt: null }
      quotationDraftDirty.value = Boolean(draft.quotationDraft)
      documentNotesDirty.value = Boolean(draft.documentNotes)
    }
    const orderNo = form.orderNo
    assignReactive(form, createEmptyProjectForm, draft)
    // 恢复草稿时重新挂载合同和联系人，避免上个客户的请求覆盖草稿。
    contactFormRevision.value++
    if (!form.id) {
      form.orderNo = orderNo
      quotationDraftDirty.value = Boolean(draft.quotationDraft)
    }
    if (key === 'create' && !pendingFileOrderTab(form)) prepareMotherOrderCreation(form)
    restoreFolderRootPath(form)
    form.emailSubjectPreview=stripTranslationManagerContact(form.emailSubjectPreview,form.managerContact)
    form.subjectPrefix = extractTranslationSubjectPrefix(form.emailSubjectPreview, translationMailSource())
  },
})
const showManagerContactInput = computed(() => !form.clientId && Boolean(form.clientShortName?.trim()))
const subOrderForm = reactive(createEmptySubOrderForm())
const requiredTextValidator = (message) => (_rule, value, callback) => {
  if (!String(value || '').trim()) return callback(new Error(message))
  callback()
}
const validateWordCountMatrix = (_rule, value, callback) => {
  if(projectDialogTab.value==='parentchildren')return callback()
  if(currentProjectSubOrders.value.length||pendingChildRows(form).length)return callback()
  if(form.customerChargeItems?.length&&form.customerChargeItems.every(row=>row.pricingMode==='fixed'))return callback()
  const hasWordCount = Object.values(value || {}).some((dimension) => (
    Object.values(dimension || {}).some((item) => (
      item !== null && item !== undefined && item !== '' && Number.isFinite(Number(item))
    ))
  ))
  if (!hasWordCount) return callback(new Error('请至少填写一项实际或预估工作量'))
  callback()
}
const rules = {
  sourceFileName: [
    { required: true, validator: (_rule,value,done) => { const error=translationFileNameError(value,{allowMissingExtension:parentOrderNameAllowed.value});done(error?new Error(error):undefined) }, trigger: ['blur', 'change'] },
    { max: 255, message: '项目名称不能超过255个字符', trigger: ['blur', 'change'] },
  ],
  contactName: [{ required: true, validator: requiredTextValidator('请选择或填写客户联系人'), trigger: ['blur','change'] }],
  clientName: [{ required: true, validator: requiredTextValidator('请输入客户全称'), trigger: ['blur', 'change'] }],
  subClientName: [],
  clientShortName: [{ required: true, validator: requiredTextValidator('请在 新咨询管理/客户管理 先输入客户名称，再选择已有客户'), trigger: ['blur', 'change'] }],
  serviceContent: [{ required: true, validator: requiredTextValidator('请选择或输入项目子类型'), trigger: ['blur', 'change'] }, { max: 255, message: '项目子类型合计不能超过255个字符', trigger: ['blur', 'change'] }],
  customerType: [{ required: true, message: '请选择客户类型', trigger: 'change' }],
  statementRequired: [{ required: true, type: 'boolean', message: '请选择是否需对账单', trigger: 'change' }],
  originalStoragePath: [{ required: canReadProjectFiles && canWriteProjectFiles, validator: (_rule,value,done) => { if(canReadProjectFiles && canWriteProjectFiles && !String(value||'').trim())return done(new Error('请填写原文路径'));done() }, trigger: ['blur','change'] }],
  customerRequirementProfessional: [{ required: true, validator: requiredTextValidator('请填写客户专业要求；如确无要求，可填写无'), trigger: ['blur', 'change'] }],
  customerRequirementSpecial: [{ required: true, validator: requiredTextValidator('请填写客户特殊要求；如确无要求，可填写无'), trigger: ['blur', 'change'] }],
  languagePair: [{ required: true, validator: requiredTextValidator('请选择翻译方向'), trigger: 'change' }],
  wordCountMatrix: [{ required: true, validator: validateWordCountMatrix, trigger: 'change' }],
  customerReceptionTime: [{ required: true, message: '请选择客户接单时间', trigger: 'change' }],
  customerDeadlineTime: [{ required: true, message: '请选择客户交稿时间', trigger: 'change' }],
  projectStatus: [{ required: true, message: '请选择状态', trigger: 'change' }],
}
watch(createWithSubOrders,()=>formRef.value?.clearValidate(['sourceFileName','initialSubOrderNamesText']))
watch(()=>form.initialSubOrderNamesText,value=>{if(!form.id&&String(value||'').trim())createWithSubOrders.value=true})
rules.initialSubOrderNamesText = [{required:true,validator:(_rule,value,done)=>{if(form.selectedSourceFiles.length||!createWithSubOrders.value||form.id||form.pendingFolderImport)return done();const names=String(value||'').split(/\r?\n/).map(name=>name.trim()).filter(Boolean);if(!names.length)return done(new Error('请至少填写一个子订单文件名称'));if(names.length>500)return done(new Error('每次最多创建500个子订单'));for(const name of names){const error=translationFileNameError(name);if(error)return done(new Error(error))}if(new Set(names.map(name=>name.toLowerCase())).size!==names.length)return done(new Error('子订单文件名称不能重复'));done()},trigger:'blur'}]
const subOrderRules = { subProjectName: [{ required: true, validator: (_rule,value,callback)=>{
  const hasChildren = !!subOrderForm.id && currentProjectSubOrders.value.some(row => row.subOrderNo?.startsWith(subOrderForm.subOrderNo + '.'))
  const message = subOrderForm.folderInfo ? (value?.trim() ? '' : '请填写文件夹名称') : translationFileNameError(value, {allowMissingExtension:hasChildren})
  callback(message ? new Error(message) : undefined)
}, trigger: ['blur','change'] }] }
const NULLABLE_FIELDS = ['sourceFileName', 'emailSubjectPreview', 'serviceContent', 'taskType', 'consultationId', 'clientId', 'subClientId', 'projectManagerId', 'customerOrderNo', 'customerReceptionTime', 'customerDeadlineTime', 'sentToClientTime', 'pmConfirmedBy', 'translatorId', 'translatorAssignmentTime', 'clientFeedback', 'referenceFilePathOne', 'fileTypeSecondary', 'projectContractType', 'projectContractStatus', 'contractPath', 'quotationStatus', 'quotationPath', 'customerRequirementProfessional', 'customerRequirementSpecial', 'languagePair', 'priority', 'remarks', 'subProjectName']
const normalizeStatus = (status) => normalizeProjectStatus('translation',status)
const getStatusLabel = (status) => projectStatusOptions.find(item => item.value === normalizeStatus(status))?.label || status || '-'
const getStatusType = (status) => ({
  pending_confirmation: 'info',
  confirmed: 'primary',
  organized: 'primary',
  arranged: 'primary',
  translator_assigned: 'warning',
  sent_to_translator: 'warning',
  translator_returned: 'primary',
  special_checked: 'primary',
  typeset: 'primary',
  special_checked_typeset: 'primary',
  reviewed: 'success',
  sent_to_client: 'success',
  client_feedback: 'success',
  feedback_sent_to_client: 'success',
  cancelled: 'danger',
  partially_cancelled: 'danger',
  paused: 'warning'
}[normalizeStatus(status)] || 'info')

function canApplySingleSourceCounts(values) {
  const company = normalizeWordCountMatrix(form.wordCountMatrix).company
  return Object.keys(values).every(key => !isWordCountRegionLocked(company, key))
}

function applySingleSourceCounts(values) {
  if (form.fileExtractionMode === 'pages_only') clearMotherSplit()
  const matrix = normalizeWordCountMatrix(form.wordCountMatrix)
  Object.assign(matrix.company, values)
  form.wordCountMatrix = matrix
  form.wordCountMatrixSource = 'project'
  form.wordCountPendingDraft = null
  formRef.value?.clearValidate('wordCountMatrix')
}

function formatWordCountSummary(target = {}) {
  const pending=target.wordCountPendingDraft
  if(pending?.version==='word-count-matrix-v2' && pending.ownerId===localStorage.getItem('user_id') && pending.matrix) return formatWordCountMatrix(pending.matrix)+'（未保存修改）'
  return (target.wordCountMatrixSource==='suborder_aggregate'?'【子订单累计】':'')+formatWordCountMatrix(target.wordCountMatrix)+(Object.keys(target.simpleRequirementWordCountMatrix||{}).length?'（含已加入的简单需求工作量）':'')
}
function getWordCountListSummary(target = {}) {
  return getWordCountMatrixListSummary(target.wordCountMatrix, {
    source: target.wordCountMatrixSource || target.word_count_matrix_source,
    translators: target.wordCountTranslators || target.assignedTranslators || target.assigned_translators || []
  })
}
const toLocalWordCountMatrix = (saved = {}) => ({
  company: saved.company || {},
  customer: saved.customer || {},
  preliminary: saved.preliminary || {},
  translatorEstimate: saved.translator_estimate || saved.translatorEstimate || {},
})
function setProjectWordCountMatrix(matrix) {
  form.wordCountMatrix = matrix
  if (!form.id && isDirectionOnlySplit(form)) {
    form.wordCountMatrixSource = 'project'
    form.pendingDirectionWordCountMatrix = null
  }
}
const handleChildWordCountSaved = async (saved, options) => {
  if ((options?.pageSplitChanged || options?.sourceChanged) && form.id) await refreshProjectSubOrders(form.id)
  await fetchData()
}
const handleProjectWordCountSaved = async (saved, options) => {
  if (options?.sourceChanged && String(saved.entity_id) === String(form.id)) {
    form.networkFilePath = saved.sourcePath
    projectFilesTabRef.value?.acceptSavedSourcePath(saved.sourcePath, saved.projectFileId)
    try {
      const latest = await getProject(form.id)
      if (latest.id === form.id) form.updatedAt = latest.updatedAt
    } catch {
      ElMessage.warning('路径已保存，未能刷新项目版本，请重新打开项目后再编辑。')
    }
  }
  form.wordCountMatrix = toLocalWordCountMatrix(saved)
  formRef.value?.clearValidate('wordCountMatrix')
  await handleChildWordCountSaved(saved, options)
}
const pad = (value) => String(value).padStart(2, '0')
const translationMailSource = () => ({ ...form, subOrderCount: currentProjectSubOrders.value.length })
const generateEmailSubject = () => {
  const { subject, missingFields } = buildTranslationEmailSubject(translationMailSource())
  if (!subject) return ElMessage.warning('暂无可用于生成邮件主题的内容')
  form.emailSubjectPreview = subject
  if (missingFields.length) ElMessage.warning(`邮件主题已生成，已跳过空字段：${missingFields.join('、')}`)
  else ElMessage.success('邮件主题已生成')
}
const clampProgress = (value) => Math.max(0, Math.min(100, Number(value) || 0))
const parseProgressValue = (value) => {
  if (value === null || value === undefined || value === '') return 0
  if (typeof value === 'number') return clampProgress(value)
  const matched = String(value).match(/-?\d+/)
  return clampProgress(matched ? Number(matched[0]) : 0)
}
const normalizeProgressValue = (value) => `${clampProgress(value)}%`
const formatProgressDisplay = (value) => `${clampProgress(value)}%`
const tableDateFieldKeys = new Set([
  'customerReceptionTime',
  'customerDeadlineTime',
  'sentToClientTime',
  'translatorAssignmentTime',
  'createdAt',
  'updatedAt',
])
const tableProgressFieldKeys = new Set(progressFieldConfigs.map((item) => item.key))
const formatTableColumnValue = (row, column) => {
  if (column.key === 'projectFileTypeLevel2' && isFolderSummaryOrder(row)) return '-'
  if (column.key === 'wordCountMatrix') return formatWordCountSummary(row)
  if (typeof column.formatter === 'function') return column.formatter(row[column.key], row)
  const value = row[column.key]
  if (tableDateFieldKeys.has(column.key)) return formatDateTime(value)
  if (tableProgressFieldKeys.has(column.key)) return formatProgressDisplay(value)
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (Array.isArray(value)) return value.length ? value.join('、') : '-'
  return value === null || value === undefined || value === '' ? '-' : value
}
const getProjectRoleAssigneeName = (project, roleCode) => {
  const assignments = Array.isArray(project?.roleAssignments) ? project.roleAssignments : []
  const assignment = assignments.find((item) => (item.roleCode || item.role_code) === roleCode)
  return assignment?.assigneeName || assignment?.assignee_name || '角色池'
}
const normalizeProject = (project) => ({
  ...project,
  projectSpecialistName: project.projectSpecialistName || getProjectRoleAssigneeName(project, 'project_specialist'),
  projectAssistantName: project.projectAssistantName || getProjectRoleAssigneeName(project, 'project_assistant'),
  layoutSpecialistName: project.layoutSpecialistName || getProjectRoleAssigneeName(project, 'layout_specialist'),
  subOrders: Array.isArray(project.subOrders) ? [...project.subOrders].sort((a, b) => (a.subOrderNo || '').localeCompare(b.subOrderNo || '')) : []
})
const hasSubOrderStatusFilter = () => (
  Array.isArray(searchForm.projectStatus)
    ? searchForm.projectStatus.length > 0
    : Boolean(searchForm.projectStatus)
)
const hasSubOrderListFilter = () => hasSubOrderStatusFilter()
const getFilteredSubOrders = (row) => filterTranslationSubOrdersByStatus(row?.subOrders,searchForm.projectStatus)
const getSubOrderCount = (row) => row?.listProjection && !row.subOrdersLoaded
  ? filterTranslationSubOrdersByStatus(row.subOrderStatusCounts || [], searchForm.projectStatus).reduce((sum, entry) => sum + entry.count, 0)
  : getFilteredSubOrders(row).length
const getTotalSubOrderCount = (row) => row?.listProjection ? Number(row.subOrderCount || 0) : (Array.isArray(row?.subOrders) ? row.subOrders.length : 0)
const subOrderLoads = new Map()
async function ensureListSubOrders(row) {
  if (!row.listProjection || row.subOrdersLoaded) return
  const sequence = requestSequence, owner = localStorage.getItem('user_id')
  const fields = [...visibleSubOrderColumnKeys.value].sort().join(',')
  const key = `${sequence}:${row.id}:${fields}`
  if (subOrderLoads.has(key)) return subOrderLoads.get(key)
  row.subOrdersLoading = true; row.subOrdersError = ''
  const task = (async () => {
    try {
      const signal = requestController?.signal
      const children = await readCertificateRows(async () => {
        // 精简列表仅随工作量返回拆页状态。用户隐藏工作量列后仍须锁定证件分类。
        const requested = canReadProjectFiles && isCertificateClient(row) && !visibleSubOrderColumnKeys.value.includes('wordCountMatrix')
          ? [fields, 'wordCountMatrix'].filter(Boolean).join(',') : fields
        const items = await getProjectListChildren(row.id, requested, {signal})
        // 兼容尚未返回证件字段的精简列表，整单只补查一次，按 UUID 匹配。
        if (canReadProjectFiles && isCertificateClient(row) && items.some(item => !('certificate' in item))) {
          const details = await getSubOrdersByProject(row.id, signal)
          const byId = new Map(details.map(item => [item.id, item]))
          for (const item of items) {
            const detail = byId.get(item.id)
            if (!('certificate' in item)) item.certificate = detail?.certificate ?? null
            if (detail?.pageSplit) item.pageSplit ??= detail.pageSplit
          }
        }
        return items
      })
      if (sequence !== requestSequence || fields !== [...visibleSubOrderColumnKeys.value].sort().join(',') || owner !== localStorage.getItem('user_id') || !tableData.value.includes(row)) return
      row.subOrders = children; row.subOrdersLoaded = true
    } catch (error) {
      if (error?.code === 'ERR_CANCELED') return
      if (sequence === requestSequence && fields === [...visibleSubOrderColumnKeys.value].sort().join(',')) row.subOrdersError = getLocalizedErrorMessage(error, '加载子订单失败')
    } finally { if (fields === [...visibleSubOrderColumnKeys.value].sort().join(',')) row.subOrdersLoading = false; subOrderLoads.delete(key) }
  })()
  subOrderLoads.set(key, task)
  return task
}
watch(visibleSubOrderColumnKeys, () => {
  for (const row of tableData.value) {
    if (!row.listProjection) continue
    row.subOrdersLoaded = false
    if (isProjectExpanded(row)) void ensureListSubOrders(row)
  }
}, {deep:true})
const clearProjectExpansion = () => {
  expandedProjectIds.value = []
  expandedInlineChanges.value = new Map()
}
const toggleDefaultSubOrderExpansion = () => {
  defaultExpandSubOrders.value = !defaultExpandSubOrders.value
  if (defaultExpandSubOrders.value) {
    expandedProjectIds.value = tableData.value.filter((item) => getSubOrderCount(item)).map((item) => item.id)
    tableData.value.filter(isProjectExpanded).forEach(row => { void ensureListSubOrders(row) })
  } else {
    clearProjectExpansion()
  }
}
const isProjectExpanded = (row) => expandedProjectIds.value.some((id) => String(id) === String(row.id))
const handleProjectExpandChange = (row, expandedRows) => {
  const isExpanded = expandedRows.some((item) => String(item.id) === String(row.id))
  if (isExpanded) void ensureListSubOrders(row)
  expandedProjectIds.value = expandedRows
    .filter((item) => getSubOrderCount(item))
    .map((item) => item.id)
  if (!isExpanded) {
    if (isCertificateClient(row)) row.subOrdersLoaded = false
    expandedInlineChanges.value = new Map(
      [...expandedInlineChanges.value].filter(([, change]) => (
        String(change.row?.parentProjectId) !== String(row.id)
      ))
    )
  }
}
const toggleProjectExpansion = (row) => {
  if (!getSubOrderCount(row)) return
  projectTableRef.value?.toggleRowExpansion(row, !isProjectExpanded(row))
}
const hasMoreSubOrders = (row) => getSubOrderCount(row) > SUB_ORDER_PREVIEW_LIMIT
const compareSubOrdersByTranslatorReturn = (left,right) => {
  const direction=getTranslationProjectSortDirection(sortMode.value,'translatorReturnTime')
  if(direction!=='none'){
    const a=getTranslationSubOrderEarliestReturnTime(left),b=getTranslationSubOrderEarliestReturnTime(right)
    if(!Number.isFinite(a)&&Number.isFinite(b))return 1
    if(Number.isFinite(a)&&!Number.isFinite(b))return -1
    if(Number.isFinite(a)&&Number.isFinite(b)&&a!==b)return (a-b)*(direction==='ascending'?1:-1)
  }
  return String(left?.subOrderNo||'').localeCompare(String(right?.subOrderNo||''),undefined,{numeric:true})
}
const getVisibleSubOrders = (row) => translationSubOrderPreview(getFilteredSubOrders(row), {compare:compareSubOrdersByTranslatorReturn, limit:SUB_ORDER_PREVIEW_LIMIT, allRows:row.subOrders})
const applyPagination = () => {
  clearProjectExpansion()
  fetchData({ expandSubOrders: hasSubOrderListFilter() })
}
const handlePageChange = () => {
  if (syncingPagination) return
  exitDeleteMode()
  applyPagination()
}
const handlePageSizeChange = () => {
  if (syncingPagination) return
  exitDeleteMode()
  pagination.page = 1
  paginationViewKey.value++
  applyPagination()
}
const cleanPayload = (payload) => {
  const result = translationContactPayload(payload)
  delete result.clientSource
  if (Object.hasOwn(result, 'sourceFileName')) {
    result.sourceFileName = String(result.sourceFileName || '').trim()
    result.projectName = result.sourceFileName
  }
  result.roleAssignments = projectRoleFieldConfigs.map((role) => ({
    roleCode: role.roleCode,
    assigneeId: result[role.formKey] || null
  }))
  projectRoleFieldConfigs.forEach((role) => delete result[role.formKey])
  NULLABLE_FIELDS.forEach((key) => {
    if (result[key] === '') result[key] = null
  })
  progressFieldSet.forEach((key) => {
    if (Object.prototype.hasOwnProperty.call(result, key)) {
      result[key] = normalizeProgressValue(result[key])
    }
  })
  delete result.translatorName
  delete result.assignedTranslators
  result.clientName = result.clientName?.trim() || null
  delete result.clientManager
  delete result.clientManagerId
  delete result.clientManagerChangeReason
  if (Object.hasOwn(payload, 'clientManagerId')) {
    Object.assign(result, projectClientManagerPayload(payload, clientManagerBaseline.value, !payload.id))
  }
  Object.assign(result, projectSubClientPayload(payload))
  delete result.secondSubClientId
  delete result.subClientCode
  result.contactName = result.contactName?.trim() || null
  result.emailSubjectPreview=stripTranslationManagerContact(result.emailSubjectPreview,result.managerContact)
  delete result.managerContact
  delete result.subjectPrefix
  delete result.createdAt
  result.expectedUpdatedAt = result.updatedAt || null
  delete result.updatedAt
  delete result.statementStatus
  delete result.projectManagerName
  result.quotationRequired = Boolean(result.quotationRequired)
  if (!result.quotationRequired) {
    result.quotationStatus = null
    result.quotationPath = null
  }
  return result
}
const assignReactive = (target, defaultsFactory, values = {}) => {
  const defaults = defaultsFactory()
  if (defaultsFactory === createEmptyProjectForm || defaultsFactory === createEmptySubOrderForm) {
    target.pageSplit = values.pageSplit || null
  }
  if (defaultsFactory === createEmptyProjectForm) target.updatedAt = values.updatedAt ?? null
  Object.keys(defaults).forEach((key) => {
    if (progressFieldSet.has(key)) {
      target[key] = parseProgressValue(values[key] ?? defaults[key])
    } else if (key === 'projectStatus' || key === 'status') {
      target[key] = normalizeStatus(values[key] ?? defaults[key])
    } else {
      target[key] = key === 'assignedTranslators' && Array.isArray(values[key])
        ? values[key].map((item) => ({ ...item }))
        : (values[key] ?? defaults[key])
    }
  })
  if (Object.prototype.hasOwnProperty.call(defaults, 'projectSpecialistId')) {
    const assignments = Array.isArray(values.roleAssignments) ? values.roleAssignments : []
    const byCode = Object.fromEntries(assignments.map((item) => [
      item.roleCode || item.role_code,
      item.assigneeId || item.assignee_id || ''
    ]))
    projectRoleFieldConfigs.forEach((role) => {
      target[role.formKey] = byCode[role.roleCode] || ''
    })
  }
}
const buildFilterParams = () => ({
  keyword: searchForm.keyword.trim() || undefined,
  field_filters: researchFilters(managedProjectFilters(withArrangementExclusions(serializeFieldFilters(searchForm, translationFilterFields),excludedArrangementStatuses.value), props.myProjects, localStorage.getItem('user_id'))),
})
function researchFilters(value){if(!props.research)return value;return JSON.stringify({...JSON.parse(value||'{}'),non_zh_en_research:{op:'eq',value:true}})}
let searchTimer = null
let requestController = null
let requestSequence = 0
const fetchData = async (options = {}) => {
  if (props.editorOnly) return
  const expandSubOrders = options?.expandSubOrders === true
  requestController?.abort()
  requestController = new AbortController()
  const signal = requestController.signal
  const sequence = ++requestSequence
  loading.value = true
  listRefreshing.value = true
  try {
    const filters = {
      ...buildFilterParams(),
      sort: sortMode.value,
      fields: listFields.value,
      limit: pagination.limit
    }
    let page = Math.max(1, pagination.page), response
    while (true) {
      const params = {...filters, skip:(page-1)*filters.limit}
      const ticket = listResultTicket('translation-projects', params)
      const cached = ticket.read()
      if (cached && page <= Math.max(1, Math.ceil(cached.total/filters.limit))) {
        tableData.value = cached.items.map(normalizeProject)
        syncPagination(page, cached.total)
        loading.value = false
      }
      response = await getProjectPage(params, {signal})
      if (sequence !== requestSequence || signal.aborted) return
      ticket.write(response)
      const total = Math.max(0, Number(response?.total) || 0)
      const lastPage = Math.max(1, Math.ceil(total/filters.limit))
      const fallback = page > lastPage ? lastPage : (!response?.items?.length && page > 1 ? 1 : page)
      if (fallback < page) { page = fallback; continue }
      syncPagination(page, total)
      break
    }
    tableData.value = linkSavedCollection(response?.items,(Array.isArray(response?.items) ? response.items : []).map(normalizeProject),normalizeProject)
    const expandableProjectIds = tableData.value
      .filter((item) => getSubOrderCount(item))
      .map((item) => item.id)
    if (defaultExpandSubOrders.value || expandSubOrders) {
      expandedProjectIds.value = expandableProjectIds
    } else {
      const validProjectIds = new Set(expandableProjectIds.map(String))
      expandedProjectIds.value = expandedProjectIds.value.filter((id) => validProjectIds.has(String(id)))
    }
    tableData.value.filter(isProjectExpanded).forEach(row => { void ensureListSubOrders(row) })
  } catch (error) {
    if (error?.code === 'ERR_CANCELED' || sequence !== requestSequence) return
    if ([401, 403].includes(error.response?.status)) { tableData.value = []; pagination.total = 0 }
    ElMessage.error(getLocalizedErrorMessage(error, '网络异常，项目列表未刷新，请检查网络后重试'))
  } finally {
    if (sequence === requestSequence) { loading.value = false; listRefreshing.value = false }
  }
}
const hasActiveListFilters = () => Object.values(searchForm).some((value) => (
  Array.isArray(value) ? value.length > 0 : Boolean(String(value || '').trim())
))
const saveProjectTextField = async (row, field, value) => {
  const updated = normalizeProject(await updateProjectTextField(row.id, field, value, row.updatedAt))
  Object.assign(row, updated)
  if (hasActiveListFilters()) void fetchData()
  return updated
}
const projectRowClass = ({ row }) => String(row.id) === highlightedProjectId.value ? 'workbench-target-row' : ''
const focusRouteProject = async () => {
  const projectId = String(route.query.projectId || '')
  if (!projectId) return
  try {
    const detail = await getProject(projectId)
    highlightedProjectId.value = projectId
    searchForm.keyword = detail.orderNo || detail.order_no || ''
    pagination.page = 1
    const listPromise = fetchData()
    if (route.query.openEditor === '1') {
      await handleEdit(detail)
      const query = { ...route.query }
      delete query.openEditor
      await router.replace({ query })
    }
    await listPromise
  } catch (error) {
    ElMessage.error(error.detail || '定位笔译项目失败')
  }
}
const refreshProjectSubOrders = async (projectId) => {
  if (!projectId) return
  const response = await readCertificateRows(() => getSubOrdersByProject(projectId))
  const normalized = Array.isArray(response) ? response.sort((a, b) => (a.subOrderNo || '').localeCompare(b.subOrderNo || '')) : []
  if (String(form.id) === String(projectId)) {
    currentProjectSubOrders.value = normalized
    const latest=await getProject(projectId)
    if (String(form.id) !== String(projectId)) return
    if (latest.pageSplit?.role === 'source' || form.pageSplit?.role === 'source') {
      form.sourceFileName = latest.sourceFileName || latest.projectName
      form.projectName = latest.projectName
    }
    form.pageSplit = latest.pageSplit || null
    form.childFieldDifferences=latest.childFieldDifferences||{}
    form.wordCountMatrix=latest.wordCountMatrix||form.wordCountMatrix
    form.simpleRequirementWordCountMatrix=latest.simpleRequirementWordCountMatrix||{}
    form.wordCountMatrixSource=latest.wordCountMatrixSource||'project'
    form.wordCountByDirection=latest.wordCountByDirection||[]
    form.wordCountSubOrderCount=latest.wordCountSubOrderCount||0
    form.updatedAt=latest.updatedAt
  }
  tableData.value = tableData.value.map((item) => String(item.id) === String(projectId) ? { ...item, subOrders: normalized } : item)
}

let projectEditorOptionsRequest = null
const loadProjectEditorOptions = () => {
  if (projectRoleOptionsLoaded.value) return Promise.resolve()
  if (projectEditorOptionsRequest) return projectEditorOptionsRequest

  projectRoleOptionsLoading.value = true
  projectEditorOptionsRequest = getProjectEditorOptionsAPI()
    .then((response) => {
      projectManagerOptions.value = Array.isArray(response?.project_managers)
        ? response.project_managers
        : []
      const groupedCandidates = response?.role_candidates || {}
      projectRoleFieldConfigs.forEach((role) => {
        const candidates = groupedCandidates[role.roleCode]
        projectRoleCandidateOptions[role.roleCode] = Array.isArray(candidates) ? candidates : []
      })
      projectRoleOptionsLoaded.value = true
    })
    .catch((error) => {
      projectManagerOptions.value = []
      projectRoleOptionsLoaded.value = false
      ElMessage.error(getLocalizedErrorMessage(error, '加载项目角色候选人失败'))
    })
    .finally(() => {
      projectRoleOptionsLoading.value = false
      projectEditorOptionsRequest = null
    })
  return projectEditorOptionsRequest
}

const fetchParentClientSuggestions = async (queryString, callback) => {
  const keyword = String(queryString || '').trim()
  try {
    const clients = await getClients({
      skip: 0,
      limit: 20,
      client_short_name: keyword || undefined,
      frequent_first: true,
    })
    callback(Array.isArray(clients) ? clients : [])
  } catch {
    callback([])
  }
}
const clearSubClientSelection = () => {
  form.subClientId = ''
  form.secondSubClientId = ''
  form.secondSubClientShortName = ''
  form.subClientName = ''
  form.subClientShortName = ''
  form.subClientCode = ''
}
const handleClientSelect = (client) => {
  const changedClient = form.clientId !== client.id
  if(changedClient)form.contactName=''
  form.clientId = client.id || ''
  form.customerType = client.customer_type || null
  applyDocumentDefaults()
  clearSubClientSelection()
  form.clientName = client.client_name || ''
  form.clientShortName = client.client_short_name || ''
  form.clientCode = client.client_code || ''
  // 项目客户经理独立于客户档案。
  form.managerContact = client.manager_contact || ''
}
const handleClientShortNameInput = () => {
  const hadSelectedClient = Boolean(form.clientId)
  form.clientId = ''
  if (hadSelectedClient) { form.clientName = '';form.contactName = '' }
  clearSubClientSelection()
  form.clientCode = ''

  form.managerContact = ''
}
const clearSelectedClient = () => {
  form.contactName = ''
  form.clientId = ''
  form.clientName = ''
  clearSubClientSelection()
  form.clientShortName = ''
  form.clientCode = ''

  form.managerContact = ''
}

const getPreferredProjectPath = async (row) => {
  if (row?.listProjection) row = await getProject(row.id)
  if (!row?.id) return null
  const files = await getProjectFilesByProject(row.id, { skip: 0, limit: 1 })
  const projectFile = Array.isArray(files) && files.length ? files[0] : {}
  return resolvePreferredProjectPath(projectFile, row)
}
const openOriginalPath = async (row) => {
  try {
    const resolvedPath = await getPreferredProjectPath(row)
    if (!resolvedPath) {
      ElMessage.warning('该订单暂无可用文件路径')
      return
    }
    if (!launchOpenPath(resolvedPath.path)) {
      ElMessage.error('该路径不在企业允许的网络目录中，已阻止打开')
    }
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, '获取文件路径失败'))
  }
}
const copyOriginalPath = async (row) => {
  try {
    const resolvedPath = await getPreferredProjectPath(row)
    if (!resolvedPath) {
      ElMessage.warning('该订单暂无可用文件路径')
      return
    }
    const copied = await copyTextToClipboard(resolvedPath.path)
    if (!copied) {
      ElMessage.error('复制失败，请手工复制')
      return
    }
    ElMessage.success(`${resolvedPath.source}已复制`)
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, '复制失败，请稍后重试'))
  }
}

const handleTextSearch = (value) => {
  clearTimeout(searchTimer)
  searchTimer = null
  requestController?.abort()
  requestSequence++
  if (!value) return handleSearch()
  searchTimer = setTimeout(handleSearch, 400)
}
const handleSearch = () => {
  exitDeleteMode()
  clearProjectExpansion()
  clearTimeout(searchTimer)
  searchTimer = null
  pagination.page = 1
  paginationViewKey.value++
  fetchData({ expandSubOrders: hasSubOrderListFilter() })
}
const handleSortChange = ({ expandSubOrders = false } = {}) => {
  exitDeleteMode()
  clearProjectExpansion()
  pagination.page = 1
  paginationViewKey.value++
  fetchData({ expandSubOrders })
}
const getTimeSortMode = getTranslationProjectTimeSortMode
const isTimeSortActive = (columnKey) => isTranslationProjectTimeSortActive(sortMode.value, columnKey)
const getTimeSortTitle = (column) => getTranslationProjectTimeSortTitle(sortMode.value, column.key, column.label)
const toggleTimeSort = (columnKey) => {
  if (!getTimeSortMode(columnKey)) return
  sortMode.value = nextTranslationProjectTimeSortMode(sortMode.value, columnKey)
  handleSortChange({ expandSubOrders: true })
}
const getSortDirection = columnKey=>getTranslationProjectSortDirection(sortMode.value,columnKey)
const getSortColumnClass = columnKey=>isTimeSortActive(columnKey)?'is-active-sort-column':''
const updateConfiguredFilter = (key, value) => { searchForm[key] = value }
const handleConfiguredTextInput = (value) => handleTextSearch(value)
const resetSearch = () => { searchForm.keyword = ''; sortMode.value = DEFAULT_SORT_MODE; excludedArrangementStatuses.value=arrangementMode.value?[...DEFAULT_ARRANGEMENT_EXCLUSIONS]:[]; resetFilterModel(searchForm, translationFilterFields); handleSearch() }
function updateExcludedStatuses(values){excludedArrangementStatuses.value=values;handleSearch()}
function restoreDefaultExclusions(){
  const defaults=arrangementMode.value?DEFAULT_ARRANGEMENT_EXCLUSIONS:[]
  const current=excludedArrangementStatuses.value
  if(current.length===defaults.length&&defaults.every(value=>current.includes(value)))return
  excludedArrangementStatuses.value=[...defaults]
  handleSearch()
}
defineExpose({restoreDefaultExclusions})
function refreshProjectWordCounts(){ if(!props.editorOnly)void fetchData() }
const clearAdvancedFilters = () => { resetFilterModel(searchForm, translationAdvancedFilterFields); handleSearch() }
const clearSearch = () => {
  searchForm.keyword = ''
  resetFilterModel(searchForm, translationFilterFields)
}
const resetProjectForm = () => {
  contractDefaultsFor.value = ''
  fileCountOptions.value = {}
  singleImageReport.value = null
  importedOrderIds.value.clear()
  clearedCreateFingerprint.value=''
  conversationError.value=''
  pendingConversation.value=null
  chatAudience.value=[]
  folderCreationFlow.value=false
  createWithSubOrders.value = false
  assignReactive(form, createEmptyProjectForm)
  projectDialogTab.value = 'basic'
  projectBasicExpandedSections.value = ['project', 'business', 'execution']
  editorBodyRef.value?.scrollTo({ top: 0 })
  clearFieldSearch()
}
const resetSubOrderForm = () => { assignReactive(subOrderForm, createEmptySubOrderForm); subOrderFormRef.value?.clearValidate(); subOrderDialogTab.value = 'basic' }

const pendingSubOrderManagerVisible=ref(false)
const pendingFolderPathComparison = computed(() => {
  const plan = form.pendingFolderImport
  return plan ? compareFolderRoot(plan.entries, form.originalStoragePath, plan.selectedRootPath) : null
})
const pendingReviewedKey=ref(''),reviewedSubOrderProject=ref('')
const pendingSubmitAiSync=ref(false)
const pendingSubmitSend=ref(false),pendingSubmitChat=ref(false),emergencySubmission=ref(false)
const pendingSubmitRequested=ref(false)
const pendingTreeKey=()=>JSON.stringify([
  form.initialSubOrderNamesText, form.languagePair, form.pendingFolderImport,
  isDirectionOnlySplit(form) ? form.wordCountMatrix : null
])
const confirmPendingSubOrders=()=>{pendingReviewedKey.value=pendingTreeKey();if(pendingSubmitRequested.value){pendingSubmitRequested.value=false;if(pendingSubmitAiSync.value){pendingSubmitAiSync.value=false;saveAndOpenAiSync()}else handleSubmit(pendingSubmitSend.value,false,pendingSubmitChat.value)}}
const subOrderManagerVisible = ref(false)
const subOrderManagerProjectId = ref('')
const showingFolderImport = ref(false)
function handleImportedOrdersLoaded(rows) {
  if (!showingFolderImport.value || !subOrderManagerVisible.value || form.id !== subOrderManagerProjectId.value) return
  currentProjectSubOrders.value = rows
  reviewedSubOrderProject.value = String(form.id)
}
async function handleSubOrderManagerClosed(){
  showingFolderImport.value = false
  try{if(form.id&&String(form.id)===String(subOrderManagerProjectId.value))await refreshProjectSubOrders(form.id);await fetchData()}
  catch(error){ElMessage.error(getLocalizedErrorMessage(error,'子订单汇总刷新失败'))}
}
async function editMotherAfterSplit(){
  const id=form.id||subOrderManagerProjectId.value;if(!id)return
  subOrderManagerVisible.value=false
  const latest=await getProject(id)
  clearDraft()
  await handleEdit(latest,false);projectDialogTab.value='basic'
  ElMessage.warning('原项目已保留在第一个子订单，请在“编辑母订单”中调整母订单信息')
}
const editorChildRows=computed(()=>form.id?currentProjectSubOrders.value:pendingChildRows(form))
const summaryMother = computed(() => isFolderSummaryOrder(form, editorChildRows.value.length > 0))
const editorParents = computed(() => recountParentNumbers(editorChildRows.value))
function isSummaryChild(child, project = form) {
  const parent = project === form ? editorParents.value.has(child.subOrderNo) :
    project.subOrders?.some(row => row.subOrderNo?.startsWith(child.subOrderNo + '.'))
  return isFolderSummaryOrder(child, parent)
}
const reuseProjectVisible=ref(false),reuseProjectLoading=ref(false)
let reuseGeneration=0
watch(()=>[dialogVisible.value,localStorage.getItem('user_id')],()=>{reuseGeneration++;if(!dialogVisible.value)reuseProjectVisible.value=false})
async function reuseProjectInformation(row){
  if(reuseProjectLoading.value||form.id||!dialogVisible.value)return
  const generation=++reuseGeneration,owner=localStorage.getItem('user_id');reuseProjectLoading.value=true
  try{
    const source=await getProject(row.id)
    if(!source?.id||String(source.orderNo||'').includes('.'))throw new Error('只能复用母订单信息')
    const files=canReadProjectFiles?await getProjectFilesByProject(source.id,{skip:0,limit:1}):[]
    if(generation!==reuseGeneration||owner!==localStorage.getItem('user_id')||form.id||!dialogVisible.value||!reuseProjectVisible.value)return
    const values=reusableTranslationValues(source,createEmptyProjectForm(),files?.[0])
    const preserved={orderNo:form.orderNo,initialSubOrderNamesText:form.initialSubOrderNamesText,createWithSubOrders:form.createWithSubOrders,pendingSubOrderDetails:form.pendingSubOrderDetails,pendingSubOrderDefaults:form.pendingSubOrderDefaults,pendingFolderImport:form.pendingFolderImport,folderRoot:form.folderRoot}
    if (form.clientId && form.clientId === values.clientId) {
      preserved.contractPath = form.contractPath
      preserved.contractFiles = form.contractFiles
    }
    const next={...createEmptyProjectForm(),...values,...preserved}
    next.clientManagerChangeReason=next.clientManagerId&&next.clientManagerId!==clientManagerBaseline.value?`复用项目 ${source.orderNo} 的客户经理`:''
    Object.assign(form,next)
    await nextTick()
    if(generation!==reuseGeneration||!dialogVisible.value||form.id||!reuseProjectVisible.value)return
    Object.assign(form,values,preserved,{clientManagerChangeReason:next.clientManagerChangeReason})
    if(form.pendingFolderImport)applyFolderRootPath(form,form.pendingFolderImport.rootPath)
    form.emailSubjectPreview='';form.subjectPrefix=source.subjectPrefix||''
    pendingReviewedKey.value='';formRef.value?.clearValidate();reuseProjectVisible.value=false;projectDialogTab.value='basic'
    ElMessage.success(`已复用 ${source.orderNo} 的母订单信息`)
  }catch(error){ElMessage.error(getLocalizedErrorMessage(error,'复用项目信息失败'))}
  finally{reuseProjectLoading.value=false}
}
const goToSubOrderManagement = (project) => {
  if (!project.id && !form.id) {
    if (projectWordCountRef.value?.prepareSubmit?.() === false) return
    pendingSubmitRequested.value = false
    pendingSubOrderManagerVisible.value = true
    return
  }
  subOrderManagerProjectId.value=project.id || form.id
  if(subOrderManagerProjectId.value){subOrderManagerVisible.value=true;reviewedSubOrderProject.value=String(subOrderManagerProjectId.value)}
}
let projectCreateOpenGeneration = 0
const creationResumeKey=()=>`translation-project:unfinished-creation:${localStorage.getItem('user_id')||''}`
const readCreationResume=()=>{try{return JSON.parse(localStorage.getItem(creationResumeKey())||'null')}catch{return null}}
async function clearNewProject(){
  if(form.id||submitLoading.value)return
  projectCreateOpenGeneration++;reuseGeneration++;statementDefaultSequence++
  clearDraft()
  localStorage.removeItem(creationResumeKey())
  quotationDraftDirty.value=false;documentNotesDirty.value=false;quotationVisible.value=false;statementVisible.value=false;reuseProjectVisible.value=false
  pendingSubOrderManagerVisible.value=false;pendingSubmitRequested.value=false;pendingReviewedKey.value='';reviewedSubOrderProject.value=''
  currentProjectSubOrders.value=[];editorInlineChanges.value=new Map()
  resetProjectForm();resetSubOrderForm()
  createClearGeneration.value++
  projectFilesTabRef.value?.resetPathGroup?.()
  clientManagerBaseline.value=localStorage.getItem('user_id')||''
  resetCreationKeys()
  await nextTick()
  formRef.value?.clearValidate()
  clearedCreateFingerprint.value=createContentFingerprint()
  startFreshDraft('create')
  ElMessage.success('已清空当前新增内容及草稿')
}
const handleAdd = async () => {
  if (pendingProjectReportId.value) { ElMessage.warning('请先填写并保存笔译客户来稿工作报告'); return }
  reviewedSubOrderProject.value='';pendingReviewedKey.value=''
  const opening = ++projectCreateOpenGeneration
  const openingUser = localStorage.getItem('user_id')
  quotationDraftDirty.value=false;documentNotesDirty.value=false;quotationVisible.value=false;statementVisible.value=false
  pauseDraft()
  dialogTitle.value = '新增项目'
  resetProjectForm()
  clientManagerBaseline.value = localStorage.getItem('user_id') || ''
  resetCreationKeys()
  currentProjectSubOrders.value = []
  void loadProjectEditorOptions()
  dialogVisible.value = true
  await beginDraft('create')
  await nextTick()
  editorBodyRef.value?.scrollTo({ top: 0, behavior: 'auto' })
  if (opening !== projectCreateOpenGeneration || openingUser !== localStorage.getItem('user_id') || !dialogVisible.value || form.id) return
}
const handleEdit = async (row,restorePreviousDraft=true) => {
  fileCountOptions.value = {}
  singleImageReport.value = null
  importedOrderIds.value.clear()
  reviewedSubOrderProject.value='';pendingReviewedKey.value=''
  const opening = ++projectCreateOpenGeneration
  const openingUser = localStorage.getItem('user_id')
  if (row.listProjection) {
    try { row = await getProject(row.id) }
    catch (error) { ElMessage.error(getLocalizedErrorMessage(error, '加载项目详情失败')); return }
    if (opening !== projectCreateOpenGeneration || openingUser !== localStorage.getItem('user_id')) return
  }
  quotationDraftDirty.value=false;documentNotesDirty.value=false;quotationVisible.value=false;statementVisible.value=false
  pauseDraft()
  dialogTitle.value = '编辑项目详情'
  clearFieldSearch()
  void loadProjectEditorOptions()
  assignReactive(form, createEmptyProjectForm, row)
  if (canReadProjectFiles && !form.originalStoragePath) form.originalStoragePath = row.networkFilePath || ''
  form.clientManagerId = row.clientManagerId || ''
  form.clientManagerChangeReason = ''
  clientManagerBaseline.value = form.clientManagerId
  if (!String(form.taskType || '').trim()) form.taskType = '笔译项目'
  currentProjectSubOrders.value = Array.isArray(row.subOrders) ? [...row.subOrders] : []
  form.emailSubjectPreview=stripTranslationManagerContact(form.emailSubjectPreview,form.managerContact)
  form.subjectPrefix = extractTranslationSubjectPrefix(form.emailSubjectPreview, translationMailSource())
  projectDialogTab.value = 'basic'
  projectBasicExpandedSections.value = ['project', 'business', 'execution']
  dialogVisible.value = true
  await nextTick()
  editorBodyRef.value?.scrollTo({ top: 0, behavior: 'auto' })
  if (row.id) {
    try {
      await refreshProjectSubOrders(row.id)
    } catch (error) {
      ElMessage.error(getLocalizedErrorMessage(error, '加载子订单失败'))
    }
  }
  if (opening !== projectCreateOpenGeneration || openingUser !== localStorage.getItem('user_id') || !dialogVisible.value || String(form.id) !== String(row.id)) return
  if (canWriteProjects) {if(restorePreviousDraft)await beginDraft(`edit:${row.id}`);else startFreshDraft(`edit:${row.id}`)}
}
const openProjectDetails = async (row) => {
  try {
    const detail = await getProject(row.id)
    if (!detail?.id) throw new Error('项目不存在或无查看权限')
    await handleEdit(detail)
    dialogTitle.value = '项目详情'
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, '项目详情加载失败'))
    if(props.editorOnly) emit('editor-closed')
  }
}
const handleProjectFileStatusChange = (status) => {
  if (!status) return
  form.projectStatus = normalizeStatus(status)
  const row = tableData.value.find((item) => item.id === form.id)
  if (row) row.projectStatus = form.projectStatus
}
const setProjectStatusSaving = (id, saving) => {
  const next = new Set(projectStatusSavingIds.value)
  if (saving) next.add(id)
  else next.delete(id)
  projectStatusSavingIds.value = next
}
const changeProjectStatus = async (row, value) => {
  const previousStatus = normalizeStatus(row.projectStatus)
  const nextStatus = normalizeStatus(value)
  if (!nextStatus || nextStatus === previousStatus) return

  setProjectStatusSaving(row.id, true)
  try {
    const updated = normalizeProject(await updateProject(row.id, { projectStatus: nextStatus }))
    Object.assign(row, updated)
    ElMessage.success('项目状态已更新')
    if ((isBlankFilter(searchForm.projectStatus) || (searchForm.projectStatus?.length && !searchForm.projectStatus.includes(updated.projectStatus)))) {
      await fetchData()
    }
  } catch (error) {
    ElMessage.error(error?.detail || '项目状态更新失败')
  } finally {
    setProjectStatusSaving(row.id, false)
  }
}
const handleSubmit = async (sendAfterSave = false, emergency = false, sendChat = false) => {
  if (!contractReady()) return
  // 用户主动清空后的空白状态只需清除草稿，不创建空业务订单。
  if(!submitLocked&&!form.id&&!sendAfterSave&&!emergency&&!sendChat&&clearedCreateFingerprint.value&&clearedCreateFingerprint.value===createContentFingerprint()){
    clearDraft();dialogVisible.value=false;ElMessage.success('清空状态已保存');return
  }
  if (!form.id && !submitLocked && pendingCreationKey.value && pendingCreationKey.value === projectCreateIdempotencyKey.value) {
    submitLocked = true
    submitLoading.value = true
    creationProgress.value = '正在核对上次保存结果…'
    const key = pendingCreationKey.value
    try {
      const saved = await findCreatedProject(key)
      if (key !== projectCreateIdempotencyKey.value || !dialogVisible.value) return
      if (saved) {
        const close = await ElMessageBox.confirm(
          '上次已创建 ' + saved.orderNo + '。本次未重复提交，后续改动未写入，请在原项目核对路径和发送状态。',
          '已找回原项目', {confirmButtonText:'清除新增草稿并关闭', cancelButtonText:'保留草稿'}
        ).then(() => true, () => false)
        if (!close || key !== projectCreateIdempotencyKey.value || !dialogVisible.value) return
        clearDraft()
        dialogVisible.value = false
        pendingProjectReportId.value = saved.id
        await fetchData().catch(() => {})
        return
      }
    } catch {
      ElMessage.warning('暂时无法核对上次保存结果，请保留草稿稍后重试。')
      return
    } finally {
      submitLoading.value = false
      submitLocked = false
      creationProgress.value = ''
    }
  }
  if(needsClientFirst()){await remindClientFirst();return}
  if (singleSourceRef.value?.busy && contactFileTypeDefault.value) {
    ElMessage.warning('正在提取工作量和文件类型二级，请完成后再保存')
    return
  }
  const childEntry=projectDialogTab.value==='parentchildren'
  if (!formRef.value) {ElMessage.warning('表单尚未准备好，请稍后再试');return}
  if (submitLocked) {ElMessage.info('正在校验或保存，请稍候');return}
  if (!form.id && !['parentchildren','suborders'].includes(projectDialogTab.value)) {
    const target = pendingFileOrderTab(form)
    if (target) {
      projectDialogTab.value = target
      ElMessage.warning(target === 'parentchildren'
        ? '文件夹待建资料已保留，请在“新增母子订单”选项卡保存'
        : '待建文件子订单已保留，请在“补充子订单”选项卡保存；新增母订单只按多个翻译方向生成子订单')
      return
    }
    prepareMotherOrderCreation(form)
  }
  if (childEntry && !form.id && !form.pendingFolderImport) {
    ElMessage.warning('请先点击右上角的「读取路径」，并将读取结果应用到新增表单')
    return
  }
  if (!form.id && pendingFolderPathComparison.value?.nameMismatch) {
    projectDialogTab.value = 'parentchildren'
    ElMessage.warning('根路径与所选文件夹名称不一致，请核对后重新读取路径')
    return
  }
  restoreFolderRootPath(form)
  submitLocked = true
  emergencySubmission.value=emergency
  submitAction.value=emergency?'emergency':sendChat?(sendAfterSave?'chatMail':'chat'):(sendAfterSave?'mail':'save')
  submitLoading.value = true
  // 先让按钮呈现忙碌状态，再执行整表与路径校验，避免点击后长时间没有反馈。
  await nextTick()
  try {
    if (form.id && !childEntry && !String(form.sourceFileName || '').trim() && canReadProjectFiles && !projectFilesTabRef.value) {
      // 文件页签按需挂载；历史项目缺少名称时先取得已有路径，再尝试读取。
      projectDialogTab.value = 'files'
      await nextTick()
    }
    if (form.id) await projectFilesTabRef.value?.fillSourceFileNameFromPath({ notifySuccess: false, notifyError: false })
  } catch {
    // 路径不可读时仍允许手工填写真实文件名，并由表单校验定位空字段。
  }
  try{
    if (projectWordCountRef.value?.prepareSubmit?.() === false) { submitLoading.value=false;submitLocked=false;return }
  }catch(error){ElMessage.error('尚未保存或发送：工作量统计准备失败，'+getLocalizedErrorMessage(error,'请重新打开工作量统计后重试'));submitLoading.value=false;submitLocked=false;return}
  const valid = await formRef.value.validate().catch(error => {
    const messages=Object.values(error||{}).flat().map(item=>item?.message).filter(Boolean)
    ElMessage.warning('尚未保存或发送：'+(messages.length?[...new Set(messages)].slice(0,3).join('；'):getLocalizedErrorMessage(error,'请检查必填信息')))
    return false
  })
  if (!valid) {
    submitLoading.value = false
    submitLocked = false
    return
  }

  let pathGroupValid
  try{pathGroupValid=await projectFilesTabRef.value?.validatePathGroup()}catch(error){ElMessage.error('尚未保存或发送：'+getLocalizedErrorMessage(error,'路径信息校验失败'));submitLoading.value=false;submitLocked=false;return}
  if (pathGroupValid === false) {
    ElMessage.warning('尚未保存或发送：请先补全“项目文件”中的路径信息')
    projectDialogTab.value = 'files'
    submitLoading.value = false
    submitLocked = false
    return
  }

  const childStatisticsConfirmed=editorChildRows.value.length>0&&!missingChildStatistics(editorChildRows.value).length&&(form.id?reviewedSubOrderProject.value===String(form.id):pendingReviewedKey.value===pendingTreeKey())
  const childDraft=childEntry&&!emergency&&!sendAfterSave&&!sendChat&&!childStatisticsConfirmed
  if(!emergency&&!childDraft){
    if(childEntry&&!editorChildRows.value.length){
      ElMessage.warning('请先读取文件或添加子订单，填写工作量并汇总至母订单后再发送')
      submitLoading.value=false;submitLocked=false;return
    }
    if(!form.id&&pendingChildRows(form).length&&pendingReviewedKey.value!==pendingTreeKey()){
      pendingSubmitAiSync.value=syncAfterSave.value
      pendingSubmitRequested.value=true
      pendingSubmitSend.value=sendAfterSave;pendingSubmitChat.value=sendChat;pendingSubOrderManagerVisible.value=true;submitLoading.value=false;submitLocked=false;return
    }
    if(form.id){
      try{await refreshProjectSubOrders(form.id)}catch(error){ElMessage.error(getLocalizedErrorMessage(error,'子订单资料读取失败'));submitLoading.value=false;submitLocked=false;return}
      if(currentProjectSubOrders.value.length){
        const missing=missingChildStatistics(currentProjectSubOrders.value)
        if(reviewedSubOrderProject.value!==String(form.id)||missing.length){
          goToSubOrderManagement(form)
          ElMessage.warning(missing.length?'请先补充每个文件子订单的我司统计或客户统计，再保存项目':'请先在子订单管理确认资料，再保存项目')
          submitLoading.value=false;submitLocked=false;return
        }
      }
    }
  }
  let projectSaved = false
  let saveStage = '项目资料'
  try {
    const payloadSource = { ...form }
    payloadSource.submissionMode=emergency?'emergency_notice':childDraft?'draft':childEntry?'normal_children':'normal'
    payloadSource.subOrdersReviewed=!emergency&&!childDraft
    if(!form.id&&!emergency)payloadSource.initialSubOrderDetails=normalizeInitialChildDetails(form.pendingSubOrderDetails||{})
    if (!form.id && form.pendingFolderImport) {
      if (emergency && isCertificateClient(form)) payloadSource.initialSubOrderDetails=pendingCertificateCounts(form)
      const { selectedRootPath, ...folderImport } = form.pendingFolderImport
      payloadSource.initialFolderImport = { ...folderImport, rootPath: pendingFolderPathComparison.value.entered }
    }
    delete payloadSource.pendingFolderImport
    delete payloadSource.folderRootPathVersion
    delete payloadSource.pendingSubOrderDetails
    delete payloadSource.pendingSubOrderDefaults
    delete payloadSource.pendingDirectionWordCountMatrix
    if(!form.statementRequiredExplicit)delete payloadSource.statementRequired
    delete payloadSource.statementRequiredExplicit
    if(!form.id && createWithSubOrders.value && !form.selectedSourceFiles.length) payloadSource.initialSubOrderNames=String(form.initialSubOrderNamesText||'').split(/\r?\n/).map(name=>name.trim()).filter(Boolean)
    delete payloadSource.createWithSubOrders
    delete payloadSource.initialSubOrderNamesText
    delete payloadSource.createWithSubOrders
    delete payloadSource.wordCountPendingDraft
    delete payloadSource.filePathDraft
    delete payloadSource.originalStoragePath
    if (form.id) delete payloadSource.networkFilePath
    else if (form.originalStoragePath) payloadSource.networkFilePath = form.originalStoragePath
    if(!quotationDraftDirty.value)delete payloadSource.quotationDraft
    if(!documentNotesDirty.value)delete payloadSource.documentNotes
    delete payloadSource.wordCountMatrixSource
    delete payloadSource.wordCountByDirection
    delete payloadSource.wordCountSubOrderCount
    const payload = cleanPayload(projectFinanceFields(payloadSource,!!form.id))
    const pathGroupSnapshot=projectFilesTabRef.value?.getPathGroupSnapshot?.()
    // 由项目保存事务一次完成自动拆页及核实。随后保存路径组时只存原文件的普通属性。
    const split = identitySplit(pathGroupSnapshot?.certificate)
    if (split && contactFileTypeDefault.value && !summaryMother.value && !splitMother.value) {
      payload.identityCertificate = pathGroupSnapshot.certificate
      // 拆页后原文路径已锁定，已有项目必须在同一事务中先同步本次统计所用路径。
      const sourcePath = (pathGroupSnapshot.storage_path || form.originalStoragePath || '').trim()
      if (form.id && canWriteProjectFiles && sourcePath) payload.networkFilePath = sourcePath
      pathGroupSnapshot.certificate = savedCertificate(pathGroupSnapshot.certificate)
    }
    const isCreate = dialogTitle.value === '新增项目'
    let savedProject
    if (isCreate) {
      const key = projectCreateIdempotencyKey.value
      const owner = localStorage.getItem('user_id')
      pendingCreationKey.value = key
      persistDraft()
      const resume = formRef.value.pauseNumberRenewal()
      creationProgress.value = '正在保存项目及子订单，请稍候…'
      try {
        savedProject = await createWithRecovery({...payload,project_date_window_order_no:form.orderNo}, key, () => {
          creationProgress.value = '正在核对保存结果，请勿重复新增…'
        })
      } finally {
        resume()
        creationProgress.value = ''
      }
      if (key !== projectCreateIdempotencyKey.value || owner !== localStorage.getItem('user_id') || !dialogVisible.value) return
      pendingCreationKey.value = ''
      // 新项目按创建时间倒序展示；回到第一页并清除可能隐藏新项目的旧筛选条件。
      pagination.page = 1
      clearSearch()
    } else {
      savedProject = await updateProject(payload.id, payload)
      notifyFinanceDirection(savedProject)
    }
    projectSaved = true
    if (payload.identityCertificate) {
      const tab = projectFilesTabRef.value
      if (tab) tab.fileTypes = { ...tab.fileTypes, certificate:pathGroupSnapshot.certificate }
      form.wordCountMatrix = savedProject.wordCountMatrix || form.wordCountMatrix
    }
    if (isCreate) pendingProjectReportId.value = savedProject.id
    if(isCreate){form.id=savedProject.id;form.orderNo=savedProject.orderNo;dialogTitle.value='编辑项目详情'}
    form.updatedAt=savedProject.updatedAt||form.updatedAt
    saveStage = '财务补充'
    await customerFinanceEditorRef.value?.persistForForm(form,savedProject)

    saveStage = '路径组'
    await nextTick()
    const savedPathGroup = await projectFilesTabRef.value?.savePathGroup({
      snapshot:pathGroupSnapshot,
      projectId: savedProject?.id || payload.id,
      orderNo: savedProject?.orderNo || form.orderNo,
      silent: true,
    })

    ElMessage.success(
      savedPathGroup
        ? (isCreate ? '项目及路径组创建成功' : '项目及路径组更新成功')
        : (isCreate ? '项目创建成功' : '项目更新成功')
    )
    if (payload.identityCertificate || Object.values(payload.initialSubOrderDetails || {}).some(item => identitySplit(item.certificate))) {
      ElMessage.success('已按证件类型拆页，生成的下级子订单可在子订单管理中查看')
    } else if (savedProject?.autoCreatedChildCount) ElMessage.success(`已按翻译方向自动生成 ${savedProject.autoCreatedChildCount} 个子订单`)
    clearDraft()
    if(readCreationResume()?.projectId===String(savedProject.id||form.id))localStorage.removeItem(creationResumeKey())
    form.updatedAt=savedProject.updatedAt||form.updatedAt
    if(savedProject.motherSplitReview!==undefined)form.motherSplitReview=savedProject.motherSplitReview
    form.motherSplitReviewed=false
    // 会话发送是本次提交的一部分，不能被保存后的只读刷新中断。
    conversationError.value=''
    if(sendChat&&!sendAfterSave){
      saveStage = '会话发送'
      try{await sendProjectConversation(savedProject.id||form.id)}catch(error){
        conversationError.value='项目已保存，会话尚未确认发送：'+getLocalizedErrorMessage(error,'请重试发送会话')
        ElMessage.error(conversationError.value)
      }
    }
    if (sendAfterSave) {
      mailAlsoChat.value=sendChat
      mailProjectId.value = savedProject?.id || payload.id
      mailConsultationId.value = savedProject?.consultationId || payload.consultationId || ''
      if (isCreate) mailAfterProjectReport.value = true
      else mailComposerVisible.value = true
    }

    // 保存完成即退出录入；只有会话未确认发送时保留已保存订单供单独重试。
    if(!conversationError.value)dialogVisible.value=false
    if (syncAfterSave.value && savedProject?.id) openAiSync(savedProject)

    try {
      await fetchData()
    } catch {
      // fetchData 内部已处理错误；保存结果不应被误报为失败。
    }
  } catch (error) {
    if (!projectSaved) await formRef.value?.applyServerErrors(error)
    const timedOut = [408,502,503,504].includes(error?.response?.status) || !error?.response && (['ECONNABORTED','ETIMEDOUT'].includes(error?.code) || /timeout/i.test(String(error?.message || '')))
    ElMessage.error(
      projectSaved
        ? `项目已保存，但${saveStage}未完成：${getLocalizedErrorMessage(error, '请重新进入项目补充保存')}`
        : timedOut ? '项目保存请求超时，保存结果尚未确认。请保留此窗口重试，将沿用同一次创建请求，避免重复登记。' : getLocalizedErrorMessage(error, '保存失败')
    )
  } finally {
    submitLoading.value = false
    submitLocked = false
  }
}
const onProjectDialogClosed = () => { if(dialogVisible.value)return;directionHistoryVisible.value=false; projectCreateOpenGeneration++;quotationVisible.value=false;statementVisible.value=false;quotationDraftDirty.value=false;documentNotesDirty.value=false;pauseDraft(); resetProjectForm(); resetSubOrderForm(); editorInlineChanges.value = new Map(); currentProjectSubOrders.value = []; if(props.editorOnly && !mailComposerVisible.value && !pendingProjectReportId.value)emit('editor-closed') }
const createSubOrderDefaultsFromProject = () => ({ serviceContent:form.serviceContent, customerRequirementProfessional:form.customerRequirementProfessional, customerRequirementSpecial:form.customerRequirementSpecial, remarks:form.remarks, fileTypeSecondary: form.fileTypeSecondary, languagePair: form.languagePair, priority: form.priority, wordCountMatrix: createEmptyWordCountMatrix(), customerChargeItems: [], customerDeadlineTime: form.customerDeadlineTime, sentToClientTime: form.sentToClientTime, translatorId: form.translatorId, translatorAssignmentTime: form.translatorAssignmentTime, status: form.projectStatus || 'pending_confirmation', translatorDeliveryProgress: form.translatorDeliveryProgress, preReviewQcProgress: form.preReviewQcProgress, review1Progress: form.review1Progress, review2Progress: form.review2Progress, postReviewQcProgress: form.postReviewQcProgress, layoutProgress: form.layoutProgress, consolidationProgress: form.consolidationProgress, clientFeedback: form.clientFeedback })
const openCreateSubOrderDialog = () => { resetSubOrderForm(); subOrderDialogTitle.value = '小量新增'; assignReactive(subOrderForm, createEmptySubOrderForm, { ...createSubOrderDefaultsFromProject(), parentProjectId: form.id }); subOrderDialogVisible.value = true }
const editedCertificate = certificateDraft()
const handleEditSubOrder = (row) => { editedCertificate.reset(row); resetSubOrderForm(); subOrderDialogTitle.value = '编辑子订单'; assignReactive(subOrderForm, createEmptySubOrderForm, { ...row, parentProjectId: row.parentProjectId || form.id }); subOrderDialogVisible.value = true }
const openSubOrderEditorFromList = async (projectRow, subOrderRow) => {
  try {
    const owner = localStorage.getItem('user_id')
    const [parent, child] = await Promise.all([
      projectRow.listProjection ? getProject(projectRow.id) : projectRow,
      subOrderRow.listProjection ? getSubOrder(subOrderRow.id) : subOrderRow,
    ])
    if (owner !== localStorage.getItem('user_id')) return
    projectRow = parent; subOrderRow = child
  } catch (error) { ElMessage.error(getLocalizedErrorMessage(error, '加载子订单详情失败')); return }
  // 子订单弹窗仍需母订单上下文，但不应因此打开母订单编辑弹窗。
  assignReactive(form, createEmptyProjectForm, projectRow)
  handleEditSubOrder(subOrderRow)
}
const saveProjectTranslatorCompletions = async (row, completions) => {
  const updated = normalizeProject(await updateProject(row.id, {
    assignedTranslatorCompletions: completions,
    expectedUpdatedAt: row.updatedAt || null,
  }))
  Object.assign(row, updated)
  if (String(form.id) === String(row.id)) assignReactive(form, createEmptyProjectForm, updated)
  return updated
}
const saveSubOrderTranslatorCompletions = async (row, completions) => {
  const updated = await updateSubOrder(row.id, { assignedTranslatorCompletions: completions })
  handleInlineSubOrderSaved(row, updated)
  if (String(subOrderForm.id) === String(row.id)) assignReactive(subOrderForm, createEmptySubOrderForm, updated)
  return updated
}
const buildSubOrderPayload = (source) => {
  return cleanPayload({ certificate:contactFileTypeDefault.value ? source.certificate : undefined, serviceContent:source.serviceContent||null, customerRequirementProfessional:source.customerRequirementProfessional||null, customerRequirementSpecial:source.customerRequirementSpecial||null, parentProjectId: form.id, subProjectName: source.subProjectName || '', fileTypeSecondary: source.fileTypeSecondary || '', languagePair: source.languagePair || '', priority: source.priority || '', wordCountMatrix: source.wordCountMatrix, customerChargeItems: source.customerChargeItems || [], customerDeadlineTime: source.customerDeadlineTime || '', sentToClientTime: source.sentToClientTime || '', clientFeedback: source.clientFeedback || '', translatorId: source.translatorId || '', assignedTranslators: source.assignedTranslators || [], translatorAssignmentTime: source.translatorAssignmentTime || '', status: source.status || 'pending', translatorDeliveryProgress: source.translatorDeliveryProgress ?? 0, preReviewQcProgress: source.preReviewQcProgress ?? 0, reviewProgress: source.reviewProgress ?? 0, review1Progress: source.review1Progress ?? 0, review2Progress: source.review2Progress ?? 0, postReviewQcProgress: source.postReviewQcProgress ?? 0, layoutProgress: source.layoutProgress ?? 0, consolidationProgress: source.consolidationProgress ?? 0, networkFilePath: source.networkFilePath || '', remarks: source.remarks || '' })
}
const pendingFolderOffset=()=>pendingFolderRows(form).filter(row=>!row.id.includes('.')).length
const pendingNames=()=>String(form.initialSubOrderNamesText||'').split(/\r?\n/).map(name=>name.trim()).filter(Boolean)
const pendingDetail=(source)=>{const payload=buildSubOrderPayload(source);delete payload.parentProjectId;delete payload.subProjectName;delete payload.assignedTranslators;return payload}
onBeforeUnmount(onOrderCertificateSaved(change => {
  if (!canReadProjectFiles) return
  if (splitMother.value?.id === change.id) applyOrderCertificate(splitMother.value, change)
  const child = currentProjectSubOrders.value.find(row => row.id === change.id)
  if (subOrderDialogVisible.value && form.id) editedCertificate.receive(subOrderForm, change)
  applyOrderCertificate(child, change)
  for (const project of tableData.value) {
    if (!isCertificateClient(project) || (change.rootId && project.id !== change.rootId)) continue
    if (project.id === change.id) {
      if (project.pageSplit?.role === 'source') applyOrderCertificate(project, change)
      project.projectFileTypeLevel2 = change.certificateCategory
      if (change.certificateCategory) project.projectFileTypeLevel1 = '证件类'
    } else {
      applyOrderCertificate(project.subOrders?.find(row => row.id === change.id), change)
    }
  }
}))
function setPendingCertificate(row, certificate) {
  const details = form.pendingSubOrderDetails || {}
  form.pendingSubOrderDetails = {...details, [row.id]:{...details[row.id], certificate}}
  pendingReviewedKey.value = ''
}
const savePendingChild=()=>{
  const originalName = String(form.sourceFileName || form.projectName || '').trim()
  if (!subOrderForm.id && !pendingNames().length && !form.pendingFolderImport && !translationFileNameError(originalName) && originalName.toLowerCase() === subOrderForm.subProjectName.trim().toLowerCase()) {
    ElMessage.warning('原文件将保留为 .001，新增文件名称不能与原文件重复');return
  }
  const preserved = !subOrderForm.id && preservePendingMotherFile(form, projectFilesTabRef.value?.fileTypes.certificate)
  const names=pendingNames(),suffix=subOrderForm.id||String(pendingFolderOffset()+names.length+1).padStart(3,'0')
  if(suffix.includes('.')){ElMessage.warning('请在子订单管理中调整自动生成的方向订单');return}
  const index=Number(suffix)-1-pendingFolderOffset(),name=subOrderForm.subProjectName.trim()
  if(names.some((value,i)=>i!==index&&value.toLowerCase()===name.toLowerCase())){ElMessage.warning('子订单文件名称不能重复');return}
  names[index]=name;form.initialSubOrderNamesText=names.join('\n');form.createWithSubOrders=true
  form.pendingSubOrderDetails={...form.pendingSubOrderDetails,[suffix]:pendingDetail(subOrderForm)}
  pendingReviewedKey.value='';subOrderDialogVisible.value=false
  if (preserved) ElMessage.warning({message:'原文件及其资料已保留为 .001，本次新增为 .002。请重新命名上级订单，名称不要带扩展名或后缀；保存母订单后正式登记。',duration:10000,showClose:true})
  else ElMessage.success('已加入当前表单，将随母订单一起保存')
}
const deletePendingChild=async(row)=>{
  if(row.id.includes('.')){ElMessage.warning('方向订单随其上级文件订单一起生成，请调整上级订单的翻译方向');return}
  try{await ElMessageBox.confirm(`确认移除子订单 ${row.subOrderNo} 吗？`,'提示',{type:'warning'})}catch{return}
  const offset=pendingFolderOffset()
  if(Number(row.id)<=offset){ElMessage.warning('目录中的订单请重新读取路径调整');return}
  const index=Number(row.id)-1-offset,names=pendingNames();names.splice(index,1)
  const details={}
  for(const [suffix,value] of Object.entries(form.pendingSubOrderDetails||{})){
    const [first,...rest]=suffix.split('.'),position=Number(first)-1-offset;if(position<0){details[suffix]=value;continue}if(position===index)continue
    const next=String(offset+(position>index?position:position+1)).padStart(3,'0')
    details[[next,...rest].join('.')]=value
  }
  form.initialSubOrderNamesText=names.join('\n');form.createWithSubOrders=!!form.pendingFolderImport||!!names.length;form.pendingSubOrderDetails=details;pendingReviewedKey.value=''
}
const handleSubmitSubOrder = async () => { if (!subOrderFormRef.value) return; const valid = await subOrderFormRef.value.validate().catch(() => false); if (!valid) return; try { if(!form.id){savePendingChild();return} const payload = projectFinanceFields(buildSubOrderPayload(subOrderForm),!!subOrderForm.id); let savedSubOrder; if (subOrderDialogTitle.value === '小量新增') { savedSubOrder=await createSubOrder({...payload,preserveOriginalFile:true});subOrderForm.id=savedSubOrder.id;subOrderDialogTitle.value='编辑子订单'; ElMessage.success('子订单创建成功') } else { editedCertificate.omitUnchanged(payload); savedSubOrder=await updateSubOrder(subOrderForm.id, payload); ElMessage.success('子订单更新成功') }
  editedCertificate.acceptSaved(subOrderForm, payload, savedSubOrder)
  notifyFinanceDirection(savedSubOrder)
  if (identitySplit(payload.certificate)) ElMessage.success('已按证件类型拆页，生成的下级子订单可在子订单管理中查看')
  else if (savedSubOrder?.autoCreatedChildCount) ElMessage.success(`已按翻译方向自动生成 ${savedSubOrder.autoCreatedChildCount} 个子订单`)
  await customerFinanceEditorRef.value?.persistForForm(subOrderForm,savedSubOrder,form); subOrderDialogVisible.value = false; await refreshProjectSubOrders(form.id); if(savedSubOrder?.motherSplitReview?.required){await editMotherAfterSplit()} await fetchData() } catch (error) {
        await subOrderFormRef.value?.applyServerErrors(error)
 ElMessage.error(getLocalizedErrorMessage(error, '子订单保存失败')) } }
const handleDeleteSubOrder = async (row) => { if(!form.id){await deletePendingChild(row);return} try { await ElMessageBox.confirm(`确认删除子订单 ${row.subOrderNo} 吗？`, '提示', { type: 'warning' }); await deleteSubOrder(row.id); ElMessage.success('子订单删除成功'); if (form.id && row.parentProjectId === form.id) await refreshProjectSubOrders(form.id); await fetchData() } catch (error) { if (error !== 'cancel' && error !== 'close') ElMessage.error(getLocalizedErrorMessage(error, '子订单删除失败')) } }
const openBatchDialog = async (project, mode = 'quantity') => {
  if (project?.listProjection) {
    try { project = await getProject(project.id) }
    catch (error) { ElMessage.error(getLocalizedErrorMessage(error, '加载项目详情失败')); return }
  }
  const target = project?.id ? project : form

  if (target.id && projectDialogTab.value === 'parentchildren' && ['unc', 'localfiles'].includes(mode)) {
    try {
      const latest = await getProject(target.id)
      if (latest.subOrders?.length || Number(latest.subOrderCount || 0)) {
        if (String(form.id) === String(target.id)) await refreshProjectSubOrders(target.id)
        ElMessage.warning(batchChildOrderHint)
        return
      }
    } catch (error) {
      ElMessage.error(getLocalizedErrorMessage(error, '核对子订单失败，请重试'))
      return
    }
  }

  batchTargetProject.value = target?.id ? { ...target } : form
  batchTargetSubOrders.value = String(target.id) === String(form.id) && currentProjectSubOrders.value.length
    ? [...currentProjectSubOrders.value]
    : [...(target.subOrders || [])]
  batchDialogMode.value = mode
  batchDialogVisible.value = true
}
const handleBatchCreated = async (result) => {
  if(result?.draftFolderImport&&!form.id){
    const plan=JSON.parse(JSON.stringify(result.draftFolderImport))
    const root=plan.entries.find(entry=>!entry.relativePath.replace(/\\/g,'/').includes('/'))
    const name=root?.relativePath||plan.rootPath.replace(/\\/g,'/').split('/').pop()
    Object.assign(form,{pendingFolderImport:plan,folderRoot:true,projectName:name,sourceFileName:name,originalStoragePath:plan.rootPath,networkFilePath:plan.rootPath,pendingSubOrderDetails:result.draftFolderDetails ?? {},initialSubOrderNamesText:'',createWithSubOrders:true})
    if (Object.keys(form.pendingSubOrderDetails).length || form.wordCountMatrixSource === 'suborder_aggregate') {
      const rows = pendingChildRows(form)
      form.wordCountMatrix = aggregatePendingStatistics(rows)
      form.wordCountMatrixSource = 'suborder_aggregate'
      form.wordCountSubOrderCount = rows.length
    }
    applyFolderRootPath(form,plan.rootPath)
    pendingReviewedKey.value='';projectDialogTab.value='parentchildren'
    ElMessage.success('已读入目录，请填写资料后点击“保存”正式登记')
    return
  }
  if(result?.draftNames){
    const names=pendingNames(),details={...form.pendingSubOrderDetails};let skipped=0
    for(const name of result.draftNames){if(names.some(value=>value.toLowerCase()===name.toLowerCase())){skipped++;continue}names.push(name);details[String(pendingFolderOffset()+names.length).padStart(3,'0')]={...(result.defaults||{})}}
    form.initialSubOrderNamesText=names.join('\n');form.createWithSubOrders=!!form.pendingFolderImport||!!names.length;form.pendingSubOrderDetails=details;pendingReviewedKey.value='';projectDialogTab.value='suborders'
    if(skipped)ElMessage.warning(`已跳过${skipped}个重复文件名`);return
  }
  const projectId = result?.projectId || batchTargetProject.value?.id
  if (!projectId) return
  const extractedRootPath=result.rootPath||result.networkFilePath||''
  if (result.emptyProjectImport) {
    if (!dialogVisible.value || String(form.id) !== String(projectId)) return
    const opening = projectCreateOpenGeneration
    const rows = result.created || []
    importedOrderIds.value = new Set(rows.map(row => row.id))
    currentProjectSubOrders.value = rows
    if (result.projectName) form.projectName = form.sourceFileName = result.projectName
    form.folderRoot = true
    projectDialogTab.value = 'basic'
    showingFolderImport.value = true
    subOrderManagerProjectId.value = form.id
    subOrderManagerVisible.value = true
    await projectFilesTabRef.value?.awaitPathGroupReady?.()
    if (opening === projectCreateOpenGeneration && dialogVisible.value && String(form.id) === String(projectId)) {
      applyFolderRootPath(form, extractedRootPath)
    }
    return
  }
  await refreshProjectSubOrders(projectId)
  const latest=await getProject(projectId)
  if(latest.motherSplitReview?.required){await editMotherAfterSplit()}
  if(extractedRootPath&&String(form.id)===String(projectId)){
    await projectFilesTabRef.value?.awaitPathGroupReady?.()
    applyFolderRootPath(form,extractedRootPath)
  }
  await fetchData()
}
const getInlineChangeRefs = (scope) => scope === 'editor'
  ? { changes: editorInlineChanges, saving: editorInlineSaving }
  : { changes: expandedInlineChanges, saving: expandedInlineSaving }
const handleInlinePendingChange = (scope, row, change) => {
  const { changes } = getInlineChangeRefs(scope)
  const next = new Map(changes.value)
  if (change.pending) next.set(String(change.id), { row, name: change.name, valid: change.valid })
  else next.delete(String(change.id))
  changes.value = next
}
const handleInlineSubOrderSaved = (row, updated, scope) => {
  if (scope) {
    const { changes } = getInlineChangeRefs(scope)
    const next = new Map(changes.value)
    next.delete(String(updated.id))
    changes.value = next
  }
  Object.assign(row, updated)
  currentProjectSubOrders.value = currentProjectSubOrders.value.map((item) => String(item.id) === String(updated.id) ? { ...item, ...updated } : item)
  tableData.value = tableData.value.map((project) => ({
    ...project,
    subOrders: Array.isArray(project.subOrders)
      ? project.subOrders.map((item) => String(item.id) === String(updated.id) ? { ...item, ...updated } : item)
      : project.subOrders,
  }))
}
const saveAllInlineNames = async (scope, projectId = null) => {
  const { changes, saving } = getInlineChangeRefs(scope)
  const pending = [...changes.value.values()].filter((change) => (
    scope !== 'expanded' || String(change.row?.parentProjectId) === String(projectId)
  ))
  if (!pending.length || saving.value) return
  if (pending.some((item) => !item.valid)) {
    ElMessage.warning('请先补全所有文件名称，再保存全部')
    return
  }
  if (saving.value) return
  saving.value = true
  try {
    const results = await Promise.allSettled(
      pending.map(async (item) => ({ item, updated: await updateSubOrder(item.row.id, { subProjectName: item.name }) }))
    )
    const remaining = new Map(changes.value)
    let successCount = 0
    results.forEach((result) => {
      if (result.status !== 'fulfilled') return
      successCount += 1
      remaining.delete(String(result.value.updated.id))
      handleInlineSubOrderSaved(result.value.item.row, result.value.updated)
    })
    changes.value = remaining
    const failedCount = results.length - successCount
    if (failedCount) ElMessage.warning(`已保存 ${successCount} 条，${failedCount} 条保存失败，请重试`)
    else ElMessage.success(`已保存 ${successCount} 条文件名称`)
  } finally {
    saving.value = false
  }
}
async function openStatementOrderEditor(){
  if(!props.editorOrderNo||!props.editorOrderNo.includes('.'))return openProjectDetails({id:props.editorProjectId})
  try{
    const [project,children]=await Promise.all([getProject(props.editorProjectId),getSubOrdersByProject(props.editorProjectId)])
    const child=children.find(item=>item.subOrderNo===props.editorOrderNo)
    if(!child)throw new Error('子订单不存在或已删除')
    openSubOrderEditorFromList(project,child)
  }catch(error){ElMessage.error(getLocalizedErrorMessage(error,'订单编辑窗口加载失败'));emit('editor-closed')}
}
const unifiedProgressVisible=ref(false),unifiedProgressProject=ref(null)
const openProjectProgress=row=>{unifiedProgressProject.value=row;unifiedProgressVisible.value=true}
const onUnifiedProgressSaved=data=>{if(unifiedProgressProject.value){unifiedProgressProject.value.projectStatus=data.project_status;unifiedProgressProject.value.updatedAt=data.updated_at}void fetchData()}
import RecountOrdersDialog from './components/RecountOrdersDialog.vue'
const recountDialog = ref(null)
const canRecount = canWriteProjects && canReadProjectFiles && canWriteProjectFiles
function recount(project, child) {
  recountDialog.value?.open(child ? [child] : [], project, child ? 'suborder' : 'project')
}
const projectFieldContext=computed(()=>({canRecount,recount,openAiSync,openProjectProgress,openProjectDetails,getTranslationClientDetailItems,projectDetailItems,getStatusLabel,getStatusType,canWriteProjects,deleteMode:deleteMode.value,saveProjectTextField,fetchData,canReadProjectFiles,openOriginalPath,copyOriginalPath,projectStatusSavingIds:projectStatusSavingIds.value,changeProjectStatus,normalizeStatus,openArrangementFromStatus,projectStatusOptions,saveProjectTranslatorCompletions,getLanguagePairSummary,formatAssignedTranslators,getAssignedTranslatorSummary,getWordCountListSummary,formatTableColumnValue,headerFilterDefinition,searchForm,handleConfiguredTextInput,handleSearch,getTimeSortMode,getSortDirection,isTimeSortActive,getTimeSortTitle,toggleTimeSort}))
onMounted(async () => {
  window.addEventListener('beforeunload', preventPendingReportUnload)
  if (!props.editorOnly) void restorePendingProjectReports()
  window.addEventListener('translation-statements-changed',onFinanceSettingsChanged)
  window.addEventListener('translation-word-count-saved',refreshProjectWordCounts)
  if(props.editorOnly) {
    await Promise.all([openStatementOrderEditor(),loadResourceRequestStatuses()])
    return
  }
  if (!props.embedded && route.query.projectId) {
    await Promise.all([focusRouteProject(), loadResourceRequestStatuses()])
    return
  }
  await Promise.all([fetchData(), loadResourceRequestStatuses()])
})
watch(
  () => [route.query.projectId, route.query.openEditor],
  ([projectId, openEditor], [previousProjectId, previousOpenEditor]) => {
    if (!props.embedded && projectId && (projectId !== previousProjectId || (openEditor === '1' && previousOpenEditor !== '1'))) {
      void focusRouteProject()
    }
  }
)
watch(()=>form.id,()=>{deliveryMailCount.value=0;deliveryChatCount.value=0;void loadDeliveryCounts()})
watch(mailComposerVisible,(value,previous)=>{
  if(props.editorOnly && previous && !value && !dialogVisible.value)emit('editor-closed')
})
onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', preventPendingReportUnload)
  window.removeEventListener('translation-statements-changed',onFinanceSettingsChanged)
  window.removeEventListener('translation-word-count-saved',refreshProjectWordCounts)
  clearTimeout(searchTimer)
  requestController?.abort()
})
function onFinanceDocumentRequirementsSaved(value){
  if(value.quotationDraftChanged)quotationDraftDirty.value=!value.persisted
  if(value.documentNotesChanged)documentNotesDirty.value=!value.persisted
}
function onFinanceSettingsChanged(event){
  const {financeItem:item,financeFields:fields=[]}=event.detail||{}
  if(!item)return
  if(dialogVisible.value && form.id===item.id){
    if(fields.includes('quotationRequired'))form.quotationRequired=item.quotationRequired
    if(fields.includes('statementRequired')){
      form.statementRequired=item.statementRequired
      form.statementRequiredExplicit=item.statementRequiredExplicit
    }
    form.paymentConfirmation=item.paymentConfirmation
  }
  if(!props.editorOnly)void fetchData()
}
const customerFinanceEditorRef=ref(null)
async function openCustomerFinance(target){
  const shortName=(form.clientShortName||'').trim()
  if(!form.id&&!form.clientId&&shortName){
    try{
      const clients=await getClients({skip:0,limit:20,client_short_name:shortName})
      if((form.clientShortName||'').trim()!==shortName)return
      const matches=(clients||[]).filter(client=>client.client_short_name?.trim().toLowerCase()===shortName.toLowerCase())
      if(!form.clientId&&matches.length===1)handleClientSelect(matches[0])
    }catch(error){
      ElMessage.warning(getLocalizedErrorMessage(error,'客户设置暂未加载'))
    }
  }
  const fileTypes = splitMother.value ? null : projectFilesTabRef.value?.fileTypes
  await customerFinanceEditorRef.value?.openForForm(target,form,fileTypes?.second,fileTypes?.variant)
}
useProjectStatusSync('translation',tableData,{enabled:()=>!props.editorOnly,onChanged:()=>{if(!loading.value&&!dialogVisible.value&&!subOrderDialogVisible.value&&!expandedInlineSaving.value&&!editorInlineSaving.value)void fetchData()}})
</script>

<style scoped>
.project-editor-header { display: flex; align-items: center; gap: 12px; padding-right: 36px; min-width: 0; }
.project-editor-header > :deep(.dialog-field-search-header) { flex: 1; min-width: 0; padding-right: 0; }
.project-editor-header__actions { flex: none; }
@media (max-width: 768px) {
  .project-editor-header { align-items: flex-start; gap: 8px; }
  .project-editor-header :deep(.dialog-field-search-header__search) { min-width: 0; }
}
.sub-order-action-note { color: var(--el-color-danger); }
.project-editor-identity { user-select: text; cursor: text; overflow-wrap: anywhere; font-size: 14px; line-height: 1.5; }
:deep(.dialog-field-search-header__heading:has(.project-editor-identity)) { min-width: 0; flex: 1; }
:deep(.dialog-field-search-header__extra:has(.project-editor-identity)) { min-width: 0; max-width: 100%; }
.folder-first-action{margin-top:16px}
:global(.project-suborder-manager-dialog){display:flex;flex-direction:column;height:94vh;max-height:94vh;overflow:hidden}
:global(.project-suborder-manager-dialog .el-dialog__body){flex:1;min-height:0;overflow:hidden;padding:0}
:global(.project-suborder-manager-dialog .el-dialog__header){flex:none}

.project-supplementary-notes :deep(.el-textarea__inner) { color: #2563eb; }
.translation-editor-only{border:0;box-shadow:none;background:transparent}
.translation-editor-only :deep(.el-card__body){padding:0}
:deep(.workbench-target-row > td.el-table__cell) { background: var(--el-color-primary-light-9) !important; }
.advanced-filter-content { max-height: min(560px, calc(100vh - 120px)); overflow-y: auto; }
.advanced-filter-footer { display: flex; justify-content: flex-end; gap: 8px; padding-top: 8px; border-top: 1px solid var(--el-border-color-lighter); }
:global(.advanced-filter-popover) { max-width: calc(100vw - 32px) !important; }
.card-header,
.section-header,
.sub-order-name-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; width: 100%; }
.sub-order-name-header :deep(.el-button) { flex: none; height: 28px; min-height: 28px; padding: 0 2px; font-weight: 400; }
.order-no-actions { display: flex; align-items: center; gap: 6px; }
.order-no-actions :deep(.el-popover__reference-wrapper) { flex: 1; min-width: 0; }
.order-no-link,
.sub-order-no-link { display: block; width: 100%; height: auto; min-width: 0; padding: 0; overflow: hidden; text-align: left; text-overflow: ellipsis; white-space: nowrap; }
.status-switch-tag.el-tag { display: inline-flex; align-items: center; gap: 4px; flex-wrap: nowrap; max-width: 100%; cursor: pointer; user-select: none; vertical-align: middle; transition: opacity 0.15s ease; }
.status-switch-tag :deep(.el-tag__content) { display: inline-flex; align-items: center; gap: 4px; flex-wrap: nowrap; white-space: nowrap; line-height: 1; }
.status-switch-text { line-height: 1; }
.status-switch-caret { width: 10px; height: 10px; flex-shrink: 0; margin: 0; font-size: 10px; }
.status-switch-tag:hover { opacity: 0.85; }
.status-switch-tag.is-updating { pointer-events: none; opacity: 0.55; }
.status-option-row { display: inline-flex; align-items: center; gap: 8px; width: 100%; }
.status-current-icon { color: var(--el-color-primary); }
.compact-cell-value { display: flex; align-items: center; min-width: 0; gap: 5px; white-space: nowrap; }
.compact-cell-value__primary { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.compact-cell-value__count { flex-shrink: 0; padding: 0 5px; border-radius: 8px; background: var(--el-color-primary-light-9); color: var(--el-color-primary); font-size: 12px; line-height: 18px; }
.client-autocomplete-hint,
.project-name-hint { margin-top: 4px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.4; }
.subject-preview-field { width: 100%; min-width: 0; }
.subject-preview-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 8px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.5; }
.subject-preview-toolbar .el-button { flex: none; }
.soft-action-button { --el-button-bg-color: var(--el-color-primary-light-9); --el-button-border-color: var(--el-color-primary-light-7); --el-button-text-color: var(--el-color-primary-dark-2); --el-button-hover-bg-color: var(--el-color-primary-light-8); --el-button-hover-border-color: var(--el-color-primary-light-5); --el-button-hover-text-color: var(--el-color-primary); flex: none; font-weight: 500; }
.word-count-summary { width: 100%; min-height: 32px; display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 0 10px; border: 1px solid var(--el-border-color); border-radius: 4px; background: var(--el-fill-color-lighter); color: var(--el-text-color-regular); }
.emergency-notice-hint { display: inline-block; max-width: 100%; font-size: 12px; color: var(--el-text-color-secondary); vertical-align: middle; }
.folder-creation-intro { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 14px 18px; margin-bottom: 16px; border: 1px solid var(--el-border-color-lighter); border-radius: 10px; background: var(--el-bg-color); }
.folder-creation-intro__text { display: grid; gap: 4px; min-width: 0; line-height: 1.6; }
.folder-creation-intro__text strong { font-size: 15px; color: var(--el-text-color-primary); }
.folder-creation-intro__text span { font-size: 13px; color: var(--el-text-color-regular); }
.folder-creation-intro__text small { font-size: 12px; color: var(--el-text-color-secondary); }
@media(max-width:767px){.folder-creation-intro{align-items:flex-start;flex-direction:column;gap:10px}}
.project-document-options{grid-column:1/-1;display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap}.project-document-options>.el-form-item{flex:1;min-width:260px}
.project-finance-controls { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:0 16px; }
.project-finance-controls .el-select { width:100%; }
.project-document-choice { display:flex; align-items:center; gap:12px; min-height:32px; flex-wrap:wrap; }
.project-document-choice :deep(.el-checkbox) { margin-right:0; }
@media(max-width:760px){.project-finance-controls{grid-template-columns:minmax(0,1fr)}}
.word-count-list-cell { display: flex; flex-wrap: wrap; align-items: center; min-width: 0; }
.list-table-region.viewport-list-table { display:flex; flex-direction:column; }
.list-table-region.viewport-list-table > .project-table { flex:1 1 0; min-height:0; }
.list-table-region > :deep(.app-table-tools-host) { flex:none; }
.sub-order-table :deep(.el-table__body td:first-child .cell) { display:flex; align-items:center; }
.sub-order-table :deep(.el-table__indent), .sub-order-table :deep(.el-table__expand-icon), .sub-order-table :deep(.el-table__placeholder) { flex:none; }
.sub-order-identity { display:flex; flex:1; flex-direction:column; align-items:flex-start; min-width:0; }
.sub-order-level { display:block; margin-top:2px; color:var(--el-text-color-secondary); font-size:11px; line-height:16px; }
.project-pagination-summary { color:var(--el-text-color-regular); white-space:nowrap; }
.word-count-list-cell:has(.order-word-count-source) { flex-direction: column; align-items: flex-start; gap: 4px; }
.word-count-compact-link { max-width: 100%; height: auto; padding: 0; }
.word-count-compact-link :deep(.compact-cell-value) { max-width: 100%; }
.word-count-compact-link :deep(.compact-cell-value__primary) { color: inherit; }
:global(.project-editor-dialog) { display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; }
:global(.suborder-editor-dialog) { display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; }
:global(.suborder-editor-dialog .el-dialog__header),
:global(.suborder-editor-dialog .el-dialog__footer) { flex: 0 0 auto; }
:global(.suborder-editor-dialog .el-dialog__body) { flex: 1; min-height: 0; overflow-y: auto; }
:global(.suborder-editor-dialog .el-dialog__footer) { border-top: 1px solid var(--el-border-color-lighter); background: var(--el-fill-color-light); box-shadow: 0 -3px 10px rgb(0 0 0 / 4%); }
:global(.project-editor-dialog .el-dialog__header),
:global(.project-editor-dialog .el-dialog__footer) { flex: 0 0 auto; }
:global(.project-editor-dialog .el-dialog__body) { display: flex; flex: 1; flex-direction: column; min-height: 0; overflow: hidden; }
.editor-body { flex: 1; min-height: 0; overflow-y: auto; padding: 0 4px 0 0; scroll-behavior: smooth; }
.project-editor-tabs > :deep(.el-tabs__header) {
  position: sticky;
  top: 0;
  z-index: 10;
  background: var(--el-bg-color);
  box-shadow: 0 6px 10px -10px rgb(0 0 0 / 35%);
}
.editor-tabs :deep(.el-tabs__content) { padding-top: 8px; }
.form-section { padding: 4px 2px 12px; }
.project-key-fields { margin-bottom: 16px; padding: 18px 16px 4px; border: 1px solid var(--el-color-primary-light-7); border-radius: 10px; background: var(--el-color-primary-light-9); }
.project-key-fields__header { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 14px; }
.project-key-fields__header h3 { margin: 0; color: var(--el-text-color-primary); font-size: 16px; line-height: 1.5; }
.project-key-fields__header p { margin: 3px 0 0; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.5; }
.project-basic-collapse__title { display: flex; align-items: center; min-width: 0; gap: 12px; color: var(--el-text-color-primary); font-weight: 600; }
.project-basic-collapse__hint { overflow: hidden; color: var(--el-text-color-secondary); font-size: 12px; font-weight: 400; text-overflow: ellipsis; white-space: nowrap; }
.project-basic-collapse__body { padding: 16px 12px 0; }
.project-basic-collapse :deep(.el-collapse-item__header) { height: 48px; padding: 0 12px; background: var(--el-fill-color-lighter); }
.project-basic-collapse :deep(.el-collapse-item__content) { padding-bottom: 8px; }
.progress-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }
.progress-card { padding: 16px; border: 1px solid var(--el-border-color-light); border-radius: var(--radius-lg); background: var(--color-surface); }
.progress-card__header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; font-size: 14px; }
.section-title { margin: 12px 0; font-size: 15px; font-weight: 600; }
.section-actions { display: flex; gap: 12px; flex-wrap: wrap; }
.sub-order-alert { margin-bottom: 12px; }
.el-alert { margin-top: 16px; }
.project-table :deep(.project-expand-column) { padding: 0 !important; border-right: 0 !important; }
.project-table :deep(.project-expand-column .cell) { display: none; padding: 0; }
.project-table :deep(th.is-active-sort-column) {
  background: var(--el-color-primary-light-9) !important;
  color: var(--el-color-primary);
}
.project-table :deep(td.is-active-sort-column) { background: rgb(51 65 85 / 4%); }
.project-column-header { display: inline-flex; align-items: center; max-width: 100%; gap: 4px; }
.time-column-sort-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  border-radius: 3px;
  background: transparent;
  color: var(--el-text-color-secondary);
  cursor: pointer;
  font-size: 13px;
}
.time-column-sort-trigger:hover { background: var(--el-fill-color); color: var(--el-color-primary); }
.time-column-sort-trigger.is-active {
  background: var(--color-primary);
  color: #fff;
  box-shadow: 0 0 0 2px var(--color-primary-soft);
}
.time-column-sort-trigger.is-active:hover { background: var(--color-primary-hover); color: #fff; }
.index-cell { display: inline-flex; flex-direction: row; flex-wrap: nowrap; align-items: center; justify-content: center; gap: 4px; min-height: 20px; line-height: 20px; white-space: nowrap; }

@media (max-width: 768px) {

  .search-form :deep(.el-form-item),
  .search-form :deep(.el-form-item__content),
  .search-form :deep(.el-input),
  .search-form :deep(.el-select) {
    width: 100%;
  }

  .search-form :deep(.el-form-item:last-child) {
    margin-left: 0;
  }
}

</style>

<style scoped>.word-count-aggregate-source{font-size:10px;color:var(--el-color-primary);margin-left:4px}</style>

<style scoped>
.project-direction-fields {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  column-gap: 16px;
  /* 两个 120px 标签和列间距以外，子类型占 20%，即原输入框的 40%。 */
  --subtype-width: calc(120px + (100% - 256px) * .2);
}
.project-direction-fields > [data-field-key="serviceContent"] {
  flex: 1 1 var(--subtype-width);
  min-width: min(100%, 286px);
}
.project-direction-fields > [data-field-key="languagePair"] {
  flex: 1 1 calc(100% - var(--subtype-width) - 16px);
  min-width: min(100%, 660px);
}
.language-pair-history-row,
.language-pair-history-row :deep(.language-pair-select__row) {
  display: flex;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 8px;
  width: 100%;
}
.language-pair-history-row > .language-pair-select { flex: 1 1 480px; min-width: 0; }
.language-pair-history-row :deep(.language-pair-select__row > :first-child) { flex: 1 1 216px; min-width: 0; }
.language-pair-history-row :deep(.language-pair-select__row > .el-button) { flex: none; margin-left: 0; }
.language-pair-history-row :deep(.language-pair-select__row > .el-button ~ .el-button) { min-width: 10em; }
</style>
