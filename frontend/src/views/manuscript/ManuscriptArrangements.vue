<template>
  <div class="manuscript-page">
    <div class="legacy-workbench">
      <div
        class="legacy-workbench__left"
        :class="{ 'is-project-collapsed': projectPanelCollapsed }"
      >
        <el-card
          class="legacy-project-panel"
          :class="{ 'is-collapsed': projectPanelCollapsed }"
          shadow="never"
        >
          <template #header>
            <div
              class="panel-header project-panel-header"
              @click="toggleProjectPanel"
            >
              <div
                role="button"
                tabindex="0"
                :aria-expanded="!projectPanelCollapsed"
                :aria-label="projectPanelCollapsed ? '展开稿件项目' : '收起稿件项目'"
                @keydown.enter.prevent="toggleProjectPanel"
                @keydown.space.prevent="toggleProjectPanel"
              >
                <h2>稿件项目</h2>
                <span>{{ projectPanelSubtitle }}</span>
              </div>
              <div class="project-panel-header__right">
                <div
                  class="panel-tools project-panel-tools"
                  @click.stop
                  @keydown.stop
                >
                  <template v-if="!projectPanelCollapsed">
                    <el-input
                      v-model="projectKeyword"
                      size="small"
                      clearable
                      placeholder="订单号、项目或客户"
                      @input="onProjectKeywordInput"
                      @keyup.enter="runProjectSearch"
                      @clear="runProjectSearch"
                    /><el-button @click="resetRememberedFilters(['projectKeyword','dispatchKeyword','translatorKeyword','projectFilterModel','translatorFilterModel','dispatchFilterModel']); runProjectSearch('')">重置</el-button>
                    <el-button size="small" type="primary" :loading="contextLoading" @click="runProjectSearch">查询</el-button>
                    <span class="panel-tools__divider" />
                  </template>
                  <el-tooltip :content="mailStatus.detail || '正在读取邮件配置'" placement="bottom">
                    <el-tag :type="mailStatusTagType" effect="plain" size="small">{{ mailStatusLabel }}</el-tag>
                  </el-tooltip>
                  <el-button size="small" :loading="loading" @click="loadAll">刷新</el-button>
                </div>
                <span
                  class="project-panel-chevron"
                  :class="{ 'is-collapsed': projectPanelCollapsed }"
                  aria-hidden="true"
                />
              </div>
            </div>
          </template>

          <el-table
            v-loading="contextLoading"
            :data="pagedProjects"
            height="100%"
            size="small"
            border
            highlight-current-row
            :row-class-name="projectRowClassName"
            @current-change="selectProject"
            @row-dblclick="selectProject"
          >
            <el-table-column type="index" :index="projectRowIndex" label="序号" width="52" align="center" />
            <el-table-column prop="order_no" label="订单号" min-width="130" show-overflow-tooltip>
              <template #header><ConfiguredColumnHeaderFilter :definition="projectHeaderFilter('orderNo')" :model-value="projectFilterModel.orderNo" @update:model-value="updateProjectFilter('orderNo', $event)" @text-input="onProjectKeywordInput" @change="loadContext" @enter="loadContext" @clear="loadContext" /></template>
            </el-table-column>
            <el-table-column label="项目" min-width="180" show-overflow-tooltip>
              <template #header><ConfiguredColumnHeaderFilter :definition="projectHeaderFilter('projectSummary')" :model-value="projectFilterModel.projectSummary" @update:model-value="updateProjectFilter('projectSummary', $event)" @text-input="onProjectKeywordInput" @change="loadContext" @enter="loadContext" @clear="loadContext" /></template>
              <template #default="{ row }">
                <div class="strong-text">{{ row.sub_project_name || row.project_name }}</div>
                <small>{{ row.client_short_name || '未填写客户' }}</small>
              </template>
            </el-table-column>
            <el-table-column label="项目助理" width="116">
              <template #header><ConfiguredColumnHeaderFilter :definition="projectHeaderFilter('projectAssistantId')" :model-value="projectFilterModel.projectAssistantId" @update:model-value="updateProjectFilter('projectAssistantId', $event)" @change="loadContext" @clear="loadContext" /></template>
              <template #default="{ row }">
                <el-tooltip :content="row.manuscript_access_reason || '项目助理责任信息'" placement="top">
                  <div class="project-assistant-cell">
                    <el-tag
                      :type="row.project_assistant_id ? 'success' : 'info'"
                      size="small"
                      effect="plain"
                    >
                      {{ row.project_assistant_name || '角色池' }}
                    </el-tag>
                    <small
                      v-if="row.current_stage_role_code === 'project_assistant' && row.current_assignee_name && row.current_assignee_id !== row.project_assistant_id"
                    >当前：{{ row.current_assignee_name }}</small>
                  </div>
                </el-tooltip>
              </template>
            </el-table-column>
            <el-table-column prop="language_pair" label="语种" min-width="80" show-overflow-tooltip>
              <template #header><ConfiguredColumnHeaderFilter :definition="projectHeaderFilter('languagePair')" :model-value="projectFilterModel.languagePair" @update:model-value="updateProjectFilter('languagePair', $event)" @text-input="onProjectKeywordInput" @change="loadContext" @enter="loadContext" @clear="loadContext" /></template>
            </el-table-column>
            <el-table-column label="工作量统计" width="126" min-width="116" header-align="left">
              <template #default="{ row }">
                <div class="legacy-word-count-summary legacy-word-count-summary--compact">
                  <WordCountMatrixPopover
                    :model-value="row.word_count_matrix"
                    :entity-type="matrixEntityType(row)"
                    :entity-id="matrixEntityId(row)"
                    :dispatch-id="activeDispatchFor(row)?.id"
                    title="项目与译员工作量统计"
                    @saved="handleWordCountMatrixSaved"
                  >
                    <template #reference>
                      <el-button
                        type="primary"
                        link
                        class="compact-table-link"
                        :title="projectWordListSummary(row).title"
                      >
                        <span class="compact-table-value">
                          <span class="compact-table-value__primary">{{ projectWordListSummary(row).primary }}</span>
                          <span
                            v-if="projectWordListSummary(row).extraCount"
                            class="compact-table-value__count"
                          >+{{ projectWordListSummary(row).extraCount }}</span>
                        </span>
                      </el-button>
                    </template>
                  </WordCountMatrixPopover>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="客户交稿时间" width="138" min-width="128">
              <template #header><ConfiguredColumnHeaderFilter :definition="projectHeaderFilter('customerDeadlineTime')" :model-value="projectFilterModel.customerDeadlineTime" @update:model-value="updateProjectFilter('customerDeadlineTime', $event)" @change="loadContext" @clear="loadContext" /></template>
              <template #default="{ row }">
                <span
                  class="compact-deadline"
                  :class="{ 'deadline-overdue': isOverdue(row.customer_deadline_time) }"
                  :title="formatDateTime(row.customer_deadline_time)"
                >
                  {{ formatDateTime(row.customer_deadline_time) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="状态" min-width="80">
              <template #header><ConfiguredColumnHeaderFilter :definition="projectHeaderFilter('projectStatus')" :model-value="projectFilterModel.projectStatus" @update:model-value="updateProjectFilter('projectStatus', $event)" @change="loadContext" @clear="loadContext" /></template>
              <template #default="{ row }">
                <el-tag :type="projectStatusType(row.project_status)" size="small">
                  {{ projectStatusLabel(row.project_status) }}
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination
            v-model:current-page="projectPage"
            class="workbench-pagination"
            v-model:page-size="workbenchPageSize" :page-sizes="[10, 20, 50]" @size-change="projectPage=1;translatorPage=1"
            :total="activeProjects.length"
            layout="total, sizes, prev, pager, next"
            small
          />
        </el-card>

        <el-card class="legacy-translator-panel" shadow="never">
          <template #header>
            <div class="panel-header translator-header">
              <div>
                <h2>译员列表</h2>
                <span>点击译员所在行即可选择，支持多选</span>
              </div>
              <div class="translator-header__tools">
                <el-input v-model="translatorKeyword" size="small" clearable placeholder="姓名、编号或语种" />
                <el-button
                  v-if="canWrite"
                  size="small"
                  type="primary"
                  plain
                  @click="openQuickTranslatorDialog"
                >
                  快捷添加译员
                </el-button>
                <el-button
                  size="small"
                  :type="showTranslatorCode ? 'primary' : 'default'"
                  :plain="!showTranslatorCode"
                  @click="showTranslatorCode = !showTranslatorCode"
                >
                  {{ showTranslatorCode ? '收起编号' : '展开编号' }}
                </el-button>
              </div>
            </div>
          </template>

          <el-tabs v-model="translatorTab" class="translator-tabs">
            <el-tab-pane :label="`全部 ${translatorCounts.total}`" name="all" />
            <el-tab-pane :label="`全职 ${translatorCounts.fullTime}`" name="full_time" />
            <el-tab-pane :label="`兼职 ${translatorCounts.partTime}`" name="part_time" />
            <el-tab-pane :label="`其他 ${translatorCounts.other}`" name="other" />
          </el-tabs>

          <div class="translator-table-wrap">
            <el-table
              ref="workspaceTranslatorTableRef"
              :data="pagedTranslators"
              row-key="id"
              height="100%"
              size="small"
              border
              highlight-current-row
              @selection-change="handleWorkspaceTranslatorSelection"
              @row-click="handleTranslatorRowClick"
            >
              <el-table-column type="selection" width="44" :reserve-selection="true" />
              <el-table-column
                v-if="showTranslatorCode"
                prop="translator_code"
                label="编号"
                width="100"
                show-overflow-tooltip
              >
                <template #header><ConfiguredColumnHeaderFilter :definition="translatorHeaderFilter('translatorCode')" :model-value="translatorFilterModel.translatorCode" @update:model-value="updateTranslatorFilter('translatorCode', $event)" /></template>
              </el-table-column>
              <el-table-column prop="translator_name" label="译员" width="100" show-overflow-tooltip>
                <template #header><ConfiguredColumnHeaderFilter :definition="translatorHeaderFilter('translatorName')" :model-value="translatorFilterModel.translatorName" @update:model-value="updateTranslatorFilter('translatorName', $event)" /></template>
              </el-table-column>
              <el-table-column label="合作形式" width="92">
                <template #header><ConfiguredColumnHeaderFilter :definition="translatorHeaderFilter('cooperationType')" :model-value="translatorFilterModel.cooperationType" @update:model-value="updateTranslatorFilter('cooperationType', $event)" /></template>
                <template #default="{ row }">{{ cooperationLabel(row) }}</template>
              </el-table-column>
              <el-table-column label="可用时间" width="130" show-overflow-tooltip>
                <template #header><ConfiguredColumnHeaderFilter :definition="translatorHeaderFilter('availableTimeSlot')" :model-value="translatorFilterModel.availableTimeSlot" @update:model-value="updateTranslatorFilter('availableTimeSlot', $event)" /></template>
                <template #default="{ row }">{{ row.available_time_slot || '-' }}</template>
              </el-table-column>
              <el-table-column label="语种 / 能力" min-width="165" show-overflow-tooltip>
                <template #header><ConfiguredColumnHeaderFilter :definition="translatorHeaderFilter('languageCapability')" :model-value="translatorFilterModel.languageCapability" @update:model-value="updateTranslatorFilter('languageCapability', $event)" /></template>
                <template #default="{ row }">
                  <div>{{ row.languages || row.direction || '-' }}</div>
                  <small>{{ formatDomains(row.domain_skills) }}</small>
                </template>
              </el-table-column>
              <el-table-column label="备注" min-width="140" show-overflow-tooltip>
                <template #header><ConfiguredColumnHeaderFilter :definition="translatorHeaderFilter('remarks')" :model-value="translatorFilterModel.remarks" @update:model-value="updateTranslatorFilter('remarks', $event)" /></template>
                <template #default="{ row }">{{ row.remarks || '-' }}</template>
              </el-table-column>
              <el-table-column label="状态" width="82">
                <template #header><ConfiguredColumnHeaderFilter :definition="translatorHeaderFilter('status')" :model-value="translatorFilterModel.status" @update:model-value="updateTranslatorFilter('status', $event)" /></template>
                <template #default="{ row }"><el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">{{ row.status === 'active' ? '活跃' : '备用' }}</el-tag></template>
              </el-table-column>
            </el-table>
          </div>
          <el-pagination
            v-model:current-page="translatorPage"
            class="workbench-pagination"
            v-model:page-size="workbenchPageSize" :page-sizes="[10, 20, 50]" @size-change="projectPage=1;translatorPage=1"
            :total="filteredTranslators.length"
            layout="total, sizes, prev, pager, next"
            small
          />
        </el-card>
      </div>

      <el-card v-loading="recordsLoading" class="legacy-assignment-panel" shadow="never">
        <template #header>
          <div class="legacy-assignment-panel__header">
            <div>
              <h2>译员派稿信息</h2>
              <span v-if="selectedProject">
                {{ selectedProject.order_no }} · {{ selectedProject.sub_project_name || selectedProject.project_name }}
              </span>
              <span v-else>请先从左上方选择稿件</span>
            </div>
            <div class="legacy-assignment-panel__actions">
              <el-tag
                v-if="selectedProjectDispatch"
                :type="dispatchStatusMeta(selectedProjectDispatch.status).type"
                size="small"
              >
                {{ dispatchStatusMeta(selectedProjectDispatch.status).label }}
              </el-tag>
              <el-button
                v-if="canWrite && canManageSelectedProject && selectedProjectDispatch?.status === 'ready' && !dispatchHasSentHistory(selectedProjectDispatch)"
                type="warning"
                link
                size="small"
                :loading="withdrawingBatchId === selectedProjectDispatch.id"
                :disabled="Boolean(withdrawingBatchId)"
                @click="withdrawAndEdit(selectedProjectDispatch)"
              >
                撤回并编辑
              </el-button>
              <el-button
                v-if="canWrite && canManageSelectedProject && selectedProjectDispatch && selectedProjectDispatch.status !== 'draft'"
                type="primary"
                link
                size="small"
                @click="startNewBatch"
              >
                新建下一批次
              </el-button>
            </div>
          </div>
        </template>

        <el-empty v-if="!selectedProject" description="选择稿件后在此填写译员合作信息" :image-size="72" />
        <div v-else class="legacy-assignment-body">
          <div class="legacy-project-meta">
            <span>项目工作量：{{ projectWordSummary(selectedProject) }}</span>
            <span>客户交稿时间：{{ formatDateTime(selectedProject.customer_deadline_time) }}</span>
            <span>项目助理：{{ selectedProject.project_assistant_name || '角色池' }}</span>
          </div>

          <el-alert
            v-if="canWrite && !canManageSelectedProject"
            :title="selectedProject.manuscript_access_reason || '当前账号不能操作该项目的稿件安排'"
            type="warning"
            :closable="false"
            show-icon
          />

          <CollapsibleHint v-if="!dispatchForm.arrangements.length"><el-alert

            title="请从左下方勾选至少一位译员"
            type="info"
            :closable="false"
            show-icon
          /></CollapsibleHint>
          <template v-else>
            <el-alert
              v-if="!selectedProjectDispatch && selectedProjectCancelledDispatch"
              title="已载入最近取消的安排参数，可修改后重新保存或确认"
              type="warning"
              :closable="false"
              show-icon
            />
            <el-tabs v-model="workbenchStage" class="assignment-tabs">
              <el-tab-pane label="安排" name="arrange">
                <div class="assignment-stage-content">
                  <div v-if="duplicateDispatches.length" class="existing-dispatch" role="status">
                    <span>该订单已安排以下译员。请取消重复选择，或打开原派稿继续办理。</span>
                    <el-button v-for="hit in duplicateDispatches" :key="hit.line.id" link type="primary"
                      @click="openExistingDispatch(hit)">{{ existingDispatchLabel(hit) }}</el-button>
                  </div>
                  <div class="legacy-field-grid order-file-name-field">
                    <label>文件名称</label>
                    <div>
                      <el-input
                        v-model="dispatchForm.file_name"
                        clearable
                        maxlength="255"
                        :disabled="workbenchReadonly"
                        placeholder="填写当前订单对应的文件名称"
                      />
                      <CollapsibleHint><div class="muted-text order-file-name-field__hint">保存后同步到笔译项目中的对应订单</div></CollapsibleHint>
                    </div>
                  </div>
                  <el-tabs v-model="activeArrangementTranslatorId" class="assignment-translator-tabs">
                    <el-tab-pane
                      v-for="assignment in dispatchForm.arrangements"
                      :key="`arrange-${assignment.translator_id}`"
                      :label="assignmentTranslatorName(assignment)"
                      :name="assignment.translator_id"
                    />
                  </el-tabs>

                  <div v-if="activeWorkbenchAssignment" class="legacy-field-grid">
                    <label>派稿单号</label>
                    <div class="legacy-readonly-value">
                      <span v-if="activeDuplicates.length">{{ activeDuplicates.map(({line}) => line.dispatch_order_no || '待核对编号').join('、') }}</span>
                      <DispatchOrderLink v-else-if="activeExistingArrangement" :assignment="activeExistingArrangement" />
                      <span v-else>确认后自动生成</span>
                    </div>
                    <label class="is-required">工作量与结算</label>
                    <div class="legacy-word-count-summary">
                      <span>{{ assignmentWordSummary(activeWorkbenchAssignment) }}</span>
                      <WordCountMatrixPopover
                        :model-value="selectedProject.word_count_matrix"
                        :entity-type="matrixEntityType(selectedProject)"
                        :entity-id="matrixEntityId(selectedProject)"
                        :dispatch-id="selectedProjectDispatch?.id"
                        :local="!selectedProjectDispatch"
                        :translators="dispatchForm.arrangements"
                        title="项目与译员工作量统计"
                        @update:translators="dispatchForm.arrangements = $event"
                        @saved="handleWordCountMatrixSaved"
                      >
                        <template #reference><el-button type="primary" link>展开工作量统计</el-button></template>
                      </WordCountMatrixPopover>
                    </div>

                    <label>需翻译部分</label>
                    <el-input
                      v-model="activeWorkbenchAssignment.translation_scope"
                      type="textarea"
                      :rows="2"
                      :disabled="workbenchReadonly"
                      placeholder="如：第1-20页、文档A或具体章节范围"
                    />

                    <label>派稿文件</label>
                    <div>
                      <ManuscriptFileSelector
                        v-if="activeWorkbenchAssignment.file_selection_mode === 'selected' || !workbenchReadonly"
                        :project-id="selectedProject.translation_project_id"
                        :file-name="dispatchForm.file_name || selectedProject.file_name || ''"
                        :model-value="activeWorkbenchAssignment.selected_files"
                        :disabled="workbenchReadonly || !selectedProject.dispatch_path"
                        @update:model-value="updateSelectedFiles(activeWorkbenchAssignment, $event)"
                      />
                      <CollapsibleHint v-else><el-alert

                        title="该历史安排按原有规则发送派稿文路径中的全部文件"
                        type="info"
                        :closable="false"
                        show-icon
                      /></CollapsibleHint>
                      <div
                        v-if="activeWorkbenchAssignment.file_selection_mode === 'legacy_all' && !workbenchReadonly"
                        class="muted-text"
                      >
                        这是历史整目录草稿；勾选任意文件后将切换为按文件发送。
                      </div>
                      <div v-if="!selectedProject.dispatch_path && !workbenchReadonly" class="muted-text">
                        可先确认安排，之后在“发送”阶段填写派稿文路径并选择文件。
                      </div>
                    </div>

                    <template
                      v-for="milestone in activeWorkbenchAssignment.milestones"
                      :key="`${activeWorkbenchAssignment.translator_id}-${milestone.sequence_no}`"
                    >
                      <label :class="{ 'is-required': isRequiredMilestone(activeWorkbenchAssignment, milestone) }">
                        {{ workbenchMilestoneLabel(milestone) }}
                      </label>
                      <el-date-picker
                        v-model="milestone.planned_at"
                        type="datetime"
                        value-format="YYYY-MM-DDTHH:mm:ss"
                        :disabled="workbenchReadonly"
                        placeholder="选择预定时间"
                        style="width: 100%"
                        format="YYYY-MM-DD HH:mm"
                        time-format="HH:mm"
                        :show-now="true"
                        :show-confirm="true"
                        :show-footer="true"
                      />
                    </template>

                    <label class="is-required">译员结账方式</label>
                    <el-input
                      v-model="activeWorkbenchAssignment.settlement_method"
                      clearable
                      :disabled="workbenchReadonly"
                      maxlength="100"
                      placeholder="请输入结账方式，如：单结、月结"
                    />

                    <label>译员计价方式</label>
                    <el-input
                      v-model="activeWorkbenchAssignment.translator_pricing_method"
                      clearable
                      :disabled="workbenchReadonly"
                      maxlength="100"
                      placeholder="如：按字数、按页数、按工作耗时"
                    />

                    <label>单价</label>
                    <el-input-number
                      v-model="activeWorkbenchAssignment.translator_unit_price"
                      :min="0"
                      :precision="4"
                      :controls="false"
                      :disabled="workbenchReadonly"
                      style="width: 100%"
                    />

                    <label>总价</label>
                    <el-input-number
                      v-model="activeWorkbenchAssignment.translator_total_price"
                      :min="0"
                      :precision="2"
                      :controls="false"
                      :disabled="workbenchReadonly"
                      style="width: 100%"
                    />

                    <label>派稿补充要求（发送给译员）</label>
                    <el-input
                      v-model="activeWorkbenchAssignment.remarks"
                      type="textarea"
                      :rows="2"
                      :disabled="workbenchReadonly"
                      maxlength="5000"
                    />
                  </div>

                  <div v-if="canManageSelectedProject && !workbenchReadonly" class="legacy-actions">
                    <el-button :loading="saving" :disabled="!!duplicateDispatches.length" @click="saveDraft(false)">保存草稿</el-button>
                    <el-button type="primary" :loading="saving" :disabled="!!duplicateDispatches.length" @click="saveDraft(true)">确认安排</el-button>
                  </div>
                </div>
              </el-tab-pane>

              <el-tab-pane label="发送" name="send">
                <div class="assignment-stage-content">
                  <template v-if="mailStageVisible">
                    <el-tabs v-model="activeArrangementTranslatorId" class="assignment-translator-tabs">
                      <el-tab-pane
                        v-for="assignment in dispatchForm.arrangements"
                        :key="`send-${assignment.translator_id}`"
                        :label="assignmentTranslatorName(assignment)"
                        :name="assignment.translator_id"
                      />
                    </el-tabs>

                    <div v-loading="mailPreviewLoading" class="mail-stage">
                      <CollapsibleHint><el-alert
                        title="发送时会将当前译员已勾选的派稿文件与参考文件路径一中的文件合并打包为 ZIP 附件；每位译员只会收到分配给自己的派稿文件。"
                        type="info"
                        :closable="false"
                        show-icon
                      /></CollapsibleHint>
                      <el-alert
                        v-if="mailPreviewError"
                        :title="mailPreviewError"
                        type="error"
                        :closable="false"
                        show-icon
                      />
                      <el-alert
                        v-else-if="mailPathsDirty || !mailPathForm.dispatch_path || !mailPreview.recipient_email"
                        :title="mailPathsDirty
                          ? '发送路径已修改，请先保存路径后再发送稿件'
                          : (!mailPathForm.dispatch_path
                            ? '请先填写派稿文路径，再发送稿件'
                            : '请先在译员资料中填写邮箱，再发送稿件')"
                        type="warning"
                        :closable="false"
                        show-icon
                      />

                      <div class="legacy-mail-fields">
                        <label>派稿单号</label>
                        <div class="legacy-readonly-value"><DispatchOrderLink :assignment="activeExistingArrangement" /></div>
                        <label>派稿文路径</label>
                        <div class="mail-path-input-row">
                          <el-input
                            v-model="mailPathForm.dispatch_path"
                            type="textarea"
                            :rows="2"
                            :disabled="!canManageSelectedProject || mailPathsSaving"
                            maxlength="5000"
                            placeholder="请输入项目文件的派稿文路径"
                            @input="mailPathsDirty = true"
                          />
                          <el-button
                            v-if="canManageSelectedProject"
                            type="primary"
                            :loading="mailPathsSaving"
                            :disabled="!mailPathsDirty"
                            @click="saveMailPaths"
                          >
                            保存发送路径
                          </el-button>
                        </div>
                        <label>参考文件路径一</label>
                        <el-input
                          v-model="mailPathForm.reference_file_path_one"
                          type="textarea"
                          :rows="2"
                          :disabled="!canManageSelectedProject || mailPathsSaving"
                          maxlength="500"
                          placeholder="请输入参考文件路径一"
                          @input="mailPathsDirty = true"
                        />
                        <label>译员邮箱</label>
                        <el-input :model-value="mailPreview.recipient_email || ''" readonly />
                        <label>本次派稿文件</label>
                        <div class="mail-file-selector">
                          <ManuscriptFileSelector
                            v-if="activeWorkbenchAssignment"
                            :project-id="selectedProject.translation_project_id"
                            :file-name="dispatchForm.file_name || selectedProject.file_name || ''"
                            :model-value="activeWorkbenchAssignment.selected_files || []"
                            :disabled="!canManageSelectedProject || selectedFilesSavingId === activeExistingArrangement?.id || mailPathsDirty || !mailPathForm.dispatch_path || activeExistingArrangement?.status === 'sent'"
                            @update:model-value="updateSendSelectedFiles(activeWorkbenchAssignment, $event)"
                          />
                          <div class="muted-text">
                            先保存派稿文路径，再选择要发给当前译员的一个或多个文件。
                          </div>
                        </div>
                      </div>

                      <div v-if="canManageSelectedProject" class="mail-path-actions">
                        <el-button
                          type="primary"
                          :loading="selectedFilesSavingId === activeExistingArrangement?.id"
                          :disabled="!activeSelectedFilesDirty || mailPathsDirty || !mailPathForm.dispatch_path || !(activeWorkbenchAssignment?.selected_files || []).length"
                          @click="saveActiveSelectedFiles"
                        >
                          保存文件选择
                        </el-button>
                      </div>

                    </div>

                    <div v-if="canManageSelectedProject && selectedProjectDispatch" class="legacy-actions">
                      <el-button
                        v-if="activeExistingArrangement && ['ready', 'failed'].includes(activeExistingArrangement.status)"
                        type="primary"
                        :loading="sendingId === activeExistingArrangement.id"
                        :disabled="!mailStatus.configured || mailPreviewLoading || mailPathsDirty || activeSelectedFilesDirty || !mailPathForm.dispatch_path || !mailPreview.recipient_email"
                        @click="sendActiveWorkbenchAssignment"
                      >
                        预览并发送
                      </el-button>
                      <el-button
                        v-if="activeExistingArrangement && ['ready', 'failed', 'sent'].includes(activeExistingArrangement.status) && !activeExistingArrangement.reassigned_to_arrangement_id"
                        type="warning"
                        link
                        @click="openReassignDialog(selectedProjectDispatch, activeExistingArrangement)"
                      >
                        改派
                      </el-button>
                      <el-button
                        v-if="['ready', 'partially_sent'].includes(selectedProjectDispatch.status)"
                        :loading="sendingBatchId === selectedProjectDispatch.id"
                        :disabled="!mailStatus.configured || mailPreviewLoading || mailPathsDirty || hasUnsavedSelectedFiles || !allPendingAssignmentsHaveSelectedFiles(selectedProjectDispatch) || !mailPathForm.dispatch_path"
                        @click="openBatchMailPreviewDialog(selectedProjectDispatch)"
                      >
                        批量发送
                      </el-button>
                      <el-tag v-if="activeExistingArrangement?.status === 'sent'" type="success">该译员已发送</el-tag>
                    </div>
                  </template>
                  <el-empty v-else description="请先在“安排”中确认本次稿件安排" :image-size="72">
                    <el-button type="primary" @click="workbenchStage = 'arrange'">返回安排</el-button>
                  </el-empty>
                </div>
              </el-tab-pane>
            </el-tabs>
          </template>
        </div>
      </el-card>
    </div>

    <el-card v-if="false && selectedProject" class="panel-card dispatch-overview" shadow="never">
      <template #header>
        <div class="panel-header">
          <div>
            <h2>所选批次概览</h2>
            <span>{{ selectedProject.order_no }} · {{ selectedProject.sub_project_name || selectedProject.project_name }}</span>
          </div>
          <div class="panel-tools">
            <el-tag
              v-if="selectedProjectDispatch"
              :type="dispatchStatusMeta(selectedProjectDispatch.status).type"
              size="small"
            >
              {{ dispatchStatusMeta(selectedProjectDispatch.status).label }}
            </el-tag>
            <el-button
              v-if="canWrite && selectedProjectDispatch?.status === 'draft'"
              type="primary"
              link
              size="small"
              @click="editDraft(selectedProjectDispatch)"
            >
              完整编辑
            </el-button>
          </div>
        </div>
      </template>

      <div v-if="!selectedProjectDispatch" class="overview-empty">
        该项目暂无稿件安排批次，可在下方选择订单与译员后新建。
      </div>

      <div v-else>
        <div class="overview-meta">
          <span>创建人：{{ selectedProjectDispatch.created_by_name || '-' }}</span>
          <span>创建时间：{{ formatDateTime(selectedProjectDispatch.created_at) }}</span>
          <span>人数：{{ activeAssignments(selectedProjectDispatch).length }}</span>
          <span>预定结算工作量：{{ assignmentTotalSummary(selectedProjectDispatch, 'planned') }}</span>
          <span>实际结算工作量：{{ assignmentTotalSummary(selectedProjectDispatch, 'actual') }}</span>
          <span>译员总价：{{ formatMoney(sumField(selectedProjectDispatch, 'translator_total_price', true)) }}</span>
        </div>

        <el-table :data="inlineSettlement" border size="small" class="overview-table">
          <el-table-column label="译员 / 译员合作形式" width="180">
            <template #default="{ row }">
              <div class="strong-text">{{ row.translator_name_snapshot }}</div>
              <small>{{ cooperationLabel(row) }}</small>
            </template>
          </el-table-column>
          <el-table-column label="工作量与口径" width="230">
            <template #default="{ row }">
              <div>{{ assignmentWordSummary(row) }}</div>
              <WordCountMatrixPopover
                :model-value="selectedProject.word_count_matrix"
                :entity-type="matrixEntityType(selectedProject)"
                :entity-id="matrixEntityId(selectedProject)"
                :dispatch-id="selectedProjectDispatch.id"
                title="项目与译员工作量统计"
                @saved="handleWordCountMatrixSaved"
              >
                <template #reference><el-button type="primary" link size="small">编辑工作量统计</el-button></template>
              </WordCountMatrixPopover>
            </template>
          </el-table-column>
          <el-table-column label="需翻译部分" min-width="160" show-overflow-tooltip>
            <template #default="{ row }">{{ row.translation_scope || '-' }}</template>
          </el-table-column>
          <el-table-column label="译员交稿_预定时间" min-width="230">
            <template #default="{ row }">
              <div
                v-for="milestone in row.milestones"
                :key="milestone.id || `${row.id}-${milestone.sequence_no}`"
                class="milestone-line"
              >
                {{ legacyMilestoneName(milestone) }}：{{ formatDateTime(milestone.planned_at) }}
              </div>
            </template>
          </el-table-column>
          <template v-if="canWrite">
            <el-table-column label="译员结账方式" width="140">
              <template #default="{ row }">
                <el-input
                  v-model="row.settlement_method"
                  size="small"
                  clearable
                  maxlength="100"
                  placeholder="请输入结账方式"
                  style="width: 100%"
                  :disabled="row.status === 'cancelled'"
                />
              </template>
            </el-table-column>
            <el-table-column label="译员计价方式" width="150">
              <template #default="{ row }">
                <el-input
                  v-model="row.translator_pricing_method"
                  size="small"
                  clearable
                  maxlength="100"
                  placeholder="如：按页数"
                  style="width: 100%"
                  :disabled="row.status === 'cancelled'"
                />
              </template>
            </el-table-column>
            <el-table-column label="译员单价" width="110">
              <template #default="{ row }">
                <el-input-number
                  v-model="row.translator_unit_price"
                  :min="0"
                  :precision="4"
                  size="small"
                  :controls="false"
                  style="width: 100%"
                  :disabled="row.status === 'cancelled'"
                />
              </template>
            </el-table-column>
            <el-table-column label="译员总价" width="110">
              <template #default="{ row }">
                <el-input-number
                  v-model="row.translator_total_price"
                  :min="0"
                  :precision="2"
                  size="small"
                  :controls="false"
                  style="width: 100%"
                  :disabled="row.status === 'cancelled'"
                />
              </template>
            </el-table-column>
            <el-table-column label="操作" width="90" fixed="right" align="center">
              <template #default="{ row }">
                <el-button
                  type="primary"
                  link
                  size="small"
                  :loading="inlineSavingId === row.id"
                  :disabled="row.status === 'cancelled'"
                  @click="saveInlineSettlement(row)"
                >
                  保存
                </el-button>
              </template>
            </el-table-column>
          </template>
          <template v-else>
            <el-table-column label="译员结账方式" min-width="120">
              <template #default="{ row }">
                {{ settlementLabel(row) }}
              </template>
            </el-table-column>
            <el-table-column label="译员计价方式" min-width="180">
              <template #default="{ row }">
                <div>{{ pricingMethodLabel(row) }}</div>
                <small>单价 {{ formatMoney(row.translator_unit_price) }} / 总价 {{ formatMoney(row.translator_total_price) }}</small>
              </template>
            </el-table-column>
          </template>
        </el-table>
      </div>
    </el-card>

    <div v-if="false" class="workspace-grid">
      <el-card class="panel-card project-panel" shadow="never">
        <template #header>
          <div class="panel-header">
            <div>
              <h2>进行中项目</h2>
              <span>选择需要安排稿件的母订单或子订单</span>
            </div>
            <div class="panel-tools">
              <el-input
                v-model="projectKeyword"
                clearable
                placeholder="订单号、项目、客户或负责人"
                @keyup.enter="loadContext"
                @clear="loadContext"
              />
              <el-button type="primary" :loading="contextLoading" @click="loadContext">查询</el-button>
            </div>
          </div>
        </template>

        <el-table
          v-loading="contextLoading"
          :data="activeProjects"
          height="430"
          size="small"
          border
          highlight-current-row
          :row-class-name="projectRowClassName"
          @current-change="selectProject"
          @row-dblclick="selectProject"
        >
          <el-table-column prop="order_no" label="订单号" width="170" show-overflow-tooltip />
          <el-table-column label="项目" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">
              <div class="strong-text">{{ row.sub_project_name || row.project_name }}</div>
              <small>{{ row.client_short_name || '未填写客户' }}</small>
            </template>
          </el-table-column>
          <el-table-column prop="language_pair" label="语种" width="100" show-overflow-tooltip />
          <el-table-column label="项目工作量摘要" width="180">
            <template #default="{ row }">{{ projectWordSummary(row) }}</template>
          </el-table-column>
          <el-table-column label="客户交稿时间" width="155">
            <template #default="{ row }">
              <span :class="{ 'deadline-overdue': isOverdue(row.customer_deadline_time) }">
                {{ formatDateTime(row.customer_deadline_time) }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="105">
            <template #default="{ row }">
              <el-tag :type="projectStatusType(row.project_status)" size="small">
                {{ projectStatusLabel(row.project_status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="75" fixed="right" align="center">
            <template #default="{ row }">
              <el-button type="primary" link size="small" @click.stop="selectProject(row)">选择</el-button>
            </template>
          </el-table-column>
        </el-table>
        <div class="table-footer">当前显示 {{ activeProjects.length }} 条进行中记录</div>
      </el-card>

      <el-card class="panel-card translator-panel" shadow="never">
        <template #header>
          <div class="panel-header translator-header">
            <div>
              <h2>译员资源</h2>
              <span>可直接勾选一位或多位译员</span>
            </div>
            <el-input v-model="translatorKeyword" clearable placeholder="姓名、编号或语种" />
          </div>
        </template>

        <el-tabs v-model="translatorTab" class="translator-tabs">
          <el-tab-pane :label="`全部 ${translatorCounts.total}`" name="all" />
          <el-tab-pane :label="`全职 ${translatorCounts.fullTime}`" name="full_time" />
          <el-tab-pane :label="`兼职 ${translatorCounts.partTime}`" name="part_time" />
          <el-tab-pane :label="`其他 ${translatorCounts.other}`" name="other" />
        </el-tabs>

        <el-table
          ref="workspaceTranslatorTableRef"
          :data="filteredTranslators"
          row-key="id"
          height="365"
          size="small"
          border
          @selection-change="handleWorkspaceTranslatorSelection"
        >
          <el-table-column type="selection" width="44" :reserve-selection="true" />
          <el-table-column label="类型" width="74">
            <template #default="{ row }">
              <el-tag size="small" effect="plain">{{ cooperationLabel(row) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="译员" min-width="110" show-overflow-tooltip>
            <template #default="{ row }">
              <div class="strong-text">{{ row.translator_name }}</div>
              <small>{{ row.translator_code || '暂无编号' }}</small>
            </template>
          </el-table-column>
          <el-table-column label="能力" min-width="120" show-overflow-tooltip>
            <template #default="{ row }">
              <div>{{ row.languages || row.direction || '-' }}</div>
              <small>{{ formatDomains(row.domain_skills) }}</small>
            </template>
          </el-table-column>
          <el-table-column label="邮箱" min-width="145" show-overflow-tooltip>
            <template #default="{ row }">
              <span v-if="preferredEmail(row)">{{ preferredEmail(row) }}</span>
              <el-tag v-else type="danger" size="small">未填写</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="68">
            <template #default="{ row }">
              <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">
                {{ row.status === 'active' ? '活跃' : '备用' }}
              </el-tag>
            </template>
          </el-table-column>
        </el-table>
        <div class="table-footer">当前分组 {{ filteredTranslators.length }} 名，已选 {{ workspaceSelectedTranslators.length }} 名</div>
      </el-card>
    </div>

    <el-card v-if="false" class="selection-card" shadow="never">
      <div class="selection-bar">
        <div class="selection-item">
          <span class="selection-label">已选订单</span>
          <strong v-if="selectedProject">
            {{ selectedProject.order_no }} ·
            {{ selectedProject.sub_project_name || selectedProject.project_name }}
          </strong>
          <em v-else>请从左侧选择订单</em>
        </div>
        <div class="selection-divider" />
        <div class="selection-item selection-item--translators">
          <span class="selection-label">已选译员</span>
          <strong v-if="workspaceSelectedTranslators.length">
            {{ workspaceSelectedTranslatorSummary }}
          </strong>
          <em v-else>请从右侧勾选译员</em>
        </div>
        <el-button
          v-if="canWrite"
          type="primary"
          size="large"
          :disabled="!selectedProject || !workspaceSelectedTranslators.length"
          @click="openCreateDialog"
        >
          新建稿件安排
        </el-button>
        <el-tag v-else type="info">当前账号仅可查看</el-tag>
      </div>
    </el-card>

    <el-card class="panel-card records-panel" :class="{ 'is-collapsed': recordsPanelCollapsed }">
      <template #header>
        <div class="panel-header">
          <div>
            <h2>
              <button class="records-panel-toggle" type="button"
                :aria-expanded="!recordsPanelCollapsed"
                :aria-label="recordsPanelCollapsed ? '展开稿件安排记录' : '收起稿件安排记录'"
                @click="recordsPanelCollapsed = !recordsPanelCollapsed">
                <span class="project-panel-chevron" :class="{ 'is-collapsed': recordsPanelCollapsed }" aria-hidden="true" />
                稿件安排记录
              </button>
            </h2>
            <span>{{ recordsPanelCollapsed ? '展开后可查询派稿单号' : '点击派稿单号查看关联订单和编号记录。展开批次可查看每位译员的分工与发送结果。' }}</span>
          </div>
          <div v-show="!recordsPanelCollapsed" class="panel-tools">
            <el-input
              v-model="dispatchKeyword"
              size="small"
              clearable
              placeholder="派稿单号、项目订单号、项目、译员或邮箱"
              @input="onDispatchKeywordInput"
              @keyup.enter="runDispatchSearch"
              @clear="runDispatchSearch"
            />
            <el-button size="small" :loading="recordsLoading" @click="runDispatchSearch">查询</el-button>
          </div>
        </div>
      </template>

      <el-table
        ref="dispatchTableRef"
        v-loading="recordsLoading"
        class="dispatch-records-table"
        :data="pagedDispatches"
        row-key="id"
        border
        size="small"
        highlight-current-row
        :expand-row-keys="expandedDispatchRowKeys"
        :row-class-name="dispatchRowClassName"
        @expand-change="handleDispatchExpandChange"
        @row-click="selectDispatchRecord"
      >
        <el-table-column
          type="expand"
          width="1"
          class-name="dispatch-expand-column"
          label-class-name="dispatch-expand-column"
        >
          <template #default="{ row }">
            <div class="assignment-detail-wrap">
              <el-table :data="row.arrangements || []" border size="small">
                <el-table-column label="状态" width="82">
                  <template #default="{ row: item }">
                    <el-tag :type="assignmentStatusMeta(item.status, item).type" size="small">
                      {{ assignmentStatusMeta(item.status, item).label }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="译员 / 合作形式" width="150">
                  <template #default="{ row: item }">
                    <div>{{ item.translator_name_snapshot }}</div>
                    <small>{{ cooperationLabel(item) }}</small>
                  </template>
                </el-table-column>
                <el-table-column label="派稿单号" min-width="194">
                  <template #default="{ row: item }">
                    <DispatchOrderLink :assignment="item" />
                    <div v-if="item.number_record?.reason === 'backfill' && item.number_record.previous_order_no" class="muted-text">原派稿引用的项目订单号 {{ item.number_record.previous_order_no }}</div>
                  </template>
                </el-table-column>
                <el-table-column prop="translation_scope" label="需翻译部分" min-width="145" show-overflow-tooltip />
                <el-table-column label="译员结算工作量" width="175">
                  <template #default="{ row: item }">
                    {{ assignmentWordSummary(item) }}
                  </template>
                </el-table-column>
                <el-table-column label="全稿预定时间" width="170">
                  <template #default="{ row: item }">{{ formatDateTime(item.planned_delivery_at) }}</template>
                </el-table-column>
                <el-table-column label="交稿节点" min-width="185">
                  <template #default="{ row: item }">
                    <div
                      v-for="milestone in item.milestones || []"
                      :key="milestone.id || `${item.id}-${milestone.sequence_no}`"
                      class="milestone-line"
                    >
                      {{ legacyMilestoneName(milestone) }}：{{ formatDateTime(milestone.planned_at) }}
                    </div>
                  </template>
                </el-table-column>
                <el-table-column label="邮件投递" min-width="155" show-overflow-tooltip>
                  <template #default="{ row: item }">
                    <span v-if="item.status === 'sent'">
                      {{ item.delivery_mode === 'test' ? '测试收件箱' : '译员邮箱' }}
                      · {{ item.delivery_recipient }}
                    </span>
                    <span v-else-if="item.status === 'failed'" class="delivery-error">
                      {{ item.send_error || '发送失败' }}
                    </span>
                    <span v-else>{{ item.recipient_email || '缺少邮箱' }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="派稿补充要求" min-width="190" show-overflow-tooltip>
                  <template #default="{ row: item }">
                    {{ item.remarks || '-' }}
                  </template>
                </el-table-column>
                <el-table-column label="任务完成情况" min-width="190" show-overflow-tooltip>
                  <template #default="{ row: item }">
                    {{ item.completion_remarks || '-' }}
                  </template>
                </el-table-column>
                <el-table-column v-if="canWrite" label="操作" width="300" fixed="right">
                  <template #default="{ row: item }">
                    <div v-if="item.reassigned_to_translator_name" class="reassignment-history">
                      改派至 {{ item.reassigned_to_translator_name }}
                      <span v-if="item.reassigned_to_reason">（{{ item.reassigned_to_reason }}）</span>
                    </div>
                    <div v-else-if="item.reassigned_from_translator_name" class="reassignment-history">
                      由 {{ item.reassigned_from_translator_name }} 改派
                    </div>
                    <template v-if="canManageDispatch(row)">
                      <el-button
                      v-if="['ready', 'failed'].includes(item.status)"
                      type="primary"
                      link
                      size="small"
                      :disabled="!mailStatus.configured"
                      :loading="sendingId === item.id"
                      @click="openMailPreviewDialog(row, item)"
                      >
                        {{ item.status === 'failed' ? '重试' : '发送' }}
                      </el-button>
                      <el-button
                      v-if="item.status !== 'cancelled'"
                      type="primary"
                      link
                      size="small"
                      @click="openSettlementDialog(row, item)"
                      >
                        结算
                      </el-button>
                      <el-button
                        v-if="['ready', 'failed', 'sent'].includes(item.status) && !item.reassigned_to_arrangement_id"
                        type="warning"
                        link
                        size="small"
                        @click="openReassignDialog(row, item)"
                      >
                        改派
                      </el-button>
                      <el-button
                      v-if="row.status === 'cancelled' && item.status === 'cancelled'"
                      type="primary"
                      link
                      size="small"
                      @click="reEditCancelled(row, item.translator_id)"
                      >
                        重新编辑
                      </el-button>
                    </template>
                    <span v-else>-</span>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="项目订单号" width="172" show-overflow-tooltip>
          <template #header><ConfiguredColumnHeaderFilter :definition="dispatchHeaderFilter('orderNo')" :model-value="dispatchFilterModel.orderNo" @update:model-value="updateDispatchFilter('orderNo', $event)" @text-input="onDispatchKeywordInput" @change="runDispatchSearch" @enter="runDispatchSearch" @clear="runDispatchSearch" /></template>
          <template #default="{ row }">
            <div class="dispatch-order-cell">
              <TableExpandButton
                v-if="row.arrangements?.length"
                :expanded="isDispatchExpanded(row)"
                expand-label="展开稿件安排详情"
                collapse-label="收起稿件安排详情"
                @click="toggleDispatchExpansion(row)"
              />
              <span>{{ row.order_no_snapshot || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="派稿单号" min-width="198">
          <template #header><ConfiguredColumnHeaderFilter :definition="dispatchHeaderFilter('dispatchOrderNo')" :model-value="dispatchFilterModel.dispatchOrderNo" @update:model-value="updateDispatchFilter('dispatchOrderNo', $event)" @text-input="onDispatchKeywordInput" @change="runDispatchSearch" @enter="runDispatchSearch" @clear="runDispatchSearch" /></template>
          <template #default="{ row }">
            <div v-for="item in row.arrangements || []" :key="item.id" class="dispatch-number">
              <DispatchOrderLink :assignment="item" />
              <small v-if="item.status === 'cancelled'">{{ assignmentStatusMeta(item.status, item).label }}</small>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="批次状态" width="88">
          <template #header><ConfiguredColumnHeaderFilter :definition="dispatchHeaderFilter('status')" :model-value="dispatchFilterModel.status" @update:model-value="updateDispatchFilter('status', $event)" @change="runDispatchSearch" @clear="runDispatchSearch" /></template>
          <template #default="{ row }">
            <el-tag :type="dispatchStatusMeta(row.status).type" size="small">
              {{ dispatchStatusMeta(row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="project_name_snapshot" label="项目" min-width="230" show-overflow-tooltip>
          <template #header><ConfiguredColumnHeaderFilter :definition="dispatchHeaderFilter('projectName')" :model-value="dispatchFilterModel.projectName" @update:model-value="updateDispatchFilter('projectName', $event)" @text-input="onDispatchKeywordInput" @change="runDispatchSearch" @enter="runDispatchSearch" @clear="runDispatchSearch" /></template>
        </el-table-column>
        <el-table-column label="译员" width="105" show-overflow-tooltip>
          <template #header><ConfiguredColumnHeaderFilter :definition="dispatchHeaderFilter('translatorName')" :model-value="dispatchFilterModel.translatorName" @update:model-value="updateDispatchFilter('translatorName', $event)" @text-input="onDispatchKeywordInput" @change="runDispatchSearch" @enter="runDispatchSearch" @clear="runDispatchSearch" /></template>
          <template #default="{ row }">{{ translatorSummary(row) }}</template>
        </el-table-column>
        <el-table-column label="邮件投递" width="110" show-overflow-tooltip>
          <template #header><ConfiguredColumnHeaderFilter :definition="dispatchHeaderFilter('deliveryStatus')" :model-value="dispatchFilterModel.deliveryStatus" @update:model-value="updateDispatchFilter('deliveryStatus', $event)" @change="runDispatchSearch" @clear="runDispatchSearch" /></template>
          <template #default="{ row }">{{ dispatchDeliverySummary(row) }}</template>
        </el-table-column>
        <el-table-column label="人数" width="55" align="center">
          <template #default="{ row }">{{ activeAssignments(row).length }}</template>
        </el-table-column>
        <el-table-column label="译员结算工作量" width="165">
          <template #default="{ row }">
            <div>{{ assignmentTotalSummary(row, 'planned') }} / {{ assignmentTotalSummary(row, 'actual') }}</div>
            <WordCountMatrixPopover
              :model-value="row.word_count_matrix"
              :entity-type="matrixEntityType(row)"
              :entity-id="matrixEntityId(row)"
              :dispatch-id="row.id"
              title="项目与译员工作量统计"
              @saved="handleWordCountMatrixSaved"
            >
              <template #reference><el-button type="primary" link size="small">工作量统计</el-button></template>
            </WordCountMatrixPopover>
          </template>
        </el-table-column>
        <el-table-column label="任务完成情况" width="240">
          <template #header><ConfiguredColumnHeaderFilter :definition="dispatchHeaderFilter('completionStatus')" :model="dispatchFilterModel" @update-field="updateDispatchFilter" @change="runDispatchSearch" @enter="runDispatchSearch" @clear="runDispatchSearch" /></template>
          <template #default="{ row }">
            <div class="dispatch-completion-cell">
              <div
                v-for="item in row.arrangements || []"
                :key="item.id"
                class="arrangement-completion-line"
              >
                <span v-if="(row.arrangements || []).length > 1" class="completion-translator-name">
                  {{ item.translator_name_snapshot }}
                </span>
                <el-input
                  :model-value="completionRemarkDrafts[item.id] ?? item.completion_remarks ?? ''"
                  size="small"
                  maxlength="255"
                  :disabled="!canManageDispatch(row) || item.status === 'cancelled'"
                  placeholder="填写完成情况"
                  @update:model-value="completionRemarkDrafts[item.id] = $event"
                  @keyup.enter="saveCompletionRemark(row, item)"
                />
                <el-button
                  v-if="canManageDispatch(row) && item.status !== 'cancelled'"
                  type="primary"
                  link
                  size="small"
                  :loading="completionRemarksSavingId === item.id"
                  :disabled="!isCompletionRemarkChanged(item)"
                  @click="saveCompletionRemark(row, item)"
                >
                  保存
                </el-button>
              </div>
              <span v-if="!(row.arrangements || []).length">-</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="created_by_name" label="实际安排人" width="100" show-overflow-tooltip>
          <template #header><ConfiguredColumnHeaderFilter :definition="dispatchHeaderFilter('createdBy')" :model-value="dispatchFilterModel.createdBy" @update:model-value="updateDispatchFilter('createdBy', $event)" @change="runDispatchSearch" @clear="runDispatchSearch" /></template>
        </el-table-column>
        <el-table-column label="创建时间" width="140">
          <template #header><ConfiguredColumnHeaderFilter :definition="dispatchHeaderFilter('createdAt')" :model-value="dispatchFilterModel.createdAt" @update:model-value="updateDispatchFilter('createdAt', $event)" @change="runDispatchSearch" @clear="runDispatchSearch" /></template>
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column v-if="canWrite" label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <template v-if="canManageDispatch(row)">
            <el-button v-if="row.status === 'draft'" type="primary" link size="small" @click="editDraft(row)">编辑</el-button>
            <el-button v-if="row.status === 'draft'" type="success" link size="small" @click="confirmExisting(row)">确认</el-button>
            <el-button
              v-if="row.status === 'cancelled'"
              type="primary"
              link
              size="small"
              @click="reEditCancelled(row)"
            >
              重新编辑
            </el-button>
            <el-button
              v-if="['ready', 'partially_sent'].includes(row.status)"
              type="primary"
              link
              size="small"
              :disabled="!mailStatus.configured"
              :loading="sendingBatchId === row.id"
              @click="openBatchMailPreviewDialog(row)"
            >
              批量发送
            </el-button>
            <el-button
              v-if="row.status === 'ready' && !dispatchHasSentHistory(row)"
              type="warning"
              link
              size="small"
              :loading="withdrawingBatchId === row.id"
              :disabled="Boolean(withdrawingBatchId)"
              @click="withdrawAndEdit(row)"
            >
              撤回并编辑
            </el-button>
            <el-button
              v-if="row.status === 'draft'"
              type="danger"
              link
              size="small"
              @click="cancelBatch(row)"
            >
              取消
            </el-button>
            </template>
            <el-tooltip v-else :content="row.manuscript_access_reason || '当前账号不能操作该项目'" placement="left">
              <span>-</span>
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        :current-page="dispatchPage"
        class="dispatch-records-pagination"
        v-model:page-size="dispatchPageSize" :page-sizes="[10, 20, 50]" @size-change="loadDispatches({resetPage:true})"
        :total="dispatchTotal"
        layout="total, sizes, prev, pager, next, jumper"
        small
        @current-change="changeDispatchPage"
      />
    </el-card>

    <DraggableFormDialog
      v-model="dispatchDialogVisible"
      help-scope="module"
      :title="dispatchForm.id ? '编辑稿件安排草稿' : '新建稿件安排'"
      width="min(1120px, calc(100vw - 32px))"
      top="3vh"
      destroy-on-close
    >
      <template #header>
        <DialogFieldSearchHeader
          ref="dispatchFieldSearchRef"
          v-model="dispatchFieldSearchKeyword"
          :title="dispatchForm.id ? '编辑稿件安排草稿' : '新建稿件安排'"
          subtitle="搜索并快速定位稿件安排字段"
          :fetch-suggestions="fetchDispatchFieldSuggestions"
          placeholder="搜索稿件安排字段，如译员结账方式"
          @select="locateDispatchField"
          @clear="clearDispatchFieldSearch"
        />
      </template>
      <div ref="dispatchEditorBodyRef" class="dispatch-editor-body">
      <el-descriptions v-if="selectedProject" :column="4" border class="dialog-summary">
        <el-descriptions-item label="订单号">{{ selectedProject.order_no }}</el-descriptions-item>
        <el-descriptions-item label="项目">{{ selectedProject.sub_project_name || selectedProject.project_name }}</el-descriptions-item>
        <el-descriptions-item label="客户">{{ selectedProject.client_short_name || '-' }}</el-descriptions-item>
        <el-descriptions-item label="语种">{{ selectedProject.language_pair || '-' }}</el-descriptions-item>
        <el-descriptions-item label="文本类型">{{ selectedProject.file_type_secondary || '-' }}</el-descriptions-item>
        <el-descriptions-item label="优先级">{{ selectedProject.priority || '-' }}</el-descriptions-item>
        <el-descriptions-item label="项目工作量">{{ projectWordSummary(selectedProject) }}</el-descriptions-item>
        <el-descriptions-item label="客户交稿时间">{{ formatDateTime(selectedProject.customer_deadline_time) }}</el-descriptions-item>
        <el-descriptions-item label="派稿文路径" :span="3">{{ selectedProject.dispatch_path || '-' }}</el-descriptions-item>
      </el-descriptions>

      <AppForm ref="dispatchFormRef" label-width="155px" class="dispatch-form">
        <el-form-item label="文件名称">
          <el-input
            v-model="dispatchForm.file_name"
            clearable
            maxlength="255"
            placeholder="填写当前订单对应的文件名称"
          />
          <div class="muted-text">保存后同步到笔译项目中的对应订单</div>
        </el-form-item>
        <el-form-item label="选择译员" required>
          <el-select
            v-model="selectedTranslatorIds"
            multiple
            filterable
            collapse-tags
            collapse-tags-tooltip
            placeholder="可同时选择多位译员"
            style="width: 100%"
            @change="syncSelectedTranslators"
          >
            <el-option
              v-for="translator in translators"
              :key="translator.id"
              :label="`${translator.translator_name} · ${cooperationLabel(translator)} · ${translator.languages || '语种未填'}`"
              :value="translator.id"
            />
          </el-select>
        </el-form-item>

        <div v-if="duplicateDispatches.length" class="existing-dispatch" role="status">
          <span>请移除重复译员，或打开原派稿继续办理。</span>
          <el-button v-for="hit in duplicateDispatches" :key="hit.line.id" link type="primary"
            @click="openExistingDispatch(hit)">{{ existingDispatchLabel(hit) }}</el-button>
        </div>
        <el-alert
          v-if="dispatchForm.arrangements.length"
          :title="wordDifferenceMessage"
          :type="wordDifferenceType"
          :closable="false"
          show-icon
          class="word-alert"
        />

        <div
          v-for="(assignment, assignmentIndex) in dispatchForm.arrangements"
          :key="assignment.translator_id"
          class="assignment-card"
          data-dialog-field-search-group
        >
          <div class="assignment-card__header">
            <div>
              <strong data-dialog-field-search-group-title>{{ translatorById(assignment.translator_id)?.translator_name }}</strong>
              <span class="muted-text">译员合作形式：</span>
              <el-tag size="small" effect="plain">{{ cooperationLabel(translatorById(assignment.translator_id) || {}) }}</el-tag>
              <span class="muted-text">{{ preferredEmail(translatorById(assignment.translator_id) || {}) || '缺少邮箱' }}</span>
            </div>
            <el-button type="danger" link @click="removeAssignment(assignment.translator_id)">移除</el-button>
          </div>

          <el-row :gutter="16">
            <el-col :span="16">
              <el-form-item label="工作量与结算" required>
                <div class="dialog-word-count-summary">
                  <span>{{ assignmentWordSummary(assignment) }}</span>
                  <WordCountMatrixPopover
                    :model-value="selectedProject.word_count_matrix"
                    :entity-type="matrixEntityType(selectedProject)"
                    :entity-id="matrixEntityId(selectedProject)"
                    :dispatch-id="dispatchForm.id"
                    :local="!dispatchForm.id"
                    :translators="dispatchForm.arrangements"
                    title="项目与译员工作量统计"
                    @update:translators="dispatchForm.arrangements = $event"
                    @saved="handleWordCountMatrixSaved"
                  >
                    <template #reference><el-button type="primary" link>展开工作量统计</el-button></template>
                  </WordCountMatrixPopover>
                </div>
              </el-form-item>
            </el-col>
            <el-col :span="8">
              <el-form-item label="译员结账方式" required>
                <el-input
                  v-model="assignment.settlement_method"
                  clearable
                  maxlength="100"
                  placeholder="请输入结账方式，如：单结、月结"
                />
              </el-form-item>
            </el-col>
          </el-row>
          <el-row :gutter="16">
            <el-col :span="8">
              <el-form-item label="译员计价方式">
                <el-input
                  v-model="assignment.translator_pricing_method"
                  clearable
                  maxlength="100"
                  placeholder="如：按字数、按页数、按工作耗时"
                />
              </el-form-item>
            </el-col>
            <el-col :span="8">
              <el-form-item label="译员单价">
                <el-input-number v-model="assignment.translator_unit_price" :min="0" :precision="4" :controls="false" style="width: 100%" />
              </el-form-item>
            </el-col>
            <el-col :span="8">
              <el-form-item label="译员总价">
                <el-input-number v-model="assignment.translator_total_price" :min="0" :precision="2" :controls="false" style="width: 100%" />
              </el-form-item>
            </el-col>
          </el-row>
          <el-form-item label="需翻译部分" :required="dispatchForm.arrangements.length > 1">
            <el-input
              v-model="assignment.translation_scope"
              type="textarea"
              :rows="2"
              maxlength="5000"
              placeholder="如：第1-20页、文档A，或具体章节范围"
            />
          </el-form-item>
          <el-form-item label="派稿文件">
            <ManuscriptFileSelector
              :project-id="selectedProject.translation_project_id"
              :file-name="dispatchForm.file_name || selectedProject.file_name || ''"
              :model-value="assignment.selected_files"
              :disabled="!selectedProject.dispatch_path"
              @update:model-value="updateSelectedFiles(assignment, $event)"
            />
            <div v-if="!selectedProject.dispatch_path" class="muted-text">
              可先保存或确认安排，之后在“发送”阶段填写派稿文路径并选择文件。
            </div>
            <div v-if="assignment.file_selection_mode === 'legacy_all'" class="muted-text">
              这是历史整目录草稿；勾选任意文件后将切换为按文件发送。
            </div>
          </el-form-item>

          <div class="milestone-editor" data-dialog-field-search-label="译员交稿_预定时间">
            <div class="subsection-header">
              <strong>译员交稿_预定时间</strong>
              <el-button type="primary" link @click="addMilestone(assignment)">增加阶段节点</el-button>
            </div>
            <el-row
              v-for="(milestone, milestoneIndex) in assignment.milestones"
              :key="`${assignment.translator_id}-${milestoneIndex}`"
              :gutter="12"
              class="milestone-row"
            >
              <el-col :span="5">
                <el-select v-model="milestone.milestone_type" :disabled="milestone.milestone_type === 'final'" style="width: 100%">
                  <el-option label="阶段" value="phase" />
                  <el-option label="全稿" value="final" />
                </el-select>
              </el-col>
              <el-col :span="6">
                <el-input v-model="milestone.name" maxlength="100" placeholder="节点名称" />
              </el-col>
              <el-col :span="11">
                <el-date-picker
                  v-model="milestone.planned_at"
                  type="datetime"
                  value-format="YYYY-MM-DDTHH:mm:ss"
                  :placeholder="isRequiredMilestone(assignment, milestone) ? '必填：选择预定时间' : '选择预定时间'"
                  :aria-required="isRequiredMilestone(assignment, milestone)"
                  style="width: 100%"
                  format="YYYY-MM-DD HH:mm"
                  time-format="HH:mm"
                  :show-now="true"
                  :show-confirm="true"
                  :show-footer="true"
                />
              </el-col>
              <el-col :span="2">
                <el-button
                  v-if="milestone.milestone_type !== 'final' && !isRequiredMilestone(assignment, milestone)"
                  type="danger"
                  link
                  @click="removeMilestone(assignment, milestoneIndex)"
                >
                  删除
                </el-button>
              </el-col>
            </el-row>
            <el-alert
              v-if="assignmentDeadlineWarning(assignment)"
              title="全稿预定时间晚于客户交稿时间，请确认排期是否合理。"
              type="warning"
              :closable="false"
              show-icon
            />
          </div>

          <el-collapse class="mail-editor">
            <el-collapse-item title="邮件与派稿要求" :name="assignmentIndex">
              <el-form-item label="邮件标题">
                <el-input v-model="assignment.email_subject" maxlength="500" />
              </el-form-item>
              <el-form-item label="邮件正文">
                <el-input v-model="assignment.email_body" type="textarea" :rows="7" maxlength="20000" show-word-limit />
              </el-form-item>
              <el-form-item label="派稿补充要求（发送给译员）">
                <el-input v-model="assignment.remarks" type="textarea" :rows="2" maxlength="5000" />
              </el-form-item>
            </el-collapse-item>
          </el-collapse>
        </div>

        <el-form-item label="批次备注">
          <el-input v-model="dispatchForm.remarks" type="textarea" :rows="2" maxlength="5000" />
        </el-form-item>
      </AppForm>
      </div>

      <template #footer>
        <el-button @click="dispatchDialogVisible = false">取消</el-button>
        <el-button :loading="saving" :disabled="!!duplicateDispatches.length" @click="saveDraft(false)">保存草稿</el-button>
        <el-button type="primary" :loading="saving" :disabled="!!duplicateDispatches.length" @click="saveDraft(true)">确认安排</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="mailSendPreviewDialogVisible"
      :title="mailSendPreviewMode === 'batch' ? '批量发送邮件预览' : '发送邮件预览'"
      width="min(820px, calc(100vw - 32px))"
      top="5vh"
      class="mail-send-preview-dialog"
      destroy-on-close
      :close-on-click-modal="!mailSendPreviewSending"
      :close-on-press-escape="!mailSendPreviewSending"
      :show-close="!mailSendPreviewSending"
      @closed="clearMailSendPreview"
    >
      <div v-loading="mailSendPreviewLoading" class="mail-send-preview-body">
        <el-alert
          v-if="mailSendPreviewMode === 'batch'"
          :title="`本次向 ${mailSendPreviewBatchCount} 位译员分别发信，以下为首位预览。修改正文后，除派稿单号外的内容将共用。分工或交稿时间不同时请逐封编辑。`"
          type="warning"
          :closable="false"
          show-icon
        />
        <el-alert
          v-if="mailSendPreviewError"
          :title="mailSendPreviewError"
          type="error"
          :closable="false"
          show-icon
        />

        <div v-if="mailSendPreview.preview.arrangement_id" class="mail-attachment-upload">
          <label>邮件附件（可选）</label>
          <el-upload
            v-model:file-list="mailAttachmentList"
            :auto-upload="false"
            :limit="1"
            :disabled="mailSendPreviewSending"
            :on-change="handleMailAttachmentChange"
            :on-remove="handleMailAttachmentRemove"
            :on-exceed="handleMailAttachmentExceed"
          >
            <el-button :disabled="mailSendPreviewSending">选择文件</el-button>
            <template #tip>
              <CollapsibleHint><div class="el-upload__tip">
                单个文件不超过 50MB；文件仅用于本次发送，不依赖局域网共享路径。批量发送时将附到每封邮件中。
              </div></CollapsibleHint>
            </template>
          </el-upload>
        </div>

        <el-descriptions v-if="mailSendPreview.preview.arrangement_id" :column="1" border size="small">
          <el-descriptions-item label="派稿单号">
            <DispatchOrderLink :assignment="mailSendPreview.assignment" />
          </el-descriptions-item>
          <el-descriptions-item label="译员">
            {{ mailSendPreview.assignment?.translator_name_snapshot || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="收件邮箱">
            {{ mailSendPreview.preview.recipient_email || '-' }}
          </el-descriptions-item>
          <el-descriptions-item v-if="mailSendPreview.preview.dispatch_path" label="派稿文路径">
            {{ mailSendPreview.preview.dispatch_path }}
          </el-descriptions-item>
          <el-descriptions-item v-if="mailSendPreview.preview.reference_file_path_one" label="参考文件路径一">
            {{ mailSendPreview.preview.reference_file_path_one }}
          </el-descriptions-item>
          <el-descriptions-item label="已选派稿文件">
            {{ selectedFileSummary(mailSendPreview.assignment) }}
          </el-descriptions-item>
        </el-descriptions>

        <div v-if="mailSendPreview.preview.arrangement_id && mailSendPreview.assignment" class="mail-preview-file-selector">
          <label>本次派稿文件</label>
          <div>
            <ManuscriptFileSelector
              :project-id="mailSendPreview.dispatch.translation_project_id"
              :file-name="dispatchForm.file_name || selectedProject?.file_name || ''"
              :model-value="mailSendPreview.assignment.selected_files || []"
              :disabled="mailSendPreviewSending || selectedFilesSavingId === mailSendPreview.assignment.id"
              @update:model-value="updatePreviewSelectedFiles"
            />
            <div class="mail-preview-file-actions">
              <span class="muted-text">确认发送前必须保存当前译员的文件选择。</span>
              <el-button
                type="primary"
                :loading="selectedFilesSavingId === mailSendPreview.assignment.id"
                :disabled="!mailPreviewSelectedFilesDirty || !(mailSendPreview.assignment.selected_files || []).length"
                @click="savePreviewSelectedFiles"
              >
                保存文件选择
              </el-button>
            </div>
          </div>
        </div>

        <div v-if="mailSendPreview.preview.arrangement_id" class="mail-send-preview-content">
          <label>邮件标题</label>
          <el-input
            v-model="mailSendPreview.preview.subject"
            maxlength="500"
            show-word-limit
            :disabled="mailSendPreviewSending"
          />
          <MailDraftRestoredAlert :sync-status="manuscriptMailDraft.syncStatus.value" :saved-at="manuscriptMailDraft.restoredAt.value" :disabled="mailSendPreviewLoading || mailSendPreviewSending" @reset="resetManuscriptMailContent" />
          <label>邮件正文</label>
          <div class="mail-send-preview-editor">
            <MailBodyEditor
              v-if="mailSendPreviewMode === 'single'"
              ref="mailBodyEditorRef"
              retain-draft-images
              v-model="mailSendPreview.preview.body"
              v-model:html-value="mailSendPreview.preview.body_html"
              :images="mailSendPreview.preview.inline_images"
              min-height="280px"
              @update:images="mailSendPreview.preview.inline_images = $event"
              @uploading-change="mailImageUploading = $event"
            />
            <template v-else>
              <CollapsibleHint><el-alert
                title="请保留正文中的派稿单号，发送时系统会替换为每位译员自己的编号。"
                type="info"
                :closable="false"
                show-icon
              /></CollapsibleHint>
              <el-input
                v-model="mailSendPreview.preview.body"
                type="textarea"
                :rows="10"
                maxlength="20000"
                show-word-limit
                :disabled="mailSendPreviewSending"
              />
              <label>批量正文图片（统一追加到每封邮件末尾）</label>
              <MailBodyEditor
                ref="mailBodyEditorRef"
                retain-draft-images
                v-model:html-value="mailSendPreview.batch_image_html"
                :images="mailSendPreview.batch_inline_images"
                image-only
                min-height="150px"
                @update:images="mailSendPreview.batch_inline_images = $event"
                @uploading-change="mailImageUploading = $event"
              />
            </template>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button :disabled="mailSendPreviewSending" @click="mailSendPreviewDialogVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="mailSendPreviewSending"
          :disabled="mailSendPreviewConfirmDisabled"
          @click="confirmMailPreviewSend"
        >
          {{ mailSendPreviewMode === 'batch' ? '确认批量发送' : '确认发送' }}
        </el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="reassignDialogVisible"
      title="改派译员"
      width="min(920px, calc(100vw - 32px))"
      top="5vh"
      class="long-form-dialog"
      destroy-on-close
      :close-on-click-modal="!reassignSaving"
      :close-on-press-escape="!reassignSaving"
      :show-close="!reassignSaving"
    >
      <el-alert
        title="确认改派后，新译员将获得独立的派稿单号。系统保留原单号和发送记录，不会自动向原译员发送取消通知，请另行联系。"
        type="warning"
        :closable="false"
        show-icon
        class="reassign-tip"
      />
      <AppForm
        ref="reassignFormRef"
        :model="reassignForm"
        :rules="reassignRules"
        label-width="140px"
      >
        <el-descriptions :column="2" border size="small" class="dialog-summary">
          <el-descriptions-item label="项目订单号">{{ reassignDispatch?.order_no_snapshot || '-' }}</el-descriptions-item>
          <el-descriptions-item label="原译员">{{ reassignForm.source_translator_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="原派稿单号"><DispatchOrderLink :assignment="reassignForm.original" /></el-descriptions-item>
        </el-descriptions>
        <el-form-item label="新译员" prop="replacement.translator_id">
          <el-select
            v-model="reassignForm.replacement.translator_id"
            filterable
            style="width: 100%"
            placeholder="请选择接替译员"
            @change="handleReassignTranslatorChange"
          >
            <el-option
              v-for="translator in reassignAvailableTranslators"
              :key="translator.id"
              :value="translator.id"
              :label="`${translator.translator_name} · ${cooperationLabel(translator)} · ${translator.languages || '语种未填'}`"
            />
          </el-select>
        </el-form-item>
        <div v-if="reassignDuplicates.length" class="existing-dispatch" role="status">
          <span>该译员已接到本订单的派稿。请选择其他译员，或打开原派稿继续办理。</span>
          <el-button v-for="hit in reassignDuplicates" :key="hit.line.id" link type="primary"
            @click="openExistingDispatch(hit)">{{ existingDispatchLabel(hit) }}</el-button>
        </div>
        <el-form-item label="改派原因" prop="reason">
          <el-input
            v-model="reassignForm.reason"
            type="textarea"
            :rows="2"
            maxlength="500"
            show-word-limit
            placeholder="请简要说明改派原因"
          />
        </el-form-item>

        <el-divider content-position="left">新译员安排</el-divider>
        <el-form-item label="工作量与结算" required>
          <div class="dialog-word-count-summary">
            <span>{{ assignmentWordSummary(reassignForm.replacement) }}</span>
            <WordCountMatrixPopover
              :model-value="reassignProject?.word_count_matrix || {}"
              :entity-type="matrixEntityType(reassignDispatch || {})"
              :entity-id="matrixEntityId(reassignDispatch || {})"
              local
              :translators="[reassignForm.replacement]"
              title="新译员工作量统计"
              @update:translators="handleReassignMatrixUpdate"
            >
              <template #reference><el-button type="primary" link>调整工作量统计</el-button></template>
            </WordCountMatrixPopover>
          </div>
        </el-form-item>
        <el-row :gutter="16">
          <el-col :xs="24" :sm="8">
            <el-form-item label="结账方式" required>
              <el-input v-model="reassignForm.replacement.settlement_method" maxlength="100" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="8">
            <el-form-item label="计价方式">
              <el-input v-model="reassignForm.replacement.translator_pricing_method" maxlength="100" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="8">
            <el-form-item label="译员总价">
              <el-input-number v-model="reassignForm.replacement.translator_total_price" :min="0" :precision="2" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="译员单价">
          <el-input-number v-model="reassignForm.replacement.translator_unit_price" :min="0" :precision="4" :controls="false" style="width: 100%" />
        </el-form-item>
        <el-form-item label="需翻译部分">
          <el-input v-model="reassignForm.replacement.translation_scope" type="textarea" :rows="2" maxlength="5000" />
        </el-form-item>
        <el-form-item label="派稿文件">
          <ManuscriptFileSelector
            :project-id="reassignDispatch?.translation_project_id"
            :file-name="reassignProject?.file_name || ''"
            :model-value="reassignForm.replacement.selected_files"
            :disabled="!reassignProject?.dispatch_path"
            @update:model-value="updateReassignSelectedFiles"
          />
        </el-form-item>
        <div class="milestone-editor">
          <div class="subsection-header">
            <strong>译员交稿_预定时间</strong>
            <el-button type="primary" link @click="addMilestone(reassignForm.replacement)">增加阶段节点</el-button>
          </div>
          <el-row
            v-for="(milestone, index) in reassignForm.replacement.milestones"
            :key="`reassign-${index}`"
            :gutter="12"
            class="milestone-row"
          >
            <el-col :xs="24" :sm="5">
              <el-select v-model="milestone.milestone_type" :disabled="milestone.milestone_type === 'final'" style="width: 100%">
                <el-option label="阶段" value="phase" />
                <el-option label="全稿" value="final" />
              </el-select>
            </el-col>
            <el-col :xs="24" :sm="6"><el-input v-model="milestone.name" maxlength="100" /></el-col>
            <el-col :xs="24" :sm="11">
              <el-date-picker
                v-model="milestone.planned_at"
                type="datetime"
                value-format="YYYY-MM-DDTHH:mm:ss"
                format="YYYY-MM-DD HH:mm"
                time-format="HH:mm"
                style="width: 100%"
              />
            </el-col>
            <el-col :xs="24" :sm="2">
              <el-button v-if="milestone.milestone_type !== 'final'" type="danger" link @click="removeMilestone(reassignForm.replacement, index)">删除</el-button>
            </el-col>
          </el-row>
        </div>
        <el-form-item label="派稿补充要求">
          <el-input v-model="reassignForm.replacement.remarks" type="textarea" :rows="2" maxlength="5000" />
        </el-form-item>
      </AppForm>
      <template #footer>
        <el-button :disabled="reassignSaving" @click="reassignDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="reassignSaving" :disabled="!!reassignDuplicates.length" @click="saveReassignment">确认改派并预览邮件</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog v-model="settlementDialogVisible" title="补录实际译员工作量与结账信息" width="560px">
      <AppForm :model="settlementForm" label-width="155px">
        <el-form-item label="派稿单号">
          <DispatchOrderLink :assignment="settlementForm.assignment" />
        </el-form-item>
        <el-form-item label="译员">
          <el-input :model-value="settlementForm.translator_name" disabled />
        </el-form-item>
        <el-form-item label="实际译员工作量">
          <div class="dialog-word-count-summary">
            <span>{{ formatWordCountValues(settlementForm.actual) }}</span>
            <WordCountMatrixPopover
              :model-value="settlementForm.word_count_matrix"
              :entity-type="settlementForm.entity_type"
              :entity-id="settlementForm.entity_id"
              :dispatch-id="settlementForm.dispatch_id"
              title="项目与译员工作量统计"
              @saved="handleSettlementMatrixSaved"
            >
              <template #reference><el-button type="primary" link>编辑工作量统计</el-button></template>
            </WordCountMatrixPopover>
          </div>
        </el-form-item>
        <el-form-item label="译员结账方式">
          <el-input
            v-model="settlementForm.settlement_method"
            clearable
            maxlength="100"
            placeholder="请输入结账方式，如：单结、月结"
          />
        </el-form-item>
        <el-form-item label="译员计价方式">
          <el-input
            v-model="settlementForm.translator_pricing_method"
            clearable
            maxlength="100"
            placeholder="如：按字数、按页数、按工作耗时"
          />
        </el-form-item>
        <el-form-item label="译员单价">
          <el-input-number v-model="settlementForm.translator_unit_price" :min="0" :precision="4" :controls="false" style="width: 100%" />
        </el-form-item>
        <el-form-item label="译员总价">
          <el-input-number v-model="settlementForm.translator_total_price" :min="0" :precision="2" :controls="false" style="width: 100%" />
        </el-form-item>
        <el-form-item label="派稿补充要求（发送给译员）">
          <el-input v-model="settlementForm.remarks" type="textarea" :rows="3" maxlength="5000" />
        </el-form-item>
      </AppForm>
      <template #footer>
        <el-button @click="settlementDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="settlementSaving" @click="saveSettlement">保存</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="quickTranslatorDialogVisible"
      title="快捷添加译员"
      width="min(640px, calc(100vw - 32px))"
      top="8vh"
      destroy-on-close
      :close-on-click-modal="!quickTranslatorSaving"
      :close-on-press-escape="!quickTranslatorSaving"
      :show-close="!quickTranslatorSaving"
      @closed="resetQuickTranslatorForm"
    >
      <CollapsibleHint><el-alert
        title="保存后会建立笔译人员档案，并自动加入当前译员列表；更多资料可稍后在人才资源库补充。"
        type="info"
        :closable="false"
        show-icon
        class="quick-translator-tip"
      /></CollapsibleHint>
      <AppForm
        ref="quickTranslatorFormRef"
        :model="quickTranslatorForm"
        :rules="quickTranslatorRules"
        label-width="88px"
      >
        <el-row :gutter="16">
          <el-col :xs="24" :sm="12">
            <el-form-item label="姓名" prop="translator_name">
              <el-input v-model="quickTranslatorForm.translator_name" maxlength="255" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="邮箱" prop="email">
              <el-input v-model="quickTranslatorForm.email" maxlength="320" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="语种" prop="languages">
              <el-input v-model="quickTranslatorForm.languages" maxlength="500" placeholder="如：中英、中日" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="合作形式" prop="cooperation_type">
              <el-select v-model="quickTranslatorForm.cooperation_type" style="width: 100%">
                <el-option label="全职" value="全职" />
                <el-option label="兼职" value="兼职" />
                <el-option label="自由职业" value="自由职业" />
                <el-option label="外包" value="外包" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="翻译方向" prop="direction">
              <el-select v-model="quickTranslatorForm.direction" clearable style="width: 100%">
                <el-option label="中译外" value="中译外" />
                <el-option label="外译中" value="外译中" />
                <el-option label="双向" value="双向" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="联系电话" prop="phone">
              <el-input v-model="quickTranslatorForm.phone" maxlength="100" />
            </el-form-item>
          </el-col>
          <el-col :span="24">
            <el-form-item label="备注" prop="remarks">
              <el-input v-model="quickTranslatorForm.remarks" type="textarea" :rows="2" maxlength="5000" />
            </el-form-item>
          </el-col>
        </el-row>
      </AppForm>
      <template #footer>
        <el-button :disabled="quickTranslatorSaving" @click="quickTranslatorDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="quickTranslatorSaving" @click="saveQuickTranslator">
          保存并选择
        </el-button>
      </template>
    </DraggableFormDialog>

  </div>
</template>

<script setup>
import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'
const resetRememberedFilters = useFilterSessionReset("views/manuscript/ManuscriptArrangements.vue")


import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { matchesSearchFields } from '@/utils/searchMatching'

import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { businessDateTimeInputValue, formatBusinessDateTimeMinute } from '@/utils/dateTime'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute } from 'vue-router'
import {
  cancelManuscriptDispatch,
  confirmManuscriptDispatch,
  createManuscriptDispatch,
  getManuscriptContext,
  getManuscriptDispatchPage,
  getManuscriptMailPreview,
  getManuscriptMailStatus,
  quickCreateManuscriptTranslator,
  reassignManuscriptAssignment,
  sendManuscriptAssignment,
  sendManuscriptDispatch,
  updateManuscriptDispatch,
  updateManuscriptCompletion,
  updateManuscriptMailPaths,
  updateManuscriptSelectedFiles,
  updateManuscriptSettlement
} from '@/api/manuscriptArrangements'
import { hasPermission } from '@/utils/permission'
import WordCountMatrixPopover from '@/components/common/WordCountMatrixPopover.vue'
import DispatchOrderLink from '@/components/common/DispatchOrderLink.vue'
import { refreshDispatchMailNumber } from '@/utils/dispatchOrder'
import { conflictNumber, existingDispatches } from '@/utils/manuscriptDuplicates'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import TableExpandButton from '@/components/common/TableExpandButton.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import MailDraftRestoredAlert from '@/components/common/MailDraftRestoredAlert.vue'
import { useMailDraftCache } from '@/composables/useMailDraftCache'
import MailBodyEditor from '@/components/common/MailBodyEditor.vue'
import ManuscriptFileSelector from './components/ManuscriptFileSelector.vue'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import {
  createEmptyWordCountMatrix,
  createEmptyWordCountValues,
  formatWordCountMatrix,
  formatWordCountValues,
  getWordCountMatrixListSummary,
  normalizeWordCountValues,
  sumWordCountValues
} from '@/utils/wordCountMatrix'
import { createFilterModel, isBlankFilter, isBlankValue, serializeFieldFilters } from '@/utils/listFieldFilters'

const route = useRoute()
const loading = ref(false)
const contextLoading = ref(false)
const recordsLoading = ref(false)
const saving = ref(false)
const settlementSaving = ref(false)
const reassignSaving = ref(false)
const completionRemarksSavingId = ref('')
const completionRemarkDrafts = reactive({})
const sendingId = ref('')
const sendingBatchId = ref('')
const withdrawingBatchId = ref('')
const activeProjects = ref([])
const workbenchPageSize = ref(10)
const projectPage = ref(1)
const translatorPage = ref(1)
const pagedProjects = computed(() => {
  const start = (projectPage.value - 1) * workbenchPageSize.value
  return activeProjects.value.slice(start, start + workbenchPageSize.value)
})
const projectRowIndex = (index) => (projectPage.value - 1) * workbenchPageSize.value + index + 1
watch(activeProjects, () => { projectPage.value = 1 })
const translators = ref([])
const dispatches = ref([])
const workbenchDispatches = ref([])
const knownDispatches = computed(() => [...new Map(
  [...workbenchDispatches.value, ...dispatches.value].map(item => [item.id, item])
).values()])
const dispatchPage = ref(1)
const dispatchTotal = ref(0)
const dispatchPageSize = ref(10)
const pagedDispatches = computed(() => dispatches.value)
const dispatchTableRef = ref(null)
const expandedDispatchIds = ref(new Set())
const expandedDispatchRowKeys = computed(() => [...expandedDispatchIds.value])
const selectedDispatchId = ref('')
let projectSelectionRequestId = 0
const selectedProject = ref(null)
const projectKeyword = ref('')
useFilterSession("views/manuscript/ManuscriptArrangements.vue", { projectKeyword })

const dispatchKeyword = ref('')
useFilterSession("views/manuscript/ManuscriptArrangements.vue", { dispatchKeyword })

const dispatchDialogVisible = ref(false)
const dispatchFormRef = ref(null)
const dispatchEditorBodyRef = ref(null)
const {
  fieldSearchRef: dispatchFieldSearchRef,
  fieldSearchKeyword: dispatchFieldSearchKeyword,
  fetchFieldSuggestions: fetchDispatchFieldSuggestions,
  locateDialogField: locateDispatchField,
  locateDialogFieldByLabel: locateDispatchFieldByLabel,
  clearFieldSearch: clearDispatchFieldSearch,
} = useDialogFieldSearch(dispatchEditorBodyRef)
const settlementDialogVisible = ref(false)
const reassignDialogVisible = ref(false)
const selectedTranslatorIds = ref([])
const activeArrangementTranslatorId = ref('')
const workbenchStage = ref('arrange')
const workspaceTranslatorTableRef = ref(null)
const workspaceSelectedTranslators = ref([])
const translatorKeyword = ref('')
useFilterSession("views/manuscript/ManuscriptArrangements.vue", { translatorKeyword })

const translatorTab = ref('all')
const projectAssistantOptionMap = ref(new Map())
const dispatchCreatorOptionMap = ref(new Map())
const projectAssistantOptions = computed(() => [...projectAssistantOptionMap.value.values()])
const dispatchCreatorOptions = computed(() => [...dispatchCreatorOptionMap.value.values()])
const projectFilterFields = [
  { key: 'orderNo', apiKey: 'order_no', label: '订单号', type: 'text' },
  { key: 'projectSummary', apiKey: 'project_summary', label: '项目/客户', type: 'text' },
  { key: 'projectAssistantId', apiKey: 'project_assistant_id', label: '项目助理', type: 'select', options: () => projectAssistantOptions.value },
  { key: 'languagePair', apiKey: 'language_pair', label: '语种', type: 'text' },
  { key: 'customerDeadlineTime', apiKey: 'customer_deadline_time', label: '客户交稿时间', type: 'date-range', wide: true },
  { key: 'projectStatus', apiKey: 'project_status', label: '项目状态', type: 'select', options: () => Object.entries(PROJECT_STATUS_LABELS).map(([value, label]) => ({ value, label })) },
]
const projectFilterModel = reactive(createFilterModel(projectFilterFields))
useFilterSession("views/manuscript/ManuscriptArrangements.vue", { projectFilterModel })

const projectHeaderFilter = (key) => projectFilterFields.find((item) => item.key === key)
const translatorFilterFields = [
  { key: 'translatorCode', label: '编号', type: 'text' },
  { key: 'translatorName', label: '译员', type: 'text' },
  { key: 'cooperationType', label: '合作形式', type: 'select', options: ['全职', '兼职', '自由职业', '外包'] },
  { key: 'availableTimeSlot', label: '可用时间', type: 'text' },
  { key: 'languageCapability', label: '语种/能力', type: 'text' },
  { key: 'status', label: '状态', type: 'select', options: [{ value: 'active', label: '活跃' }, { value: 'standby', label: '备用' }, { value: 'inactive', label: '停用' }] },
  { key: 'remarks', label: '备注', type: 'text' },
]
const translatorFilterModel = reactive(createFilterModel(translatorFilterFields))
useFilterSession("views/manuscript/ManuscriptArrangements.vue", { translatorFilterModel })

const translatorHeaderFilter = (key) => translatorFilterFields.find((item) => item.key === key)
const dispatchFilterFields = [
  { key: 'orderNo', apiKey: 'order_no', label: '项目订单号', type: 'text' },
  { key: 'dispatchOrderNo', apiKey: 'dispatch_order_no', label: '派稿单号', type: 'text' },
  { key: 'status', label: '批次状态', type: 'select', options: [{ value: 'draft', label: '草稿' }, { value: 'ready', label: '已确认' }, { value: 'partially_sent', label: '部分发送' }, { value: 'sent', label: '已发送' }, { value: 'cancelled', label: '已取消' }] },
  { key: 'projectName', apiKey: 'project_name', label: '项目', type: 'text' },
  { key: 'translatorName', apiKey: 'translator_name', label: '译员', type: 'text' },
  { key: 'deliveryStatus', apiKey: 'delivery_status', label: '邮件投递', type: 'select', options: [{ value: 'draft', label: '草稿' }, { value: 'ready', label: '待发送' }, { value: 'sent', label: '已发送' }, { value: 'failed', label: '发送失败' }, { value: 'cancelled', label: '已取消' }] },
  { key: 'completionStatus', apiKey: 'completion_status', label: '任务完成情况', type: 'select', options: [{ value: 'completed', label: '已填写' }, { value: 'pending', label: '未填写' }] },
  { key: 'completionRemarks', apiKey: 'completion_remarks', label: '任务完成情况关键词', type: 'text', allowEmpty: false },
  { key: 'createdBy', apiKey: 'created_by', label: '实际安排人', type: 'select', options: () => dispatchCreatorOptions.value },
  { key: 'createdAt', apiKey: 'created_at', label: '创建时间', type: 'date-range', wide: true },
]
const dispatchFilterModel = reactive(createFilterModel(dispatchFilterFields))
useFilterSession("views/manuscript/ManuscriptArrangements.vue", { dispatchFilterModel })

const dispatchCompletionGroupFilter = {
  key: 'completionStatusGroup',
  label: '任务完成情况',
  type: 'group',
  headerWidth: 340,
  fields: [
    { ...dispatchFilterFields.find((item) => item.key === 'completionStatus'), groupLabel: '填写状态' },
    { ...dispatchFilterFields.find((item) => item.key === 'completionRemarks'), groupLabel: '关键词筛选', placeholder: '输入任务完成情况关键词' },
  ],
}
const dispatchHeaderFilter = (key) => key === 'completionStatus'
  ? dispatchCompletionGroupFilter
  : dispatchFilterFields.find((item) => item.key === key)
const updateProjectFilter = (key, value) => { projectFilterModel[key] = value }
const updateTranslatorFilter = (key, value) => { translatorFilterModel[key] = value }
const updateDispatchFilter = (key, value) => { dispatchFilterModel[key] = value }
const showTranslatorCode = ref(false)
const quickTranslatorDialogVisible = ref(false)
const quickTranslatorSaving = ref(false)
const quickTranslatorFormRef = ref(null)
const createDefaultQuickTranslatorForm = () => ({
  translator_name: '',
  email: '',
  languages: selectedProject.value?.language_pair || '',
  cooperation_type: '兼职',
  direction: '',
  phone: '',
  remarks: ''
})
const quickTranslatorForm = reactive(createDefaultQuickTranslatorForm())
const quickTranslatorRules = {
  translator_name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  email: [
    { required: true, message: '请输入邮箱', trigger: 'blur' },
    { type: 'email', message: '请输入正确的邮箱格式', trigger: ['blur', 'change'] }
  ],
  languages: [{ required: true, message: '请输入语种', trigger: 'blur' }],
  cooperation_type: [{ required: true, message: '请选择合作形式', trigger: 'change' }]
}
const manuscriptLayoutUserKey = localStorage.getItem('user_id') || localStorage.getItem('user_name') || 'anonymous'
const projectPanelStorageKey = `manuscript_project_panel_collapsed:${manuscriptLayoutUserKey}`
const projectPanelCollapsed = ref(false)
const recordsPanelCollapsed = ref(true)
try {
  projectPanelCollapsed.value = localStorage.getItem(projectPanelStorageKey) === '1'
} catch {}

const projectPanelSubtitle = computed(() => {
  if (!projectPanelCollapsed.value) return '选择需要安排译员的母订单或子订单'
  if (selectedProject.value) {
    const name = selectedProject.value.sub_project_name || selectedProject.value.project_name
    return `当前：${selectedProject.value.order_no} · ${name}`
  }
  return `${activeProjects.value.length} 个可安排项目，点击展开选择`
})

function toggleProjectPanel() {
  projectPanelCollapsed.value = !projectPanelCollapsed.value
  try {
    localStorage.setItem(projectPanelStorageKey, projectPanelCollapsed.value ? '1' : '0')
  } catch {}
}

const canWrite = computed(() => hasPermission('projects:write'))
const creatingNewBatch = ref(false)
const SEARCH_DEBOUNCE_MS = 400
const DEFAULT_SETTLEMENT_METHOD = '次月结'
let projectSearchTimer = null
let dispatchSearchTimer = null
let contextRequestId = 0
let dispatchRequestId = 0
let contextController = null
let dispatchController = null
const canManageSelectedProject = computed(() => (
  canWrite.value && Boolean(selectedProject.value?.can_manage_manuscript)
))
const inlineSettlement = ref([])
const inlineSavingId = ref('')

const canManageDispatch = (dispatch) => (
  canWrite.value && Boolean(dispatch?.can_manage_manuscript)
)

function ensureCanManage(target = selectedProject.value) {
  if (!canWrite.value) {
    ElMessage.warning('当前账号没有项目写入权限')
    return false
  }
  if (!target?.can_manage_manuscript) {
    ElMessage.warning(
      target?.manuscript_access_reason || '当前账号不能操作该项目的稿件安排'
    )
    return false
  }
  return true
}

function activeDispatchFor(project) {
  const target = projectIdentity(project)
  const items = knownDispatches.value.filter(
    (item) => projectIdentity(item) === target && item.status !== 'cancelled'
  )
  return items.find((item) => item.status === 'draft') || items[0] || null
}

const selectedProjectDispatch = computed(() => {
  if (creatingNewBatch.value) return null
  if (!selectedProject.value) return null
  const selectedIdentity = projectIdentity(selectedProject.value)
  const selectedDispatch = selectedDispatchId.value
    ? knownDispatches.value.find(
        (item) => item.id === selectedDispatchId.value
          && projectIdentity(item) === selectedIdentity
      )
    : null
  return selectedDispatch || activeDispatchFor(selectedProject.value)
})

const selectedProjectCancelledDispatch = computed(() => {
  if (!selectedProject.value) return null
  const target = projectIdentity(selectedProject.value)
  return (
    knownDispatches.value.find(
      (item) => projectIdentity(item) === target && item.status === 'cancelled'
    ) || null
  )
})

const workbenchReadonly = computed(
  () => Boolean(selectedProjectDispatch.value && selectedProjectDispatch.value.status !== 'draft')
)

const activeWorkbenchAssignment = computed(() => {
  const activeId = activeArrangementTranslatorId.value
  return (
    dispatchForm.arrangements.find((item) => item.translator_id === activeId) ||
    dispatchForm.arrangements[0] ||
    null
  )
})

const activeWorkbenchTranslator = computed(() =>
  translatorById(activeWorkbenchAssignment.value?.translator_id)
)

const activeExistingArrangement = computed(() => {
  const translatorId = activeWorkbenchAssignment.value?.translator_id
  if (!translatorId || !selectedProjectDispatch.value) return null
  return (
    selectedProjectDispatch.value.arrangements?.find(
      (item) => item.translator_id === translatorId && item.status !== 'cancelled'
    ) || null
  )
})

const mailStageVisible = computed(
  () => Boolean(
    selectedProjectDispatch.value
    && ['ready', 'partially_sent', 'sent'].includes(selectedProjectDispatch.value.status)
  )
)
const mailPreviewLoading = ref(false)
const mailPreviewError = ref('')
const mailPathsSaving = ref(false)
const mailPathsDirty = ref(false)
const mailPathsDispatchId = ref('')
const selectedFilesSavingId = ref('')
const selectedFilesDirtyIds = ref(new Set())
const mailPreviewSelectedFilesDirty = ref(false)
const mailSendPreviewDialogVisible = ref(false)
const mailSendPreviewLoading = ref(false)
const mailSendPreviewSending = ref(false)
const mailSendPreviewError = ref('')
const mailSendPreviewMode = ref('single')
const mailBatchOriginalSubject = ref('')
const mailBatchOriginalBody = ref('')
const mailBodyEditorRef = ref(null)
const mailImageUploading = ref(false)
const MAX_MAIL_ATTACHMENT_BYTES = 50 * 1024 * 1024
const mailAttachmentFile = ref(null)
const mailAttachmentList = ref([])
const mailPreview = reactive({
  arrangement_id: '',
  recipient_email: '',
  subject: '',
  body: '',
  body_html: '',
  inline_images: [],
  dispatch_path: '',
  reference_file_path_one: ''
})
const mailPathForm = reactive({
  dispatch_path: '',
  reference_file_path_one: ''
})
const mailSendPreview = reactive({
  dispatch: null,
  assignment: null,
  batch_image_html: '',
  batch_inline_images: [],
  preview: {
    arrangement_id: '',
    recipient_email: '',
    subject: '',
    body: '',
    body_html: '',
    inline_images: [],
    dispatch_path: '',
    reference_file_path_one: ''
  }
})
let mailPreviewRequestId = 0
let mailSendPreviewRequestId = 0

const mailSendPreviewBatchCount = computed(() => {
  const dispatch = mailSendPreview.dispatch
  if (!dispatch) return 0
  return activeAssignments(dispatch).filter((item) => item.status !== 'sent').length
})

const activeSelectedFilesDirty = computed(() => {
  const arrangementId = activeExistingArrangement.value?.id
  return Boolean(arrangementId && selectedFilesDirtyIds.value.has(arrangementId))
})

const hasUnsavedSelectedFiles = computed(() => selectedFilesDirtyIds.value.size > 0)

const mailSendPreviewConfirmDisabled = computed(() => {
  const preview = mailSendPreview.preview
  const selectionReady = mailSendPreviewMode.value === 'batch'
    ? allPendingAssignmentsHaveSelectedFiles(mailSendPreview.dispatch)
    : hasSelectedDispatchFiles(mailSendPreview.assignment)
  return Boolean(
    mailSendPreviewLoading.value
    || mailSendPreviewSending.value
    || mailImageUploading.value
    || mailSendPreviewError.value
    || !preview.arrangement_id
    || !preview.recipient_email
    || !preview.subject.trim()
    || !preview.dispatch_path
    || mailPreviewSelectedFilesDirty.value
    || !selectionReady
  )
})

function clearMailPreview() {
  Object.assign(mailPreview, {
    arrangement_id: '',
    recipient_email: '',
    subject: '',
    body: '',
    body_html: '',
    inline_images: [],
    dispatch_path: '',
    reference_file_path_one: ''
  })
  mailPreviewError.value = ''
}

function resetMailPathForm() {
  Object.assign(mailPathForm, {
    dispatch_path: '',
    reference_file_path_one: ''
  })
  mailPathsDispatchId.value = ''
  mailPathsDirty.value = false
}

const manuscriptMailDraft = useMailDraftCache()
const manuscriptMailFields = () => mailSendPreviewMode.value === 'batch'
  ? { subject: mailSendPreview.preview.subject, body: mailSendPreview.preview.body,
      batch_image_html: mailSendPreview.batch_image_html, batch_inline_images: mailSendPreview.batch_inline_images }
  : { subject: mailSendPreview.preview.subject, body: mailSendPreview.preview.body,
      body_html: mailSendPreview.preview.body_html, inline_images: mailSendPreview.preview.inline_images }
const applyManuscriptMailFields = fields => {
  const allowed = Object.fromEntries(Object.entries(fields).filter(([key]) => key in manuscriptMailFields()))
  const { batch_image_html, batch_inline_images, ...previewFields } = allowed
  for (const field of ['body', 'body_html']) {
    const assignment = mailSendPreview.assignment
    if (previewFields[field]) previewFields[field] = refreshDispatchMailNumber(
      previewFields[field], assignment?.dispatch_order_no, assignment?.order_no_snapshot, field === 'body_html',
    )
  }
  Object.assign(mailSendPreview.preview, previewFields)
  if (mailSendPreviewMode.value === 'batch') {
    mailSendPreview.batch_image_html = batch_image_html || ''
    mailSendPreview.batch_inline_images = batch_inline_images || []
  }
}
const resetManuscriptMailContent = async () => {
  manuscriptMailDraft.clear()
  mailSendPreview.batch_image_html = ''
  mailSendPreview.batch_inline_images = []
  await openMailPreviewDialog(mailSendPreview.dispatch, mailSendPreview.assignment, mailSendPreviewMode.value)
}
watch(mailSendPreviewDialogVisible, value => { if (!value) manuscriptMailDraft.pause() }, { flush: 'sync' })

function clearMailSendPreview() {
  manuscriptMailDraft.pause()
  mailSendPreviewRequestId += 1
  mailSendPreviewLoading.value = false
  mailSendPreviewError.value = ''
  mailSendPreviewMode.value = 'single'
  mailBatchOriginalSubject.value = ''
  mailBatchOriginalBody.value = ''
  mailSendPreview.dispatch = null
  mailSendPreview.assignment = null
  mailPreviewSelectedFilesDirty.value = false
  mailAttachmentFile.value = null
  mailAttachmentList.value = []
  mailSendPreview.batch_image_html = ''
  mailSendPreview.batch_inline_images = []
  Object.assign(mailSendPreview.preview, {
    arrangement_id: '',
    recipient_email: '',
    subject: '',
    body: '',
    body_html: '',
    inline_images: [],
    dispatch_path: '',
    reference_file_path_one: ''
  })
}

function handleMailAttachmentChange(uploadFile) {
  const rawFile = uploadFile?.raw
  if (!rawFile) {
    mailAttachmentFile.value = null
    return
  }
  if (rawFile.size > MAX_MAIL_ATTACHMENT_BYTES) {
    mailAttachmentFile.value = null
    mailAttachmentList.value = []
    ElMessage.error('上传文件不能超过 50MB')
    return
  }
  if (rawFile.size === 0) {
    mailAttachmentFile.value = null
    mailAttachmentList.value = []
    ElMessage.error('不能上传空文件')
    return
  }
  mailAttachmentFile.value = rawFile
}

function handleMailAttachmentRemove() {
  mailAttachmentFile.value = null
}

function handleMailAttachmentExceed() {
  ElMessage.warning('每次发送只能上传一个附件，请先移除已选文件')
}

async function openMailPreviewDialog(dispatch, assignment, mode = 'single') {
  if (!ensureCanManage(dispatch)) return
  if (!mailStatus.configured) {
    ElMessage.error(mailStatus.detail || '邮件服务尚未配置')
    return
  }
  if (
    mailPathsDirty.value
    && selectedProjectDispatch.value?.id === dispatch?.id
  ) {
    ElMessage.warning('发送路径已修改，请先保存发送路径')
    return
  }
  if (!dispatch?.id || !assignment?.id) {
    ElMessage.warning('未找到可预览的待发送邮件')
    return
  }

  manuscriptMailDraft.pause()
  const requestId = ++mailSendPreviewRequestId
  mailSendPreviewMode.value = mode
  mailSendPreview.dispatch = dispatch
  mailSendPreview.assignment = {
    ...assignment,
    selected_files: (assignment.selected_files || []).map((file) => ({
      relative_path: file.relative_path
    }))
  }
  mailPreviewSelectedFilesDirty.value = false
  mailSendPreviewError.value = ''
  mailSendPreviewLoading.value = true
  mailSendPreviewDialogVisible.value = true
  try {
    const preview = await getManuscriptMailPreview(dispatch.id, assignment.id)
    if (requestId !== mailSendPreviewRequestId) return
    if (preview?.dispatch_order_no) mailSendPreview.assignment.dispatch_order_no = preview.dispatch_order_no
    Object.assign(mailSendPreview.preview, preview || {})
    mailBatchOriginalSubject.value = mode === 'batch' ? (preview?.subject || '') : ''
    mailBatchOriginalBody.value = mode === 'batch' ? (preview?.body || '') : ''
    const draftKey = mode === 'batch' ? `manuscript:batch:${dispatch.id}` : `manuscript:assignment:${assignment.id}`
    const draft = manuscriptMailDraft.track(draftKey, manuscriptMailFields, manuscriptMailFields(), applyManuscriptMailFields)
    if (draft) applyManuscriptMailFields(draft.fields)
  } catch (error) {
    if (requestId !== mailSendPreviewRequestId) return
    mailSendPreviewError.value = error.detail || '加载邮件预览失败'
  } finally {
    if (requestId === mailSendPreviewRequestId) {
      mailSendPreviewLoading.value = false
    }
  }
}

function openBatchMailPreviewDialog(dispatch) {
  const assignment = activeAssignments(dispatch).find(
    (item) => item.status !== 'sent'
  )
  if (!assignment) {
    ElMessage.info('该批次没有待发送邮件')
    return
  }
  openMailPreviewDialog(dispatch, assignment, 'batch')
}

async function confirmMailPreviewSend() {
  const dispatch = mailSendPreview.dispatch
  const assignment = mailSendPreview.assignment
  if (!dispatch || !assignment || mailSendPreviewConfirmDisabled.value) return

  mailSendPreviewSending.value = true
  try {
    const sent = mailSendPreviewMode.value === 'batch'
      ? await sendBatch(dispatch)
      : await sendAssignment(dispatch, assignment)
    if (sent) mailSendPreviewDialogVisible.value = false
  } finally {
    mailSendPreviewSending.value = false
  }
}

async function loadActiveMailPreview() {
  const requestId = ++mailPreviewRequestId
  const dispatchId = selectedProjectDispatch.value?.id
  const arrangementId = activeExistingArrangement.value?.id
  if (!mailStageVisible.value || !dispatchId || !arrangementId) {
    clearMailPreview()
    resetMailPathForm()
    mailPreviewLoading.value = false
    return
  }

  mailPreviewLoading.value = true
  mailPreviewError.value = ''
  try {
    const response = await getManuscriptMailPreview(dispatchId, arrangementId)
    if (requestId !== mailPreviewRequestId) return
    Object.assign(mailPreview, response || {})
    if (mailPathsDispatchId.value !== dispatchId || !mailPathsDirty.value) {
      Object.assign(mailPathForm, {
        dispatch_path: response?.dispatch_path || '',
        reference_file_path_one: response?.reference_file_path_one || ''
      })
      mailPathsDispatchId.value = dispatchId
      mailPathsDirty.value = false
    }
  } catch (error) {
    if (requestId !== mailPreviewRequestId) return
    clearMailPreview()
    mailPreviewError.value = error.detail || '加载邮件预览失败'
  } finally {
    if (requestId === mailPreviewRequestId) {
      mailPreviewLoading.value = false
    }
  }
}

async function saveMailPaths() {
  const dispatchId = selectedProjectDispatch.value?.id
  if (!dispatchId) return
  if (!ensureCanManage(selectedProjectDispatch.value)) return
  if (mailPathsSaving.value) return
  mailPathsSaving.value = true
  try {
    const saved = await updateManuscriptMailPaths(dispatchId, {
      dispatch_path: mailPathForm.dispatch_path.trim() || null,
      reference_file_path_one: mailPathForm.reference_file_path_one.trim() || null
    })
    const identity = projectIdentity(selectedProject.value)
    const freshValues = {
      dispatch_path: saved?.dispatch_path || '',
      reference_file_path_one: saved?.reference_file_path_one || ''
    }
    const contextProject = activeProjects.value.find(
      (item) => projectIdentity(item) === identity
    )
    if (contextProject) Object.assign(contextProject, freshValues)
    if (selectedProject.value) Object.assign(selectedProject.value, freshValues)
    mailPathsDirty.value = false
    await loadActiveMailPreview()
    ElMessage.success('发送路径已保存，并同步到项目详情')
  } catch (error) {
    ElMessage.error(error.detail || '保存发送路径失败')
  } finally {
    mailPathsSaving.value = false
  }
}

function buildInlineSettlement(dispatch) {
  if (!dispatch) return []
  return (dispatch.arrangements || []).map((item) => ({
    id: item.id,
    status: item.status,
    translator_name_snapshot: item.translator_name_snapshot,
    cooperation_type_snapshot: item.cooperation_type_snapshot,
    planned: normalizeWordCountValues(item.planned),
    actual: normalizeWordCountValues(item.actual),
    translation_scope: item.translation_scope,
    milestones: item.milestones || [],
    settlement_method: settlementInputValue(item),
    custom_settlement_method: item.custom_settlement_method || '',
    translator_pricing_method: item.translator_pricing_method || '',
    translator_unit_price:
      item.translator_unit_price === null ? null : Number(item.translator_unit_price),
    translator_total_price:
      item.translator_total_price === null ? null : Number(item.translator_total_price)
  }))
}

watch(
  selectedProjectDispatch,
  (dispatch) => {
    inlineSettlement.value = buildInlineSettlement(dispatch)
  },
  { immediate: true }
)

async function saveInlineSettlement(row) {
  const dispatch = selectedProjectDispatch.value
  if (!dispatch) return
  if (!ensureCanManage(dispatch)) return
  inlineSavingId.value = row.id
  try {
    await updateManuscriptSettlement(dispatch.id, row.id, {
      settlement_method: String(row.settlement_method || '').trim() || null,
      custom_settlement_method: null,
      translator_pricing_method: String(row.translator_pricing_method || '').trim() || null,
      translator_unit_price: row.translator_unit_price,
      translator_total_price: row.translator_total_price
    })
    ElMessage.success('结算信息已保存')
    await loadDispatches()
  } catch (error) {
    ElMessage.error(error.detail || '保存结算信息失败')
  } finally {
    inlineSavingId.value = ''
  }
}

const mailStatus = reactive({
  mode: 'disabled',
  configured: false,
  detail: '正在读取邮件配置',
  test_recipient_masked: null
})

const dispatchForm = reactive({
  id: '',
  file_name: '',
  remarks: '',
  arrangements: [],
  updated_at: null
})

watch(
  [
    () => mailStageVisible.value,
    () => selectedProjectDispatch.value?.id,
    () => activeExistingArrangement.value?.id
  ],
  loadActiveMailPreview,
  { immediate: true }
)

const reassignFormRef = ref(null)
const createEmptyReassignForm = () => ({
  original: null,
  dispatch_id: '',
  arrangement_id: '',
  expected_updated_at: '',
  source_translator_id: '',
  source_translator_name: '',
  reason: '',
  replacement: {
    translator_id: '',
    translator_name: '',
    planned: createEmptyWordCountValues(),
    actual: createEmptyWordCountValues(),
    translation_scope: '',
    settlement_method: DEFAULT_SETTLEMENT_METHOD,
    custom_settlement_method: '',
    translator_pricing_method: '',
    translator_unit_price: null,
    translator_total_price: null,
    email_subject: '',
    email_body: '',
    remarks: '',
    file_selection_mode: 'selected',
    selected_files: [],
    milestones: []
  }
})
const reassignForm = reactive(createEmptyReassignForm())
const reassignRules = {
  'replacement.translator_id': [
    { required: true, message: '请选择新译员', trigger: 'change' }
  ],
  reason: [
    { required: true, message: '请填写改派原因', trigger: 'blur' }
  ]
}
const reassignDispatch = computed(() => (
  knownDispatches.value.find((item) => item.id === reassignForm.dispatch_id) || null
))
const reassignProject = computed(() => (
  activeProjects.value.find(
    (item) => projectIdentity(item) === projectIdentity(reassignDispatch.value)
  ) || selectedProject.value
))
const reassignAvailableTranslators = computed(() => {
  const activeIds = new Set(
    (reassignDispatch.value?.arrangements || [])
      .filter((item) => item.status !== 'cancelled' && item.id !== reassignForm.arrangement_id)
      .map((item) => item.translator_id)
  )
  return translators.value.filter(
    (item) => item.id !== reassignForm.source_translator_id && !activeIds.has(item.id)
  )
})

const duplicateDispatches = computed(() => workbenchReadonly.value && !dispatchDialogVisible.value
  ? [] : existingDispatches(selectedProject.value, selectedTranslatorIds.value, knownDispatches.value))
const activeDuplicates = computed(() => duplicateDispatches.value.filter(
  ({ line }) => line.translator_id === activeWorkbenchAssignment.value?.translator_id
))
const reassignDuplicates = computed(() => reassignDialogVisible.value
  ? existingDispatches(reassignDispatch.value, [reassignForm.replacement.translator_id], knownDispatches.value) : [])

function existingDispatchLabel({ line }) {
  return `打开 ${line.dispatch_order_no || '原派稿'} · ${line.translator_name_snapshot}（${assignmentStatusMeta(line.status).label}）`
}

async function openExistingDispatch(hit) {
  try {
    await ElMessageBox.confirm(
      `${existingDispatchLabel(hit)}？切换后会放弃当前未保存的输入，不会发送邮件。`,
      '本订单已安排该译员',
      { type: 'warning', confirmButtonText: '打开原派稿', cancelButtonText: '保留当前输入' }
    )
  } catch { return }
  dispatchDialogVisible.value = false
  reassignDialogVisible.value = false
  if (!knownDispatches.value.some(row => row.id === hit.batch.id)) {
    workbenchDispatches.value.push(hit.batch)
  }
  selectDispatchRecord(hit.batch)
  activeArrangementTranslatorId.value = hit.line.translator_id
}

// 记录有分页，另一个窗口也可能刚完成派稿。仅在服务端拒绝重复操作后按派稿号补查。
async function handleDispatchConflict(error, order) {
  const number = conflictNumber(error.detail)
  if (!number) return false
  try {
    const { items } = await getManuscriptDispatchPage({
      skip: 0, limit: 10,
      field_filters: JSON.stringify({ dispatch_order_no: { op: 'contains', value: number } })
    })
    const [hit] = existingDispatches(order, [], items || [], number)
    if (!hit) return false
    await openExistingDispatch(hit)
    return true
  } catch { return false }
}

const settlementForm = reactive({
  assignment: null,
  dispatch_id: '',
  arrangement_id: '',
  entity_type: 'project',
  entity_id: '',
  translator_name: '',
  actual: createEmptyWordCountValues(),
  word_count_matrix: createEmptyWordCountMatrix(),
  settlement_method: null,
  custom_settlement_method: '',
  translator_pricing_method: '',
  translator_unit_price: null,
  translator_total_price: null,
  remarks: ''
})

const PROJECT_STATUS_LABELS = {
  initial_consultation: '初步咨询',
  pending_confirmation: '待确认',
  confirmed: '已确认',
  organized: '已整理',
  arranged: '已安排',
  translator_assigned: '已排译员',
  sent_to_translator: '已发译员',
  translator_returned: '译员发回',
  special_checked: '已专检',
  typeset: '已排版',
  special_checked_typeset: '已专检排版',
  reviewed: '已审核',
  sent_to_client: '已发客户',
  client_feedback: '客户反馈',
  feedback_sent_to_client: '反馈后发客户',
  cancelled: '已取消',
  partially_cancelled: '已部分取消',
  paused: '已暂停',
  pending: '待确认',
  in_progress: '已确认',
  completed: '已发客户',
  terminated: '已取消'
}
const HIDDEN_MANUSCRIPT_PROJECT_STATUSES = new Set([
  '',
  'pending',
  'pending_confirmation'
])

function canShowInManuscriptArrangements(row) {
  return !HIDDEN_MANUSCRIPT_PROJECT_STATUSES.has(
    String(row?.project_status || '').trim()
  )
}

const mailStatusTagType = computed(() => {
  if (!mailStatus.configured) return 'danger'
  return mailStatus.mode === 'test' ? 'warning' : 'success'
})

const mailStatusLabel = computed(() => {
  if (!mailStatus.configured) return '邮件未配置'
  return mailStatus.mode === 'test' ? '邮件测试模式' : '邮件正式发送'
})

const translatorCounts = computed(() => {
  const counts = {
    total: translators.value.length,
    fullTime: 0,
    partTime: 0,
    other: 0
  }
  for (const row of translators.value) {
    const group = cooperationGroup(row)
    if (group === 'full_time') counts.fullTime += 1
    else if (group === 'part_time') counts.partTime += 1
    else counts.other += 1
  }
  return counts
})

const filteredTranslators = computed(() => {
  const keyword = translatorKeyword.value.trim().toLowerCase()
  return translators.value.filter((row) => {
    if (translatorTab.value !== 'all' && cooperationGroup(row) !== translatorTab.value) {
      return false
    }
    if (keyword && !matchesSearchFields([
      row.translator_name,
      row.translator_code,
      row.languages,
      row.direction,
      row.translation_type
    ], keyword)) return false
    const textMatches = (key, values) => {
      if (isBlankFilter(translatorFilterModel[key])) return values.every(isBlankValue)
      const filterValue = String(translatorFilterModel[key] || '').trim().toLowerCase()
      return !filterValue || matchesSearchFields(values, filterValue)
    }
    if (!textMatches('translatorCode', [row.translator_code])) return false
    if (!textMatches('translatorName', [row.translator_name])) return false
    if (!textMatches('availableTimeSlot', [row.available_time_slot])) return false
    const domains = isBlankFilter(translatorFilterModel.languageCapability) ? row.domain_skills : formatDomains(row.domain_skills)
    if (!textMatches('languageCapability', [row.languages, row.direction, row.translation_type, domains])) return false
    if (!textMatches('remarks', [row.remarks, row.schedule_remarks])) return false
    if (isBlankFilter(translatorFilterModel.cooperationType) ? !isBlankValue(row.cooperation_type)
      : translatorFilterModel.cooperationType.length && !translatorFilterModel.cooperationType.includes(cooperationGroup(row))) return false
    if (isBlankFilter(translatorFilterModel.status) ? !isBlankValue(row.status)
      : translatorFilterModel.status.length && !translatorFilterModel.status.includes(String(row.status || 'standby'))) return false
    return true
  })
})

const pagedTranslators = computed(() => {
  const start = (translatorPage.value - 1) * workbenchPageSize.value
  return filteredTranslators.value.slice(start, start + workbenchPageSize.value)
})
watch(filteredTranslators, () => { translatorPage.value = 1 })

const workspaceSelectedTranslatorSummary = computed(() =>
  workspaceSelectedTranslators.value
    .map((item) => `${item.translator_name}（${cooperationLabel(item)}）`)
    .join('、')
)

const plannedWordTotals = computed(() =>
  sumWordCountValues(dispatchForm.arrangements.map((item) => item.planned))
)

const wordDifferenceMessage = computed(() => {
  const estimate = selectedProject.value?.word_count_matrix?.translator_estimate
  return `译员预定合计：${formatWordCountValues(plannedWordTotals.value)}；项目预估：${formatWordCountValues(estimate)}。各计量口径分别汇总。`
})

const wordDifferenceType = computed(() => 'info')

function preferredEmail(row) {
  return String(row?.email1 || row?.email2 || row?.recipient_email || '').trim()
}

function cooperationValue(row) {
  return String(row?.cooperation_type ?? row?.cooperation_type_snapshot ?? '').trim()
}

function cooperationLabel(row) {
  const value = cooperationValue(row).toLowerCase()
  if (['全职', '全职译员', 'full_time', 'full-time', 'full time'].includes(value)) return '全职'
  if (['兼职', '兼职译员', 'part_time', 'part-time', 'part time'].includes(value)) return '兼职'
  return cooperationValue(row) || '未分类'
}

function cooperationGroup(row) {
  const value = cooperationValue(row).toLowerCase()
  if (['全职', '全职译员', 'full_time', 'full-time', 'full time'].includes(value)) {
    return 'full_time'
  }
  if (['兼职', '兼职译员', 'part_time', 'part-time', 'part time'].includes(value)) {
    return 'part_time'
  }
  return 'other'
}

function formatDomains(skills) {
  if (!Array.isArray(skills) || !skills.length) return '暂无领域标签'
  return skills
    .map((item) => (typeof item === 'string' ? item : item?.domain))
    .filter(Boolean)
    .slice(0, 3)
    .join('、') || '暂无领域标签'
}

function handleWorkspaceTranslatorSelection(selection) {
  workspaceSelectedTranslators.value = selection
  if (!selectedProject.value || workbenchReadonly.value || !canManageSelectedProject.value) return
  selectedTranslatorIds.value = selection.map((item) => item.id)
  syncSelectedTranslators(selectedTranslatorIds.value)
  if (
    !dispatchForm.arrangements.some(
      (item) => item.translator_id === activeArrangementTranslatorId.value
    )
  ) {
    activeArrangementTranslatorId.value =
      dispatchForm.arrangements[0]?.translator_id || ''
  }
}

function handleTranslatorRowClick(row, column) {
  if (!row || column?.type === 'selection') return

  const isSelected = workspaceSelectedTranslators.value.some(
    (item) => item.id === row.id
  )
  workspaceTranslatorTableRef.value?.toggleRowSelection(row, !isSelected)

  if (
    !isSelected
    && dispatchForm.arrangements.some((item) => item.translator_id === row.id)
  ) {
    activeArrangementTranslatorId.value = row.id
  }
}

function resetQuickTranslatorForm() {
  Object.assign(quickTranslatorForm, createDefaultQuickTranslatorForm())
  quickTranslatorFormRef.value?.clearValidate()
}

function openQuickTranslatorDialog() {
  resetQuickTranslatorForm()
  quickTranslatorDialogVisible.value = true
}

async function saveQuickTranslator() {
  if (!quickTranslatorFormRef.value) return
  try {
    await quickTranslatorFormRef.value.validate()
  } catch {
    return
  }

  if (quickTranslatorSaving.value) return

  quickTranslatorSaving.value = true
  try {
    const created = await quickCreateManuscriptTranslator({
      translator_name: quickTranslatorForm.translator_name.trim(),
      email: quickTranslatorForm.email.trim(),
      languages: quickTranslatorForm.languages.trim(),
      cooperation_type: quickTranslatorForm.cooperation_type,
      direction: quickTranslatorForm.direction || null,
      phone: quickTranslatorForm.phone.trim() || null,
      remarks: quickTranslatorForm.remarks.trim() || null
    })
    translators.value = [created, ...translators.value.filter((item) => item.id !== created.id)]
    translatorKeyword.value = ''
    translatorTab.value = 'all'
    quickTranslatorDialogVisible.value = false
    await nextTick()
    workspaceTranslatorTableRef.value?.toggleRowSelection(created, true)
    ElMessage.success(`已添加并选择译员“${created.translator_name}”`)
  } catch (error) {
    await quickTranslatorFormRef.value?.applyServerErrors(error)
    ElMessage.error(error?.detail || '快捷添加译员失败')
  } finally {
    quickTranslatorSaving.value = false
  }
}

function settlementInputValue(row) {
  const labels = {
    single: '单结',
    monthly: '月结',
    prepaid: '预付'
  }
  if (row?.settlement_method === 'other') {
    return String(row?.custom_settlement_method || '其他').trim()
  }
  return labels[row?.settlement_method] || String(row?.settlement_method || '').trim()
}

function settlementLabel(row) {
  return settlementInputValue(row) || '未填写'
}

function pricingMethodLabel(row) {
  return String(row?.translator_pricing_method || '').trim() || '未填写'
}

function dispatchStatusMeta(status) {
  const map = {
    draft: { label: '草稿', type: 'info' },
    ready: { label: '已确认', type: 'warning' },
    partially_sent: { label: '部分发送', type: 'primary' },
    sent: { label: '已发送', type: 'success' },
    cancelled: { label: '已取消', type: 'info' }
  }
  return map[status] || { label: status || '未知', type: 'info' }
}

function assignmentStatusMeta(status, assignment = null) {
  if (assignment?.reassigned_to_arrangement_id) {
    return { label: '已改派', type: 'info' }
  }
  const map = {
    draft: { label: '草稿', type: 'info' },
    ready: { label: '待发送', type: 'warning' },
    sent: { label: '已发送', type: 'success' },
    failed: { label: '发送失败', type: 'danger' },
    cancelled: { label: '已取消', type: 'info' }
  }
  return map[status] || { label: status || '未知', type: 'info' }
}

function projectStatusLabel(status) {
  return PROJECT_STATUS_LABELS[status] || status || '-'
}

function projectStatusType(status) {
  if (['cancelled', 'partially_cancelled', 'terminated'].includes(status)) return 'danger'
  if (['translator_assigned', 'sent_to_translator', 'paused'].includes(status)) return 'warning'
  if (['reviewed', 'sent_to_client', 'client_feedback', 'feedback_sent_to_client', 'completed'].includes(status)) return 'success'
  if (['confirmed', 'organized', 'translator_returned', 'special_checked', 'typeset', 'special_checked_typeset', 'in_progress'].includes(status)) return 'primary'
  return 'info'
}

function formatDateTime(value) {
  return formatBusinessDateTimeMinute(value)
}

function formatInteger(value) {
  if (value === null || value === undefined || value === '') return '-'
  return Number(value).toLocaleString('zh-CN', { maximumFractionDigits: 0 })
}

function formatMoney(value) {
  if (value === null || value === undefined || value === '') return '-'
  return `¥${Number(value).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

function isOverdue(value) {
  if (!value) return false
  const normalized = businessDateTimeInputValue(value)
  const time = normalized ? new Date(normalized.replace(' ', 'T') + '+08:00').getTime() : NaN
  return Number.isFinite(time) && time < Date.now()
}

function projectWordSummary(row) {
  return formatWordCountMatrix(row?.word_count_matrix, { empty: '未填写' })
}

function projectWordCount(row) {
  return projectWordSummary(row)
}

function projectWordListSummary(row) {
  return getWordCountMatrixListSummary(row?.word_count_matrix)
}

function assignmentWordSummary(assignment) {
  if (!assignment) return '未填写'
  return `预定：${formatWordCountValues(assignment.planned)} / 实际：${formatWordCountValues(assignment.actual)}`
}

function assignmentTotalSummary(dispatch, dimension) {
  const totals = sumWordCountValues(
    activeAssignments(dispatch).map((item) => item?.[dimension])
  )
  return formatWordCountValues(totals)
}

function matrixEntityType(row) {
  return row?.entity_type === 'suborder' ? 'suborder' : 'project'
}

function matrixEntityId(row) {
  return matrixEntityType(row) === 'suborder' ? row?.sub_order_id : row?.translation_project_id
}

async function handleWordCountMatrixSaved() {
  const identity = projectIdentity(selectedProject.value)
  const pendingFileName = dispatchForm.file_name
  await Promise.all([loadContext(), loadDispatches()])
  const freshProject = activeProjects.value.find((item) => projectIdentity(item) === identity)
  if (freshProject) selectedProject.value = freshProject
  const freshDispatch = selectedProjectDispatch.value
  if (freshDispatch && dispatchForm.id === freshDispatch.id) {
    hydrateDispatchForm(freshDispatch)
    dispatchForm.file_name = pendingFileName
  }
  await loadActiveMailPreview()
}

async function handleSettlementMatrixSaved(saved) {
  const translator = saved?.translators?.find(
    (item) => item.arrangement_id === settlementForm.arrangement_id
  )
  if (translator) settlementForm.actual = normalizeWordCountValues(translator.actual)
  await handleWordCountMatrixSaved()
}

function projectIdentity(row) {
  return row?.entity_type === 'suborder'
    ? `suborder:${row.sub_order_id}`
    : `project:${row.translation_project_id}`
}

function projectRowClassName({ row }) {
  const classes = []
  if (row.entity_type === 'suborder') classes.push('child-order-row')
  if (selectedProject.value && projectIdentity(row) === projectIdentity(selectedProject.value)) {
    classes.push('selected-row')
  }
  return classes.join(' ')
}

async function selectProject(row) {
  if (!row) return
  const selectionId = ++projectSelectionRequestId
  selectedDispatchId.value = ''
  selectedProject.value = row
  const loaded = await loadDispatches()
  if (selectionId !== projectSelectionRequestId || projectIdentity(selectedProject.value) !== projectIdentity(row)) return
  if (loaded) prepareWorkbenchForProject()
  else selectedProject.value = null
}

function dispatchRowClassName({ row }) {
  return row.id === selectedDispatchId.value ? 'selected-row dispatch-record-row' : 'dispatch-record-row'
}

function selectDispatchRecord(row, _column, event) {
  if (!row) return
  if (event?.target?.closest?.('button, a, input, textarea, select, [role="button"], .assignment-detail-wrap')) {
    return
  }
  ++projectSelectionRequestId
  const matchedProject = activeProjects.value.find(
    (item) => projectIdentity(item) === projectIdentity(row)
  )
  selectedProject.value = matchedProject
    ? {
        ...matchedProject,
        file_name: matchedProject.file_name || row.file_name || ''
      }
    : {
        entity_type: row.entity_type,
        translation_project_id: row.translation_project_id,
        sub_order_id: row.sub_order_id,
        order_no: row.order_no_snapshot,
        project_name: row.project_name_snapshot,
        sub_project_name: row.entity_type === 'suborder' ? row.project_name_snapshot : null,
        file_name: row.file_name || '',
        project_assistant_id: row.project_assistant_id,
        project_assistant_name: row.project_assistant_name,
        can_manage_manuscript: row.can_manage_manuscript,
        manuscript_access_reason: row.manuscript_access_reason
      }
  selectedDispatchId.value = row.id
  creatingNewBatch.value = false
  hydrateDispatchForm(row)
  workbenchStage.value = ['ready', 'partially_sent', 'sent'].includes(row.status)
    ? 'send'
    : 'arrange'
}

function translatorById(id) {
  return translators.value.find((item) => item.id === id)
}

function assignmentTranslatorName(assignment) {
  return translatorById(assignment?.translator_id)?.translator_name
    || assignment?.translator_name_snapshot
    || assignment?.translator_name
    || '译员'
}

function legacyMilestoneName(milestone) {
  const name = milestone?.name?.trim()
  if (milestone?.milestone_type === 'final' && (!name || name === '全稿')) {
    return '译员交稿_全稿预定时间'
  }
  const legacyPhase = name?.match(/^阶段(\d+)$/)
  if (legacyPhase) return `译员交稿_预定时间${legacyPhase[1]}`
  if (!name) {
    return milestone?.milestone_type === 'final'
      ? '译员交稿_全稿预定时间'
      : `译员交稿_预定时间${milestone?.sequence_no || 1}`
  }
  return name
}

function workbenchMilestoneLabel(milestone) {
  const name = legacyMilestoneName(milestone)
  if (milestone?.milestone_type === 'final') return '译员交稿全稿预定时间'
  const phase = name.match(/(?:预定时间|阶段)(\d+)$/)
  return phase ? `译员交稿_预定时间${phase[1]}` : name
}

function defaultMilestones() {
  return [
    { milestone_type: 'phase', name: '译员交稿_预定时间1', sequence_no: 1, planned_at: null },
    { milestone_type: 'phase', name: '译员交稿_预定时间2', sequence_no: 2, planned_at: null },
    { milestone_type: 'phase', name: '译员交稿_预定时间3', sequence_no: 3, planned_at: null },
    { milestone_type: 'final', name: '译员交稿_全稿预定时间', sequence_no: 4, planned_at: null }
  ]
}

function isRequiredMilestone(assignment, milestone) {
  return milestone?.milestone_type === 'final'
}

function normalizeAssignmentMilestones(milestones) {
  const normalized = milestones?.length
    ? milestones.map((milestone) => ({
        milestone_type: milestone.milestone_type,
        name: legacyMilestoneName(milestone),
        sequence_no: milestone.sequence_no,
        planned_at: milestone.planned_at
      })).sort((left, right) => left.sequence_no - right.sequence_no)
    : defaultMilestones()
  if (!normalized.some((milestone) => milestone.milestone_type === 'phase')) {
    normalized.unshift({ ...defaultMilestones()[0] })
  }
  normalized.forEach((milestone, index) => {
    milestone.sequence_no = index + 1
  })
  return normalized
}

function defaultSubject(translator) {
  if (!translator) return ''
  return `信实翻译派发稿件 -- ${translator.translator_name}`
}

function defaultBody(translator) {
  if (!selectedProject.value || !translator) return ''
  const projectName = selectedProject.value.sub_project_name || selectedProject.value.project_name
  return `${translator.translator_name}您好：

现安排您处理以下稿件：
派稿单号：确认后自动生成
项目名称：${projectName}
语种：${selectedProject.value.language_pair || '待确认'}
需翻译部分：待填写
预定译员结算工作量：待确认

请以项目经理提供的稿件文件和最终要求为准。`
}

function createAssignment(translator) {
  return {
    translator_id: translator.id,
    translator_name: translator.translator_name,
    planned: createEmptyWordCountValues(),
    actual: createEmptyWordCountValues(),
    translation_scope: '',
    settlement_method: DEFAULT_SETTLEMENT_METHOD,
    custom_settlement_method: '',
    translator_pricing_method: '',
    translator_unit_price: null,
    translator_total_price: null,
    email_subject: defaultSubject(translator),
    email_body: defaultBody(translator),
    remarks: '',
    file_selection_mode: 'selected',
    selected_files: [],
    milestones: defaultMilestones()
  }
}

function updateSelectedFiles(assignment, files) {
  assignment.file_selection_mode = 'selected'
  assignment.selected_files = files
}

function hasSelectedDispatchFiles(assignment) {
  return assignment?.file_selection_mode === 'selected'
    && Boolean(assignment.selected_files?.length)
}

function allPendingAssignmentsHaveSelectedFiles(dispatch) {
  if (!dispatch) return false
  const pending = activeAssignments(dispatch).filter((item) => item.status !== 'sent')
  return Boolean(pending.length) && pending.every(hasSelectedDispatchFiles)
}

function setSelectedFilesDirty(arrangementId, dirty) {
  if (!arrangementId) return
  const next = new Set(selectedFilesDirtyIds.value)
  if (dirty) next.add(arrangementId)
  else next.delete(arrangementId)
  selectedFilesDirtyIds.value = next
}

function updateSendSelectedFiles(assignment, files) {
  updateSelectedFiles(assignment, files)
  setSelectedFilesDirty(assignment?.id, true)
}

function updatePreviewSelectedFiles(files) {
  if (!mailSendPreview.assignment) return
  mailSendPreview.assignment = {
    ...mailSendPreview.assignment,
    file_selection_mode: 'selected',
    selected_files: files
  }
  mailPreviewSelectedFilesDirty.value = true
}

function applySavedSelectedFiles(saved) {
  if (!saved?.id) return
  const selectedFiles = (saved.selected_files || []).map((file) => ({
    relative_path: file.relative_path
  }))
  for (const dispatch of knownDispatches.value) {
    const arrangement = dispatch.arrangements?.find((item) => item.id === saved.id)
    if (arrangement) Object.assign(arrangement, saved)
  }
  const formAssignment = dispatchForm.arrangements.find((item) => item.id === saved.id)
  if (formAssignment) {
    formAssignment.file_selection_mode = 'selected'
    formAssignment.selected_files = selectedFiles
  }
  if (mailSendPreview.assignment?.id === saved.id) {
    mailSendPreview.assignment = {
      ...mailSendPreview.assignment,
      ...saved,
      selected_files: selectedFiles
    }
  }
  setSelectedFilesDirty(saved.id, false)
}

async function persistSelectedFiles(dispatch, assignment, files) {
  if (!dispatch?.id || !assignment?.id) return null
  if (!files?.length) {
    ElMessage.warning('请至少选择一个派稿文件')
    return null
  }
  selectedFilesSavingId.value = assignment.id
  try {
    const saved = await updateManuscriptSelectedFiles(dispatch.id, assignment.id, {
      selected_files: files.map((file) => ({ relative_path: file.relative_path }))
    })
    applySavedSelectedFiles(saved)
    return saved
  } catch (error) {
    ElMessage.error(error.detail || '保存派稿文件选择失败')
    return null
  } finally {
    selectedFilesSavingId.value = ''
  }
}

async function saveActiveSelectedFiles() {
  if (!ensureCanManage(selectedProjectDispatch.value)) return
  const saved = await persistSelectedFiles(
    selectedProjectDispatch.value,
    activeExistingArrangement.value,
    activeWorkbenchAssignment.value?.selected_files || []
  )
  if (saved) ElMessage.success('当前译员的派稿文件已保存')
}

async function savePreviewSelectedFiles() {
  if (!ensureCanManage(mailSendPreview.dispatch)) return
  const saved = await persistSelectedFiles(
    mailSendPreview.dispatch,
    mailSendPreview.assignment,
    mailSendPreview.assignment?.selected_files || []
  )
  if (saved) {
    mailPreviewSelectedFilesDirty.value = false
    ElMessage.success('当前译员的派稿文件已保存')
  }
}

function selectedFileSummary(assignment) {
  if (assignment?.file_selection_mode !== 'selected') return '历史安排：派稿目录中的全部文件'
  const paths = (assignment?.selected_files || []).map((file) => file.relative_path)
  return paths.length ? paths.join('；') : '尚未选择'
}

function normalizedProjectTranslatorEstimate() {
  return normalizeWordCountValues(
    selectedProject.value?.word_count_matrix?.translator_estimate
      || selectedProject.value?.word_count_matrix?.translatorEstimate
  )
}

function hasWordCountValue(values) {
  return Object.values(normalizeWordCountValues(values)).some((value) => value !== null)
}

function serializedWordCountValues(values) {
  return JSON.stringify(normalizeWordCountValues(values))
}

function applySingleTranslatorEstimateDefault(assignments = dispatchForm.arrangements) {
  if (assignments.length !== 1) return

  const estimate = normalizedProjectTranslatorEstimate()
  if (!hasWordCountValue(estimate)) return

  const assignment = assignments[0]
  const currentSnapshot = serializedWordCountValues(assignment.planned)
  const automaticSnapshot = assignment._projectEstimatePrefillSnapshot

  // 自动值未被改动时，项目预估发生变化也同步刷新；人工填写的内容永不覆盖。
  if (automaticSnapshot && currentSnapshot === automaticSnapshot) {
    assignment.planned = estimate
    assignment._projectEstimatePrefillSnapshot = serializedWordCountValues(estimate)
    return
  }
  if (hasWordCountValue(assignment.planned)) return

  assignment.planned = estimate
  assignment._projectEstimatePrefillSnapshot = serializedWordCountValues(estimate)
}

function revokeUnchangedSingleTranslatorDefaults(assignments) {
  if (assignments.length <= 1) return
  assignments.forEach((assignment) => {
    const automaticSnapshot = assignment._projectEstimatePrefillSnapshot
    if (!automaticSnapshot) return

    // 从单人改为多人时，仅撤回尚未被用户修改过的自动带入值。
    if (serializedWordCountValues(assignment.planned) === automaticSnapshot) {
      assignment.planned = createEmptyWordCountValues()
    }
    delete assignment._projectEstimatePrefillSnapshot
  })
}

function syncSelectedTranslators(ids) {
  const existing = new Map(
    dispatchForm.arrangements.map((item) => [item.translator_id, item])
  )
  const assignments = ids
    .map((id) => {
      if (existing.has(id)) return existing.get(id)
      const translator = translatorById(id)
      return translator ? createAssignment(translator) : null
    })
    .filter(Boolean)
  revokeUnchangedSingleTranslatorDefaults(assignments)
  applySingleTranslatorEstimateDefault(assignments)
  dispatchForm.arrangements = assignments
}

function removeAssignment(translatorId) {
  selectedTranslatorIds.value = selectedTranslatorIds.value.filter((id) => id !== translatorId)
  syncSelectedTranslators(selectedTranslatorIds.value)
}

function addMilestone(assignment) {
  const finalIndex = assignment.milestones.findIndex((item) => item.milestone_type === 'final')
  const insertAt = finalIndex >= 0 ? finalIndex : assignment.milestones.length
  assignment.milestones.splice(insertAt, 0, {
    milestone_type: 'phase',
    name: `译员交稿_预定时间${insertAt + 1}`,
    sequence_no: insertAt + 1,
    planned_at: null
  })
  resequenceMilestones(assignment)
}

function removeMilestone(assignment, index) {
  assignment.milestones.splice(index, 1)
  resequenceMilestones(assignment)
}

function resequenceMilestones(assignment) {
  assignment.milestones.forEach((item, index) => {
    item.sequence_no = index + 1
  })
}

function assignmentDeadlineWarning(assignment) {
  if (!selectedProject.value?.customer_deadline_time) return false
  const final = assignment.milestones.find((item) => item.milestone_type === 'final')
  if (!final?.planned_at) return false
  return new Date(final.planned_at).getTime() > new Date(selectedProject.value.customer_deadline_time).getTime()
}

function activeAssignments(dispatch) {
  return (dispatch.arrangements || []).filter((item) => item.status !== 'cancelled')
}

function dispatchHasSentHistory(dispatch) {
  return (dispatch?.arrangements || []).some((item) => Boolean(item.sent_at))
}

function isDispatchExpanded(row) {
  return expandedDispatchIds.value.has(row.id)
}

function handleDispatchExpandChange(_row, expandedRows) {
  expandedDispatchIds.value = new Set(expandedRows.map((item) => item.id))
}

function toggleDispatchExpansion(row) {
  if (!row.arrangements?.length) return
  dispatchTableRef.value?.toggleRowExpansion(row, !isDispatchExpanded(row))
}

function translatorSummary(dispatch) {
  const names = activeAssignments(dispatch).map((item) => item.translator_name_snapshot)
  return names.length ? names.join('、') : '-'
}

function dispatchDeliverySummary(dispatch) {
  const labels = [...new Set(activeAssignments(dispatch).map((item) => assignmentStatusMeta(item.status, item).label))]
  return labels.length ? labels.join('、') : '-'
}

function pricingMethodSummary(dispatch) {
  const assignments = activeAssignments(dispatch)
  if (!assignments.length) return '-'
  const methods = assignments.map((item) => pricingMethodLabel(item))
  const uniqueMethods = [...new Set(methods)]
  if (uniqueMethods.length === 1) return uniqueMethods[0]
  return assignments
    .map((item) => `${item.translator_name_snapshot || '译员'}：${pricingMethodLabel(item)}`)
    .join('；')
}

function sumField(dispatch, field, nullWhenEmpty = false) {
  const values = activeAssignments(dispatch)
    .map((item) => item[field])
    .filter((value) => value !== null && value !== undefined && value !== '')
  if (!values.length && nullWhenEmpty) return null
  return values.reduce((total, value) => total + Number(value || 0), 0)
}

function resetDispatchForm() {
  clearDispatchFieldSearch()
  selectedFilesDirtyIds.value = new Set()
  Object.assign(dispatchForm, {
    id: '',
    file_name: selectedProject.value?.file_name || '',
    remarks: '',
    arrangements: [],
    updated_at: null
  })
  selectedTranslatorIds.value = []
  activeArrangementTranslatorId.value = ''
  workbenchStage.value = 'arrange'
}

function hydrateDispatchForm(row, { asNew = false } = {}) {
  selectedFilesDirtyIds.value = new Set()
  dispatchForm.id = asNew ? '' : row.id
  dispatchForm.file_name = selectedProject.value?.file_name || ''
  dispatchForm.remarks = row.remarks || ''
  dispatchForm.updated_at = asNew ? null : (row.updated_at || null)
  const sourceArrangements = asNew
    ? (row.arrangements || [])
    : (row.arrangements || []).filter((item) => item.status !== 'cancelled')
  dispatchForm.arrangements = sourceArrangements.map((item) => ({
    id: item.id,
    dispatch_order_no: asNew ? null : item.dispatch_order_no,
    translator_id: item.translator_id,
    translator_name: item.translator_name_snapshot,
    translator_name_snapshot: item.translator_name_snapshot,
    planned: normalizeWordCountValues(item.planned),
    actual: normalizeWordCountValues(item.actual),
    translation_scope: item.translation_scope || '',
    settlement_method: settlementInputValue(item),
    custom_settlement_method: item.custom_settlement_method || '',
    translator_pricing_method: item.translator_pricing_method || '',
    translator_unit_price:
      item.translator_unit_price === null ? null : Number(item.translator_unit_price),
    translator_total_price:
      item.translator_total_price === null ? null : Number(item.translator_total_price),
    email_subject: item.email_subject || '',
    email_body: refreshDispatchMailNumber(
      item.email_body || '', asNew || item.status === 'draft' ? '确认后自动生成' : item.dispatch_order_no, item.order_no_snapshot,
    ),
    remarks: item.remarks || '',
    file_selection_mode:
      item.file_selection_mode === 'selected' || asNew ? 'selected' : 'legacy_all',
    selected_files: (item.selected_files || []).map((file) => ({
      relative_path: file.relative_path
    })),
    milestones: normalizeAssignmentMilestones(item.milestones)
  }))
  selectedTranslatorIds.value = dispatchForm.arrangements.map(
    (item) => item.translator_id
  )
  activeArrangementTranslatorId.value =
    dispatchForm.arrangements[0]?.translator_id || ''
  if (asNew) applySingleTranslatorEstimateDefault()
}

function prepareWorkbenchForProject() {
  creatingNewBatch.value = false
  const existing = selectedProjectDispatch.value
  if (existing) {
    hydrateDispatchForm(existing)
    workbenchStage.value = existing.status === 'draft' ? 'arrange' : 'send'
    return
  }
  const cancelled = selectedProjectCancelledDispatch.value
  if (cancelled) {
    hydrateDispatchForm(cancelled, { asNew: true })
    return
  }
  resetDispatchForm()
  selectedTranslatorIds.value = workspaceSelectedTranslators.value.map(
    (item) => item.id
  )
  syncSelectedTranslators(selectedTranslatorIds.value)
  activeArrangementTranslatorId.value =
    dispatchForm.arrangements[0]?.translator_id || ''
}

function startNewBatch() {
  if (!selectedProject.value) {
    ElMessage.warning('请先选择订单')
    return
  }
  if (!ensureCanManage()) return
  selectedDispatchId.value = ''
  creatingNewBatch.value = true
  resetDispatchForm()
  selectedTranslatorIds.value = workspaceSelectedTranslators.value.map((item) => item.id)
  syncSelectedTranslators(selectedTranslatorIds.value)
  applySingleTranslatorEstimateDefault()
  activeArrangementTranslatorId.value = dispatchForm.arrangements[0]?.translator_id || ''
  workbenchStage.value = 'arrange'
}

function openCreateDialog() {
  if (!selectedProject.value) {
    ElMessage.warning('请先选择订单')
    return
  }
  if (!ensureCanManage()) return
  selectedDispatchId.value = ''
  resetDispatchForm()
  selectedTranslatorIds.value = workspaceSelectedTranslators.value.map((item) => item.id)
  syncSelectedTranslators(selectedTranslatorIds.value)
  activeArrangementTranslatorId.value =
    dispatchForm.arrangements[0]?.translator_id || ''
  dispatchDialogVisible.value = true
}

function editDraft(row) {
  if (!ensureCanManage(row)) return
  ++projectSelectionRequestId
  const matchedProject = activeProjects.value.find(
    (item) => projectIdentity(item) === projectIdentity(row)
  )
  selectedProject.value = matchedProject || {
    entity_type: row.entity_type,
    translation_project_id: row.translation_project_id,
    sub_order_id: row.sub_order_id,
    order_no: row.order_no_snapshot,
    project_name: row.project_name_snapshot
  }
  selectedDispatchId.value = row.id
  hydrateDispatchForm(row)
  dispatchDialogVisible.value = true
}

function reEditCancelled(row, translatorId = '') {
  if (!ensureCanManage(row)) return
  ++projectSelectionRequestId
  const matchedProject = activeProjects.value.find(
    (item) => projectIdentity(item) === projectIdentity(row)
  )
  selectedProject.value = matchedProject || {
    entity_type: row.entity_type,
    translation_project_id: row.translation_project_id,
    sub_order_id: row.sub_order_id,
    order_no: row.order_no_snapshot,
    project_name: row.project_name_snapshot
  }
  selectedDispatchId.value = ''
  // 取消记录保留用于审计；这里只复制参数，新保存时会创建独立草稿。
  hydrateDispatchForm(row, { asNew: true })
  if (
    translatorId &&
    dispatchForm.arrangements.some((item) => item.translator_id === translatorId)
  ) {
    activeArrangementTranslatorId.value = translatorId
  }
  dispatchDialogVisible.value = true
}

function editCancelledInWorkbench(row, translatorId = '') {
  const matchedProject = activeProjects.value.find(
    (item) => projectIdentity(item) === projectIdentity(row)
  )
  selectedProject.value = matchedProject || {
    entity_type: row.entity_type,
    translation_project_id: row.translation_project_id,
    sub_order_id: row.sub_order_id,
    order_no: row.order_no_snapshot,
    project_name: row.project_name_snapshot,
    can_manage_manuscript: row.can_manage_manuscript,
    manuscript_access_reason: row.manuscript_access_reason
  }
  selectedDispatchId.value = ''
  creatingNewBatch.value = true
  hydrateDispatchForm(row, { asNew: true })
  if (
    translatorId &&
    dispatchForm.arrangements.some((item) => item.translator_id === translatorId)
  ) {
    activeArrangementTranslatorId.value = translatorId
  }
  dispatchDialogVisible.value = false
  workbenchStage.value = 'arrange'
}

function validateDispatchForm() {
  if (!selectedProject.value) return { message: '请选择订单' }
  if (!dispatchForm.arrangements.length) {
    return { message: '请至少选择一位译员', label: '选择译员' }
  }
  if (dispatchForm.arrangements.length > 1) {
    const missingScopeIndex = dispatchForm.arrangements.findIndex((item) => !item.translation_scope.trim())
    if (missingScopeIndex >= 0) {
      return {
        message: '多人派稿时，每位译员都必须填写需翻译部分',
        label: '需翻译部分',
        occurrence: missingScopeIndex + 1,
      }
    }
  }
  for (const [assignmentIndex, assignment] of dispatchForm.arrangements.entries()) {
    const translatorName = translatorById(assignment.translator_id)?.translator_name || '译员'
    if (!hasWordCountValue(assignment.planned)) {
      return {
        message: `${translatorName}：工作量与结算至少需要填写一个计量数值`,
        label: '工作量与结算',
        occurrence: assignmentIndex + 1,
      }
    }
    const finalMilestone = assignment.milestones.find((item) => item.milestone_type === 'final')
    if (!finalMilestone?.planned_at) {
      return {
        message: `${translatorName}：请填写全稿预定时间`,
        label: '译员交稿_预定时间',
        occurrence: assignmentIndex + 1,
      }
    }
    if (!String(assignment.settlement_method || '').trim()) {
      return {
        message: `${translatorName}：请填写译员结账方式`,
        label: '译员结账方式',
        occurrence: assignmentIndex + 1,
      }
    }
    const dated = assignment.milestones
      .filter((item) => item.planned_at)
      .sort((a, b) => a.sequence_no - b.sequence_no)
    for (let index = 1; index < dated.length; index += 1) {
      if (new Date(dated[index - 1].planned_at) > new Date(dated[index].planned_at)) {
        return {
          message: `${translatorById(assignment.translator_id)?.translator_name || '译员'}：交稿节点时间必须按顺序递增`,
          label: '译员交稿_预定时间',
          occurrence: assignmentIndex + 1,
        }
      }
    }
  }
  return ''
}

function buildDispatchPayload() {
  return {
    entity_type: selectedProject.value.entity_type,
    translation_project_id: selectedProject.value.translation_project_id,
    sub_order_id:
      selectedProject.value.entity_type === 'suborder'
        ? selectedProject.value.sub_order_id
        : null,
    file_name: dispatchForm.file_name.trim() || null,
    remarks: dispatchForm.remarks || null,
    expected_updated_at: dispatchForm.id ? dispatchForm.updated_at || null : undefined,
    arrangements: dispatchForm.arrangements.map((item) => ({
      translator_id: item.translator_id,
      planned: item.planned,
      actual: item.actual,
      translation_scope: item.translation_scope || null,
      settlement_method: String(item.settlement_method || '').trim() || null,
      custom_settlement_method: null,
      translator_pricing_method: String(item.translator_pricing_method || '').trim() || null,
      translator_unit_price: item.translator_unit_price,
      translator_total_price: item.translator_total_price,
      email_subject: item.email_subject || null,
      email_body: item.email_body || null,
      remarks: item.remarks || null,
      file_selection_mode: item.file_selection_mode || 'legacy_all',
      selected_files: (item.selected_files || []).map((file) => ({
        relative_path: file.relative_path
      })),
      milestones: item.milestones.map((milestone, index) => ({
        milestone_type: milestone.milestone_type,
        name:
          milestone.name ||
          (milestone.milestone_type === 'final'
            ? '译员交稿_全稿预定时间'
            : `译员交稿_预定时间${index + 1}`),
        sequence_no: index + 1,
        planned_at: milestone.planned_at || null
      }))
    }))
  }
}

async function saveDraft(shouldConfirm) {
  if (!ensureCanManage()) return
  if (duplicateDispatches.value.length) return
  const order = selectedProject.value
  const validationError = validateDispatchForm()
  if (validationError) {
    ElMessage.warning(validationError.message)
    if (validationError.label) {
      await locateDispatchFieldByLabel(validationError.label, validationError.occurrence)
    }
    return
  }
  if (saving.value) return
  saving.value = true
  try {
    const payload = buildDispatchPayload()
    const saved = dispatchForm.id
      ? await updateManuscriptDispatch(dispatchForm.id, payload)
      : await createManuscriptDispatch(payload)
    creatingNewBatch.value = false
    selectedDispatchId.value = saved.id
    dispatchForm.id = saved.id
    dispatchForm.updated_at = saved.updated_at || null
    if (shouldConfirm) {
      await confirmManuscriptDispatch(saved.id)
      ElMessage.success('派稿批次已确认，订单状态已更新为“已排译员”')
    } else {
      ElMessage.success('派稿草稿已保存')
    }
    dispatchDialogVisible.value = false
    await Promise.all([loadContext(), loadDispatches()])
    prepareWorkbenchForProject()
    if (shouldConfirm) workbenchStage.value = 'send'
  } catch (error) {
    if (await handleDispatchConflict(error, order)) return
    ElMessage.error(error.detail || '保存稿件安排失败')
  } finally {
    saving.value = false
  }
}

async function sendActiveWorkbenchAssignment() {
  if (!selectedProjectDispatch.value || !activeExistingArrangement.value) return
  if (!ensureCanManage(selectedProjectDispatch.value)) return
  await openMailPreviewDialog(
    selectedProjectDispatch.value,
    activeExistingArrangement.value
  )
}

async function confirmExisting(row) {
  if (!ensureCanManage(row)) return
  const [existing] = existingDispatches(row, activeAssignments(row).map(line => line.translator_id), knownDispatches.value)
  if (existing) return openExistingDispatch(existing)
  try {
    await ElMessageBox.confirm(
      `确认 ${row.order_no_snapshot} 的派稿批次吗？确认后订单状态将更新为“已排译员”。`,
      '确认派稿',
      { type: 'warning' }
    )
    await confirmManuscriptDispatch(row.id)
    ElMessage.success('派稿批次已确认，订单状态已更新为“已排译员”')
    await Promise.all([loadContext(), loadDispatches()])
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    if (await handleDispatchConflict(error, row)) return
    ElMessage.error(error.detail || '确认派稿失败')
  }
}

async function sendBatch(row) {
  if (!ensureCanManage(row)) return false
  if (!mailStatus.configured) {
    ElMessage.error(mailStatus.detail || '邮件服务尚未配置')
    return false
  }
  try {
    sendingBatchId.value = row.id
    const result = await sendManuscriptDispatch(row.id, mailAttachmentFile.value, {
      subject: mailSendPreview.preview.subject !== mailBatchOriginalSubject.value
        ? mailSendPreview.preview.subject.trim()
        : null,
      body: mailSendPreview.preview.body !== mailBatchOriginalBody.value
        ? mailSendPreview.preview.body
        : null,
      inlineImageHtml: mailSendPreview.batch_image_html || null,
      inlineImageIds: mailSendPreview.batch_inline_images.map(item => item.id)
    })
    mailBodyEditorRef.value?.markImagesSaved()
    if (!result.failed_count && result.sent_count > 0) manuscriptMailDraft.clear()
    if (result.failed_count) {
      ElMessage.warning(`发送完成：成功 ${result.sent_count}，失败 ${result.failed_count}，跳过 ${result.skipped_count}`)
    } else {
      ElMessage.success(`发送完成：成功 ${result.sent_count}，跳过 ${result.skipped_count}`)
    }
    await Promise.all([loadContext(), loadDispatches()])
    return true
  } catch (error) {
    ElMessage.error(error.detail || '批量发送失败')
    return false
  } finally {
    sendingBatchId.value = ''
  }
}

async function sendAssignment(dispatch, assignment) {
  if (!ensureCanManage(dispatch)) return false
  if (!mailStatus.configured) {
    ElMessage.error(mailStatus.detail || '邮件服务尚未配置')
    return false
  }
  try {
    sendingId.value = assignment.id
    await sendManuscriptAssignment(
      dispatch.id,
      assignment.id,
      mailAttachmentFile.value,
      {
        subject: mailSendPreview.preview.subject.trim(),
        body: mailSendPreview.preview.body,
        bodyHtml: mailSendPreview.preview.body_html || null,
        inlineImageIds: mailSendPreview.preview.inline_images.map(item => item.id)
      }
    )
    mailBodyEditorRef.value?.markImagesSaved()
    manuscriptMailDraft.clear()
    ElMessage.success('邮件发送成功')
    await Promise.all([loadContext(), loadDispatches()])
    return true
  } catch (error) {
    ElMessage.error(error.detail || '邮件发送失败')
    await loadDispatches()
    return false
  } finally {
    sendingId.value = ''
  }
}

async function cancelBatch(row) {
  if (!ensureCanManage(row)) return
  if (row.status !== 'draft') {
    ElMessage.warning('只有草稿批次可以取消')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确定取消 ${row.order_no_snapshot} 的派稿草稿吗？`,
      '取消派稿',
      { type: 'warning' }
    )
    await cancelManuscriptDispatch(row.id)
    ElMessage.success('派稿草稿已取消')
    await Promise.all([loadContext(), loadDispatches()])
    if (
      selectedProject.value &&
      projectIdentity(selectedProject.value) === projectIdentity(row)
    ) {
      prepareWorkbenchForProject()
    }
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error(error.detail || '取消派稿失败')
  }
}

async function withdrawAndEdit(row) {
  if (!ensureCanManage(row)) return
  if (withdrawingBatchId.value) return
  if (
    row.status !== 'ready' ||
    dispatchHasSentHistory(row)
  ) {
    ElMessage.warning('只有尚未发送给译员的已确认批次可以撤回编辑')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确定撤回 ${row.order_no_snapshot} 的本次派稿安排并重新编辑吗？撤回后订单状态将根据其他有效安排自动回退，原确认记录会保留，原字段将自动带入新草稿。`,
      '撤回并编辑',
      {
        type: 'warning',
        confirmButtonText: '撤回并编辑',
        cancelButtonText: '暂不撤回'
      }
    )
    withdrawingBatchId.value = row.id
    const cancelled = await cancelManuscriptDispatch(row.id)
    await Promise.all([loadContext(), loadDispatches()])
    const refreshedCancelled = knownDispatches.value.find((item) => item.id === row.id)
    editCancelledInWorkbench(refreshedCancelled || cancelled || row)
    ElMessage.success('安排已撤回，原字段已带入新草稿，可修改后重新确认')
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error(error.detail || '撤回稿件安排失败')
  } finally {
    withdrawingBatchId.value = ''
  }
}

function resetReassignForm() {
  Object.assign(reassignForm, createEmptyReassignForm())
  reassignFormRef.value?.clearValidate()
}

function openReassignDialog(dispatch, assignment) {
  if (!ensureCanManage(dispatch)) return
  if (!['ready', 'failed', 'sent'].includes(assignment?.status)) {
    ElMessage.warning('只有待发送、发送失败或已发送的译员明细可以改派')
    return
  }
  if (assignment.reassigned_to_arrangement_id) {
    ElMessage.warning('该译员明细已经改派')
    return
  }
  resetReassignForm()
  Object.assign(reassignForm, {
    original: assignment,
    dispatch_id: dispatch.id,
    arrangement_id: assignment.id,
    expected_updated_at: assignment.updated_at,
    source_translator_id: assignment.translator_id,
    source_translator_name: assignment.translator_name_snapshot,
    reason: '',
    replacement: {
      translator_id: '',
      translator_name: '',
      planned: normalizeWordCountValues(assignment.planned),
      actual: createEmptyWordCountValues(),
      translation_scope: assignment.translation_scope || '',
      settlement_method: settlementInputValue(assignment) || DEFAULT_SETTLEMENT_METHOD,
      custom_settlement_method: '',
      translator_pricing_method: assignment.translator_pricing_method || '',
      translator_unit_price:
        assignment.translator_unit_price === null ? null : Number(assignment.translator_unit_price),
      translator_total_price:
        assignment.translator_total_price === null ? null : Number(assignment.translator_total_price),
      email_subject: '',
      email_body: '',
      remarks: assignment.remarks || '',
      file_selection_mode: assignment.file_selection_mode || 'legacy_all',
      selected_files: (assignment.selected_files || []).map((file) => ({
        relative_path: file.relative_path
      })),
      milestones: normalizeAssignmentMilestones(assignment.milestones)
    }
  })
  reassignDialogVisible.value = true
}

function handleReassignTranslatorChange(translatorId) {
  reassignForm.replacement.translator_name =
    translatorById(translatorId)?.translator_name || ''
}

function handleReassignMatrixUpdate(items) {
  const updated = Array.isArray(items) ? items[0] : null
  if (!updated) return
  reassignForm.replacement.planned = normalizeWordCountValues(updated.planned)
}

function updateReassignSelectedFiles(files) {
  reassignForm.replacement.selected_files = files
  reassignForm.replacement.file_selection_mode = 'selected'
}

function validateReassignment() {
  const assignment = reassignForm.replacement
  if (!hasWordCountValue(assignment.planned)) {
    return '工作量与结算至少需要填写一个计量数值'
  }
  if (!String(assignment.settlement_method || '').trim()) {
    return '请填写新译员结账方式'
  }
  const finalMilestone = assignment.milestones.find(
    (item) => item.milestone_type === 'final'
  )
  if (!finalMilestone?.planned_at) return '请填写新译员全稿预定时间'
  const dated = assignment.milestones
    .filter((item) => item.planned_at)
    .sort((a, b) => a.sequence_no - b.sequence_no)
  for (let index = 1; index < dated.length; index += 1) {
    if (new Date(dated[index - 1].planned_at) > new Date(dated[index].planned_at)) {
      return '新译员交稿节点时间必须按顺序递增'
    }
  }
  return ''
}

async function saveReassignment() {
  if (reassignDuplicates.value.length) return
  const order = reassignDispatch.value
  try {
    await reassignFormRef.value?.validate()
  } catch {
    return
  }
  const validationMessage = validateReassignment()
  if (validationMessage) {
    ElMessage.warning(validationMessage)
    return
  }
  const assignment = reassignForm.replacement
  if (reassignSaving.value) return
  reassignSaving.value = true
  try {
    const response = await reassignManuscriptAssignment(
      reassignForm.dispatch_id,
      reassignForm.arrangement_id,
      {
        expected_updated_at: reassignForm.expected_updated_at,
        reason: reassignForm.reason.trim(),
        replacement: {
          translator_id: assignment.translator_id,
          planned: assignment.planned,
          actual: createEmptyWordCountValues(),
          translation_scope: assignment.translation_scope || null,
          settlement_method: String(assignment.settlement_method || '').trim(),
          custom_settlement_method: null,
          translator_pricing_method:
            String(assignment.translator_pricing_method || '').trim() || null,
          translator_unit_price: assignment.translator_unit_price,
          translator_total_price: assignment.translator_total_price,
          email_subject: null,
          email_body: null,
          remarks: assignment.remarks || null,
          file_selection_mode: assignment.file_selection_mode || 'legacy_all',
          selected_files: (assignment.selected_files || []).map((file) => ({
            relative_path: file.relative_path
          })),
          milestones: assignment.milestones.map((milestone, index) => ({
            milestone_type: milestone.milestone_type,
            name: milestone.name || (
              milestone.milestone_type === 'final'
                ? '译员交稿_全稿预定时间'
                : `译员交稿_预定时间${index + 1}`
            ),
            sequence_no: index + 1,
            planned_at: milestone.planned_at || null
          }))
        }
      }
    )
    reassignDialogVisible.value = false
    await Promise.all([loadContext(), loadDispatches()])
    const dispatch = knownDispatches.value.find((item) => item.id === reassignForm.dispatch_id)
      || response.dispatch
    const replacementId = response.replacement_arrangement_id
    const replacement = dispatch?.arrangements?.find((item) => item.id === replacementId)
    if (!dispatch || !replacement) {
      ElMessage.success('改派成功，请在派稿记录中继续发送')
      return
    }
    const matchedProject = activeProjects.value.find(
      (item) => projectIdentity(item) === projectIdentity(dispatch)
    )
    if (matchedProject) selectedProject.value = matchedProject
    selectedDispatchId.value = dispatch.id
    creatingNewBatch.value = false
    hydrateDispatchForm(dispatch)
    activeArrangementTranslatorId.value = replacement.translator_id
    workbenchStage.value = 'send'
    ElMessage.success('改派成功，原记录已保留，请确认邮件后发送给新译员')
    await nextTick()
    await openMailPreviewDialog(dispatch, replacement)
  } catch (error) {
    if (await handleDispatchConflict(error, order)) return
    await reassignFormRef.value?.applyServerErrors(error)
    ElMessage.error(error.detail || '改派失败')
  } finally {
    reassignSaving.value = false
  }
}

function openSettlementDialog(dispatch, assignment) {
  if (!ensureCanManage(dispatch)) return
  Object.assign(settlementForm, {
    assignment,
    dispatch_id: dispatch.id,
    arrangement_id: assignment.id,
    entity_type: matrixEntityType(dispatch),
    entity_id: matrixEntityId(dispatch),
    translator_name: assignment.translator_name_snapshot,
    actual: normalizeWordCountValues(assignment.actual),
    word_count_matrix: createEmptyWordCountMatrix(),
    settlement_method: settlementInputValue(assignment),
    custom_settlement_method: assignment.custom_settlement_method || '',
    translator_pricing_method: assignment.translator_pricing_method || '',
    translator_unit_price:
      assignment.translator_unit_price === null ? null : Number(assignment.translator_unit_price),
    translator_total_price:
      assignment.translator_total_price === null ? null : Number(assignment.translator_total_price),
    remarks: assignment.remarks || ''
  })
  settlementDialogVisible.value = true
}

function isCompletionRemarkChanged(assignment) {
  const draft = String(completionRemarkDrafts[assignment.id] ?? assignment.completion_remarks ?? '').trim()
  const saved = String(assignment.completion_remarks || '').trim()
  return draft !== saved
}

async function saveCompletionRemark(dispatch, assignment) {
  if (!ensureCanManage(dispatch) || assignment.status === 'cancelled') return
  if (!isCompletionRemarkChanged(assignment)) return
  completionRemarksSavingId.value = assignment.id
  const completionRemarks = String(
    completionRemarkDrafts[assignment.id] ?? assignment.completion_remarks ?? ''
  ).trim()
  try {
    const updated = await updateManuscriptCompletion(dispatch.id, assignment.id, {
      completion_remarks: completionRemarks || null
    })
    assignment.completion_remarks = updated?.completion_remarks ?? null
    completionRemarkDrafts[assignment.id] = updated?.completion_remarks || ''
    ElMessage.success('任务完成情况已保存')
  } catch (error) {
    ElMessage.error(error.detail || '保存任务完成情况失败')
  } finally {
    completionRemarksSavingId.value = ''
  }
}

async function saveSettlement() {
  const dispatch = knownDispatches.value.find(
    (item) => item.id === settlementForm.dispatch_id
  )
  if (!ensureCanManage(dispatch)) return
  if (settlementSaving.value) return
  settlementSaving.value = true
  try {
    await updateManuscriptSettlement(
      settlementForm.dispatch_id,
      settlementForm.arrangement_id,
      {
        settlement_method: String(settlementForm.settlement_method || '').trim() || null,
        custom_settlement_method: null,
        translator_pricing_method: String(settlementForm.translator_pricing_method || '').trim() || null,
        translator_unit_price: settlementForm.translator_unit_price,
        translator_total_price: settlementForm.translator_total_price,
        remarks: settlementForm.remarks || null
      }
    )
    settlementDialogVisible.value = false
    ElMessage.success('结算信息已保存')
    await loadDispatches()
  } catch (error) {
    ElMessage.error(error.detail || '保存结算信息失败')
  } finally {
    settlementSaving.value = false
  }
}

function isAbortError(error) {
  return error?.code === 'ERR_CANCELED' || error?.name === 'CanceledError' || error?.name === 'AbortError'
}

function onProjectKeywordInput(value) {
  clearTimeout(projectSearchTimer)
  projectSearchTimer = null
  if (!String(value || '').trim()) {
    loadContext()
    return
  }
  projectSearchTimer = setTimeout(() => {
    projectSearchTimer = null
    loadContext()
  }, SEARCH_DEBOUNCE_MS)
}

function runProjectSearch() {
  clearTimeout(projectSearchTimer)
  projectSearchTimer = null
  loadContext()
}

function onDispatchKeywordInput(value) {
  clearTimeout(dispatchSearchTimer)
  dispatchSearchTimer = null
  if (!String(value || '').trim()) {
    loadDispatches({ resetPage: true })
    return
  }
  dispatchSearchTimer = setTimeout(() => {
    dispatchSearchTimer = null
    loadDispatches({ resetPage: true })
  }, SEARCH_DEBOUNCE_MS)
}

function runDispatchSearch() {
  clearTimeout(dispatchSearchTimer)
  dispatchSearchTimer = null
  loadDispatches({ resetPage: true })
}

async function loadContext() {
  projectPage.value = 1
  contextController?.abort()
  contextController = new AbortController()
  const requestId = ++contextRequestId
  contextLoading.value = true
  try {
    const response = await getManuscriptContext({
      keyword: projectKeyword.value.trim() || undefined,
      project_field_filters: serializeFieldFilters(projectFilterModel, projectFilterFields),
      project_limit: 100
    }, { signal: contextController.signal })
    if (requestId !== contextRequestId) return
    activeProjects.value = Array.isArray(response?.active_projects?.items)
      ? response.active_projects.items.filter(canShowInManuscriptArrangements)
      : []
    translators.value = Array.isArray(response?.translators) ? response.translators : []
    const assistantOptions = new Map(projectAssistantOptionMap.value)
    for (const item of activeProjects.value) {
      if (item.project_assistant_id) assistantOptions.set(item.project_assistant_id, { value: item.project_assistant_id, label: item.project_assistant_name || '未命名用户' })
    }
    projectAssistantOptionMap.value = assistantOptions
    if (selectedProject.value) {
      const selectedIdentity = projectIdentity(selectedProject.value)
      selectedProject.value = activeProjects.value.find(
        (item) => projectIdentity(item) === selectedIdentity
      ) || null
    }
  } catch (error) {
    if (requestId !== contextRequestId || isAbortError(error)) return
    ElMessage.error(error.detail || '加载项目和译员信息失败，请检查网络后重试')
  } finally {
    if (requestId === contextRequestId) contextLoading.value = false
  }
}

async function loadDispatches({ resetPage = false } = {}) {
  if (resetPage) dispatchPage.value = 1
  dispatchController?.abort()
  dispatchController = new AbortController()
  const requestId = ++dispatchRequestId
  const requestedPageSize = dispatchPageSize.value
  recordsLoading.value = true
  try {
    const response = await getManuscriptDispatchPage({
      skip: (dispatchPage.value - 1) * requestedPageSize,
      limit: requestedPageSize,
      keyword: dispatchKeyword.value.trim() || undefined,
      field_filters: serializeFieldFilters(dispatchFilterModel, dispatchFilterFields),
      project_id: selectedProject.value?.translation_project_id || undefined,
      sub_order_id: selectedProject.value?.entity_type === 'suborder' ? selectedProject.value.sub_order_id : undefined,
      selected_dispatch_id: selectedDispatchId.value || undefined,
    }, { signal: dispatchController.signal })
    if (requestId !== dispatchRequestId) return false
    dispatches.value = Array.isArray(response?.items) ? response.items : []
    workbenchDispatches.value = Array.isArray(response?.workbench_items) ? response.workbench_items : []
    dispatchTotal.value = response?.total || 0
    dispatchPage.value = Math.floor((response?.skip || 0) / requestedPageSize) + 1
    const creatorOptions = new Map((response?.creator_options || []).map(item => [item.value, item]))
    for (const item of dispatches.value) {
      if (item.created_by) creatorOptions.set(item.created_by, { value: item.created_by, label: item.created_by_name || '未命名用户' })
    }
    dispatchCreatorOptionMap.value = creatorOptions
    for (const dispatch of knownDispatches.value) {
      for (const assignment of dispatch.arrangements || []) {
        completionRemarkDrafts[assignment.id] = assignment.completion_remarks || ''
      }
    }
    return true
  } catch (error) {
    if (requestId !== dispatchRequestId || isAbortError(error)) return
    ElMessage.error(error.detail || '加载稿件安排记录失败，请检查网络后重试')
    return false
  } finally {
    if (requestId === dispatchRequestId) recordsLoading.value = false
  }
}

function changeDispatchPage(page) {
  if (page === dispatchPage.value) return
  dispatchPage.value = page
  clearTimeout(dispatchSearchTimer)
  void loadDispatches()
}

async function loadMailStatus() {
  try {
    const response = await getManuscriptMailStatus()
    Object.assign(mailStatus, response || {})
  } catch (error) {
    Object.assign(mailStatus, {
      mode: 'disabled',
      configured: false,
      detail: error.detail || '读取邮件配置失败'
    })
  }
}

async function loadAll() {
  loading.value = true
  try {
    await Promise.all([loadContext(), loadDispatches(), loadMailStatus()])
    if (selectedProject.value) prepareWorkbenchForProject()
    await loadActiveMailPreview()
  } finally {
    loading.value = false
  }
}

async function selectRouteProject() {
  const projectId = String(route.query.projectId || '')
  if (!projectId) return
  const entityType = route.query.entityType === 'suborder' ? 'suborder' : 'project'
  const subOrderId = String(route.query.subOrderId || '')
  const target = activeProjects.value.find((item) => (
    String(item.translation_project_id || '') === projectId
    && (
      entityType === 'suborder'
        ? item.entity_type === 'suborder' && String(item.sub_order_id || '') === subOrderId
        : item.entity_type === 'project'
    )
  ))
  if (!target) {
    ElMessage.warning('未在当前可操作的稿件安排中找到目标订单')
    return
  }
  await selectProject(target)
  await loadActiveMailPreview()
}

async function loadRouteTarget() {
  const orderNo = String(route.query.orderNo || '').trim()
  if (route.query.projectId) projectKeyword.value = orderNo
  await loadAll()
  await selectRouteProject()
}

onMounted(loadRouteTarget)
watch(
  () => [route.query.projectId, route.query.entityType, route.query.subOrderId, route.query.orderNo],
  (current, previous) => {
    if (current.some((value, index) => value !== previous[index])) void loadRouteTarget()
  }
)
onBeforeUnmount(() => {
  clearTimeout(projectSearchTimer)
  clearTimeout(dispatchSearchTimer)
  contextController?.abort()
  dispatchController?.abort()
})
</script>

<style scoped>
.manuscript-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 1120px;
}

.panel-header,
.panel-tools,
.selection-bar,
.assignment-card__header,
.subsection-header {
  display: flex;
  align-items: center;
}

.panel-header,
.selection-bar,
.assignment-card__header,
.subsection-header {
  justify-content: space-between;
}

.panel-header h2 {
  margin: 0;
}

.panel-header h2 {
  flex: none;
  font-size: 16px;
  line-height: 22px;
}

.panel-header > div:first-child {
  display: flex;
  min-width: 0;
  align-items: baseline;
  gap: 10px;
}

.panel-header > div:first-child > span {
  margin: 0;
  overflow: hidden;
  font-size: 12px;
  line-height: 18px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.panel-header span {
  margin: 5px 0 0;
  color: var(--el-text-color-secondary);
}

.panel-tools {
  gap: 10px;
}

.panel-tools__divider {
  flex: none;
  width: 1px;
  height: 20px;
  margin: 0;
  background: var(--el-border-color);
}

.panel-header .el-button {
  height: 28px;
  min-height: 28px;
}

.panel-header :deep(.el-input__wrapper) {
  min-height: 28px;
}

.legacy-workbench {
  display: grid;
  grid-template-columns: minmax(680px, 2.15fr) minmax(390px, 1fr);
  height: calc(100vh - 200px);
  min-height: 480px;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: none;
}

.legacy-workbench__left {
  display: grid;
  grid-template-rows: 1fr 1fr;
  min-width: 0;
  min-height: 0;
  border-right: 1px solid var(--el-border-color);
}

.legacy-workbench__left.is-project-collapsed {
  grid-template-rows: auto minmax(0, 1fr);
}

.legacy-project-panel,
.legacy-translator-panel,
.legacy-assignment-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border: 0;
  border-radius: 0;
}

.legacy-project-panel {
  border-bottom: 1px solid var(--el-border-color);
}

.legacy-project-panel.is-collapsed :deep(.el-card__body) {
  display: none;
}

.project-panel-header {
  cursor: pointer;
  user-select: none;
}

.project-panel-header:hover h2 {
  color: var(--el-color-primary);
}

.project-panel-header:focus-visible {
  outline: 2px solid var(--el-color-primary);
  outline-offset: -2px;
}

.project-panel-header__right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.project-panel-chevron {
  flex: none;
  width: 8px;
  height: 8px;
  margin-right: 3px;
  border-right: 2px solid var(--el-text-color-secondary);
  border-bottom: 2px solid var(--el-text-color-secondary);
  transform: rotate(225deg);
  transition: transform 0.2s ease;
}

.project-panel-chevron.is-collapsed {
  transform: rotate(45deg);
}

.legacy-project-panel :deep(.el-card__header),
.legacy-translator-panel :deep(.el-card__header) {
  padding: 5px 10px;
  background: var(--el-fill-color-light);
}

.legacy-assignment-panel :deep(.el-card__header) {
  padding: 6px 10px;
  background: var(--el-fill-color-light);
}

.records-panel :deep(.el-card__header) {
  padding: 6px 12px;
}

.records-panel.is-collapsed :deep(.el-card__body) {
  display: none;
}

.records-panel-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}

.records-panel-toggle:hover {
  color: var(--el-color-primary);
}

.records-panel-toggle:focus-visible {
  outline: 2px solid var(--el-color-primary);
  outline-offset: 3px;
}

.dispatch-records-pagination {
  justify-content: flex-end;
  margin-top: 16px;
  max-width: 100%;
  overflow-x: auto;
}

.workbench-pagination {
  flex-shrink: 0;
  justify-content: flex-end;
  margin-top: 8px;
  max-width: 100%;
  overflow-x: auto;
}

.legacy-project-panel :deep(.el-card__body),
.legacy-translator-panel :deep(.el-card__body) {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: 6px 8px 8px;
}

.legacy-project-panel :deep(.el-table),
.legacy-translator-panel :deep(.el-table) {
  flex: 1;
  min-height: 0;
}

.translator-table-wrap {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.legacy-translator-panel :deep(.el-table__row) {
  cursor: pointer;
}

.legacy-project-panel :deep(.el-table .cell),
.legacy-translator-panel :deep(.el-table .cell) {
  padding-right: 6px;
  padding-left: 6px;
}

.legacy-assignment-panel :deep(.el-card__body) {
  flex: 1;
  min-height: 0;
  padding: 0;
  overflow-y: auto;
}

.legacy-assignment-panel__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.legacy-assignment-panel__header > div:first-child {
  display: flex;
  min-width: 0;
  align-items: baseline;
  gap: 8px;
}

.legacy-assignment-panel__header h2 {
  flex: none;
  margin: 0;
  color: var(--el-color-primary);
  font-size: 16px;
}

.legacy-assignment-panel__header span {
  display: block;
  min-width: 0;
  margin-top: 0;
  overflow: hidden;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.legacy-assignment-panel__actions {
  display: flex;
  flex: none;
  align-items: center;
  gap: 8px;
}

.legacy-assignment-body {
  padding: 12px;
}

.legacy-project-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-bottom: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.assignment-tabs {
  margin-bottom: 0;
}

.assignment-tabs > :deep(.el-tabs__header) {
  margin-bottom: 12px;
}

.assignment-tabs > :deep(.el-tabs__header .el-tabs__item) {
  min-width: 88px;
  font-weight: 600;
}

.assignment-stage-content {
  min-width: 0;
}

.existing-dispatch {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  margin-bottom: 10px;
  font-size: 13px;
  color: var(--el-text-color-primary);
}

.existing-dispatch > span { width: 100%; }
.existing-dispatch .el-button { margin: 0; height: auto; white-space: normal; }

.order-file-name-field {
  margin-bottom: 10px;
}

.order-file-name-field__hint {
  margin-top: 4px;
}

.assignment-translator-tabs {
  margin-bottom: 8px;
}

.assignment-translator-tabs :deep(.el-tabs__header) {
  margin-bottom: 8px;
}

.assignment-translator-tabs :deep(.el-tabs__item) {
  height: 32px;
  padding: 0 12px;
  font-size: 13px;
}

.legacy-field-grid {
  display: grid;
  grid-template-columns: 170px minmax(0, 1fr);
  border-top: 1px solid var(--el-border-color);
  border-left: 1px solid var(--el-border-color);
}

.legacy-mail-fields {
  display: grid;
  grid-template-columns: 116px minmax(0, 1fr);
  border-top: 1px solid var(--el-border-color);
  border-left: 1px solid var(--el-border-color);
}

.legacy-field-grid > label,
.legacy-mail-fields > label {
  display: flex;
  min-height: 39px;
  align-items: center;
  padding: 7px 6px;
  border-right: 1px solid var(--el-border-color);
  border-bottom: 1px solid var(--el-border-color);
  background: var(--el-color-primary-light-9);
  color: var(--el-text-color-regular);
  font-size: 13px;
  word-break: break-word;
}

.legacy-field-grid > label.is-required::before {
  margin-right: 4px;
  color: var(--el-color-danger);
  content: '*';
}

.legacy-field-grid > :not(label),
.legacy-mail-fields > :not(label) {
  min-height: 39px;
  padding: 4px 6px;
  border-right: 1px solid var(--el-border-color);
  border-bottom: 1px solid var(--el-border-color);
}

.legacy-readonly-value {
  display: flex;
  align-items: center;
  color: var(--el-text-color-regular);
}

.legacy-word-count-summary,
.dialog-word-count-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  width: 100%;
  color: var(--el-text-color-regular);
}

.legacy-word-count-summary--compact {
  justify-content: flex-start;
  min-width: 0;
}

.compact-table-link {
  max-width: 100%;
  height: auto;
  padding: 0;
}

.compact-table-value {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 5px;
  white-space: nowrap;
}

.compact-table-value__primary {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.compact-table-value__count {
  flex: none;
  padding: 0 5px;
  border-radius: 8px;
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-size: 12px;
  line-height: 18px;
}

.compact-deadline {
  display: block;
  overflow: hidden;
  font-size: 12px;
  line-height: 18px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mail-path-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 10px;
}

.mail-path-input-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px;
  align-items: center;
}

.mail-file-selector {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

:deep(.mail-send-preview-dialog),
:deep(.long-form-dialog) {
  display: flex;
  max-height: 90vh;
  flex-direction: column;
  overflow: hidden;
}

:deep(.mail-send-preview-dialog .el-dialog__header),
:deep(.mail-send-preview-dialog .el-dialog__footer),
:deep(.long-form-dialog .el-dialog__header),
:deep(.long-form-dialog .el-dialog__footer) {
  flex: none;
}

:deep(.mail-send-preview-dialog .el-dialog__body),
:deep(.long-form-dialog .el-dialog__body) {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

:deep(.mail-send-preview-dialog .el-dialog__footer),
:deep(.long-form-dialog .el-dialog__footer) {
  border-top: 1px solid var(--el-border-color);
  background: var(--el-fill-color-lighter);
}

.mail-send-preview-body > .el-alert {
  margin-bottom: 12px;
}

.mail-attachment-upload {
  display: grid;
  grid-template-columns: 120px minmax(0, 1fr);
  gap: 12px;
  align-items: start;
  margin-bottom: 12px;
  padding: 12px;
  border: 1px solid var(--el-border-color);
  border-radius: 4px;
  background: var(--el-fill-color-lighter);
}

.mail-attachment-upload > label {
  color: var(--el-text-color-regular);
  font-size: 14px;
  line-height: 32px;
}

.mail-attachment-upload :deep(.el-upload-list) {
  margin-bottom: 0;
}

.mail-send-preview-body :deep(.el-descriptions__content) {
  word-break: break-all;
}

.mail-preview-file-selector {
  display: grid;
  grid-template-columns: 120px minmax(0, 1fr);
  gap: 12px;
  align-items: start;
  margin-top: 12px;
  padding: 12px;
  border: 1px solid var(--el-border-color);
  border-radius: 4px;
}

.mail-preview-file-selector > label {
  color: var(--el-text-color-regular);
  font-size: 14px;
  line-height: 32px;
}

.mail-preview-file-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 8px;
}

.mail-send-preview-content {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  margin-top: 14px;
  border-top: 1px solid var(--el-border-color);
  border-left: 1px solid var(--el-border-color);
}

.mail-send-preview-content > label,
.mail-send-preview-content > :not(label) {
  padding: 6px;
  border-right: 1px solid var(--el-border-color);
  border-bottom: 1px solid var(--el-border-color);
}

.mail-send-preview-content > label {
  display: flex;
  align-items: center;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 13px;
}

.mail-send-preview-editor {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 10px;
}

.mail-send-preview-editor > label {
  color: var(--el-text-color-regular);
  font-size: 13px;
  line-height: 20px;
}

@media (max-width: 600px) {
  .mail-send-preview-content {
    grid-template-columns: 82px minmax(0, 1fr);
  }

  .mail-attachment-upload {
    grid-template-columns: 1fr;
  }

  .mail-preview-file-selector {
    grid-template-columns: 1fr;
  }
}

.mail-stage .el-alert {
  margin-bottom: 8px;
}

.quick-translator-tip {
  margin-bottom: 18px;
}

.reassign-tip {
  margin-bottom: 16px;
}

.reassignment-history {
  margin-bottom: 4px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.4;
  white-space: normal;
}

.mail-body-input {
  margin-top: 8px;
}

.legacy-actions {
  display: flex;
  min-height: 54px;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 12px;
}

.panel-tools .el-input {
  width: 290px;
}

.panel-tools.project-panel-tools .el-input {
  width: 200px;
}

.dispatch-overview {
  border-top: 3px solid var(--el-color-primary);
}

.overview-empty {
  padding: 10px 2px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.overview-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  margin-bottom: 12px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.overview-table .milestone-line {
  line-height: 1.6;
}

.workspace-grid {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(440px, 2fr);
  gap: 16px;
}

.workspace-grid .panel-card {
  min-width: 0;
}

.translator-header__tools {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}

.translator-header__tools .el-input {
  width: 190px;
}

.translator-tabs {
  margin-top: -8px;
}

.translator-tabs :deep(.el-tabs__header) {
  margin-bottom: 6px;
}

.translator-tabs :deep(.el-tabs__item.is-top) {
  height: 30px;
  padding: 0 10px;
  font-size: 12px;
  line-height: 30px;
}

.table-footer {
  padding-top: 9px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  text-align: right;
}

.selection-bar {
  min-height: 56px;
  gap: 18px;
}

.selection-item {
  min-width: 0;
}

.selection-item--translators {
  flex: 1;
}

.selection-item strong {
  display: inline-block;
  max-width: calc(100% - 92px);
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: middle;
  white-space: nowrap;
}

.selection-divider {
  width: 1px;
  height: 34px;
  background: var(--el-border-color);
}

.selection-label {
  margin-right: 12px;
  color: var(--el-text-color-secondary);
}

.selection-bar em {
  color: var(--el-text-color-placeholder);
  font-style: normal;
}

.strong-text {
  font-weight: 600;
}

.muted-text,
small {
  color: var(--el-text-color-secondary);
}

.deadline-overdue,
.delivery-error {
  color: var(--el-color-danger);
}

.assignment-detail-wrap {
  padding: 8px 10px;
  background: var(--el-fill-color-lighter);
}

.assignment-detail-wrap :deep(.el-table .cell),
.dispatch-records-table :deep(.el-table__cell .cell) {
  padding-right: 8px;
  padding-left: 8px;
}

.arrangement-completion-line {
  display: flex;
  align-items: center;
  gap: 6px;
}

.arrangement-completion-line + .arrangement-completion-line {
  margin-top: 4px;
}

.arrangement-completion-line .el-input {
  min-width: 0;
}

.arrangement-completion-line .el-button {
  flex: none;
  margin: 0;
}

.completion-translator-name {
  width: 68px;
  flex: none;
  overflow: hidden;
  color: var(--el-text-color-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dispatch-records-table :deep(.dispatch-expand-column) {
  padding: 0 !important;
  border-right: 0 !important;
}

.dispatch-records-table :deep(.dispatch-expand-column .cell) {
  display: none;
  padding: 0;
}

.dispatch-order-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.dispatch-order-cell > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dispatch-number {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}

.dispatch-number small {
  color: var(--el-text-color-secondary);
}

.milestone-line {
  line-height: 1.6;
}

.dialog-summary {
  margin-bottom: 18px;
}

.dispatch-form {
  max-height: 62vh;
  padding-right: 8px;
  overflow-y: auto;
}

.word-alert {
  margin-bottom: 14px;
}

.assignment-card {
  margin-bottom: 16px;
  padding: 16px 16px 4px;
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
}

.assignment-card__header {
  margin-bottom: 14px;
}

.assignment-card__header > div {
  display: flex;
  align-items: center;
  gap: 10px;
}

.milestone-editor {
  margin: 4px 0 14px 105px;
  padding: 12px;
  border-radius: 6px;
  background: var(--el-fill-color-light);
}

.subsection-header {
  margin-bottom: 10px;
}

.milestone-row {
  margin-bottom: 8px;
}

.mail-editor {
  margin: 0 0 14px 105px;
}

:deep(.selected-row > td.el-table__cell) {
  background: var(--el-color-primary-light-9) !important;
}

:deep(.child-order-row > td:first-child) {
  border-left: 3px solid var(--el-color-primary-light-5);
}

@media (max-width: 1200px) {
  .manuscript-page {
    min-width: 1020px;
  }

  .legacy-workbench {
    grid-template-columns: minmax(620px, 1.75fr) minmax(380px, 1fr);
  }

  .workspace-grid {
    grid-template-columns: minmax(0, 1fr) 420px;
  }
}
</style>
