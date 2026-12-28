<template>
  <DraggableFormDialog
    :model-value="modelValue"
    help-scope="module"
    :title="detail ? `离职办理 · ${detail.case_no}（${detail.employee_name}）` : '离职办理详情'"
    width="min(1060px, calc(100vw - 32px))"
    top="4vh"
    class="offboarding-detail-dialog"
    @update:model-value="$emit('update:modelValue', $event)"
  >
    <div v-loading="loading" class="detail-container">
      <template v-if="detail">
        <!-- 顶部员工概览与关键操作栏 -->
        <div class="detail-banner">
          <div class="banner-profile">
            <div class="banner-avatar">{{ (detail.employee_name || '?').slice(0, 1) }}</div>
            <div class="banner-info">
              <div class="banner-title-row">
                <span class="banner-name">{{ detail.employee_name }}</span>
                <span class="banner-sub">{{ detail.department || '未分部门' }} · {{ detail.position || '员工' }}</span>
                <span class="status-pill" :class="`is-${STATUS_TAG[detail.status] || 'info'}`">
                  <span class="status-pill__dot" />
                  {{ STATUS_LABEL[detail.status] || detail.status }}
                </span>
              </div>
              <div class="banner-badges">
                <span class="meta-chip" :class="detail.account_deactivated_at ? 'is-danger' : 'is-success'">
                  <span class="meta-chip__dot" />
                  {{ detail.account_deactivated_at ? '账号已停用' : '账号在职可用' }}
                </span>
                <span class="meta-chip" :class="detail.email_released_at ? 'is-success' : 'is-warning'">
                  <span class="meta-chip__dot" />
                  {{ detail.email_released_at ? `邮箱已释放（${detail.released_email || '无邮箱'}）` : `当前邮箱：${detail.current_email || '未绑定'}` }}
                </span>
                <span class="meta-chip is-neutral">最后工作日：{{ detail.last_working_date }}</span>
              </div>
            </div>
          </div>
          <div class="banner-actions">
            <el-button v-if="detail.permissions?.can_approve" type="success" size="small" @click="handleApprove">
              审批通过
            </el-button>
            <el-button v-if="detail.permissions?.can_approve" type="danger" plain size="small" @click="handleReject">
              驳回申请
            </el-button>
            <el-button v-if="detail.permissions?.can_release_email" type="warning" plain size="small" @click="handleReleaseEmail">
              提前释放企业邮箱
            </el-button>
            <el-button v-if="detail.permissions?.can_deactivate" type="danger" size="small" @click="handleDeactivate">
              立即停用账号
            </el-button>
            <el-button v-if="detail.permissions?.can_complete" type="primary" size="small" @click="handleComplete">
              确认办结离职
            </el-button>
            <el-button v-if="detail.permissions?.can_cancel" type="info" plain size="small" @click="handleCancel">
              取消/撤回
            </el-button>
          </div>
        </div>

        <!-- 顶部审批与办理进度时间线（常驻精简，点击节点弹出详情气泡） -->
        <div v-if="timelineSteps.length" class="offboarding-timeline" aria-label="离职审批与办理进度">
          <div class="offboarding-timeline__grid">
            <el-popover
              v-for="(step, idx) in timelineSteps"
              :key="step.key"
              trigger="click"
              placement="bottom"
              :width="270"
              :show-after="0"
              popper-class="offboarding-step-popover"
            >
              <template #reference>
                <div class="timeline-step" :class="`is-${step.status}`" role="button" tabindex="0">
                  <div class="timeline-step__head">
                    <span class="timeline-step__dot">{{ idx + 1 }}</span>
                    <span class="timeline-step__title">{{ step.title }}</span>
                    <span v-if="idx < timelineSteps.length - 1" class="timeline-step__line" />
                  </div>
                  <div class="timeline-step__compact">
                    <span class="timeline-step__owner" :title="`${step.ownerLabel}：${step.owner}`">{{ step.owner }}</span>
                    <span class="timeline-step__brief">{{ step.brief }}</span>
                  </div>
                </div>
              </template>
              <div class="step-popover" :class="`is-${step.status}`">
                <div class="step-popover__header">
                  <span class="step-popover__title">{{ idx + 1 }}. {{ step.title }}</span>
                  <el-tag
                    size="small"
                    effect="light"
                    :type="step.status === 'finish' ? 'success' : step.status === 'process' ? 'primary' : step.status === 'error' ? 'danger' : 'info'"
                  >
                    {{ step.brief }}
                  </el-tag>
                </div>
                <div class="step-popover__body">
                  <div class="step-popover__row">
                    <span class="step-popover__label">{{ step.ownerLabel }}：</span>
                    <span class="step-popover__value">{{ step.owner }}</span>
                  </div>
                  <div v-if="step.meta" class="step-popover__row">
                    <span class="step-popover__label">进度：</span>
                    <span class="step-popover__value">{{ step.meta }}</span>
                  </div>
                  <div v-if="step.hint" class="step-popover__hint">{{ step.hint }}</div>
                </div>
              </div>
            </el-popover>
          </div>
        </div>

        <el-tabs v-model="activeTab" class="detail-tabs">
          <!-- Tab 1: 总览与基本信息 -->
          <el-tab-pane label="总览与审批" name="overview">
            <div class="surface-card">
              <div class="surface-card__header">
                <span class="surface-card__title">基础档案与关键节点</span>
                <span class="surface-card__badge">{{ detail.initiate_source === 'self_apply' ? '员工自发起' : '行政直接发起' }}</span>
              </div>
              <div class="info-grid">
                <div class="info-cell">
                  <span class="info-cell__label">离职单号</span>
                  <span class="info-cell__value is-mono">{{ detail.case_no }}</span>
                </div>
                <div class="info-cell">
                  <span class="info-cell__label">离职员工</span>
                  <span class="info-cell__value">{{ detail.employee_name }}（{{ detail.username }}）</span>
                </div>
                <div class="info-cell">
                  <span class="info-cell__label">部门 / 职位</span>
                  <span class="info-cell__value">{{ detail.department || '-' }} / {{ detail.position || '-' }}</span>
                </div>
                <div class="info-cell">
                  <span class="info-cell__label">离职类型</span>
                  <span class="info-cell__value">{{ RESIGNATION_TYPE_LABEL[detail.resignation_type] || detail.resignation_type }}</span>
                </div>
                <div class="info-cell">
                  <span class="info-cell__label">入职日期</span>
                  <span class="info-cell__value">{{ detail.hire_date || '-' }}</span>
                </div>
                <div class="info-cell">
                  <span class="info-cell__label">最后工作日</span>
                  <span class="info-cell__value is-strong">{{ detail.last_working_date }}</span>
                </div>
                <div class="info-cell">
                  <span class="info-cell__label">直属主管</span>
                  <span class="info-cell__value">{{ detail.manager_approver_name || '-' }}</span>
                </div>
                <div class="info-cell">
                  <span class="info-cell__label">行政跟进专员</span>
                  <span class="info-cell__value">{{ detail.hr_owner_name || '-' }}</span>
                </div>
                <div class="info-cell">
                  <span class="info-cell__label">计划自动停用时间</span>
                  <span class="info-cell__value">
                    {{ formatDateTime(detail.scheduled_deactivate_at) }}
                    <el-tag size="small" effect="light" :type="detail.auto_deactivate_enabled ? 'success' : 'info'" style="margin-left: 6px">
                      {{ detail.auto_deactivate_enabled ? '自动停用已开' : '仅手动停用' }}
                    </el-tag>
                  </span>
                </div>
                <div class="info-cell">
                  <span class="info-cell__label">账号停用时间</span>
                  <span class="info-cell__value">
                    {{ detail.account_deactivated_at ? `${formatDateTime(detail.account_deactivated_at)}（${detail.account_deactivated_by_name}）` : '尚未停用' }}
                  </span>
                </div>
                <div class="info-cell info-cell--full">
                  <span class="info-cell__label">邮箱归档与释放</span>
                  <span class="info-cell__value">
                    {{ detail.email_released_at ? `${detail.released_email || '无邮箱'} · ${formatDateTime(detail.email_released_at)} 已释放` : (detail.current_email || '未绑定') }}
                  </span>
                </div>
              </div>
              <div class="note-blocks">
                <div class="note-block">
                  <span class="note-block__label">离职原因</span>
                  <div class="note-block__content">{{ detail.resignation_reason || '未填写' }}</div>
                </div>
                <div class="note-block">
                  <span class="note-block__label">备注说明</span>
                  <div class="note-block__content">{{ detail.remarks || '暂无备注' }}</div>
                </div>
              </div>
            </div>

            <div class="surface-card" style="margin-top: 12px">
              <div class="surface-card__header">
                <span class="surface-card__title">凭证附件（离职申请书 / 交接单 / 离职证明）</span>
                <el-upload
                  :show-file-list="false"
                  :http-request="handleUploadAttachment"
                >
                  <el-button type="primary" plain size="small">上传凭证附件</el-button>
                </el-upload>
              </div>
              <div v-if="detail.attachments?.length" class="surface-card__table">
                <el-table :data="detail.attachments" size="small">
                  <el-table-column prop="original_name" label="文件名" min-width="200" show-overflow-tooltip />
                  <el-table-column prop="uploaded_by_name" label="上传人" width="120" />
                  <el-table-column label="上传时间" width="160">
                    <template #default="{ row }">{{ formatDateTime(row.uploaded_at) }}</template>
                  </el-table-column>
                  <el-table-column label="操作" width="120" align="center">
                    <template #default="{ row }">
                      <el-link :href="downloadOffboardingAttachmentUrl(row.id)" target="_blank" type="primary" style="margin-right: 10px">下载</el-link>
                      <el-button link type="danger" size="small" @click="handleDeleteAttachment(row)">删除</el-button>
                    </template>
                  </el-table-column>
                </el-table>
              </div>
              <div v-else class="compact-empty">暂无上传附件，可点击右上角上传离职申请书、交接单或离职证明。</div>
            </div>
          </el-tab-pane>

          <!-- Tab 2: 系统业务全景扫描与一键交接 -->
          <el-tab-pane label="业务全景扫描与一键联动" name="business">
            <template v-if="scan">
              <el-row :gutter="12" class="scan-cards">
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.workflow_task_count }}</div>
                    <div class="scan-label">项目执行任务</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.manager_project_count }}</div>
                    <div class="scan-label">项目/客户主责</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.non_project_task_count }}</div>
                    <div class="scan-label">非项目任务</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.future_shift_count }}</div>
                    <div class="scan-label">未来排班/值班</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.pending_attendance_count }}</div>
                    <div class="scan-label">待审考勤/请假</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.attendance?.annual_leave_days ?? '-' }}</div>
                    <div class="scan-label">本年年假额度(天)</div>
                  </div>
                </el-col>
              </el-row>

              <!-- 批量转交操作条 -->
              <div v-if="canTransferBusiness" class="transfer-bar">
                <el-select v-model="transferTargetId" filterable placeholder="选择在职交接人（用于一键/勾选转交）" style="width: 240px">
                  <el-option
                    v-for="p in handoverCandidates"
                    :key="p.id"
                    :label="`${p.display_name}${p.department ? `（${p.department}）` : ''}`"
                    :value="p.id"
                  />
                </el-select>
                <el-input
                  v-model="transferNote"
                  clearable
                  maxlength="500"
                  placeholder="交接原因（留空自动带出离职单号）"
                  style="width: 240px"
                />
                <el-button
                  type="primary"
                  size="small"
                  :disabled="!transferTargetId || (scan.summary.workflow_task_count + scan.summary.non_project_task_count + scan.summary.active_recurrence_count === 0)"
                  :loading="actionLoading"
                  @click="handleTransferAllTasks"
                >
                  一键转交全部执行/个人任务
                </el-button>
                <el-button
                  type="primary"
                  plain
                  size="small"
                  :disabled="!transferTargetId || (selectedManagerRows.length === 0 && scan.summary.manager_project_count === 0)"
                  :loading="actionLoading"
                  @click="handleTransferAllManagers"
                >
                  {{ selectedManagerRows.length ? `移交已选主责（${selectedManagerRows.length}）` : '一键转交全部项目主责' }}
                </el-button>
                <el-button
                  v-if="detail.permissions?.can_manage_handover"
                  type="warning"
                  plain
                  size="small"
                  :disabled="scan.summary.future_shift_count === 0"
                  :loading="actionLoading"
                  @click="handleCleanFutureShifts"
                >
                  一键清理未来排班与值班
                </el-button>
                <el-checkbox v-model="includeTerminal" size="small" @change="refreshDetail">
                  包含已结束/历史项目
                </el-checkbox>
                <el-button size="small" @click="refreshDetail">刷新扫描</el-button>
              </div>
              <div v-else class="transfer-bar transfer-bar--readonly">
                <el-alert
                  :title="handoverDisabledHint"
                  type="info"
                  :closable="false"
                  show-icon
                  style="flex: 1; min-width: 280px"
                />
                <el-checkbox v-model="includeTerminal" size="small" @change="refreshDetail">
                  包含已结束/历史项目
                </el-checkbox>
                <el-button size="small" @click="refreshDetail">刷新扫描</el-button>
              </div>

              <!-- 明细展示 -->
              <el-collapse v-model="openScanPanels">
                <el-collapse-item :title="`项目执行任务与协作职责（${scan.summary.workflow_task_count}）`" name="wf">
                  <el-table :data="[...(scan.workflow_tasks || []), ...(scan.project_responsibilities || [])]" size="small" border>
                    <el-table-column label="板块" width="110">
                      <template #default="{ row }">{{ formatModuleLabel(row.module) }}</template>
                    </el-table-column>
                    <el-table-column prop="order_no" label="单号" width="160" />
                    <el-table-column prop="title" label="项目名称" min-width="200" show-overflow-tooltip />
                    <el-table-column label="状态" width="140">
                      <template #default="{ row }">
                        <el-tag :type="formatProjectStatusType(row.module, row.status)" size="small" effect="plain">
                          {{ formatProjectStatusLabel(row.module, row.status) }}
                        </el-tag>
                      </template>
                    </el-table-column>
                  </el-table>
                </el-collapse-item>

                <el-collapse-item :title="`项目经理 / 客户经理主责（${scan.summary.manager_project_count}）`" name="pm">
                  <div class="manager-filter-bar">
                    <el-radio-group v-model="managerModuleFilter" size="small">
                      <el-radio-button label="all">全部板块</el-radio-button>
                      <el-radio-button label="annotation">标注项目</el-radio-button>
                      <el-radio-button label="translation">笔译项目</el-radio-button>
                      <el-radio-button label="interpretation">口译项目</el-radio-button>
                      <el-radio-button label="recruitment">招聘项目</el-radio-button>
                    </el-radio-group>
                    <el-radio-group v-model="managerRoleFilter" size="small">
                      <el-radio-button label="all">全部角色</el-radio-button>
                      <el-radio-button label="project_manager">项目经理</el-radio-button>
                      <el-radio-button label="client_manager">客户经理</el-radio-button>
                    </el-radio-group>
                    <span class="muted-text">
                      当前显示 {{ filteredManagerProjects.length }} 项
                      <template v-if="canTransferBusiness">
                        · 已勾选 {{ selectedManagerRows.length }} 项（勾选后可分批移交给不同接收人，并同步各板块变更记录与群聊）
                      </template>
                    </span>
                  </div>
                  <el-table
                    ref="managerTableRef"
                    :data="filteredManagerProjects"
                    row-key="key"
                    size="small"
                    border
                    @selection-change="handleManagerSelectionChange"
                  >
                    <el-table-column v-if="canTransferBusiness" type="selection" width="44" />
                    <el-table-column label="板块" width="105">
                      <template #default="{ row }">{{ formatModuleLabel(row.module) }}</template>
                    </el-table-column>
                    <el-table-column label="主责角色" width="100">
                      <template #default="{ row }">{{ formatManagerRoleLabel(row.role) }}</template>
                    </el-table-column>
                    <el-table-column prop="order_no" label="单号" width="150" show-overflow-tooltip />
                    <el-table-column prop="title" label="项目名称" min-width="190" show-overflow-tooltip />
                    <el-table-column prop="client_short_name" label="客户简称" width="120" show-overflow-tooltip>
                      <template #default="{ row }">{{ row.client_short_name || '-' }}</template>
                    </el-table-column>
                    <el-table-column label="状态" width="135">
                      <template #default="{ row }">
                        <el-tag :type="formatProjectStatusType(row.module, row.status)" size="small" effect="plain">
                          {{ formatProjectStatusLabel(row.module, row.status) }}
                        </el-tag>
                      </template>
                    </el-table-column>
                  </el-table>
                </el-collapse-item>

                <el-collapse-item :title="`非项目任务（${scan.summary.non_project_task_count}）与周期模板（${scan.summary.active_recurrence_count}）`" name="tasks">
                  <el-table :data="scan.non_project_tasks || []" size="small" border>
                    <el-table-column prop="title" label="任务名称" min-width="220" />
                    <el-table-column label="状态" width="110">
                      <template #default="{ row }">
                        <el-tag :type="NON_PROJECT_TASK_STATUS_TAG[row.status] || 'info'" size="small" effect="plain">
                          {{ NON_PROJECT_TASK_STATUS_LABEL[row.status] || row.status || '-' }}
                        </el-tag>
                      </template>
                    </el-table-column>
                    <el-table-column prop="due_date" label="截止日期" width="130" />
                  </el-table>
                </el-collapse-item>

                <el-collapse-item :title="`最后工作日（${scan.cutoff_date}）之后的未来排班与值班（${scan.summary.future_shift_count}）`" name="shifts">
                  <div class="shift-list">
                    <el-tag v-for="s in scan.future_shift_overrides || []" :key="`o-${s.id}`" style="margin: 4px">
                      单日排班：{{ s.date }}（{{ formatShiftCodeLabel(s.shift_code) }}）
                    </el-tag>
                    <el-tag v-for="s in scan.future_weekend_duties || []" :key="`w-${s.date}`" type="warning" style="margin: 4px">
                      周末值班：{{ s.date }}
                    </el-tag>
                    <el-tag v-for="s in scan.future_night_duties || []" :key="`n-${s.date}`" type="danger" style="margin: 4px">
                      周末夜班：{{ s.date }}
                    </el-tag>
                    <span v-if="scan.summary.future_shift_count === 0" class="muted-text">无未来排班与值班安排</span>
                  </div>
                </el-collapse-item>
              </el-collapse>
            </template>
          </el-tab-pane>

          <!-- Tab 3: 多部门离职交接清单 -->
          <el-tab-pane :label="`离职交接清单 (${detail.checklist_progress.completed}/${detail.checklist_progress.total})`" name="checklist">
            <div class="surface-card">
              <div class="surface-card__header">
                <div class="checklist-summary">
                  <span class="surface-card__title">交接进度</span>
                  <el-progress
                    :percentage="detail.checklist_progress.total ? Math.round((detail.checklist_progress.completed / detail.checklist_progress.total) * 100) : 0"
                    :stroke-width="7"
                    style="width: 140px"
                  />
                  <span class="muted-text">
                    办结前必办剩余 {{ detail.checklist_progress.required_pending }} 项 · 停用前必办剩余 {{ detail.checklist_progress.deactivate_blocker_pending }} 项
                  </span>
                </div>
                <div v-if="canBatchCompleteChecklist || detail.permissions?.can_manage_handover" class="checklist-actions">
                  <el-button
                    v-if="canBatchCompleteChecklist"
                    type="success"
                    size="small"
                    :disabled="pendingOperableChecklistItems.length === 0"
                    :loading="actionLoading"
                    @click="handleBatchCompleteChecklist"
                  >
                    {{ pendingOperableChecklistItems.length ? `一键办结（${pendingOperableChecklistItems.length}）` : '一键办结' }}
                  </el-button>
                  <el-button v-if="detail.permissions?.can_manage_handover" type="primary" plain size="small" @click="addItemVisible = true">
                    增补临时交接项
                  </el-button>
                </div>
              </div>

              <div class="surface-card__table">
                <el-table :data="detail.checklist_items || []" size="small">
              <el-table-column label="分类" width="130">
                <template #default="{ row }">{{ CATEGORY_LABELS[row.category] || row.category }}</template>
              </el-table-column>
              <el-table-column label="交接事项" min-width="220">
                <template #default="{ row }">
                  <div class="item-title-cell">
                    <span>{{ row.title }}</span>
                    <el-tag v-if="row.is_required_before_deactivate" type="danger" size="small" style="margin-left: 6px">停用必办</el-tag>
                    <el-tag v-else-if="row.is_required_before_complete" type="warning" size="small" style="margin-left: 6px">办结必办</el-tag>
                  </div>
                  <div v-if="row.description" class="item-desc">{{ row.description }}</div>
                </template>
              </el-table-column>
              <el-table-column prop="assignee_name" label="交接经办人" width="120">
                <template #default="{ row }">{{ row.assignee_name || '行政与财务部' }}</template>
              </el-table-column>
              <el-table-column label="交接状态" width="100" align="center">
                <template #default="{ row }">
                  <el-tag :type="row.status === 'completed' ? 'success' : row.status === 'not_applicable' ? 'info' : 'warning'" size="small">
                    {{ row.status === 'completed' ? '已完成' : row.status === 'not_applicable' ? '不涉及' : '待处理' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="办理备注 / 时间" min-width="170">
                <template #default="{ row }">
                  <div>{{ row.note || '-' }}</div>
                  <div v-if="row.completed_at" class="item-desc">{{ row.completed_by_name }} · {{ formatDateTime(row.completed_at) }}</div>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="150" fixed="right" align="center">
                <template #default="{ row }">
                  <template v-if="row.can_operate">
                    <el-button v-if="row.status === 'pending'" link type="success" size="small" @click="handleCheckItem(row, 'completed')">
                      确认完成
                    </el-button>
                    <el-button v-if="row.status === 'pending'" link type="info" size="small" @click="handleCheckItem(row, 'not_applicable')">
                      不涉及
                    </el-button>
                    <el-button v-else link type="warning" size="small" @click="handleCheckItem(row, 'pending')">
                      重置
                    </el-button>
                  </template>
                  <span v-else class="muted-text">-</span>
                </template>
              </el-table-column>
            </el-table>
              </div>
            </div>
          </el-tab-pane>

          <!-- Tab 4: 操作与审计时间轴 -->
          <el-tab-pane label="操作与审计日志" name="logs" lazy>
            <div class="audit-list">
              <div v-for="log in detail.action_logs || []" :key="log.id" class="audit-card">
                <div class="audit-card__head">
                  <span class="audit-card__actor">{{ log.actor_name }}</span>
                  <span class="audit-card__time">{{ formatDateTime(log.created_at) }}</span>
                </div>
                <div class="log-entry__detail">{{ formatReasonMultiline(log.detail) }}</div>
              </div>
              <div v-if="!(detail.action_logs || []).length" class="compact-empty">暂无操作与审计记录</div>
            </div>
          </el-tab-pane>
        </el-tabs>
      </template>
    </div>

    <template #footer>
      <el-button @click="$emit('update:modelValue', false)">关闭</el-button>
    </template>

    <!-- 增补临时交接项弹窗 -->
    <DraggableFormDialog v-model="addItemVisible" title="增补临时交接项" width="min(520px, calc(100vw - 32px))" append-to-body>
      <AppForm ref="addItemFormRef" :model="addItemForm" :rules="addItemRules" label-width="105px">
        <el-form-item label="分类" prop="category">
          <el-select v-model="addItemForm.category" style="width: 100%">
            <el-option v-for="(label, key) in CATEGORY_LABELS" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="交接事项" prop="title">
          <el-input v-model="addItemForm.title" maxlength="120" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="addItemForm.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="交接经办人">
          <el-select v-model="addItemForm.assignee_user_id" filterable clearable style="width: 100%">
            <el-option
              v-for="p in handoverCandidates"
              :key="p.id"
              :label="`${p.display_name}${p.department ? `（${p.department}）` : ''}`"
              :value="p.id"
            />
          </el-select>
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="停用前必办">
              <el-switch v-model="addItemForm.is_required_before_deactivate" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="办结前必办">
              <el-switch v-model="addItemForm.is_required_before_complete" />
            </el-form-item>
          </el-col>
        </el-row>
      </AppForm>
      <template #footer>
        <el-button @click="addItemVisible = false">取消</el-button>
        <el-button type="primary" :loading="actionLoading" @click="submitAddItem">确定添加</el-button>
      </template>
    </DraggableFormDialog>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { formatBusinessDateTimeMinute as formatDateTime } from '@/utils/dateTime'
import { getProjectStatusLabel, getProjectStatusType } from '@/utils/projectStatus'
import { buildOffboardingTimeline, formatReasonMultiline } from '@/utils/offboardingTimeline'
import {
  addOffboardingChecklistItem,
  approveOffboardingCase,
  batchCompleteOffboardingChecklistItems,
  cancelOffboardingCase,
  cleanOffboardingFutureShifts,
  completeOffboardingCase,
  deactivateOffboardingAccount,
  deleteOffboardingAttachment,
  downloadOffboardingAttachmentUrl,
  getOffboardingCaseDetail,
  getOffboardingPeopleOptions,
  rejectOffboardingCase,
  releaseOffboardingEmail,
  transferOffboardingManagers,
  transferOffboardingTasks,
  updateOffboardingChecklistItem,
  uploadOffboardingAttachment,
} from '@/api/offboarding'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  caseId: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'changed'])

const STATUS_LABEL = {
  pending_manager: '待主管审批',
  pending_hr: '待行政审批',
  handover_in_progress: '交接办理中',
  deactivated: '已停用待收尾',
  completed: '已办结离职',
  rejected: '已驳回',
  cancelled: '已取消',
}
const STATUS_TAG = {
  pending_manager: 'warning',
  pending_hr: 'warning',
  handover_in_progress: 'primary',
  deactivated: 'danger',
  completed: 'success',
  rejected: 'info',
  cancelled: 'info',
}
const RESIGNATION_TYPE_LABEL = {
  voluntary: '主动离职',
  involuntary: '被动离职',
  contract_end: '合同到期',
  probation_fail: '试用期未通过',
  retirement: '退休',
  other: '其他',
}
const CATEGORY_LABELS = {
  admin_asset: '行政与办公资产',
  it_account: 'IT 与外部账号',
  business: '业务与文档交接',
  finance: '财务与薪资',
  hr: '人事手续',
}
const MODULE_LABELS = {
  translation: '笔译项目',
  interpretation: '口译项目',
  annotation: '标注项目',
  recruitment: '招聘项目',
}
const MANAGER_ROLE_LABELS = {
  project_manager: '项目经理',
  client_manager: '客户经理',
}
const FALLBACK_PROJECT_STATUS_LABELS = {
  active: '进行中',
  pending: '待处理',
  in_progress: '进行中',
  completed: '已完成',
}
const NON_PROJECT_TASK_STATUS_LABEL = {
  pending: '待处理',
  in_progress: '进行中',
  completed: '已完成',
  cancelled: '已取消',
}
const NON_PROJECT_TASK_STATUS_TAG = {
  pending: 'warning',
  in_progress: 'primary',
  completed: 'success',
  cancelled: 'info',
}

const SHIFT_CODE_LABELS = {
  early_early: '早早班',
  early: '早班',
  late: '晚班',
  late_late: '晚晚班',
  weekend_duty: '周末值班',
  custom: '自定义时间',
  off: '休息',
  unassigned: '未安排',
}

const formatModuleLabel = (module) => MODULE_LABELS[module] || module || '-'
const formatManagerRoleLabel = (role) => MANAGER_ROLE_LABELS[role] || role || '-'
const formatShiftCodeLabel = (code) => SHIFT_CODE_LABELS[code] || code || '-'
const formatProjectStatusLabel = (module, status) => {
  if (!status) return '-'
  const label = getProjectStatusLabel(module, status)
  if (label && label !== status) return label
  return FALLBACK_PROJECT_STATUS_LABELS[status] || label || status
}
const formatProjectStatusType = (module, status) => {
  if (!status) return 'info'
  return getProjectStatusType(module, status) || 'info'
}

const loading = ref(false)
const actionLoading = ref(false)
const activeTab = ref('overview')
const openScanPanels = ref(['wf', 'pm', 'shifts'])
const detail = ref(null)
const peopleOptions = ref([])
const transferTargetId = ref('')
const transferNote = ref('')
const includeTerminal = ref(false)
const managerModuleFilter = ref('all')
const managerRoleFilter = ref('all')
const managerTableRef = ref(null)
const selectedManagerRows = ref([])

const addItemVisible = ref(false)
const addItemFormRef = ref(null)
const addItemForm = reactive({
  category: 'admin_asset',
  title: '',
  description: '',
  assignee_user_id: '',
  is_required_before_complete: true,
  is_required_before_deactivate: false,
})
const addItemRules = {
  category: [{ required: true, message: '请选择分类', trigger: 'change' }],
  title: [{ required: true, message: '请输入交接事项', trigger: 'blur' }],
}

const scan = computed(() => detail.value?.business_scan || null)
const timelineSteps = computed(() => buildOffboardingTimeline(detail.value))
const canTransferBusiness = computed(() =>
  Boolean(detail.value?.permissions?.can_transfer_business || detail.value?.permissions?.can_manage_handover)
)
const handoverDisabledHint = computed(() => {
  const status = detail.value?.status
  if (status === 'pending_manager' || status === 'pending_hr') {
    return `当前离职单处于「${STATUS_LABEL[status] || status}」阶段，仅可预览待交接清单；审批通过进入「交接办理中」后，即可勾选项目并执行分批/一键交接。`
  }
  if (status === 'completed' || status === 'cancelled' || status === 'rejected') {
    return `当前离职单已处于「${STATUS_LABEL[status] || status}」状态，不可再执行交接操作。`
  }
  return '仅行政专员或直属主管可在「交接办理中 / 已停用待收尾」阶段执行勾选交接操作。'
})
const filteredManagerProjects = computed(() => {
  const rows = scan.value?.manager_projects || []
  return rows.filter((row) => {
    if (managerModuleFilter.value !== 'all' && row.module !== managerModuleFilter.value) return false
    if (managerRoleFilter.value !== 'all' && row.role !== managerRoleFilter.value) return false
    return true
  })
})
const handoverCandidates = computed(() =>
  peopleOptions.value.filter((p) => p.id !== detail.value?.employee_id)
)
const operableChecklistItems = computed(() =>
  (detail.value?.checklist_items || []).filter((item) => item.can_operate)
)
const pendingOperableChecklistItems = computed(() =>
  operableChecklistItems.value.filter((item) => item.status === 'pending')
)
const canBatchCompleteChecklist = computed(() =>
  Boolean(detail.value?.permissions?.can_manage_handover || operableChecklistItems.value.length > 0)
)

const handleManagerSelectionChange = (rows) => {
  selectedManagerRows.value = Array.isArray(rows) ? rows : []
}

const refreshDetail = async () => {
  if (!props.caseId) return
  loading.value = true
  try {
    detail.value = await getOffboardingCaseDetail(props.caseId, {
      include_terminal: includeTerminal.value,
    })
    selectedManagerRows.value = []
    managerTableRef.value?.clearSelection?.()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载离职详情失败')
  } finally {
    loading.value = false
  }
}

const applyUpdated = (updated, msg) => {
  detail.value = updated
  if (msg) ElMessage.success(msg)
  emit('changed', updated)
}

const handleApprove = async () => {
  try {
    const { value } = await ElMessageBox.prompt('可填写审批意见（选填）', '审批通过确认', {
      confirmButtonText: '同意通过',
      cancelButtonText: '取消',
    })
    const updated = await approveOffboardingCase(props.caseId, { note: value || undefined })
    applyUpdated(updated, '审批已通过')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '操作失败')
  }
}

const handleReject = async () => {
  try {
    const { value } = await ElMessageBox.prompt('请输入驳回原因', '驳回离职申请', {
      confirmButtonText: '确认驳回',
      cancelButtonText: '取消',
      inputValidator: (v) => (v && v.trim() ? true : '请填写驳回原因'),
    })
    const updated = await rejectOffboardingCase(props.caseId, { note: value.trim() })
    applyUpdated(updated, '已驳回离职申请')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '操作失败')
  }
}

const handleCancel = async () => {
  try {
    const { value } = await ElMessageBox.prompt('请输入取消/撤回原因', '取消离职单', {
      confirmButtonText: '确认取消',
      cancelButtonText: '返回',
    })
    const updated = await cancelOffboardingCase(props.caseId, { reason: value || undefined })
    applyUpdated(updated, '离职单已取消')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '取消失败')
  }
}

const handleReleaseEmail = async () => {
  try {
    await ElMessageBox.confirm(
      `确认归档并释放企业邮箱「${detail.value?.current_email || '未绑定'}」？释放后将删除该员工的 SMTP 发件授权并清空其邮箱绑定，以便新员工复用该邮箱。`,
      '释放企业邮箱确认',
      { type: 'warning' }
    )
    const updated = await releaseOffboardingEmail(props.caseId, {})
    applyUpdated(updated, '企业邮箱已归档并释放，可供新员工复用')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '释放邮箱失败')
  }
}

const handleDeactivate = async () => {
  const hasBlockers = (detail.value?.checklist_progress?.deactivate_blocker_pending || 0) > 0
  try {
    await ElMessageBox.confirm(
      hasBlockers
        ? `当前仍有 ${detail.value.checklist_progress.deactivate_blocker_pending} 项「停用前必办」未完成。确认强制立即停用该账号、强制踢出在线会话并释放企业邮箱？`
        : '确认立即停用该员工账号？停用后该员工将被强制下线、禁止登录，同时按配置自动释放企业邮箱并清理未来排班。',
      '立即停用账号确认',
      { type: 'warning', confirmButtonText: '确认停用', cancelButtonText: '取消' }
    )
    const updated = await deactivateOffboardingAccount(props.caseId, {
      force_ignore_blockers: hasBlockers,
      complete_immediately: false,
    })
    applyUpdated(updated, '账号已停用并踢出在线会话')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '停用账号失败')
  }
}

const handleComplete = async () => {
  try {
    await ElMessageBox.confirm(
      '确认办结该离职档案？若账号尚未停用将同步执行停用、邮箱释放与排班清理。',
      '办结离职确认',
      { type: 'warning' }
    )
    const updated = await completeOffboardingCase(props.caseId, {})
    applyUpdated(updated, '离职手续已全部办结')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '办结失败')
  }
}

const handleCheckItem = async (row, nextStatus) => {
  try {
    let note = row.note || ''
    if (nextStatus !== 'pending') {
      const { value } = await ElMessageBox.prompt(
        `交接项「${row.title}」办理备注（选填）`,
        nextStatus === 'completed' ? '确认已完成' : '标记为不涉及',
        { inputValue: note }
      )
      note = value || ''
    }
    const updated = await updateOffboardingChecklistItem(row.id, { status: nextStatus, note })
    applyUpdated(updated, '交接项状态已更新')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '更新失败')
  }
}

const handleBatchCompleteChecklist = async () => {
  const count = pendingOperableChecklistItems.value.length
  if (count === 0) return
  try {
    const { value } = await ElMessageBox.prompt(
      `确认将当前 ${count} 项待处理交接事项全部标记为「已完成」？可填写统一办理备注（选填）`,
      '一键办结交接项',
      {
        confirmButtonText: '确认一键办结',
        cancelButtonText: '取消',
        inputPlaceholder: '例如：已统一核实完成',
      }
    )
    actionLoading.value = true
    const updated = await batchCompleteOffboardingChecklistItems(props.caseId, {
      note: value?.trim() || undefined,
    })
    applyUpdated(updated, `已一键办结 ${count} 项交接事项`)
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '一键办结失败')
  } finally {
    actionLoading.value = false
  }
}

const submitAddItem = async () => {
  const valid = await addItemFormRef.value?.validate().catch(() => false)
  if (!valid) return
  actionLoading.value = true
  try {
    const updated = await addOffboardingChecklistItem(props.caseId, {
      ...addItemForm,
      assignee_user_id: addItemForm.assignee_user_id || null,
    })
    addItemVisible.value = false
    addItemForm.title = ''
    addItemForm.description = ''
    applyUpdated(updated, '临时交接项已添加')
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '添加失败')
  } finally {
    actionLoading.value = false
  }
}

const handleTransferAllTasks = async () => {
  actionLoading.value = true
  try {
    const res = await transferOffboardingTasks(props.caseId, {
      target_user_id: transferTargetId.value,
      transfer_all: true,
    })
    applyUpdated(res.case, '已完成在途执行/个人任务一键转交')
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '任务转交失败')
  } finally {
    actionLoading.value = false
  }
}

const handleTransferAllManagers = async () => {
  const picked = selectedManagerRows.value
  const transferAll = picked.length === 0
  actionLoading.value = true
  try {
    const res = await transferOffboardingManagers(props.caseId, {
      target_user_id: transferTargetId.value,
      transfer_all: transferAll,
      include_terminal: includeTerminal.value,
      note: transferNote.value.trim() || undefined,
      items: picked.map((row) => ({
        module: row.module,
        role: row.role,
        project_id: row.id,
      })),
    })
    selectedManagerRows.value = []
    managerTableRef.value?.clearSelection?.()
    applyUpdated(
      res.case,
      transferAll
        ? `已完成全部项目主责交接（共 ${res.result?.total_transferred ?? 0} 项）`
        : `已完成所选项目主责交接（共 ${res.result?.total_transferred ?? picked.length} 项）`
    )
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '主责转交失败')
  } finally {
    actionLoading.value = false
  }
}

const handleCleanFutureShifts = async () => {
  actionLoading.value = true
  try {
    const res = await cleanOffboardingFutureShifts(props.caseId, {})
    applyUpdated(res.case, '未来排班与值班已清理')
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '排班清理失败')
  } finally {
    actionLoading.value = false
  }
}

const handleUploadAttachment = async ({ file }) => {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('attachment_type', 'handover_form')
  try {
    await uploadOffboardingAttachment(props.caseId, formData)
    ElMessage.success('附件已上传')
    await refreshDetail()
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '上传失败')
  }
}

const handleDeleteAttachment = async (row) => {
  try {
    await ElMessageBox.confirm(`确认删除附件「${row.original_name}」？`, '删除确认', { type: 'warning' })
    await deleteOffboardingAttachment(row.id)
    ElMessage.success('附件已删除')
    await refreshDetail()
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '删除失败')
  }
}

watch(
  () => [props.modelValue, props.caseId],
  async ([visible, id]) => {
    if (visible && id) {
      activeTab.value = 'overview'
      transferTargetId.value = ''
      transferNote.value = ''
      includeTerminal.value = false
      managerModuleFilter.value = 'all'
      managerRoleFilter.value = 'all'
      selectedManagerRows.value = []
      refreshDetail()
      try {
        peopleOptions.value = await getOffboardingPeopleOptions()
      } catch {
        peopleOptions.value = []
      }
    }
  }
)
</script>

<style scoped>
.detail-banner {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%);
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
  margin-bottom: 10px;
}
.banner-profile {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.banner-avatar {
  flex-shrink: 0;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: linear-gradient(135deg, #2563eb 0%, #3b82f6 100%);
  color: #ffffff;
  font-size: 16px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 4px 10px rgba(37, 99, 235, 0.22);
}
.banner-info {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}
.banner-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.banner-name {
  font-size: 15px;
  font-weight: 700;
  color: #0f172a;
}
.banner-sub {
  font-size: 12px;
  color: #64748b;
}
.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  background: #f1f5f9;
  color: #475569;
}
.status-pill__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}
.status-pill.is-primary { background: #eff6ff; color: #1d4ed8; }
.status-pill.is-success { background: #f0fdf4; color: #15803d; }
.status-pill.is-warning { background: #fffbeb; color: #b45309; }
.status-pill.is-danger { background: #fef2f2; color: #b91c1c; }
.banner-badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: 6px;
  font-size: 11px;
  border: 1px solid #e2e8f0;
  background: #ffffff;
  color: #475569;
}
.meta-chip__dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
}
.meta-chip.is-success { color: #15803d; border-color: #bbf7d0; background: #f0fdf4; }
.meta-chip.is-warning { color: #b45309; border-color: #fde68a; background: #fffbeb; }
.meta-chip.is-danger { color: #b91c1c; border-color: #fecaca; background: #fef2f2; }
.meta-chip.is-neutral { color: #475569; background: #f8fafc; }
.banner-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.detail-tabs :deep(.el-tabs__header) {
  margin: 0 0 14px;
}
.detail-tabs :deep(.el-tabs__nav-wrap::after) {
  display: none;
}
.detail-tabs :deep(.el-tabs__nav) {
  background: #f1f5f9;
  padding: 3px;
  border-radius: 9px;
  border: 1px solid #e2e8f0;
}
.detail-tabs :deep(.el-tabs__active-bar) {
  display: none;
}
.detail-tabs :deep(.el-tabs__item) {
  height: 32px;
  line-height: 32px;
  padding: 0 14px !important;
  border-radius: 7px;
  font-size: 13px;
  font-weight: 500;
  color: #475569;
  transition: all 0.18s ease;
}
.detail-tabs :deep(.el-tabs__item.is-active) {
  background: #ffffff;
  color: #0f172a;
  font-weight: 600;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08);
}
.surface-card {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.03);
  overflow: hidden;
}
.surface-card__header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}
.surface-card__title {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.surface-card__badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #eff6ff;
  color: #1d4ed8;
  font-weight: 500;
}
.surface-card__table {
  padding: 0;
}
.surface-card__table :deep(.el-table th.el-table__cell) {
  background: #f8fafc;
  color: #475569;
  font-weight: 600;
}
.info-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding: 6px 14px;
}
@media (max-width: 720px) {
  .info-grid {
    grid-template-columns: 1fr;
  }
}
.info-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 6px;
  border-bottom: 1px solid #f1f5f9;
  font-size: 13px;
}
.info-cell--full {
  grid-column: 1 / -1;
}
.info-cell__label {
  flex-shrink: 0;
  width: 112px;
  font-size: 12px;
  color: #64748b;
}
.info-cell__value {
  color: #0f172a;
  word-break: break-word;
}
.info-cell__value.is-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-weight: 600;
}
.info-cell__value.is-strong {
  font-weight: 600;
  color: #1d4ed8;
}
.note-blocks {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  padding: 10px 14px 14px;
}
@media (max-width: 720px) {
  .note-blocks {
    grid-template-columns: 1fr;
  }
}
.note-block {
  padding: 8px 12px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-left: 3px solid #94a3b8;
  border-radius: 6px;
}
.note-block__label {
  display: block;
  font-size: 11px;
  font-weight: 600;
  color: #64748b;
  margin-bottom: 4px;
}
.note-block__content {
  font-size: 13px;
  color: #334155;
  line-height: 1.5;
  white-space: pre-line;
  word-break: break-word;
}
.compact-empty {
  padding: 16px;
  text-align: center;
  font-size: 12px;
  color: #94a3b8;
  background: #ffffff;
}
.checklist-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.checklist-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.audit-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.audit-card {
  padding: 10px 14px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-left: 3px solid #3b82f6;
  border-radius: 8px;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.03);
}
.audit-card__head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}
.audit-card__actor {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.audit-card__time {
  font-size: 12px;
  color: #94a3b8;
}
.offboarding-timeline {
  padding: 8px 12px;
  margin-bottom: 12px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
}
.offboarding-timeline__grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
}
@media (max-width: 860px) {
  .offboarding-timeline__grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.timeline-step {
  min-width: 0;
  padding: 5px 8px;
  border-radius: 6px;
  border: 1px solid transparent;
  background: transparent;
  cursor: pointer;
  transition: background-color 0.18s ease, border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}
.timeline-step:hover {
  background: #ffffff;
  border-color: #cbd5e1;
  transform: translateY(-1px);
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.06);
}
.timeline-step.is-process {
  background: #eff6ff;
  border-color: #bfdbfe;
}
.timeline-step.is-process:hover {
  background: #dbeafe;
  border-color: #93c5fd;
}
.timeline-step.is-error {
  background: #fef2f2;
  border-color: #fecaca;
}
.timeline-step.is-error:hover {
  background: #fee2e2;
  border-color: #fca5a5;
}
.timeline-step__head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 3px;
}
.timeline-step__dot {
  flex-shrink: 0;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 600;
  background: #e2e8f0;
  color: #475569;
}
.timeline-step.is-finish .timeline-step__dot {
  background: #16a34a;
  color: #ffffff;
}
.timeline-step.is-process .timeline-step__dot {
  background: #2563eb;
  color: #ffffff;
}
.timeline-step.is-error .timeline-step__dot {
  background: #dc2626;
  color: #ffffff;
}
.timeline-step__title {
  font-size: 12px;
  font-weight: 600;
  color: #1e293b;
  white-space: nowrap;
}
.timeline-step__line {
  flex: 1;
  height: 2px;
  background: #e2e8f0;
  margin-left: 2px;
}
.timeline-step.is-finish .timeline-step__line {
  background: #86efac;
}
.timeline-step__compact {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  line-height: 1.4;
}
.timeline-step__owner {
  color: #0f172a;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.timeline-step__brief {
  flex-shrink: 0;
  color: #64748b;
  font-size: 11px;
}
.timeline-step.is-process .timeline-step__brief {
  color: #1d4ed8;
  font-weight: 600;
}
.timeline-step.is-error .timeline-step__brief {
  color: #b91c1c;
  font-weight: 600;
}
.step-popover {
  font-size: 12px;
  line-height: 1.6;
  color: #334155;
}
.step-popover__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 8px;
  margin-bottom: 8px;
  border-bottom: 1px solid #f1f5f9;
}
.step-popover__title {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.step-popover__row {
  display: flex;
  gap: 4px;
  margin-bottom: 4px;
}
.step-popover__label {
  flex-shrink: 0;
  color: #64748b;
}
.step-popover__value {
  color: #0f172a;
  word-break: break-word;
}
.step-popover__hint {
  margin-top: 6px;
  padding: 6px 8px;
  background: #f8fafc;
  border-radius: 6px;
  color: #475569;
  white-space: pre-line;
  word-break: break-word;
}
.log-entry__detail {
  margin-top: 2px;
  white-space: pre-line;
  word-break: break-word;
  color: #334155;
  line-height: 1.5;
}
.banner-meta,
.banner-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.scan-cards {
  margin-bottom: 12px;
}
.scan-card {
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 11px 12px;
  text-align: center;
  background: #ffffff;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
  transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
}
.scan-card:hover {
  transform: translateY(-1px);
  border-color: #cbd5e1;
  box-shadow: 0 4px 12px rgba(15, 23, 42, 0.07);
}
.scan-num {
  font-size: 20px;
  font-weight: 700;
  color: #1d4ed8;
}
.scan-label {
  font-size: 12px;
  color: #64748b;
  margin-top: 2px;
}
.transfer-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  padding: 10px 14px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}
.detail-tabs :deep(.el-collapse) {
  border: none;
}
.detail-tabs :deep(.el-collapse-item) {
  margin-bottom: 10px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  overflow: hidden;
  background: #ffffff;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.03);
}
.detail-tabs :deep(.el-collapse-item__header) {
  padding: 0 14px;
  height: 42px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.detail-tabs :deep(.el-collapse-item__wrap) {
  border-bottom: none;
}
.detail-tabs :deep(.el-collapse-item__content) {
  padding: 12px 14px;
}
.detail-tabs :deep(.el-table th.el-table__cell) {
  background: #f8fafc;
  color: #475569;
  font-weight: 600;
}
.manager-filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}
.section-header h4 {
  margin: 0;
  font-size: 14px;
}
.item-title-cell {
  display: flex;
  align-items: center;
  font-weight: 500;
}
.item-desc,
.muted-text {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.shift-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
}
</style>

<style>
.offboarding-step-popover.el-popover.el-popper {
  padding: 0;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  overflow: hidden;
  box-shadow: 0 14px 32px -4px rgba(15, 23, 42, 0.18), 0 4px 12px -2px rgba(15, 23, 42, 0.1);
}
.offboarding-step-popover.el-popper .el-popper__arrow::before {
  border-color: #cbd5e1;
  background: #f8fafc;
}
.offboarding-step-popover .step-popover {
  font-size: 12px;
  line-height: 1.6;
  color: #334155;
  background: #ffffff;
}
.offboarding-step-popover .step-popover__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 14px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}
.offboarding-step-popover .step-popover__title {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.offboarding-step-popover .step-popover__body {
  padding: 10px 14px 12px;
}
.offboarding-step-popover .step-popover__row {
  display: flex;
  gap: 4px;
  margin-bottom: 4px;
}
.offboarding-step-popover .step-popover__label {
  flex-shrink: 0;
  color: #64748b;
}
.offboarding-step-popover .step-popover__value {
  color: #0f172a;
  font-weight: 500;
  word-break: break-word;
}
.offboarding-step-popover .step-popover__hint {
  margin-top: 8px;
  padding: 7px 10px;
  background: #f1f5f9;
  border-left: 3px solid #94a3b8;
  border-radius: 0 6px 6px 0;
  color: #334155;
  white-space: pre-line;
  word-break: break-word;
}
.offboarding-step-popover .step-popover.is-finish .step-popover__hint {
  border-left-color: #16a34a;
}
.offboarding-step-popover .step-popover.is-process .step-popover__hint {
  background: #eff6ff;
  border-left-color: #2563eb;
}
.offboarding-step-popover .step-popover.is-error .step-popover__hint {
  background: #fef2f2;
  border-left-color: #dc2626;
  color: #991b1b;
}
</style>
