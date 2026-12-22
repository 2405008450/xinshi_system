<template>
  <el-card class="common-page-card viewport-list-card compact-list-card">
    <template #header>
      <div class="card-header">
        <span>招聘项目管理</span>
        <div class="header-actions">
          <el-button :aria-pressed="expandAllOrders" :type="expandAllOrders?'primary':'default'" :plain="expandAllOrders"
            title="展开或收起当前页子订单；进入模块时默认收起" @click="toggleAllOrders">子订单：{{ expandAllOrders ? '展开' : '收起' }}</el-button>
          <el-button v-if="!deleteMode" @click="statisticsVisible=true">数据统计</el-button>
          <ProjectExportMenu v-if="!deleteMode" module="recruitment" :build-filters="buildFilters" />
          <TableColumnSettings settings-key="recruitment-projects" v-model="visibleColumnKeys" :columns="tableColumns" :column-count="2" @reset="resetColumns" />
          <BatchDeleteToolbar v-if="canWrite" :active="deleteMode" :selected-count="selectedRows.length" :loading="deleting" @enter="enterDeleteMode" @exit="exitDeleteMode" @confirm="confirmBatchDelete" />
          <el-button v-if="canWrite && !deleteMode" type="primary" @click="openAdd">新增招聘项目</el-button>
        </div>
      </div>
    </template>

    <AppForm data-auto-draft="off" :inline="true" :model="searchForm" class="search-form project-list-search-form">
      <div class="project-list-primary-filters">
        <el-form-item label="关键词" class="project-list-keyword-filter"><el-input v-model="searchForm.keyword" clearable placeholder="订单号、项目名称、客户名称或客户单号" @input="handleTextSearch" @keyup.enter="handleSearch" /></el-form-item>
        <el-form-item label="项目状态" class="project-list-status-filter"><ListFilterSelect v-model="searchForm.projectStatus" collapse-tags :max-collapse-tags="1" clearable placeholder="全部" @change="handleSearch"><el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" /></ListFilterSelect></el-form-item>
      </div>
      <el-form-item class="project-list-search-actions">
        <el-button type="primary" @click="handleSearch">查询</el-button><el-button @click="resetSearch">重置</el-button>
        <AdvancedFilterPopover v-model:visible="advancedVisible" :count="advancedCount" popper-class="recruitment-advanced-filter-popover" @clear="clearAdvanced" @reset="resetSearch">
            <CompactFilterGrid :fields="recruitmentAdvancedFilterFields" :model="searchForm" @update="updateConfiguredFilter" @text-input="handleConfiguredTextInput" @change="handleSearch" @enter="handleSearch" />
        </AdvancedFilterPopover>
      </el-form-item>
    </AppForm>

    <div class="viewport-list-table">
    <el-table height="100%" ref="projectTableRef" :data="visibleProjectRows" v-loading="loading" :row-class-name="projectRowClass" border row-key="id" class="recruitment-list-table project-detail-list-table" @selection-change="handleDeleteSelectionChange">
<OrderedTableColumns settings-key="recruitment-projects">
      <el-table-column v-if="deleteMode" type="selection" width="48" fixed="left" />
      <el-table-column label="序号" :width="PROJECT_LIST_COLUMN_WIDTHS.indexExpandable" align="center">
        <template #default="{ row }">
          <span v-if="row.dispatchMonth" class="dispatch-month" :title="row.dispatchMonth + ' 子订单'">
            <span class="dispatch-branch" aria-hidden="true"></span>{{ row.dispatchMonth }}
          </span>
          <div v-else class="index-cell">
            <span>{{ projectNumbers.get(row.id) }}</span>
            <TableExpandButton v-if="row.subOrders?.length" :expanded="expandedOrders.has(row.id)"
              :count="row.subOrders.length" expand-label="展开子订单" collapse-label="收起子订单" @click="toggleOrder(row.id)" />
          </div>
        </template>
      </el-table-column>
      <el-table-column v-for="column in visibleColumns" :key="column.key" :prop="column.key" :label="column.label" show-sub-client :width="column.width" :min-width="column.minWidth" :show-overflow-tooltip="!['projectName','jobDescription'].includes(column.key) && column.tooltip !== false">
        <template #header>
          <ConfiguredColumnHeaderFilter v-if="headerFilterDefinition(column.key)" :definition="headerFilterDefinition(column.key)" :model-value="searchForm[headerFilterDefinition(column.key).key]" @update:model-value="searchForm[headerFilterDefinition(column.key).key]=$event" @text-input="handleConfiguredTextInput" @change="handleSearch" @enter="handleSearch" @clear="handleSearch">
            <template #label><ClickableColumnHeader v-if="column.clickHint" :label="column.label" :hint="column.clickHint" /><span v-else>{{ column.label }}</span></template>
          </ConfiguredColumnHeaderFilter>
          <template v-else><ClickableColumnHeader v-if="column.clickHint" :label="column.label" :hint="column.clickHint" /><span v-else>{{ column.label }}</span></template>
        </template>
        <template #default="{ row }">
          <div v-if="column.key === 'orderNo'" class="order-cell">
            <span v-if="row.dispatchMonth" class="dispatch-tag child-tag">子单</span>
            <span v-else-if="row.subOrders?.length" class="dispatch-tag parent-tag">母单</span>
            <BusinessDetailPopover
              :row="row"
              title="招聘项目详情"
              :items="detailItems"
              :status-label="value => statusLabel(value, row)"
              :status-type="statusType"
              :editable="canWrite && !deleteMode"
              :save-field="(field, value) => saveDetailTextField(row, field, value)"
              @conflict="fetchData"
            >
              <template #reference><el-button type="primary" link class="order-no-link business-clickable-cell" :title="row.orderNo" @click.stop>{{ row.orderNo }}</el-button></template>
            </BusinessDetailPopover>
            <PathActionButtons @open="openPath(row.projectPath)" @copy="copyPath(row.projectPath)" />
          </div>
          <ProjectClientManagerHistory v-else-if="column.key === 'clientManagerName'" project-type="recruitment" :project-id="row.id" :label="row.clientManagerName || '未分配'" />
          <el-button v-else-if="column.key === 'projectName'" type="primary" link class="project-name-ellipsis business-clickable-cell" :title="row.projectName || '待生成'" @click="openProgress(row)">{{ row.projectName || '待生成' }}</el-button>
          <ProjectTaskPopover v-else-if="column.key==='jobDescription'" :row="row" module="recruitment"
            :editable="canWrite&&!deleteMode" @saved="updated=>Object.assign(row,updated)" />
          <el-popover title="客户关联信息" v-else-if="column.key === 'clientShortName'" trigger="click" placement="left" :width="420">
            <template #reference><el-button type="primary" link class="business-clickable-cell">{{ row.parentClientShortName || row.clientShortName || '-' }}</el-button></template>
            <el-descriptions title="客户关联信息" :column="1" border size="small">
              <el-descriptions-item label="子客户/联系人">{{ displayValue(row.contactName) }}</el-descriptions-item>
              <el-descriptions-item label="客户单号/项目标识">{{ displayValue(row.customerOrderNo) }}</el-descriptions-item>
            </el-descriptions>
          </el-popover>
          <el-dropdown
            v-else-if="column.key === 'projectStatus' && canWrite"
            trigger="click"
            :disabled="projectStatusSavingIds.has(row.id)"
            @command="(command) => changeProjectStatus(row, command)"
          >
            <el-tag
              :type="statusType(row.projectStatus)"
              size="small"
              class="status-switch-tag"
              :class="{ 'is-updating': projectStatusSavingIds.has(row.id) }"
            >
              <span class="status-switch-text">{{ statusLabel(row.projectStatus, row) }}</span>
              <el-icon class="status-switch-caret"><CaretBottom /></el-icon>
            </el-tag>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="item in projectStatuses(row)"
                  :key="item.value"
                  :command="item.value"
                  :disabled="item.value === row.projectStatus || projectStatusSavingIds.has(row.id)"
                >
                  <span class="status-option-row">
                    <el-tag :type="statusType(item.value)" size="small" effect="plain" class="status-option-tag">{{ item.label }}</el-tag>
                    <el-icon v-if="item.value === row.projectStatus" class="status-current-icon"><Check /></el-icon>
                  </span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-tag v-else-if="column.key === 'projectStatus'" :type="statusType(row.projectStatus)">{{ statusLabel(row.projectStatus, row) }}</el-tag>
          <el-button v-else-if="column.key === 'candidateCount'" type="primary" link class="business-clickable-cell candidate-count-link" @click="openCandidates(row)">
            <span>{{ row.candidateCount || 0 }} 人</span><el-icon><ArrowRight /></el-icon>
          </el-button>
          <span v-else-if="column.key === 'headcount'">{{ headcountText(row) }}</span>
          <span v-else-if="column.key === 'languageSummary'">{{ languageText(row) }}</span>
          <span v-else-if="column.key === 'employmentPeriod'" class="employment-period-text">{{ periodText(row) }}</span>
          <span v-else-if="column.key === 'targetOnboard'">{{ row.targetOnboardType === 'anytime' ? '随时' : formatDate(row.targetOnboardDate) }}</span>
          <span v-else-if="column.key === 'serviceFee'">{{ feeText(row) }}</span>
          <span v-else-if="dateTimeColumnKeys.has(column.key)">{{ formatDateTime(row[column.key]) }}</span>
          <span v-else>{{ displayValue(row[column.key]) }}</span>
        </template>
      </el-table-column>
      <el-table-column v-if="!deleteMode" label="操作" :width="PROJECT_LIST_COLUMN_WIDTHS.actions" fixed="right" align="center">
        <template #default="{ row }">
          <ProjectListRowActions :editable="canWrite" :show-start-request="canWrite"
            :conversation-project="{module:'recruitment',id:row.id}" :start-request-label="resourceRequestActionLabel(row.id)"
            :extra-actions="monthlyActions(row)" @extra-command="handleMonthlyOrder(row, $event)"
            @edit="openEdit(row)" @start-request="startResourceRequest(row)" />
        </template>
      </el-table-column>
    </OrderedTableColumns>
</el-table>
    </div>
    <el-pagination v-model:current-page="pagination.page" v-model:page-size="pagination.limit" :total="pagination.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next, jumper" class="pagination" @current-change="handlePageChange" @size-change="handleSizeChange" />

    <BusinessFinanceEditor v-if="financeRow && editorVisible" editor-only module-override="recruitment"
      :editor-row="financeRow" @draft-saved="saveFinanceDraft" @saved="fetchData" @editor-closed="financeRow=null" />
    <DraggableFormDialog v-model="editorVisible" width="min(1080px, calc(100vw - 32px))" top="5vh" class="recruitment-editor" @closed="onEditorClosed">
      <template #header>
        <DialogFieldSearchHeader
          ref="fieldSearchRef"
          v-model="fieldSearchKeyword"
          :title="editorTitle"
          subtitle="集中维护职位、客户、招聘要求和项目资料"
          :fetch-suggestions="fetchFieldSuggestions"
          @select="locateDialogField"
          @clear="clearFieldSearch"
        ><template #tools><ProjectDateAdjustment kind="recruitment" :model="form" :disabled="!canWrite || saving" @adjusted="form.id && fetchData()" /><ProjectConsultationLinkBar v-if="form.id" project-type="recruitment" :project-id="form.id" @linked="fetchData()" @unlinked="fetchData()" /></template></DialogFieldSearchHeader>
      </template>
      <div ref="editorBodyRef" class="editor-body unified-editor-body">
        <AppForm number-scope="recruitment" number-field="orderNo" :number-date="form.projectDate || undefined" :number-active="editorVisible && !form.id"  ref="formRef" :model="form" :rules="rules" label-width="124px" class="recruitment-form">
          <div class="form-section unified-form-section project-key-fields unified-key-fields"><div class="project-key-fields__header unified-section-header"><div><h3>关键必填信息</h3><p>请优先完成以下内容，再补充其余项目资料。</p></div><el-tag type="danger" effect="plain">请完成必填项</el-tag></div>
            <el-row :gutter="16" class="project-client-identity-row"><el-col :xs="24" :md="8"><el-form-item label="客户简称" show-sub-client prop="clientShortName" data-field-key="clientShortName">
                  <div class="client-autocomplete-field">
                    <ExistingClientAutocomplete v-model="form.clientShortName" :fetch-suggestions="fetchClientSuggestions" value-key="client_short_name" placeholder="搜索并选择已有客户简称" clearable :debounce="300" :trigger-on-focus="true" style="width:100%" @select="handleClientSelect" @input="handleClientShortNameInput" @clear="clearSelectedClient">
                      <template #default="{ item }">
                        <div class="client-suggestion">
                          <span>{{ item.client_short_name }} <el-tag v-if="item.sub_client_id" size="small" type="warning">子客户</el-tag></span>
                          <span class="client-suggestion__meta">{{ item.client_code }} · {{ item.client_name }}{{ item.parent_client_short_name ? ` · 归属 ${item.parent_client_short_name}` : '' }}</span>
                        </div>
                      </template>
                    </ExistingClientAutocomplete>
                  </div>
                <ClientNameGuidance />
</el-form-item></el-col><el-col :xs="24" :md="8"><el-form-item label="客户全称" prop="clientName"><ClientFullNameInput existing-only v-model="form.clientName" :client-id="form.clientId" include-sub-clients @select="handleClientSelect" /></el-form-item></el-col></el-row>
            <ProjectSubClientFields :project="form" @change="values=>Object.assign(form,values)" :active="editorVisible" />
            <ProjectClientContactFields :active="editorVisible" v-model:contact-job-title="form.clientContactJobTitle" v-model:contact-department="form.clientContactDepartment" v-model:contact-company="form.clientContactCompany" :client-id="form.clientId" :sub-client-id="form.secondSubClientId || form.subClientId" v-model:contact-name="form.contactName" v-model:contact-method="form.clientContactMethod" v-model:contact-description="form.clientContactDescription" v-model:contact-version="form.clientContactVersion" v-model:contacts-visible="form.clientContactsVisible">
              <template #afterName>
                <el-col :xs="24" :md="12">
                  <el-form-item label="价格与付款">
                    <el-button type="primary" plain :loading="financeLoading" :disabled="saving" @click="openFinance">价格与付款</el-button>
                    <span v-if="!form.id && form.financeDraft">已暂存，随项目保存</span>
                  </el-form-item>
                </el-col>
              </template>
            </ProjectClientContactFields>
            <ProjectCustomerRequirements module="recruitment" :project="form" @apply="values => Object.assign(form, values)" />
            <el-form-item label="补充说明"><ProjectSupplementInput v-model="form.remarks" :rows="3" /></el-form-item>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="订单号"><ReadonlyField :model-value="form.orderNo" source="auto" placeholder="保存后自动生成" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="项目状态" prop="projectStatus"><el-select v-model="form.projectStatus" style="width:100%"><el-option v-for="item in projectStatuses(form)" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item></el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :span="24">
                <el-form-item label="项目名称">
                  <GeneratedProjectNameInput
                    v-model="form.projectName"
                    hint="填齐后，按「拟履职周期 + 任职工作属地 + 外语/翻译方向 + 职位名称」生成。超过 3 个方向时仅列前 3 个并加「等方向」。"
                    :loading="nameLoading"
                    @manual-input="handleProjectNameInput"
                    @regenerate="generateName"
                  />
                </el-form-item>
              </el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="项目子类型" prop="projectSubtype"><el-select v-model="form.projectSubtype" clearable placeholder="请选择项目子类型"><el-option v-for="item in subtypeOptions" :key="item.value" :label="item.label" :value="item.value"/></el-select></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="职位名称/类型" prop="positionTitle"><el-input v-model="form.positionTitle" placeholder="例如：法语翻译、海外销售" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="招聘人数" prop="headcountMin"><div class="number-range"><el-input-number v-model="form.headcountMin" :min="0" :controls="false" placeholder="最低人数" /><span class="range-separator">—</span><el-input-number v-model="form.headcountMax" :min="form.headcountMin || 0" :controls="false" placeholder="最高人数" /><span class="range-unit">人</span></div></el-form-item></el-col>
            </el-row>
            <el-form-item label="职位描述">
              <div class="job-description-editor">
                <el-input v-model="form.jobDescription" type="textarea" :autosize="{ minRows: 7, maxRows: 14 }" placeholder="填写岗位职责、任职要求和补充说明" />
                <div class="job-description-toolbar">
                  <span>{{ (form.jobDescription || '').length }} 字符，支持粘贴较长的职位说明</span>
                  <el-button class="soft-action-button" :icon="FullScreen" @click="jobDescriptionEditorVisible=true">大窗编辑</el-button>
                </div>
              </div>
            </el-form-item>
          </div>

          <div class="form-section unified-form-section"><h3>客户信息</h3>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="客户编号"><ReadonlyField v-model="form.clientCode" :source="form.clientId ? 'auto' : 'editable'" :placeholder="form.clientId ? '选择客户后自动带出' : '新客户不填则自动生成'" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="客户领域"><ReadonlyField :model-value="form.clientDomain" source="auto" placeholder="选择客户后自动带出" /></el-form-item></el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="客户单号/项目标识"><el-input v-model="form.customerOrderNo" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><ProjectClientManagerField v-model="form.clientManagerId" v-model:reason="form.clientManagerChangeReason" :baseline-id="clientManagerBaseline" :baseline-name="form.clientManagerName" :project-id="form.id" project-type="recruitment" /></el-col>
            </el-row>
          </div>

          <div class="form-section unified-form-section"><h3>招聘要求</h3>
            <el-form-item label="外语/翻译方向"><RecruitmentLanguageDirections v-model="form.languageDirections" /></el-form-item>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="拟履职周期" prop="employmentRange"><el-date-picker v-model="form.employmentRange" type="daterange" value-format="YYYY-MM-DD" range-separator="至" start-placeholder="开始日期" end-placeholder="结束日期" style="width:100%" /></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="任职工作属地" prop="workLocation"><el-input v-model="form.workLocation" /></el-form-item></el-col>
            </el-row>
            <el-row :gutter="16">
              <el-col :xs="24" :md="12"><el-form-item label="拟入职时间"><el-radio-group v-model="form.targetOnboardType"><el-radio value="date">具体日期</el-radio><el-radio value="anytime">随时</el-radio></el-radio-group></el-form-item></el-col>
              <el-col :xs="24" :md="12"><el-form-item label="拟入职日期"><el-date-picker v-model="form.targetOnboardDate" value-format="YYYY-MM-DD" :disabled="form.targetOnboardType==='anytime'" style="width:100%" /></el-form-item></el-col>
            </el-row>
          </div>

          <el-collapse v-if="editorVisible" class="form-section unified-form-section">
            <el-collapse-item name="extended">
              <template #title><h3>扩展信息</h3></template>
              <el-row :gutter="16"><el-col :xs="24" :md="12"><el-form-item label="客户咨询时间"><el-date-picker v-model="form.customerConsultationTime" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col><el-col :xs="24" :md="12"><el-form-item label="客户确认时间"><el-date-picker v-model="form.customerConfirmationTime" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col></el-row>
              <el-form-item label="项目路径"><PathInput v-model="form.projectPath" @open="openPath(form.projectPath)" @copy="copyPath(form.projectPath)" /></el-form-item>
              <el-form-item label="报价单路径"><PathInput v-model="form.quotationPath" @open="openPath(form.quotationPath)" @copy="copyPath(form.quotationPath)" /></el-form-item>
              <ProjectContractFields v-if="editorVisible" module="recruitment" :client-id="form.clientId" :project-id="form.id"
                v-model:path="form.contractPath" v-model:files="form.contractFiles" :disabled="saving"
                @uploading-change="contractBusy = $event" />

              <el-form-item label="标题前缀">
                <el-input v-model="form.subjectPrefix" maxlength="50" show-word-limit clearable placeholder="可选，例如：紧急、请优先处理" />
              </el-form-item>
              <el-form-item label="会话标题预览">
                <div class="subject-preview-field">
                  <el-input v-model="form.emailSubjectPreview" type="textarea" :rows="2" />
                  <div class="subject-preview-toolbar">
                    <span>按“标题前缀、订单号、客户简称、客户单号/标识、项目名称”顺序生成</span>
                    <el-button class="soft-action-button" :icon="MagicStick" @click="generateEmailSubject">生成会话标题</el-button>
                  </div>
                </div>
              </el-form-item>
            </el-collapse-item>
          </el-collapse>

          <InternalProjectRolesForm v-if="editorVisible" v-model="form.roleAssignments" />

          <div v-if="form.id" class="form-section unified-form-section candidate-section">
            <div class="section-heading">
              <h3>简历人选管理</h3>
              <div class="candidate-heading-actions">
                <span>共 {{ candidateRows.length }} 人</span>
                <el-button class="soft-action-button" :icon="Plus" size="small" @click="openCandidateEditor()">新增候选人</el-button>
              </div>
            </div>
            <RecruitmentCandidateTable
              :dispatch="activeProject?.projectSubtype==='全职外派'" :rows="candidateRows" :loading="candidateLoading" :can-write="canWrite" :resume-sources="resumeSources"
              layout="cards"
              @edit="openCandidateEditor" @delete="removeCandidate" @refresh="loadCandidates"
              @row-updated="replaceCandidate" @source-created="addResumeSource"
            />
          </div>
        </AppForm>
      </div>
      <template #footer><div class="editor-footer"><el-button v-if="!form.id && canWrite" :disabled="saving || contractBusy" type="warning" plain @click="clearNewProject">清空</el-button><el-button @click="editorVisible=false">取消</el-button><el-button type="primary" :loading="saving" :disabled="contractBusy" @click="saveProject(false)">保存</el-button><ConversationAudiencePicker v-model="chatAudience" :disabled="saving" /><el-tooltip content="紧急预告仍需完成本页必填信息；会话将标记为紧急项目预告知。" placement="top"><el-button type="warning" plain :loading="saving" :disabled="contractBusy" @click="saveProject(false,true,true)">（紧急）项目预告知</el-button></el-tooltip>
        <el-button :loading="saving" :disabled="contractBusy" @click="saveProject(false,false,true)">保存并发送会话</el-button>
        </div></template>
    </DraggableFormDialog>

    <DraggableFormDialog v-model="jobDescriptionEditorVisible" title="编辑职位描述" width="min(900px, calc(100vw - 32px))" top="5vh" append-to-body class="job-description-dialog">
      <div class="job-description-dialog__body">
        <CollapsibleHint><p>可在此集中编辑岗位职责、任职要求及其他补充说明，内容会实时同步到项目表单。</p></CollapsibleHint>
        <el-input v-model="form.jobDescription" class="job-description-large-input" type="textarea" :rows="22" placeholder="填写岗位职责、任职要求和补充说明" />
        <div class="job-description-count">{{ (form.jobDescription || '').length }} 字符</div>
      </div>
      <template #footer><el-button type="primary" @click="jobDescriptionEditorVisible=false">完成</el-button></template>
    </DraggableFormDialog>

    <DraggableFormDialog v-model="progressVisible" width="min(760px, calc(100vw - 32px))" top="5vh" class="progress-dialog" :before-close="beforeProgressClose">
      <template #header>
        <div class="progress-dialog-heading">
          <span class="progress-dialog-title">项目进度</span>
          <span class="progress-dialog-order">{{ activeProject?.orderNo || '-' }}</span>
        </div>
      </template>
      <div class="progress-project-name">
        <span class="progress-project-name__label">项目名称</span>
        <InlineTextField
          :model-value="activeProject?.projectName"
          :editable="canWrite"
          label="项目名称"
          :maxlength="500"
          :save-field="(value) => saveDetailTextField(activeProject, 'projectName', value)"
          @conflict="refreshProgressProject"
        />
      </div>
      <ProjectProgressEntryForm v-if="canWrite" ref="recruitmentProgressEntryRef" :show-submit="false" :disabled="progressLoading || progressUpdating || !!editingProgressId" v-model="progressEntryForm" :statuses="projectStatuses(activeProject)" :saving="progressSaving" @submit="addProgress" />
      <el-timeline v-loading="progressLoading">
        <el-timeline-item v-for="item in progressRows" :key="item.id" :timestamp="formatDateTime(item.occurredAt)" :type="item.isSystem ? 'primary' : 'success'" placement="top">
          <el-card shadow="never">
            <template v-if="editingProgressId === item.id">
              <AppForm :ref="el => progressEditFormRef = el" :model="{ note: editingProgressNote, occurredAt: editingProgressOccurredAt }" :rules="progressRules" label-position="top" class="progress-edit-form" :disabled="progressUpdating">
                <el-form-item label="发生时间" prop="occurredAt">
                <el-date-picker v-model="editingProgressOccurredAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" placeholder="选择发生时间" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" />
                </el-form-item>
                <el-form-item label="进度说明" prop="note">
                  <el-input v-model="editingProgressNote" type="textarea" :rows="3" :maxlength="10000" :disabled="progressUpdating" show-word-limit placeholder="填写进度说明，支持粘贴截图" />
                </el-form-item>
              </AppForm>
            </template>
            <template v-else>
              <div class="progress-card-heading">
                <div v-if="item.fromStatus || item.toStatus"><b>{{ item.fromStatus ? statusLabel(item.fromStatus, activeProject) : '创建项目' }}</b><span> → </span><b>{{ item.toStatus ? statusLabel(item.toStatus, activeProject) : '补充记录' }}</b></div>
                <span v-else></span>
                <el-button v-if="canWrite && !item.isSystem" type="primary" link :disabled="progressSaving || progressUpdating" @click="startEditProgress(item)">编辑</el-button>
              </div>
              <CollapsibleHint><div class="progress-note"><ScreenshotText :text="item.note || '-'" /></div></CollapsibleHint>
              <small>{{ item.operatorName || '系统' }} · {{ item.isSystem ? '系统记录' : '人工记录' }}</small>
            </template>
          </el-card>
        </el-timeline-item>
      </el-timeline>
      <template #footer>
        <template v-if="canWrite && editingProgressId">
          <el-button :disabled="progressUpdating" @click="cancelEditProgress">取消编辑</el-button>
          <el-button type="primary" :loading="progressUpdating" @click="saveProgressEdit({ id: editingProgressId })">保存修改</el-button>
        </template>
        <el-button v-else-if="canWrite" :disabled="progressLoading" type="primary" :loading="progressSaving" @click="recruitmentProgressEntryRef?.submit()">添加记录</el-button>
        <el-button :disabled="progressSaving || progressUpdating" @click="progressVisible=false">关闭</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog v-model="candidateVisible" :title="`${activeProject?.projectName || activeProject?.orderNo || ''} 简历人选跟进情况表`" width="min(980px, calc(100vw - 32px))" top="5vh" append-to-body class="candidate-list-dialog">
      <div class="candidate-toolbar"><span>共 {{ candidateRows.length }} 人</span><el-button v-if="canWrite" type="primary" @click="openCandidateEditor()">新增候选人</el-button></div>
      <RecruitmentCandidateTable
        :dispatch="activeProject?.projectSubtype==='全职外派'" :rows="candidateRows" :loading="candidateLoading" :can-write="canWrite" :resume-sources="resumeSources"
        layout="cards"
        @edit="openCandidateEditor" @delete="removeCandidate" @refresh="loadCandidates"
        @row-updated="replaceCandidate" @source-created="addResumeSource"
      />
    </DraggableFormDialog>

    <DraggableFormDialog v-model="candidateEditorVisible" :title="candidateForm.id ? '编辑候选人' : '新增候选人'" width="min(760px, calc(100vw - 32px))" top="5vh" append-to-body class="candidate-editor-dialog">
      <template #header><DialogFieldSearchHeader v-model="candidateFieldSearch.fieldSearchKeyword.value" :title="candidateForm.id ? '编辑候选人' : '新增候选人'" :fetch-suggestions="candidateFieldSearch.fetchFieldSuggestions" @select="candidateFieldSearch.locateDialogField" @clear="candidateFieldSearch.clearFieldSearch"/></template><div ref="candidateBody" class="candidate-editor-body"><AppForm number-scope="talent" number-field="resourceCode" :number-active="candidateEditorVisible && !candidateForm.id && !candidateForm.personId" ref="candidateFormRef" :model="candidateForm" :rules="candidateRules" label-width="110px">
        <el-form-item label="复用人才档案"><InterpreterTalentSelect v-model="candidateForm.personId" :selected-label="candidateForm.candidateName" :allow-create="false" @select="handleCandidatePersonChange" /></el-form-item>
        <el-form-item label="候选人姓名" prop="candidateName"><el-input v-model="candidateForm.candidateName" /></el-form-item>
        <el-form-item label="联系方式" prop="contactInfo"><el-input v-model="candidateForm.contactInfo" placeholder="至少填写一种联系方式" /></el-form-item>
        <el-form-item label="简历路径" prop="resumePath"><el-input v-model="candidateForm.resumePath" placeholder="填写以个人名字命名的文件夹路径" /><small>这里填写以个人名字命名的文件夹路径。</small></el-form-item>
        <el-row :gutter="16"><el-col :xs="24" :md="12"><el-form-item label="简历来源"><el-select :model-value="candidateForm.resumeSourceId" filterable clearable :loading="candidateSourceSaving" :disabled="candidateSourceSaving" style="width:100%" @update:model-value="selectCandidateResumeSource"><el-option v-for="source in resumeSources" :key="source.id" :label="source.label" :value="source.id" /><el-option label="自定义添加" value="__add_resume_source__" /></el-select></el-form-item></el-col><el-col :xs="24" :md="12"><el-form-item label="实际入职日期"><el-date-picker v-model="candidateForm.actualOnboardDate" value-format="YYYY-MM-DD" style="width:100%" /></el-form-item></el-col></el-row>
        <div v-for="(interview, index) in candidateForm.interviews" :key="interview.localKey" class="candidate-interview-editor">
          <div class="candidate-interview-editor__heading">
            <span>{{ candidateInterviewLabel(interview.roundNo) }}日期与详情</span>
            <el-button v-if="index > 0 && index === candidateForm.interviews.length - 1" link type="danger" @click="removeLastCandidateInterview">移除本轮</el-button>
          </div>
          <el-form-item :label="`${candidateInterviewLabel(interview.roundNo)}日期`"><el-date-picker v-model="interview.interviewDate" value-format="YYYY-MM-DD" clearable style="width:100%" /></el-form-item>
          <el-form-item :label="`${candidateInterviewLabel(interview.roundNo)}详情`"><el-input v-model="interview.details" type="textarea" :autosize="{ minRows: 4, maxRows: 10 }" :placeholder="`填写${candidateInterviewLabel(interview.roundNo)}反馈、结论及后续安排`" /></el-form-item>
        </div>
        <div class="candidate-interview-actions"><el-button type="primary" plain @click="addCandidateInterview">增加下一轮面试</el-button></div>
        <el-collapse><el-collapse-item title="更多信息" name="legacy">
          <el-form-item label="当前阶段"><el-select v-model="candidateForm.stage" style="width:100%"><el-option v-for="item in candidateStageOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item>
          <el-row :gutter="16"><el-col :xs="24" :md="12"><el-form-item label="跟进人"><el-select v-model="candidateForm.ownerId" filterable clearable style="width:100%"><el-option v-for="user in activeUsers" :key="user.id" :label="userLabel(user)" :value="user.id" /></el-select></el-form-item></el-col></el-row>
          <el-row :gutter="16"><el-col :xs="24" :md="12"><el-form-item label="推荐时间"><el-date-picker v-model="candidateForm.recommendedAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col><el-col :xs="24" :md="12"><el-form-item label="原面试时间"><el-date-picker v-model="candidateForm.interviewAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col></el-row>
          <el-row :gutter="16"><el-col :xs="24" :md="12"><el-form-item label="Offer时间"><el-date-picker v-model="candidateForm.offerAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col><el-col :xs="24" :md="12"><el-form-item label="下次跟进"><el-date-picker v-model="candidateForm.nextFollowUpAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col></el-row>
          <el-form-item label="计划入职"><el-date-picker v-model="candidateForm.plannedOnboardDate" value-format="YYYY-MM-DD" style="width:100%" /></el-form-item>
          <el-form-item label="备注"><el-input v-model="candidateForm.remarks" type="textarea" :rows="3" /></el-form-item>
        </el-collapse-item></el-collapse>
      </AppForm></div>
      <template #footer><el-button @click="candidateEditorVisible=false">取消</el-button><el-button type="primary" :loading="candidateSaving" @click="saveCandidate">保存</el-button></template>
    </DraggableFormDialog>
    <ConsultationWorkReportDialog v-if="pendingReportId && !saving" :key="pendingReportId" :project-id="pendingReportId" project-type="recruitment" @saved="completeReport" />
  </el-card>
  <ProjectStatisticsDialog v-model="statisticsVisible" module="recruitment" />
<ResourceRequestEditor v-if="resourceRequestSource" editor-only :source-request="resourceRequestSource" @requests-changed="loadResourceRequestStatuses" @editor-closed="resourceRequestSource=null;loadResourceRequestStatuses()" />
</template>

<script setup>
import ProjectSupplementInput from '@/components/common/ProjectSupplementInput.vue'
import ProjectContractFields from '@/components/common/ProjectContractFields.vue'
import ProjectSubClientFields from '@/components/common/ProjectSubClientFields.vue'
import { projectSubClientFields, projectSubClientPayload } from '@/utils/projectSubClientPayload'
import ProjectDateAdjustment from '@/components/common/ProjectDateAdjustment.vue'
import { useFilterSession } from '@/composables/useFilterSession'


import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

const props=defineProps({embedded:Boolean,myProjects:Boolean})
import {managedProjectFilters} from '@/utils/managedProjectFilters'
import ExistingClientAutocomplete from '@/components/common/ExistingClientAutocomplete.vue'
import ProjectProgressEntryForm from '@/components/common/ProjectProgressEntryForm.vue'
import {businessDateTimeInputValue} from '@/utils/dateTime'
import ConsultationWorkReportDialog from '@/views/client/components/ConsultationWorkReportDialog.vue'
import { useProjectCreationReport } from '@/composables/useProjectCreationReport'

import ProjectTaskPopover from '@/components/common/ProjectTaskPopover.vue'
import {useProjectDelivery} from '@/composables/useProjectDelivery'
import ConversationAudiencePicker from '@/components/common/ConversationAudiencePicker.vue'
const {sendConversation,chatAudience}=useProjectDelivery('recruitment')
import ClientFullNameInput from '@/components/common/ClientFullNameInput.vue'
import ProjectStatisticsDialog from '@/components/common/ProjectStatisticsDialog.vue'
const statisticsVisible=ref(false)
import ProjectClientContactFields from '@/components/common/ProjectClientContactFields.vue'
import ProjectCustomerRequirements from '@/components/common/ProjectCustomerRequirements.vue'
import {emptyProjectContactDetails,projectContactPayload} from '@/utils/projectClientContacts'

import ClientNameGuidance from '@/components/common/ClientNameGuidance.vue'
import {useProjectStatusSync} from '@/composables/useProjectStatusSync'
const BusinessFinanceEditor = defineAsyncComponent(() => import('./BusinessFinance.vue'))
import ProjectClientManagerField from '@/components/common/ProjectClientManagerField.vue'
import ProjectClientManagerHistory from '@/components/common/ProjectClientManagerHistory.vue'
const clientManagerBaseline = ref(localStorage.getItem('user_id') || '')
import OrderedTableColumns from '@/components/common/OrderedTableColumns.vue'
import { recruitmentProjectDetailItems, formatDate, formatDateTime, headcountText, languageText, fullPeriodText, periodText, feeText } from '@/utils/recruitmentProjectDetail'
import ProjectExportMenu from '@/components/common/ProjectExportMenu.vue'
import { defineAsyncComponent, computed, h, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getProjectStatusOptions, getProjectStatusLabel } from '@/utils/projectStatus'
import { ElMessage, ElMessageBox, ElRadio, ElRadioGroup, ElDatePicker } from 'element-plus'
import { ArrowRight, CaretBottom, Check, FullScreen, MagicStick, Plus } from '@element-plus/icons-vue'
import TableExpandButton from '@/components/common/TableExpandButton.vue'
import BusinessDetailPopover from '@/components/common/BusinessDetailPopover.vue'
import InlineTextField from '@/components/common/InlineTextField.vue'
import InternalProjectRolesForm from '@/components/common/InternalProjectRolesForm.vue'
import ClickableColumnHeader from '@/components/common/ClickableColumnHeader.vue'
import { PROJECT_LIST_COLUMN_WIDTHS } from '@/constants/projectListTable'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import ProjectConsultationLinkBar from '@/components/consultation/ProjectConsultationLinkBar.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import GeneratedProjectNameInput from '@/components/common/GeneratedProjectNameInput.vue'
import PathActionButtons from '@/components/common/PathActionButtons.vue'
import PathInput from '@/components/common/PathInput.vue'
import BatchDeleteToolbar from '@/components/common/BatchDeleteToolbar.vue'
import AdvancedFilterPopover from '@/components/common/AdvancedFilterPopover.vue'
import CompactFilterGrid from '@/components/common/CompactFilterGrid.vue'
import ListFilterSelect from '@/components/common/ListFilterSelect.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import ProjectListRowActions from '@/components/common/ProjectListRowActions.vue'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import { useBatchDelete } from '@/composables/useBatchDelete'
import { useTableColumns } from '@/composables/useTableColumns'
import { useFormDraft } from '@/composables/useFormDraft'
import { useResourceRequestStatuses } from '@/composables/useResourceRequestStatuses'
import { buildEmailSubject, extractSubjectPrefix } from '@/utils/emailSubject'
import { hasPermission } from '@/utils/permission'
import { fetchProjectClientSuggestions } from '@/utils/projectClientAutocomplete'
import { copyTextToClipboard } from '@/utils/clipboard'
import { launchOpenPath } from '@/utils/openPath'
import { getClients } from '@/api/clients'
import { getUsers } from '@/api/users'
import { getRecruitmentTalents, getTalent } from '@/api/talents'
import projectApi from '@/api'
import InterpreterTalentSelect from './interpretation/InterpreterTalentSelect.vue'
import { getProjectLanguages } from '@/api/projectLanguages'
import {
  createRecruitmentCandidate, createRecruitmentProject, createRecruitmentResumeSource,
  getMonthlyOrderOptions, generateMonthlyOrder, adjustMonthlyOrder,
  deleteRecruitmentCandidate, deleteRecruitmentProject, getRecruitmentCandidates,
  getRecruitmentProgress, getRecruitmentProject, getRecruitmentProjectPage,
  getRecruitmentProjects, getRecruitmentResumeSources, patchRecruitmentProjectStatus, previewRecruitmentProjectName, updateRecruitmentCandidate,
  resetRecruitmentProjectIdempotency, updateRecruitmentProgress, updateRecruitmentProject, updateRecruitmentProjectTextField,
} from '@/api/recruitmentProjects'
import RecruitmentLanguageDirections from '@/components/common/LanguageDirectionsEditor.vue'
import RecruitmentCandidateTable from './recruitment/RecruitmentCandidateTable.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import { countActiveFilters, createFilterModel, isBlankFilter, resetFilterModel, serializeFieldFilters } from '@/utils/listFieldFilters'

const canWrite = hasPermission('projects:write')
const generatingOrders = reactive(new Set())
const monthlyActions = row => {
  if (!canWrite || row.projectSubtype !== '全职外派') return []
  const disabled = generatingOrders.has(row.id)
  if (row.dispatchMonth) return [{ command: 'adjust-month', label: '调整子订单月份', disabled }]
  return row.orderNo.includes('.') ? [] : [
    { command: 'monthly-order', label: '生成子订单', disabled },
    { command: 'specified-month', label: '指定月份生成子订单', disabled },
  ]
}

async function handleMonthlyOrder(row, command) {
  if (!monthlyActions(row).some(action => action.command === command && !action.disabled)) return
  generatingOrders.add(row.id)
  try {
    const adjusting = command === 'adjust-month'
    const specified = command === 'specified-month'
    const { months, previous } = adjusting
      ? { months: [row.dispatchMonth], previous: row.dispatchMonth }
      : await getMonthlyOrderOptions(row.id)
    const selected = ref(months[0])
    if (adjusting || specified) {
      await ElMessageBox({
        title: adjusting ? '调整子订单月份' : '指定月份生成子订单',
        message: () => h('div', [
          h('p', adjusting ? `当前子订单 ${row.orderNo}（${previous}）` : `母订单 ${row.orderNo}`),
          h(ElDatePicker, {
            type: 'month', valueFormat: 'YYYY-MM', format: 'YYYY 年 MM 月', clearable: false,
            modelValue: selected.value, 'aria-label': '子订单月份',
            'onUpdate:modelValue': value => { selected.value = value },
          }),
          h('p', `子订单号 ${row.orderNo.split('.')[0]}.0${selected.value.slice(-2)}`),
          adjusting && h('small', '调整月份会同步修改订单号，保留人选、薪资和原生成顺序。'),
        ]),
        showCancelButton: true, cancelButtonText: '取消', confirmButtonText: adjusting ? '确认调整' : '生成子订单',
      })
      if (adjusting && selected.value === previous) return
    } else if (!previous) {
      await ElMessageBox({
        title: '首次生成子订单',
        message: () => h('div', [
          h('div', `请选择 ${row.orderNo} 的起始月份，之后每次生成顺延一个月。`),
          h(ElRadioGroup, {
            modelValue: selected.value,
            'onUpdate:modelValue': value => { selected.value = value },
          }, () => months.map((value, index) => h(ElRadio, {
            key: value, value, label: `${index ? '下个月' : '本月'}（${value}）`,
          }))),
        ]),
        showCancelButton: true, cancelButtonText: '取消', confirmButtonText: '生成子订单',
      })
    }
    const child = adjusting
      ? await adjustMonthlyOrder(row.id, selected.value, previous)
      : await generateMonthlyOrder(row.id, selected.value, previous, specified)
    ElMessage.success(`${adjusting ? '已调整为' : '已生成'} ${child.month} 子订单 ${child.orderNo}`)
    if (!adjusting) expandedOrders.add(row.id)
    await fetchData()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error?.response?.data?.detail || error?.detail || error?.message || '子订单操作失败，请刷新后重试')
  } finally {
    generatingOrders.delete(row.id)
  }
}
const route = useRoute()
const router = useRouter()
const { load: loadResourceRequestStatuses, actionLabel: resourceRequestActionLabel } = useResourceRequestStatuses('recruitment')
const ResourceRequestEditor=defineAsyncComponent(()=>import('@/views/resource/ResourceRequests.vue'))
const resourceRequestSource=ref(null)
const startResourceRequest=row=>{if(!resourceRequestSource.value)resourceRequestSource.value={sourceType:'recruitment',sourceProjectId:row.id}}
const highlightedProjectId = ref('')
const subtypeOptions = ['全职外派','兼职猎头','全职猎头'].map(value => ({ label: value, value }))
const projectStatuses = project => getProjectStatusOptions('recruitment', project?.projectSubtype)
const statusOptions = projectStatuses().map(item => item.value === 'probation'
  ? { ...item, label: '已入职保用期 / 已派遣/执行中' } : item)
const candidateStageOptions = [['screening','待筛选'],['recommended','已推荐'],['interviewing','面试中'],['offer','Offer阶段'],['pending_onboard','待入职'],['onboarded','已入职'],['rejected','已淘汰']].map(([value,label]) => ({value,label}))
const statusLabel = (value, project) => getProjectStatusLabel('recruitment', value, project?.projectSubtype)
const statusType = (value) => ({ pending_setup:'info', sourcing:'primary', recommending:'warning', interviewing:'warning', offer_negotiation:'warning', pending_onboard:'primary', probation:'success', full_time_dispatch:'success', cancelled:'danger', closed:'success' }[value] || 'info')
const candidateStageLabel = (value) => candidateStageOptions.find((item) => item.value === value)?.label || value || '-'

// 顺序严格对应业务字段清单；序号、操作是结构列，不参与字段设置。
const tableColumns = [
  {key:'orderNo',label:'订单号',width:PROJECT_LIST_COLUMN_WIDTHS.orderNo + 84,tooltip:false,clickHint:'点击订单号查看项目详情'},
  {key:'projectSubtype',label:'项目子类型',width:130},
  {key:'projectName',label:'项目名称',minWidth:PROJECT_LIST_COLUMN_WIDTHS.projectName,tooltip:false,clickHint:'点击项目名称查看项目进度'},
  {key:'jobDescription',label:'职位描述',minWidth:PROJECT_LIST_COLUMN_WIDTHS.longText,tooltip:false,clickHint:'点击职位描述查看完整内容'},
  {key:'positionTitle',label:'职位名称/类型',width:118},
  {key:'headcount',label:'招聘人数',width:PROJECT_LIST_COLUMN_WIDTHS.shortCount},
  {key:'clientManagerName',label:'现客户经理',width:PROJECT_LIST_COLUMN_WIDTHS.personName},
  {key:'projectStatus',label:'项目状态',width:PROJECT_LIST_COLUMN_WIDTHS.projectStatus + 34},
  {key:'clientShortName',label:'客户简称',width:PROJECT_LIST_COLUMN_WIDTHS.clientNamePath,clickHint:'点击客户简称查看关联信息'},
  {key:'clientCode',label:'客户编号',width:96},
  {key:'clientName',label:'客户全称',minWidth:135},
  {key:'clientDomain',label:'客户领域',width:110},
  {key:'contactName',label:'子客户/联系人',width:115},
  {key:'customerOrderNo',label:'客户单号/项目标识',width:135},
  {key:'languageSummary',label:'外语/翻译方向',width:130},
  {key:'targetOnboard',label:'拟入职日期',width:PROJECT_LIST_COLUMN_WIDTHS.dateShort},
  {key:'employmentPeriod',label:'拟履职周期',width:144},
  {key:'workLocation',label:'任职工作属地',width:120},
  {key:'serviceFee',label:'服务费用',width:88},
  {key:'candidateCount',label:'简历人选数',width:124,clickHint:'点击人数查看候选人跟进情况'},
  {key:'customerConsultationTime',label:'客户咨询时间',width:PROJECT_LIST_COLUMN_WIDTHS.dateTime},
  {key:'customerConfirmationTime',label:'客户确认时间',width:PROJECT_LIST_COLUMN_WIDTHS.dateTime},
  {key:'quotationPath',label:'报价单路径',minWidth:155},
  {key:'contractPath',label:'合同路径',minWidth:155},
  {key:'projectPath',label:'项目路径',minWidth:155},
  {key:'remarks',label:'备注',minWidth:140},
  {key:'emailSubjectPreview',label:'会话标题预览',minWidth:165},
  {key:'socialPostRequest',label:'发圈请求',minWidth:150},
  {key:'resourceRequest',label:'资源请求',minWidth:150},
  {key:'createdAt',label:'创建时间',width:PROJECT_LIST_COLUMN_WIDTHS.dateTime},
  {key:'updatedAt',label:'更新时间',width:PROJECT_LIST_COLUMN_WIDTHS.dateTime},
]
const defaultColumnKeys = [
  'orderNo','projectSubtype','projectName','jobDescription','headcount','projectStatus','clientShortName',
  'languageSummary','targetOnboard','employmentPeriod','workLocation','candidateCount',
]
const dateTimeColumnKeys = new Set(['customerConsultationTime', 'customerConfirmationTime', 'createdAt', 'updatedAt'])
const { selectedKeys: visibleColumnKeys, isVisible, reset: resetColumns } = useTableColumns('recruitment-details-v5', tableColumns, defaultColumnKeys,{keyAliases:{subClientShortName:'clientShortName'}})
const visibleColumns = computed(() => tableColumns.filter((item) => isVisible(item.key)))
const summarizeDetail = (value, maxLength = 80) => {
  const text = String(value || '').replace(/\s+/g, ' ').trim()
  return text.length > maxLength ? `${text.slice(0, maxLength)}…` : text
}
const detailItems = recruitmentProjectDetailItems

const rows = ref([]); const loading = ref(true); const users = ref([]); const clients = ref([]); const resumeSources = ref([]); const talentOptions = ref([]); const languages = ref([]); const projectTableRef = ref(null)
const activeUsers = computed(() => users.value.filter((item) => item.is_active !== false))
const managerUserOptions = computed(() => { const current = users.value.find((item) => item.id === form.clientManagerId); return current && !current.is_active ? [current, ...activeUsers.value] : activeUsers.value })
const userLabel = (user) => user.full_name || user.username
const userOptionLabel = (user) => `${userLabel(user)}${user.is_active === false ? '（已停用）' : ''}`
const clientDomainText = (item) => [item?.field_level1, item?.field_level2].filter(Boolean).join(' / ')
const clientOptions = computed(() => clients.value.flatMap((client) => [
  {
    value:`client:${client.id}`,label:client.client_short_name || client.client_name,
    clientId:client.id,subClientId:'',clientShortName:client.client_short_name || '',
    clientCode:client.client_code || '',clientName:client.client_name || '',
    clientDomain:clientDomainText(client),
    managerContact:client.manager_contact || '',
  },
  ...((client.sub_clients || []).map((sub) => ({
    value:`sub:${sub.id}`,label:`${client.client_short_name || client.client_name} / ${sub.client_short_name || sub.client_name}`,
    clientId:client.id,subClientId:sub.id,clientShortName:sub.client_short_name || '',
    clientCode:sub.sub_client_code || '',clientName:sub.client_name || '',
    clientDomain:clientDomainText(sub),
    managerContact:sub.manager_contact || client.manager_contact || '',
  }))),
]))

const pagination = reactive({page:1,limit:10,total:0})
useFilterSession("views/project/RecruitmentProjects.vue", { pagination })
const {deleteMode,deleting,selectedRows,enterDeleteMode,exitDeleteMode,handleDeleteSelectionChange,confirmBatchDelete}=useBatchDelete({rows,tableRef:projectTableRef,pagination,deleteRow:(row)=>deleteRecruitmentProject(row.id),getLabel:(row)=>row.orderNo||row.projectName,reload:()=>fetchData(),entityName:'招聘项目'})
const searchForm = reactive({keyword:'',projectStatus:'',clientManagerId:'',employmentRange:[],clientSelection:'',languageId:'',targetOnboardRange:[],createdRange:[]})

const projectStatusSavingIds = ref(new Set())
const advancedVisible = ref(false)
const recruitmentFilterFields=[
  {key:'orderNo',label:'订单号',type:'text'},{key:'projectName',label:'项目名称',type:'text'},
  {key:'jobDescription',label:'职位描述',type:'text'},{key:'positionTitle',label:'职位名称/类型',type:'text'},
  {key:'headcount',label:'招聘人数',type:'number-range',wide:true,min:0},
  {key:'clientManagerName',apiKey:'client_manager_id',label:'客户经理',type:'select',options:()=>activeUsers.value.map((user)=>({label:userLabel(user),value:user.id}))},
  {key:'projectSubtype',label:'项目子类型',type:'select',options:subtypeOptions},
  {key:'projectStatus',label:'项目状态',type:'select',options:statusOptions},
  {key:'clientShortName',label:'客户简称',type:'text'},{key:'clientCode',label:'客户编号',type:'text'},
  {key:'clientName',label:'客户全称',type:'text'},{key:'clientDomain',label:'客户领域',type:'text'},
  {key:'contactName',label:'子客户/联系人',type:'text'},{key:'customerOrderNo',label:'客户单号/项目标识',type:'text'},
  {key:'languageSummary',apiKey:'language_id',label:'外语/翻译方向',type:'select',options:()=>languages.value.map((item)=>({label:item.label,value:item.id}))},
  {key:'targetOnboard',apiKey:'target_onboard_date',label:'拟入职日期',type:'date-range',wide:true},
  {key:'employmentPeriod',label:'拟履职周期',type:'date-range',wide:true},
  {key:'workLocation',label:'任职工作属地',type:'text'},
  {key:'serviceFee',apiKey:'service_fee_amount',label:'服务费用',type:'number-range',wide:true,min:0,precision:2},
  {key:'candidateCount',label:'简历人选数',type:'number-range',wide:true,min:0},
  {key:'customerConsultationTime',label:'客户咨询时间',type:'date-range',wide:true},
  {key:'customerConfirmationTime',label:'客户确认时间',type:'date-range',wide:true},
  {key:'remarks',label:'备注',type:'text'},{key:'createdAt',label:'创建时间',type:'date-range',wide:true},{key:'updatedAt',label:'更新时间',type:'date-range',wide:true},
]
Object.assign(searchForm,createFilterModel(recruitmentFilterFields),{keyword:''})
useFilterSession("views/project/RecruitmentProjects.vue", { searchForm })

const recruitmentAdvancedFilterFields=recruitmentFilterFields.filter((item)=>item.key!=='projectStatus')
const advancedCount = computed(() => countActiveFilters(searchForm,recruitmentAdvancedFilterFields))
const headerFilterDefinition=(key)=>recruitmentFilterFields.find((item)=>item.key===key)||null
let searchTimer = null; let controller = null; let sequence = 0
const buildFilters = () => {
  return {
    keyword: searchForm.keyword.trim() || undefined,
    field_filters:managedProjectFilters(serializeFieldFilters(searchForm,recruitmentFilterFields),props.myProjects,localStorage.getItem('user_id')),
  }
}
const expandedOrders = reactive(new Set())
const expandAllOrders = ref(false)
const projectNumbers = computed(() => new Map(rows.value.map((row, index) =>
  [row.id, (pagination.page - 1) * pagination.limit + index + 1])))
const visibleProjectRows = computed(() => rows.value.flatMap(row =>
  expandedOrders.has(row.id) ? [row, ...(row.subOrders || [])] : [row]))
function toggleOrder(id) {
  if (expandedOrders.has(id)) expandedOrders.delete(id)
  else expandedOrders.add(id)
}
function toggleAllOrders() {
  expandAllOrders.value = !expandAllOrders.value
  expandedOrders.clear()
  if (expandAllOrders.value) rows.value.forEach(row => expandedOrders.add(row.id))
}
const fetchData = async () => { controller?.abort(); controller=new AbortController(); const current=++sequence; loading.value=true; try { const filters=buildFilters(); const page=await getRecruitmentProjectPage({group_monthly:true,skip:(pagination.page-1)*pagination.limit,limit:pagination.limit,...filters},{signal:controller.signal}); if(current!==sequence)return; rows.value=page?.items||[]
  if (expandAllOrders.value || hasActiveListFilters()) {
    for (const row of rows.value) if (row.subOrders?.length) expandedOrders.add(row.id)
  }
  pagination.total=page?.total||0 } catch(error){ if(error?.code!=='ERR_CANCELED'&&current===sequence) ElMessage.error(error?.detail||'网络异常，招聘项目列表未刷新，请检查网络后重试') } finally { if(current===sequence)loading.value=false } }
const hasActiveListFilters = () => Object.values(searchForm).some((value) => Array.isArray(value) ? value.length > 0 : Boolean(String(value || '').trim()))
const saveDetailTextField = async (row, field, value) => {
  const updated = await updateRecruitmentProjectTextField(row.id, field, value, row.updatedAt)
  Object.assign(row, updated)
  if (hasActiveListFilters()) void fetchData()
  return updated
}
const loadReferenceData=async()=>{const results=await Promise.allSettled([getUsers({skip:0,limit:500}),getClients({skip:0,limit:500}),getRecruitmentResumeSources(),Promise.resolve([]),getProjectLanguages()]);users.value=results[0].status==='fulfilled'?(results[0].value||[]):[];clients.value=results[1].status==='fulfilled'?(results[1].value||[]):[];resumeSources.value=results[2].status==='fulfilled'?(results[2].value||[]):[];talentOptions.value=results[3].status==='fulfilled'?(results[3].value||[]):[];languages.value=results[4].status==='fulfilled'?(results[4].value||[]):[]}
const projectRowClass = ({row}) => [
  row.dispatchMonth ? 'dispatch-child-row' : row.subOrders?.length ? 'dispatch-parent-row' : '',
  String(row.id) === highlightedProjectId.value ? 'workbench-target-row' : '',
].filter(Boolean).join(' ')
const focusRouteProject=async(editorReady=Promise.resolve())=>{const projectId=String(route.query.projectId||'');if(!projectId)return;try{const detail=await getRecruitmentProject(projectId);highlightedProjectId.value=projectId;searchForm.keyword=detail.orderNo||'';pagination.page=1;const listPromise=fetchData();if(route.query.openEditor==='1'){await editorReady;await openEdit(detail,true);const query={...route.query};delete query.openEditor;await router.replace({query})}await Promise.all([listPromise,editorReady])}catch(error){ElMessage.error(error?.detail||'定位招聘项目失败')}}
const handleTextSearch = (value) => { clearTimeout(searchTimer); if(!value)return handleSearch(); searchTimer=setTimeout(handleSearch,400) }
const handleSearch = () => { exitDeleteMode(); clearTimeout(searchTimer); pagination.page=1; fetchData() }
const updateConfiguredFilter=(key,value)=>{searchForm[key]=value}
const handleConfiguredTextInput=(value)=>handleTextSearch(value)
const resetSearch = () => { searchForm.keyword='';resetFilterModel(searchForm,recruitmentFilterFields);handleSearch() }
const clearAdvanced = () => { resetFilterModel(searchForm,recruitmentAdvancedFilterFields);handleSearch() }
const handlePageChange = () => { exitDeleteMode(); fetchData() }
const handleSizeChange = () => { exitDeleteMode(); pagination.page=1; fetchData() }

const emptyForm = () => ({...emptyProjectContactDetails(),id:'',orderNo:'', projectDate:'', projectDateAdjustments:[],projectName:'',jobDescription:'',projectSubtype:'',positionTitle:'',headcountMin:null,headcountMax:null,projectStatus:'pending_setup',clientId:'',...projectSubClientFields(),clientSelection:'',clientShortName:'',clientCode:'',clientName:'',clientDomain:'',contactName:'',customerOrderNo:'',clientManagerId:localStorage.getItem('user_id')||'',clientManagerChangeReason:'',managerContact:'',targetOnboardType:'date',targetOnboardDate:'',employmentRange:[],workLocation:'',financeDraft:null,customerConsultationTime:'',customerConfirmationTime:'',projectPath:'',quotationPath:'',contractPath:'',contractFiles:[],remarks:'',subjectPrefix:'',emailSubjectPreview:'',languageDirections:[],roleAssignments:[]})
const financeRow = ref(null)
const financeLoading = ref(false)
const financeScope = () => JSON.stringify([form.clientId, form.secondSubClientId || form.subClientId,
  form.subClientShortName, form.secondSubClientShortName, form.positionTitle, form.projectSubtype, form.headcountMin, form.headcountMax])
function saveFinanceDraft(payload) {
  form.financeDraft = { scope: financeScope(), payload }
}
async function openFinance() {
  if (financeLoading.value) return
  const id = form.id
  const scope = financeScope()
  financeLoading.value = true
  try {
    if (id) {
      financeRow.value = { id }
      return
    }
    const reuse = form.financeDraft?.scope === scope
    if (form.financeDraft && !reuse) {
      await ElMessageBox.confirm('客户、职位、子类型或人数已变化。重新按当前资料填写价格与付款？原暂存内容会在再次暂存后替换。', '核对价格与付款')
    }
    const row = await projectApi.get('/business-finance/recruitment/draft', { params: {
      client_id: form.clientId || undefined, sub_client_id: form.secondSubClientId || form.subClientId || undefined,
      order_no: form.orderNo, position_title: form.positionTitle, project_subtype: form.projectSubtype || undefined,
      headcount: form.headcountMin ?? form.headcountMax ?? undefined,
    } })
    if (!editorVisible.value || form.id || scope !== financeScope()) return
    if (reuse) row.payload = { ...row.payload, ...form.financeDraft.payload }
    financeRow.value = { ...row, client_name: form.clientShortName, project_name: form.projectName,
      project_status: form.projectStatus, project_subtype: form.projectSubtype, order_no: form.orderNo || '新增招聘项目' }
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error?.detail || '价格与付款加载失败')
  } finally { financeLoading.value = false }
}
const contractBusy = ref(false)
const form = reactive(emptyForm()); const formRef=ref(); const editorBodyRef=ref(); const editorVisible=ref(false); const jobDescriptionEditorVisible=ref(false); const saving=ref(false); const nameLoading=ref(false); const nameManuallyEdited=ref(false); const editorTitle=computed(()=>form.id?'编辑招聘项目':'新增招聘项目')
const { beginDraft, pauseDraft, clearDraft, startFreshDraft } = useFormDraft({
  namespace: 'recruitment-project', form, createDefault: emptyForm, formRef,
  applyDraft: (draft, key, { initial }) => {
    if (key.startsWith('edit:') && !Array.isArray(draft.contractFiles)) draft.contractFiles = initial.contractFiles
    Object.assign(form, emptyForm(), draft)
    nameManuallyEdited.value = Boolean(draft.projectName)
  },
})
const showManagerContactInput=computed(() => !form.clientId && Boolean(form.clientShortName?.trim() || form.clientName?.trim()))
let submitLocked=false
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(editorBodyRef)
let autoNameTimer=null; let namePreviewRequestId=0
const rules = { clientName:[{required:true,pattern:/\S/,message:'请输入客户全称',trigger:['blur','change']}], clientShortName:[{required:true,pattern:/\S/,message:'请输入客户简称',trigger:['blur','change']}], projectStatus:[{required:true,message:'请选择项目状态',trigger:'change'}], positionTitle:[{required:true,message:'请输入职位名称/类型',trigger:'blur'}], headcountMin:[{required:true,message:'请输入招聘人数',trigger:'change'}], employmentRange:[{required:true,message:'请选择拟履职周期',trigger:'change'}], workLocation:[{required:true,message:'请输入任职工作属地',trigger:'blur'}] }
const resolveManagerByName = (name) => {
  const exact = activeUsers.value.filter((user) => userLabel(user) === String(name || '').trim())
  if (exact.length === 1) return exact[0].id
  const fallback = activeUsers.value.filter((user) => userLabel(user) === '欧阳靖琳')
  return fallback.length === 1 ? fallback[0].id : ''
}
const fetchClientSuggestions = fetchProjectClientSuggestions
const handleClientSelect = (item) => {
  Object.assign(form, {
    clientId:item?.parent_client_id||item?.id||'',
    ...projectSubClientFields({subClientId:item?.sub_client_id,parentClientShortName:item?.parent_client_short_name}),
    clientShortName:item?.client_short_name||'',clientCode:item?.client_code||'',
    clientName:item?.client_name||'',clientDomain:item?.client_domain||'',
    managerContact:item?.manager_contact||'',
  })
}
const handleClientShortNameInput = () => {
  const hadSelectedClient=Boolean(form.clientId||form.subClientId)
  Object.assign(form,{clientId:'',...projectSubClientFields(),clientCode:'',clientDomain:'',managerContact:''})
  if(hadSelectedClient)form.clientName=''
}
const clearSelectedClient = () => {
  Object.assign(form,{clientId:'',...projectSubClientFields(),clientShortName:'',clientCode:'',clientName:'',clientDomain:'',managerContact:''})
}
const resetForm = () => { jobDescriptionEditorVisible.value=false; Object.assign(form,emptyForm()); nameManuallyEdited.value=false; namePreviewRequestId+=1; formRef.value?.clearValidate(); clearFieldSearch() }
const onEditorClosed = () => { financeRow.value=null; pauseDraft(); resetForm() }
const resetEditorScroll=async()=>{await nextTick();editorBodyRef.value?.scrollTo({top:0,behavior:'auto'})}
const clearNewProject=async()=>{
  if(form.id||saving.value||submitLocked)return
  try{await ElMessageBox.confirm('清空当前新增内容及草稿，恢复新增时的默认值。是否继续？','清空新增项目',{type:'warning',confirmButtonText:'清空',cancelButtonText:'取消',closeOnClickModal:false})}catch{return}
  if(form.id||saving.value||submitLocked)return
  clearDraft();clearTimeout(autoNameTimer);nameLoading.value=false
  resetForm();resetRecruitmentProjectIdempotency()
  clientManagerBaseline.value=localStorage.getItem('user_id')||''
  activeProject.value=null;candidateRows.value=[]
  await resetEditorScroll()
  formRef.value?.clearValidate()
  startFreshDraft('create')
  ElMessage.success('已清空当前新增内容及草稿')
}
const openAdd = async () => { resetForm(); resetRecruitmentProjectIdempotency(); clientManagerBaseline.value=localStorage.getItem('user_id')||''; editorVisible.value=true; await resetEditorScroll(); await beginDraft('create') }
const openEdit = async (row,useProvidedDetail=false) => { try { const item=useProvidedDetail?row:await getRecruitmentProject(row.id); const clientSelection=item.subClientId?`sub:${item.subClientId}`:(item.clientId?`client:${item.clientId}`:''); const selectedClient=clientOptions.value.find((option)=>option.value===clientSelection); Object.assign(form,emptyForm(),item,{...projectSubClientFields(item),contractPath:item.contractPath||'',contractFiles:[...(item.contractFiles||[])],employmentRange:item.employmentStart&&item.employmentEnd?[item.employmentStart,item.employmentEnd]:[],clientSelection,managerContact:selectedClient?.managerContact||item.managerContact||''}); form.clientManagerId=item.clientManagerId||'';form.clientManagerChangeReason='';clientManagerBaseline.value=form.clientManagerId;form.subjectPrefix=(extractSubjectPrefix(item.emailSubjectPreview,{...form,managerContact:''})||extractSubjectPrefix(item.emailSubjectPreview,form)); nameManuallyEdited.value=Boolean(item.projectName); activeProject.value=item; candidateRows.value=[]; editorVisible.value=true; await resetEditorScroll(); await beginDraft(`edit:${item.id}`); void loadCandidates() } catch(error){ElMessage.error(error?.detail||'项目详情加载失败')} }
const clean = (value) => value===''?null:value
const buildPayload = () => ({...projectContactPayload(form),projectName:clean(form.projectName),jobDescription:clean(form.jobDescription),positionTitle:clean(form.positionTitle),projectSubtype:clean(form.projectSubtype),headcountMin:form.headcountMin,headcountMax:form.headcountMax??form.headcountMin,projectStatus:form.projectStatus,clientId:clean(form.clientId),...projectSubClientPayload(form),clientShortName:clean(form.clientShortName?.trim()),clientCode:clean(form.clientCode?.trim()),clientName:clean(form.clientName?.trim()),managerContact:clean(form.managerContact?.trim()),contactName:clean(form.contactName),customerOrderNo:clean(form.customerOrderNo),clientManagerId:clean(form.clientManagerId),clientManagerChangeReason:clean(form.clientManagerChangeReason),targetOnboardType:form.targetOnboardType,targetOnboardDate:form.targetOnboardType==='anytime'?null:clean(form.targetOnboardDate),employmentStart:form.employmentRange?.[0]||null,employmentEnd:form.employmentRange?.[1]||null,workLocation:clean(form.workLocation),customerConsultationTime:clean(form.customerConsultationTime),customerConfirmationTime:clean(form.customerConfirmationTime),projectPath:clean(form.projectPath),quotationPath:clean(form.quotationPath),contractPath:clean(form.contractPath),contractFiles:form.contractFiles,remarks:clean(form.remarks),emailSubjectPreview:clean(form.emailSubjectPreview),expectedUpdatedAt:form.updatedAt||null,roleAssignments:form.roleAssignments,languageDirections:form.languageDirections.filter((item)=>item.sourceLanguageId).map((item)=>({...item,targetLanguageId:item.directionType==='translation'?item.targetLanguageId:null}))})
const projectNamePayload = () => ({
  employmentStart: form.employmentRange?.[0] || null,
  employmentEnd: form.employmentRange?.[1] || null,
  workLocation: form.workLocation?.trim() || null,
  positionTitle: form.positionTitle?.trim() || null,
  languageDirections: form.languageDirections
    .filter((item) => item.sourceLanguageId)
    .map((item) => ({ ...item, targetLanguageId: item.directionType === 'translation' ? item.targetLanguageId : null })),
})
const hasCompleteProjectNameSource = (payload) => (
  payload.employmentStart
  && payload.employmentEnd
  && payload.workLocation
  && payload.positionTitle
  && payload.languageDirections.length > 0
  && payload.languageDirections.every((item) => item.directionType !== 'translation' || item.targetLanguageId)
)
const previewProjectName = async ({ automatic = false } = {}) => {
  const payload = projectNamePayload()
  if (!hasCompleteProjectNameSource(payload)) {
    if (!automatic) ElMessage.warning('请先填写拟履职周期、工作属地、外语/翻译方向和职位名称')
    return
  }
  const currentRequestId = ++namePreviewRequestId
  if (!automatic) nameLoading.value = true
  try {
    const result = await previewRecruitmentProjectName(payload)
    if (currentRequestId !== namePreviewRequestId || (automatic && nameManuallyEdited.value)) return
    form.projectName = result.projectName
    nameManuallyEdited.value = false
    if (!automatic) ElMessage.success('项目名称已重新生成，仍可手工修改')
  } catch(error) {
    if (!automatic) ElMessage.error(error?.detail || '项目名称生成失败')
  } finally {
    if (!automatic) nameLoading.value = false
  }
}
const generateName = () => previewProjectName()
const handleProjectNameInput = () => { nameManuallyEdited.value=true; namePreviewRequestId+=1 }
const generateEmailSubject = () => {
  form.emailSubjectPreview = buildEmailSubject({...form,managerContact:''}).subject; ElMessage.success('会话标题已生成')
}
const {pendingReportId,requireReport,completeReport}=useProjectCreationReport('recruitment')
const requestCancellationReason=async()=>{try{const result=await ElMessageBox.prompt('请填写项目取消原因','项目取消',{inputType:'textarea',inputValidator:value=>!!String(value||'').trim()||'请填写取消原因',closeOnClickModal:false});return result.value.trim()}catch{return null}}
const saveProject = async (sendAfterSave=false,emergency=false,sendChat=false) => { if(!formRef.value||submitLocked)return; submitLocked=true; const valid=await formRef.value.validate().catch(()=>false); if(!valid||contractBusy.value){ submitLocked=false; return } saving.value=true; try { const payload=buildPayload()
    if (!form.id && form.financeDraft) {
      if (form.financeDraft.scope !== financeScope()) {
        ElMessage.warning('项目资料已变化，请重新打开价格与付款核对并暂存')
        return
      }
      payload.financeDraft = form.financeDraft.payload
    }
    if(form.projectStatus==='cancelled'&&(!form.id||activeProject.value?.projectStatus!=='cancelled')){const note=await requestCancellationReason();if(note==null)return;payload.cancellationReason=note} const wasNew=!form.id; const saved=form.id?await updateRecruitmentProject(form.id,payload):await createRecruitmentProject({...payload,project_date_window_order_no:form.orderNo}); if(wasNew)requireReport(saved); ElMessage.success(form.id?'招聘项目已更新':'招聘项目已创建'); clearDraft(); editorVisible.value=false; if(sendChat||sendAfterSave)await sendConversation(saved?.id||form.id,emergency);  fetchData() } catch(error){
        await formRef.value?.applyServerErrors(error)
ElMessage.error(error?.detail||'保存失败')} finally{saving.value=false;submitLocked=false} }
const setProjectStatusSaving=(id,saving)=>{const next=new Set(projectStatusSavingIds.value);if(saving)next.add(id);else next.delete(id);projectStatusSavingIds.value=next}
const changeProjectStatus=async(row,value)=>{if(!value||value===row.projectStatus)return;setProjectStatusSaving(row.id,true);try{const note=value==='cancelled'?await requestCancellationReason():undefined;if(note===null)return;const updated=await patchRecruitmentProjectStatus(row.id,{projectStatus:value,note,expectedUpdatedAt:row.updatedAt});Object.assign(row,updated);ElMessage.success('项目状态已更新');if(isBlankFilter(searchForm.projectStatus)||(searchForm.projectStatus?.length&&!searchForm.projectStatus.includes(updated.projectStatus)))await fetchData()}catch(error){ElMessage.error(error?.detail||'项目状态更新失败')}finally{setProjectStatusSaving(row.id,false)}}

watch(
  () => [form.employmentRange, form.workLocation, form.positionTitle, form.languageDirections],
  () => {
    clearTimeout(autoNameTimer)
    if (nameManuallyEdited.value || !editorVisible.value) return
    autoNameTimer=setTimeout(() => previewProjectName({automatic:true}), 400)
  },
  {deep:true},
)

const currentLocalDateTime = () => businessDateTimeInputValue().replace(' ','T')

const progressVisible=ref(false), progressLoading=ref(false), progressSaving=ref(false), progressUpdating=ref(false), progressRows=ref([]), progressNote=ref(''), progressOccurredAt=ref(currentLocalDateTime()), activeProject=ref(null)
const recruitmentProgressEntryRef=ref()
const progressStatus=ref('')
const progressEntryForm=computed({get:()=>({projectStatus:progressStatus.value,effectiveOn:progressOccurredAt.value,changeNote:progressNote.value}),set:value=>{progressStatus.value=value.projectStatus;progressOccurredAt.value=value.effectiveOn;progressNote.value=value.changeNote}})
const editingProgressId=ref(''), editingProgressNote=ref(''), editingProgressOccurredAt=ref('')
const progressEditFormRef=ref()
const progressRules={occurredAt:[{required:true,message:'请选择发生时间',trigger:'change'}],note:[{required:true,whitespace:true,message:'请输入进度说明',trigger:'blur'}]}
const beforeProgressClose=(done)=>{if(!progressSaving.value&&!progressUpdating.value)done()}
const cancelEditProgress=()=>{editingProgressId.value='';editingProgressNote.value='';editingProgressOccurredAt.value=''}
const openProgress = async (row) => { activeProject.value=row; progressStatus.value=row.projectStatus; progressNote.value=''; progressOccurredAt.value=currentLocalDateTime(); cancelEditProgress(); progressVisible.value=true; progressLoading.value=true; try{progressRows.value=await getRecruitmentProgress(row.id)}catch{ElMessage.error('进度记录加载失败')}finally{progressLoading.value=false} }
const refreshProgressProject = async () => { const id=activeProject.value?.id; if(!id)return; try{const updated=await getRecruitmentProject(id); const listRow=visibleProjectRows.value.find((item)=>String(item.id)===String(id)); if(listRow)Object.assign(listRow,updated); activeProject.value=listRow||updated}catch{void fetchData()} }
const addProgress = async () => {
  if(progressSaving.value||progressUpdating.value||!activeProject.value)return
  const projectId=activeProject.value.id
  progressSaving.value=true
  try{
    if(!progressVisible.value||activeProject.value?.id!==projectId)return
    const updated=await patchRecruitmentProjectStatus(projectId,{projectStatus:progressStatus.value,note:progressNote.value.trim(),occurredAt:progressOccurredAt.value+'+08:00',expectedUpdatedAt:activeProject.value.updatedAt})
    Object.assign(activeProject.value,updated)
    const listRow=rows.value.find(row=>row.id===updated.id)
    if(listRow)Object.assign(listRow,updated)
    progressNote.value='';progressOccurredAt.value=currentLocalDateTime()
    progressRows.value=await getRecruitmentProgress(projectId)
  }catch(error){ElMessage.error(error?.detail||'添加失败')}finally{progressSaving.value=false}
}
const startEditProgress=(item)=>{if(progressSaving.value||progressUpdating.value)return;editingProgressId.value=item.id;editingProgressNote.value=item.note||'';editingProgressOccurredAt.value=item.occurredAt||''}
const saveProgressEdit=async(item)=>{
  if(progressSaving.value||progressUpdating.value||!activeProject.value)return
  const projectId=activeProject.value.id
  progressUpdating.value=true
  try{
    if(!await progressEditFormRef.value?.validate().catch(()=>false))return
    if(!progressVisible.value||activeProject.value?.id!==projectId||editingProgressId.value!==item.id)return
    const updated=await updateRecruitmentProgress(activeProject.value.id,item.id,{note:editingProgressNote.value.trim(),occurredAt:editingProgressOccurredAt.value})
    const index=progressRows.value.findIndex((row)=>row.id===item.id)
    if(index>=0)progressRows.value.splice(index,1,updated)
    progressRows.value.sort((a,b)=>new Date(b.occurredAt)-new Date(a.occurredAt))
    cancelEditProgress();ElMessage.success('进度记录已更新')
  }catch(error){ElMessage.error(error?.detail||'更新失败')}finally{progressUpdating.value=false}
}

const candidateVisible=ref(false),candidateLoading=ref(false),candidateRows=ref([]),candidateEditorVisible=ref(false),candidateSaving=ref(false),candidateFormRef=ref()
let candidateInterviewKey=0
const emptyCandidateInterview=(roundNo)=>({localKey:`interview-${++candidateInterviewKey}`,roundNo,interviewDate:'',details:''})
const emptyCandidate=()=>({id:'',personId:'',candidateName:'',contactInfo:'',resumePath:'',resumeSourceId:'',stage:'screening',recommendedAt:'',interviewAt:'',offerAt:'',plannedOnboardDate:'',actualOnboardDate:'',interviews:[emptyCandidateInterview(1)],ownerId:'',nextFollowUpAt:'',remarks:''})
const candidateBody=ref();const candidateFieldSearch=useDialogFieldSearch(candidateBody)
const candidateForm=reactive(emptyCandidate()); const candidateRules={candidateName:[{required:true,whitespace:true,message:'请输入候选人姓名',trigger:'blur'}],contactInfo:[{required:true,whitespace:true,message:'请填写联系方式',trigger:'blur'}],resumePath:[{required:true,whitespace:true,message:'请填写以个人名字命名的文件夹路径',trigger:'blur'}]}
const loadCandidates=async()=>{candidateLoading.value=true;try{candidateRows.value=await getRecruitmentCandidates(activeProject.value.id)}catch{ElMessage.error('候选人加载失败')}finally{candidateLoading.value=false}}
const openCandidates=async(row)=>{activeProject.value=row;candidateVisible.value=true;await loadCandidates()}
const normalizeCandidateInterviews=(row)=>{
  const values=(row?.interviews||[]).map((item,index)=>({...emptyCandidateInterview(index+1),...item,roundNo:index+1}))
  return values.length?values:[emptyCandidateInterview(1)]
}
const openCandidateEditor=(row=null)=>{Object.assign(candidateForm,emptyCandidate(),row||{}, {interviews:normalizeCandidateInterviews(row)});candidateEditorVisible.value=true}
const candidateInterviewLabel=(roundNo)=>roundNo<=10?`${['零','一','二','三','四','五','六','七','八','九','十'][roundNo]}面`:`第${roundNo}轮面试`
const addCandidateInterview=()=>candidateForm.interviews.push(emptyCandidateInterview(candidateForm.interviews.length+1))
const removeLastCandidateInterview=()=>{if(candidateForm.interviews.length>1)candidateForm.interviews.pop()}
let candidatePersonSequence=0
const handleCandidatePersonChange=async(person)=>{const id=person.id,sequence=++candidatePersonSequence;candidateForm.candidateName=person.fullName||'';try{let full;try{full=await getTalent(id)}catch{full=await projectApi.get('/talent-options/profile/'+id)}if(sequence!==candidatePersonSequence||candidateForm.personId!==id)return;candidateForm.resumePath=full.resumePath||full.resume_path||'';const contacts=[full.contactInfo,full.primaryPhone,full.primaryEmail,full.wechat,full.whatsapp].filter(v=>v&&v!=='******');candidateForm.contactInfo=[...new Set(contacts)].join(' / ')}catch{ElMessage.warning('档案已选中，请核对联系方式与简历路径')}}

const candidatePayloadKeys=['personId','candidateName','contactInfo','resumePath','resumeSourceId','stage','recommendedAt','interviewAt','offerAt','plannedOnboardDate','actualOnboardDate','interviews','ownerId','nextFollowUpAt','remarks']
const candidatePayload=()=>Object.fromEntries(candidatePayloadKeys.map((key)=>[key,key==='interviews'?candidateForm.interviews.map((item,index)=>({roundNo:index+1,interviewDate:clean(item.interviewDate),details:clean(item.details)})):clean(candidateForm[key])]))
const saveCandidate=async()=>{const valid=await candidateFormRef.value?.validate().catch(()=>false);if(!valid)return;if (candidateSaving.value) return
  candidateSaving.value=true;try{if(candidateForm.id)await updateRecruitmentCandidate(candidateForm.id,candidatePayload());else{let payload=candidatePayload();try{await createRecruitmentCandidate(activeProject.value.id,payload)}catch(error){const detail=error.rawDetail;if(detail?.code!=='duplicate_talent')throw error;const first=detail.duplicates?.[0];try{await ElMessageBox.confirm(`人才库中已有联系方式相同的“${first?.full_name||first?.fullName||'候选人'}”，是否复用该人才档案？`,'疑似重复人才',{confirmButtonText:'复用已有档案',cancelButtonText:'仍然新建',distinguishCancelAndClose:true,type:'warning'});payload.personId=first.id;await createRecruitmentCandidate(activeProject.value.id,payload)}catch(action){if(action==='cancel')await createRecruitmentCandidate(activeProject.value.id,{...payload,allowDuplicate:true});else throw action}}}candidateEditorVisible.value=false;await loadCandidates();await fetchData();ElMessage.success('候选人已保存')}catch(error){
        if(error!=='close'){await candidateFormRef.value?.applyServerErrors(error);ElMessage.error(error?.detail||'保存失败')}}finally{candidateSaving.value=false}}
const removeCandidate=async(row)=>{try{await ElMessageBox.confirm(`确认删除候选人 ${row.candidateName} 吗？`,'提示',{type:'warning'});await deleteRecruitmentCandidate(row.id);await loadCandidates();await fetchData()}catch(error){if(error!=='cancel'&&error!=='close')ElMessage.error('删除失败')}}
const replaceCandidate=(updated)=>{const index=candidateRows.value.findIndex((item)=>item.id===updated.id);if(index>=0)candidateRows.value.splice(index,1,updated)}
const addResumeSource=(source)=>{if(!resumeSources.value.some((item)=>item.id===source.id))resumeSources.value.push(source);resumeSources.value.sort((a,b)=>Number(a.isCustom)-Number(b.isCustom)||a.label.localeCompare(b.label,'zh-CN'))}
const candidateSourceSaving=ref(false)
async function selectCandidateResumeSource(value){
  if(value!=='__add_resume_source__'){candidateForm.resumeSourceId=value||'';return}
  let result
  try{result=await ElMessageBox.prompt('请输入简历来源名称，保存后可在来源下拉中继续选用。','自定义添加简历来源',{confirmButtonText:'保存并选用',cancelButtonText:'取消',inputValidator:value=>!!value?.trim()&&value.trim().length<=100&&!/[\x00-\x1f]/.test(value)&&value.trim()!=='__add_resume_source__'||'请输入1～100字的有效来源名称'})}catch{return}
  candidateSourceSaving.value=true
  try{
    const label=result.value.trim()
    const source=resumeSources.value.find(item=>item.label.trim().toLowerCase()===label.toLowerCase())||await createRecruitmentResumeSource(label)
    addResumeSource(source);candidateForm.resumeSourceId=source.id
    ElMessage.success('简历来源已保存并选用')
  }catch(error){ElMessage.error(error?.detail||'简历来源添加失败')}finally{candidateSourceSaving.value=false}
}

const displayValue=(value)=>value===null||value===undefined||value===''?'-':value
const openPath=(path)=>{if(!path?.trim())return ElMessage.warning('该项目暂无路径');if(!launchOpenPath(path.trim()))ElMessage.error('该路径不在企业允许的网络目录中，已阻止打开')}
const copyPath=async(path)=>{if(!path?.trim())return ElMessage.warning('该项目暂无路径');try{const copied=await copyTextToClipboard(path.trim());if(!copied)return ElMessage.error('复制失败，请手工复制');ElMessage.success('路径已复制')}catch{ElMessage.error('复制失败，请手工复制')}}

onMounted(async()=>{const editorReady=Promise.all([loadReferenceData(),loadResourceRequestStatuses()]);if(route.query.projectId){await focusRouteProject(editorReady);return}await Promise.all([fetchData(),editorReady])})
watch(()=>[route.query.projectId,route.query.openEditor],([projectId,openEditor],[previousProjectId,previousOpenEditor])=>{if(projectId&&(projectId!==previousProjectId||(openEditor==='1'&&previousOpenEditor!=='1')))void focusRouteProject()})
onBeforeUnmount(()=>{clearTimeout(searchTimer);clearTimeout(autoNameTimer);controller?.abort()})
useProjectStatusSync('recruitment',rows,{onChanged:()=>{if(!loading.value&&!editorVisible.value)void fetchData()}})
watch(editorVisible,visible=>{if(visible)chatAudience.value=[]})
</script>

<style scoped>
.index-cell {display:inline-flex;align-items:center;justify-content:center;gap:4px;white-space:nowrap}
.dispatch-month {display:inline-flex;align-items:center;gap:4px;white-space:nowrap;font-size:12px;font-variant-numeric:tabular-nums;color:#326657}
.dispatch-branch {width:8px;height:9px;border:solid #76a899;border-width:0 0 1.5px 1.5px;border-radius:0 0 0 3px;transform:translateY(-2px)}
.dispatch-tag {display:inline-flex;align-items:center;flex:none;margin-right:4px;padding:0 5px;border-radius:4px;font-size:12px;font-weight:600;line-height:20px}
.parent-tag {background:#d6e5f8;color:#254e80}
.child-tag {background:#d5eee4;color:#225d4d}
.recruitment-list-table :deep(tr.dispatch-parent-row:not(.workbench-target-row) > td.el-table__cell) {background-color:#edf4fd}
.recruitment-list-table :deep(tr.dispatch-parent-row .order-no-link) {font-weight:600;color:#254e80}
.recruitment-list-table :deep(tr.dispatch-child-row:not(.workbench-target-row) > td.el-table__cell) {background-color:#f0f8f5;padding-block:4px;border-bottom-color:#dcebe5}
.recruitment-list-table :deep(tr.dispatch-child-row > td:first-child) {box-shadow:inset 3px 0 #6ba893}
.recruitment-list-table :deep(tr.dispatch-child-row .order-cell) {padding-left:12px}
.recruitment-list-table :deep(tr.dispatch-child-row .order-no-link) {color:#235f51;font-size:13px}
.recruitment-list-table :deep(tr.dispatch-child-row:hover > td.el-table__cell) {background-color:#e2f2eb}
.recruitment-list-table :deep(tr.dispatch-parent-row:hover > td.el-table__cell) {background-color:#dfeafa}
:deep(.workbench-target-row > td.el-table__cell) { background: var(--el-color-primary-light-9) !important; }
.client-autocomplete-field{width:100%}.client-autocomplete-hint{margin-top:4px;color:var(--el-text-color-secondary);font-size:12px;line-height:1.4}.client-suggestion{display:flex;flex-direction:column;min-width:0;padding:4px 0;line-height:1.45}.client-suggestion__meta{overflow:hidden;color:var(--el-text-color-secondary);font-size:12px;text-overflow:ellipsis;white-space:nowrap}
:global(.recruitment-advanced-filter-popover){max-width:calc(100vw - 32px)!important;max-height:calc(100vh - 32px);overflow:hidden}:global(.recruitment-advanced-filter-popover .advanced-content){max-height:calc(100vh - 64px);overflow-y:auto}
.card-header,.advanced-footer,.candidate-toolbar,.inline-create,.number-range,.money-field,.candidate-heading-actions{display:flex;align-items:center;gap:8px}.card-header,.candidate-toolbar{justify-content:space-between}.advanced-content{max-height:min(560px,calc(100vh - 120px));overflow-y:auto}.advanced-footer{justify-content:flex-end;border-top:1px solid var(--el-border-color-lighter);padding-top:10px}.order-cell{display:flex;align-items:center}.description-preview{display:block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.long-text-detail{max-height:560px;overflow-y:auto;white-space:pre-wrap;word-break:break-word}.editor-body{overflow-y:auto}.section-heading{position:relative}.section-heading h3{padding-right:210px}.candidate-heading-actions{position:absolute;right:8px;top:6px}.number-range .el-input-number{width:130px}.money-field{width:100%;min-width:0}.money-field .el-select{width:120px;flex:none}.money-field .el-input-number{flex:1;min-width:140px}.suffix{margin-left:6px}.editor-footer{justify-content:flex-end}.inline-create{margin-bottom:18px}.inline-create .el-input{flex:1}.progress-create{padding:8px 0}.progress-create :deep(.el-date-editor){width:210px;flex:none}.progress-note{margin:8px 0;white-space:pre-wrap}.candidate-toolbar{margin-bottom:12px}
.progress-dialog-heading{display:flex;align-items:baseline;gap:10px;padding-right:36px}.progress-dialog-title{color:var(--el-text-color-primary);font-size:18px;font-weight:600}.progress-dialog-order{color:var(--el-text-color-secondary);font-size:12px}.progress-project-name{display:grid;grid-template-columns:72px minmax(0,1fr);gap:12px;margin-bottom:16px;padding:14px 16px;border:1px solid var(--el-border-color-lighter);border-radius:8px;background:var(--el-fill-color-extra-light)}.progress-project-name__label{padding-top:1px;color:var(--el-text-color-secondary);font-size:13px}.progress-project-name :deep(.inline-text-field__trigger){font-weight:600;line-height:1.5}.progress-project-name :deep(.inline-text-field__value){color:var(--el-text-color-primary)}.progress-card-heading,.progress-edit-actions{display:flex;align-items:center;justify-content:space-between;gap:12px}.progress-edit-form{display:flex;flex-direction:column;gap:12px}.progress-edit-form :deep(.el-date-editor){width:100%}.progress-edit-actions{justify-content:flex-end}
.candidate-count-link{gap:2px}
.recruitment-list-table .order-cell{min-width:0;gap:2px}.recruitment-list-table .order-cell :deep(.el-popover__reference-wrapper){flex:1;min-width:0}.recruitment-list-table .order-no-link{display:block;width:100%;height:auto;min-width:0;padding:0;overflow:hidden;text-align:left;text-overflow:ellipsis;white-space:nowrap}
.employment-period-text{font-size:12px;font-variant-numeric:tabular-nums;letter-spacing:-.1px;white-space:nowrap}
.status-switch-tag.el-tag{display:inline-flex;align-items:center;gap:4px;flex-wrap:nowrap;max-width:100%;cursor:pointer;user-select:none;vertical-align:middle;transition:opacity .15s ease}.status-switch-tag :deep(.el-tag__content){display:inline-flex;align-items:center;gap:4px;flex-wrap:nowrap;white-space:nowrap;line-height:1}.status-switch-text{line-height:1}.status-switch-caret{width:10px;height:10px;flex-shrink:0;margin:0;font-size:10px}.status-switch-tag:hover{opacity:.85}.status-switch-tag.is-updating{pointer-events:none;opacity:.55}.status-option-row{display:inline-flex;align-items:center;gap:8px;width:100%}.status-current-icon{color:var(--el-color-primary)}
.candidate-interview-editor{margin-bottom:14px;padding:14px 14px 2px;border:1px solid var(--el-border-color-lighter);border-radius:8px;background:var(--el-fill-color-extra-light)}.candidate-interview-editor__heading{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px;color:var(--el-text-color-primary);font-size:14px;font-weight:600}.candidate-interview-actions{display:flex;justify-content:center;margin:-2px 0 18px}
.job-description-editor{width:100%}.job-description-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:8px;color:var(--el-text-color-secondary);font-size:12px}.job-description-toolbar .el-button{flex:none}.job-description-dialog__body>p{margin:0 0 12px;color:var(--el-text-color-secondary);font-size:13px;line-height:1.6}.job-description-count{margin-top:8px;color:var(--el-text-color-secondary);font-size:12px;text-align:right}.job-description-large-input :deep(.el-textarea__inner){min-height:min(520px,calc(90vh - 210px));line-height:1.7;resize:none}
.subject-preview-field{width:100%;min-width:0}.subject-preview-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:8px;color:var(--el-text-color-secondary);font-size:12px;line-height:1.5}.subject-preview-toolbar .el-button{flex:none}
:deep(.recruitment-editor){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:deep(.recruitment-editor .el-dialog__header),:deep(.recruitment-editor .el-dialog__footer){flex:none}:deep(.recruitment-editor .el-dialog__body){display:flex;flex:1;min-height:0;overflow:hidden;padding-top:8px}:deep(.recruitment-editor .editor-body){flex:1;min-height:0}:deep(.recruitment-editor .el-dialog__footer){border-top:1px solid var(--el-border-color-lighter);background:var(--el-fill-color-lighter)}
:global(.job-description-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.job-description-dialog .el-dialog__header),:global(.job-description-dialog .el-dialog__footer){flex:none}:global(.job-description-dialog .el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.job-description-dialog .el-dialog__footer){border-top:1px solid var(--el-border-color-lighter);background:var(--el-bg-color)}
:global(.candidate-list-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.candidate-list-dialog .el-dialog__header){flex:none}:global(.candidate-list-dialog .el-dialog__body){flex:1;min-width:0;min-height:0;overflow-x:hidden;overflow-y:auto}:global(.candidate-list-dialog .candidate-toolbar){position:sticky;top:0;z-index:2;padding-bottom:10px;background:var(--el-bg-color)}
:global(.progress-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.progress-dialog .el-dialog__header){flex:none}:global(.progress-dialog .el-dialog__body){flex:1;min-height:0;overflow-y:auto}
:global(.candidate-editor-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.candidate-editor-dialog .el-dialog__header),:global(.candidate-editor-dialog .el-dialog__footer){flex:none}:global(.candidate-editor-dialog .el-dialog__body){display:flex;flex:1;min-height:0;overflow:hidden;padding-top:8px}:global(.candidate-editor-dialog .candidate-editor-body){box-sizing:border-box;flex:1;min-width:0;min-height:0;overflow-x:hidden;overflow-y:auto;padding:0 4px}:global(.candidate-editor-dialog .candidate-editor-body>.el-form){box-sizing:border-box;width:100%}:global(.candidate-editor-dialog .el-dialog__footer){border-top:1px solid var(--el-border-color-lighter);background:var(--el-fill-color-lighter)}
.editor-dialog-heading{display:flex;flex-direction:column;gap:4px;padding-right:36px}.editor-dialog-title{color:var(--el-text-color-primary);font-size:18px;font-weight:600;line-height:1.35}.editor-dialog-subtitle{color:var(--el-text-color-secondary);font-size:12px;font-weight:400}.recruitment-form{max-width:100%}.recruitment-form :deep(.el-form-item){margin-bottom:16px}.recruitment-form :deep(.el-input__wrapper),.recruitment-form :deep(.el-select__wrapper),.recruitment-form :deep(.el-textarea__inner){transition:border-color .2s ease,box-shadow .2s ease}.soft-action-button{--el-button-bg-color:var(--el-color-primary-light-9);--el-button-border-color:var(--el-color-primary-light-7);--el-button-text-color:var(--el-color-primary-dark-2);--el-button-hover-bg-color:var(--el-color-primary-light-8);--el-button-hover-border-color:var(--el-color-primary-light-5);--el-button-hover-text-color:var(--el-color-primary);font-weight:500}.number-range{width:100%;min-width:0}.number-range .el-input-number{flex:1;width:auto;min-width:0}.number-range :deep(.el-input__inner),.money-field :deep(.el-input__inner){text-align:left}.range-separator,.range-unit{flex:none;color:var(--el-text-color-secondary)}.range-unit{font-size:13px}.money-field .el-input-number{flex:1;min-width:140px}.editor-footer{gap:10px}.editor-footer .el-button{min-width:88px}:deep(.recruitment-editor .el-dialog__body){padding:0}:deep(.recruitment-editor .el-dialog__footer){padding:12px 20px;background:var(--el-fill-color-light);box-shadow:0 -3px 10px rgb(0 0 0 / 4%)}
@media(max-width:720px){.search-form :deep(.el-form-item){display:flex;margin-right:0}.search-form :deep(.el-form-item__content){flex:1}.money-field,.progress-create,.subject-preview-toolbar{align-items:stretch;flex-direction:column}.money-field .el-select,.progress-create :deep(.el-date-editor){width:100%}.subject-preview-toolbar .el-button{align-self:flex-end}.recruitment-form :deep(.el-form-item){display:block}.recruitment-form :deep(.el-form-item__label){width:auto!important;margin-bottom:6px;justify-content:flex-start}.recruitment-form :deep(.el-form-item__content){margin-left:0!important}.section-heading h3{padding-right:8px;padding-bottom:52px}.candidate-heading-actions{left:8px;right:auto;top:38px}}
:global(.progress-dialog .el-dialog__footer){flex:none;border-top:1px solid var(--el-border-color-lighter);background:var(--el-bg-color)}
</style>
