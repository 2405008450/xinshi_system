<template>
  <el-config-provider :z-index="props.dialogOnly ? props.dialogZIndex : undefined">
  <WorkReportHelp v-if="reportHelpVisible" v-model="reportHelpVisible" />
  <el-card v-show="!props.dialogOnly" class="common-page-card technical-development" shadow="never">
    <template #header>
      <div class="page-header">
        <span class="page-title">{{ moduleTitle }}</span>
        <div class="actions">
          <TableColumnSettings v-if="!deleteMode" v-model="columnKeys" :columns="columns" :settings-key="moduleKey" @reset="resetColumns" />
          <BatchDeleteToolbar :active="deleteMode" :selected-count="selectedRows.length" :loading="deleting" @enter="enterDeleteMode" @exit="exitDeleteMode" @confirm="deleteSelected" />
          <el-button :loading="loading" :disabled="deleting" @click="load">刷新</el-button>
          <el-button v-if="!deleteMode" type="primary" :disabled="!enabled" @click="openEditor()">新增任务</el-button>
        </div>
      </div>
    </template>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="notice" />
    <el-alert v-if="!enabled && !loading" title="技术开发数据表尚未初始化" type="warning" :closable="false" class="notice" />
    <div class="filters">
      <el-input v-model="keyword" clearable placeholder="任务编号、任务名称、具体任务、安排人、执行人、调整、备注" aria-label="搜索技术开发任务" @keyup.enter="search" />
      <el-button @click="search">查询</el-button><el-button @click="keyword = ''; search()">重置</el-button>
    </div>
    <CollapsibleHint><div class="tree-help" :class="{ 'is-dragging': draggingId }" @dragover.prevent @drop.prevent="dropTask(null)">
      拖动任务名称前的 ⠿ 到另一任务名称上，成为其子任务；拖到此处恢复为一级任务。最多支持三级。
    </div></CollapsibleHint>
    <el-table ref="tableRef" @selection-change="handleDeleteSelectionChange" v-loading="loading || moving || deleting" :key="appliedKeyword" :data="pagedTree" :default-sort="{ prop: 'task_no', order: 'descending' }" @sort-change="sortTasks" row-key="id" border default-expand-all :tree-props="{ children: 'children', checkStrictly: true }">
      <el-table-column v-if="deleteMode" type="selection" width="48" />
      <el-table-column v-if="isVisible('task_no')" label="任务编号" min-width="230" prop="task_no" sortable="custom"><template #header><ColumnHeaderFilter label="任务编号" :active="!!columnFilters.task_no" @clear="columnFilters.task_no=''"><el-input v-model="columnFilters.task_no" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template><template #default="{ row }">
          <el-popover trigger="click" placement="left" :width="760" title="技术开发任务详情" @before-enter="loadDetail(row.id)">
            <template #reference><el-button link type="primary">{{ row.task_no }}</el-button></template>
            <div v-loading="detailLoading" class="task-detail">
              <el-alert v-if="detailError" :title="detailError" type="error" :closable="false" />
              <el-descriptions v-if="detail?.id === row.id" :column="2" border size="small">
                <el-descriptions-item v-for="item in detailFields" :key="item.label" :label="item.label">{{ item.value || '-' }}</el-descriptions-item>
              </el-descriptions>
            </div>
          </el-popover>
      </template></el-table-column>
      <el-table-column v-if="!isVisible('name')" label="层级" width="100"><template #default="{ row }">{{ row.level }}级</template></el-table-column>
      <el-table-column v-if="isVisible('name')" label="任务名称" min-width="290" prop="name" sortable="custom"><template #header><ColumnHeaderFilter label="任务名称" :active="!!columnFilters.name" @clear="columnFilters.name=''"><el-input v-model="columnFilters.name" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template>
        <template #default="{ row }">
          <span class="task-name" :class="{ 'drop-target': dropTarget === row.id }" @dragover.prevent="dropTarget = row.id" @dragleave="dropTarget = null" @drop.stop.prevent="dropTask(row.id)">
            <button class="drag-handle" draggable="true" :disabled="moving || deleteMode" :aria-label="`拖动任务：${row.name}`" title="拖动调整任务层级" @dragstart="startDrag($event, row)" @dragend="endDrag">⠿</button>
            <el-button link class="task-name-edit" :disabled="deleteMode || moving" @click="openEditor(row)">{{ row.name }}<small v-if="row.research?.subject_name && !otherResearchMode"> · {{ row.research.subject_name }}</small></el-button>
            <el-tag v-if="row.level > 1" size="small" type="info">{{ row.level === 2 ? '子任务' : '三级任务' }}</el-tag>
          </span>
        </template>
      </el-table-column>
      <el-table-column v-if="isVisible('content')" prop="content" label="具体任务与进度" min-width="230" sortable="custom"><template #header><ColumnHeaderFilter label="具体任务与进度" :active="!!columnFilters.content" @clear="columnFilters.content=''"><el-input v-model="columnFilters.content" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template><template #default="{ row }"><button type="button" class="task-content-preview" aria-label="点击查看具体任务与进度" @click="openActivity(row, 'progress')">{{ row.content || '查看具体任务与进度' }}</button><small v-if="row.file_count" class="task-file-count">文件：{{ row.file_count }} 个</small><button class="progress-button" :aria-label="`${row.name}：进度 ${row.progress}%，查看和修改进度`" @click="openActivity(row, 'progress')"><el-progress :percentage="row.progress" /><small>修改于：{{ formatTime(row.progress_updated_at) }}</small></button></template></el-table-column>
      <el-table-column v-if="isVisible('arranger')" prop="arranger_name" label="安排人" width="110" sortable="custom"><template #header><ColumnHeaderFilter label="安排人" :active="!!columnFilters.arranger_name" @clear="columnFilters.arranger_name=''"><el-input v-model="columnFilters.arranger_name" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template></el-table-column>
      <el-table-column v-if="isVisible('executor')" label="执行人" min-width="180" prop="executor_name" sortable="custom"><template #header><ColumnHeaderFilter label="执行人" :active="!!columnFilters.executor_name" @clear="columnFilters.executor_name=''"><el-input v-model="columnFilters.executor_name" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template><template #default="{ row }">{{ row.executor_name }}<el-button v-if="row.has_allocations" link type="primary" @click="allocationViewerId = row.id">分工与完成情况</el-button></template></el-table-column>
      <el-table-column v-if="isVisible('due_at')" label="预定完成时间" width="185" prop="due_at" sortable="custom"><template #header><ColumnHeaderFilter label="预定完成时间" :active="!!columnFilters.due_at" @clear="columnFilters.due_at=''"><el-input v-model="columnFilters.due_at" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template><template #default="{ row }">{{ formatTime(row.due_at) }}</template></el-table-column>
      <el-table-column v-if="isVisible('completed_on')" label="完成日期" min-width="220" prop="completed_on" sortable="custom"><template #header><ColumnHeaderFilter label="完成日期" :active="!!columnFilters.completed_on" @clear="columnFilters.completed_on=''"><el-input v-model="columnFilters.completed_on" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template><template #default="{ row }"><el-button v-if="row.has_allocations" link type="primary" @click="allocationViewerId = row.id">按分工分别记录</el-button><el-date-picker v-else :ref="control => { if (control) completionPickers.set(row.id, control); else completionPickers.delete(row.id) }" :model-value="row.completed_on" type="date" value-format="YYYY-MM-DD" :automatic-dropdown="false" :disabled="!row.completion_enabled" placeholder="选择完成日期" @update:model-value="value => requestCompletionDate(row, value)" /><TaskCompletionHistory :task-id="row.id" /></template></el-table-column>
      <el-table-column v-if="isVisible('on_time')" label="是否按时完成" min-width="190" prop="on_time" sortable="custom"><template #header><ColumnHeaderFilter label="是否按时完成" :active="!!columnFilters.on_time" @clear="columnFilters.on_time=''"><el-input v-model="columnFilters.on_time" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template><template #default="{ row }"><el-button v-if="row.has_allocations" link type="primary" @click="allocationViewerId = row.id">按人分别计算</el-button><span v-else-if="row.on_time == null">{{ row.completed_on ? '待设置预定完成时间' : '待完成' }}</span><el-button v-else link :type="row.on_time ? 'success' : 'warning'" @click="completionEditor = { taskId: row.id, mode: 'amount' }">{{ row.on_time ? '是 · 给予奖励' : '否 · 抵消奖金' }}</el-button><small v-if="row.on_time != null">{{ row.incentive ? `当前金额：${row.incentive.amount}` : '待登记金额' }}</small></template></el-table-column>
      <el-table-column v-if="isVisible('feedback')" label="反馈意见" width="140" prop="feedback" sortable="custom"><template #header><ColumnHeaderFilter label="反馈意见" :active="!!columnFilters.feedback" @clear="columnFilters.feedback=''"><el-input v-model="columnFilters.feedback" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template><template #default="{ row }"><el-button link type="primary" @click="openActivity(row, 'feedback')">查看 / 填写反馈</el-button></template></el-table-column>
      <el-table-column v-if="isVisible('adjustment')" prop="adjustment" label="反馈后调整" min-width="200" show-overflow-tooltip sortable="custom"><template #header><ColumnHeaderFilter label="反馈后调整" :active="!!columnFilters.adjustment" @clear="columnFilters.adjustment=''"><el-input v-model="columnFilters.adjustment" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template></el-table-column>
      <el-table-column v-if="isVisible('notes')" prop="notes" label="备注" min-width="180" show-overflow-tooltip sortable="custom"><template #header><ColumnHeaderFilter label="备注" :active="!!columnFilters.notes" @clear="columnFilters.notes=''"><el-input v-model="columnFilters.notes" clearable placeholder="多关键词模糊筛选" @keyup.enter="applyColumnFilters" /></ColumnHeaderFilter></template></el-table-column>
      <el-table-column v-if="!deleteMode" label="操作" width="80" align="center" fixed="right">
        <template #default="{ row }">
          <ProjectListRowActions
            edit-in-more
            :show-start-request="false"
            :extra-actions="taskActions(row)"
            @edit="openEditor(row)"
            @extra-command="command => handleTaskAction(command, row)"
          />
        </template>
      </el-table-column>
    </el-table>
    <div class="task-pagination">
      <span class="count">共 {{ rows.length }} 个任务，当前页 {{ visibleCount }} 个（含子任务）；按一级任务分页，子任务随母任务显示</span>
      <el-pagination :current-page="page" :page-size="pageSize" :page-sizes="[10, 20, 50]" :total="tree.length" :disabled="deleting || moving" layout="total, sizes, prev, pager, next" @update:current-page="changePage" @update:page-size="changePageSize" />
    </div>

    <DraggableFormDialog ref="taskEditorDialog" v-model="editorVisible" :help-scope="form.parent_id ? 'local' : 'module'" :title="editorTitle" class="technical-task-dialog" :class="{'research-editor-compact':researchMode && !otherResearchMode && editing && (researchDraft.models?.length || 0)<2}" :width="editing && researchMode && !otherResearchMode ? modelWindowWidth(researchDraft.models?.length || 0) : 'min(960px, calc(100vw - 32px))'" top="5vh" append-to-body :before-close="closeEditor" :close-on-click-modal="false" @closed="props.dialogOnly && emit('close')">
      <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="editorTitle" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
      <div ref="editorBody">
        <AppForm :saved-sync-enabled="false" :number-scope="researchMode ? undefined : form.parent_id ? 'technical_subtask' : 'technical_task'" number-field="task_no" :number-active="!researchMode && editorVisible && !editing" :number-parent="form.parent_id || undefined" ref="editorForm" :model="form" :rules="rules" label-position="top" class="task-form">
          <el-form-item label="任务编号" class="full"><ReadonlyField :model-value="editing?.task_no || (researchMode ? '保存后自动生成 TT 编号' : form.task_no)" source="auto" placeholder="正在占用编号" /></el-form-item>
          <el-form-item v-if="researchMode && !otherResearchMode" label="任务名称" prop="name" class="full" data-dialog-field-search-aliases="一级任务 二级任务 三级任务"><ResearchTaskNamePicker :model-value="researchTaskPath" :primary="researchNames" :paths="researchTaskPaths" :fields="form.parent_id ? ['research.task_type','research.subtask','name'] : ['name','research.subtask']" :minimum-depth="form.parent_id ? 3 : 1" :max-depth="form.parent_id ? 3 : 2" :disabled="saving" @update:model-value="setResearchTaskPath" /></el-form-item>
          <section v-if="editing && researchMode && !otherResearchMode" class="full research-models-editor">
            <div class="research-models-toolbar"><el-button @click="addResearchModel">新增{{ researchLabel }}</el-button></div>
            <ResearchModelCards :items="researchDraft.models || []" :label="researchLabel" @remove="removeResearchModel" />
          </section>
          <el-form-item v-if="!researchMode || otherResearchMode" :label="sourceBaseName ? '开发任务' : '任务名称'" prop="name" class="full"><template v-if="sourceBaseName"><ReadonlyField :model-value="sourceBaseName" source="auto" /><el-input v-model="sourceSuffix" maxlength="80" show-word-limit placeholder="可在项目名称后补充内容，最多80字" aria-label="任务名称补充内容" /></template><el-input v-else v-model="form.name" maxlength="300" show-word-limit /></el-form-item>
          <el-form-item v-if="!researchMode" label="上级任务" prop="parent_id" class="full"><el-select v-model="form.parent_id" clearable filterable placeholder="一级任务（无上级）" :disabled="!!editing"><el-option v-for="option in parentOptions" :key="option.id" :value="option.id" :label="option.name" /></el-select><small v-if="editing">调整层级请使用列表拖拽，或下方“调整层级”。</small></el-form-item>
          <template v-if="showResearchChildFields">
            <el-form-item v-if="otherResearchMode" label="子任务类型" prop="research.subtask" class="full"><el-select v-model="researchDraft.subtask" filterable allow-create default-first-option clearable placeholder="选择或输入自定义子任务类型" style="width:100%"><el-option v-for="item in researchSubtasks" :key="item" :value="item" :label="item" /></el-select></el-form-item>
          </template>
          <el-form-item label="具体任务" prop="content" class="full"><el-input v-model="form.content" type="textarea" :rows="4" maxlength="100000" /></el-form-item>
          <template v-if="researchMode">
            <el-form-item label="测试环境" prop="research.test_environment" class="full"><el-input v-model="researchDraft.test_environment" type="textarea" :rows="3" maxlength="30000" /></el-form-item>
            <el-form-item label="测试说明" prop="research.test_notes" class="full"><el-input v-model="researchDraft.test_notes" type="textarea" :rows="4" maxlength="30000" /></el-form-item>
          </template>
          <el-form-item label="安排人" prop="arranger_id"><el-select v-model="form.arranger_id" filterable clearable placeholder="公司全体人员，可留空"><el-option v-for="person in arrangerOptions" :key="person.id" :value="person.id" :label="person.name" /></el-select></el-form-item>
          <el-form-item label="执行人" prop="executor_id"><el-select ref="executorSelect" v-model="selectedExecutorIds" multiple filterable placeholder="技术部全体人员，可多选" @change="executorsChanged"><el-option v-for="person in executorOptions" :key="person.id" :value="person.id" :label="person.name" /></el-select><el-button v-if="selectedExecutorIds.length > 1 || editing?.has_allocations" link type="primary" @click="allocationEditorVisible = true">设置分工</el-button></el-form-item>
          <el-form-item label="预定完成时间" prop="due_at" class="full"><el-date-picker v-model="form.due_at" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" placeholder="按香港时间选择" /></el-form-item>
          <el-form-item v-if="editing" label="完成日期" class="full"><ReadonlyField :model-value="editing.has_allocations ? '按分工分别记录' : editing.completed_on || '待完成'" source="auto" /><el-button link type="primary" @click="editing.has_allocations ? allocationViewerId = editing.id : completionEditor = { taskId: editing.id, mode: 'date' }">调整完成日期</el-button></el-form-item>
          <el-form-item label="反馈后调整" prop="adjustment" class="full"><el-input v-model="form.adjustment" type="textarea" :rows="4" maxlength="30000" /></el-form-item>
          <el-form-item label="备注" prop="notes" class="full"><el-input v-model="form.notes" type="textarea" :rows="3" maxlength="30000" /></el-form-item>
        </AppForm>
      </div>
      <el-alert v-if="saveError" :title="saveError" type="error" :closable="false" />
      <template #footer><el-button :disabled="saving" @click="clearEditor">清空</el-button><el-button :disabled="saving" @click="editorVisible = false">取消</el-button><el-button type="primary" :loading="saving" @click="saveTask">保存</el-button></template>
    </DraggableFormDialog>

    <DraggableFormDialog v-model="activityVisible" :class="{ 'task-progress-tall-dialog': props.progressMode }" @closed="props.dialogOnly&&props.progressMode&&emit('close')" :title="activityMode === 'progress' ? '具体任务与进度' : '任务反馈意见'" class="technical-task-dialog" width="min(820px, calc(100vw - 32px))" top="5vh" :close-on-click-modal="false" :before-close="closeActivity">
      <div v-if="props.progressMode" class="progress-task-picker">
        <el-select v-model="progressExecutor" clearable filterable placeholder="按执行人筛选" aria-label="筛选进度执行人"><el-option v-for="person in progressExecutors" :key="person.id" :value="person.id" :label="person.name" /></el-select>
      </div>
      <div v-loading="activityLoading">
        <el-alert v-if="activityError" :title="activityError" type="error" :closable="false" class="notice" />
        <TaskProgressTaskPicker v-if="!activity && props.progressMode && !activityLoading" v-model:keyword="progressKeyword" :model-value="progressTarget" :root-id="activityRootId" :scoped="!!activityRootId" :options="progressTaskOptions" :disabled="saving" @change="selectProgressTask" />
        <template v-if="activity">
          <p v-if="activityMode !== 'progress'" class="activity-name">{{ activity.name }}</p>
          <TaskProgressSections v-if="activityMode === 'progress'" ref="progressSectionsRef" :task="activity" @files-changed="updateFileCount">
            <template #task-selector><TaskProgressTaskPicker v-model:keyword="progressKeyword" :model-value="activity.id" :root-id="activityRootId" :scoped="!!activityRootId" :options="progressTaskOptions" :disabled="saving || activityLoading || testUploading" @change="selectProgressTask" /></template>
            <template #update>
              <AppForm ref="progressForm" :model="progress" :rules="progressRules" label-position="top">
                <el-form-item label="进度（1—100）" prop="percentage"><el-input-number v-model="progress.percentage" :min="1" :max="100" :precision="0" /></el-form-item>
                <el-form-item label="简要说明" prop="content"><el-input v-model="progress.content" type="textarea" :rows="2" maxlength="30000" /></el-form-item>
                <el-form-item label="具体情况"><el-button @click="testDetailsVisible=true">编辑测试情况（{{ progress.test_details.length }} 个项目）</el-button></el-form-item>
                <el-form-item label="文件与截图"><TechnicalTaskFiles :task-id="activity.id" :count="activity.file_count || 0" @count-change="count=>updateFileCount({id:activity.id,count})" /></el-form-item>
              </AppForm>
            </template>
          </TaskProgressSections>
          <template v-else>
            <AppForm ref="feedbackForm" :model="feedback" :rules="feedbackRules" label-position="top"><el-form-item label="反馈意见" prop="content"><el-input v-model="feedback.content" type="textarea" :rows="4" maxlength="30000" placeholder="填写反馈意见，保存后自动记录反馈人和时间" /></el-form-item></AppForm>
            <h4>全部反馈意见</h4>
            <el-empty v-if="!activity.feedback.length" description="暂无反馈意见" :image-size="60" />
            <article v-for="record in activity.feedback" :key="record.id" class="history-record"><div><strong>{{ record.author_name }}</strong><span>{{ formatTime(record.created_at) }}</span></div><p>{{ record.content }}</p></article>
          </template>
        </template>
      </div>
      <template #footer><el-button v-if="activityMode === 'progress'" :disabled="saving || activityLoading || !activity || testUploading" @click="openProgressReport">工作报告</el-button><el-button :disabled="saving || testUploading" @click="activityVisible = false">关闭</el-button><el-button type="primary" :loading="saving" :disabled="activityLoading || !activity || testUploading" @click="saveActivity">{{ activityMode === 'progress' ? '保存进度' : '提交反馈' }}</el-button></template>
    </DraggableFormDialog>
    <DraggableFormDialog v-if="activityVisible && activity" v-model="testDetailsVisible" title="具体情况" class="technical-task-dialog" width="min(1500px, calc(100vw - 32px))" top="5vh" append-to-body :before-close="closeTests" :close-on-click-modal="false">
      <template #header><DialogFieldSearchHeader ref="testFieldSearchRef" v-model="testFieldKeyword" title="具体情况" :fetch-suggestions="fetchTestFields" @select="locateTestField" @clear="clearTestFields" /></template>
      <p>{{ activity.task_no }} · {{ activity.name }}</p>
      <div ref="testBody" data-dialog-field-search-label="测试项目与测试表现"><ProgressTestTable v-model:rows="progress.test_details" :models="testModels" @uploading-change="testUploading=$event" /></div>
      <template #footer><span class="test-save-hint">返回后点击保存进度，测试情况随本次更新一起留存。</span><el-button type="primary" :disabled="testUploading" @click="testDetailsVisible=false">完成并返回</el-button></template>
    </DraggableFormDialog>

    <DraggableFormDialog v-model="moveVisible" title="调整任务层级" width="min(600px, calc(100vw - 32px))" :before-close="closeMove">
      <p>{{ moveRow?.name }}</p><el-select v-model="moveParent" clearable filterable placeholder="一级任务（无上级）" style="width:100%"><el-option v-for="item in moveOptions" :key="item.id" :value="item.id" :label="item.name" /></el-select>
      <template #footer><el-button :disabled="moving" @click="moveVisible = false">取消</el-button><el-button type="primary" :loading="moving" @click="performMove(moveRow, moveParent)">确定</el-button></template>
    </DraggableFormDialog>
    <el-dropdown v-if="rows.length && !deleteMode" class="move-entry" @command="openMove"><el-button>调整层级（选择任务）</el-button><template #dropdown><el-dropdown-menu><el-dropdown-item v-for="row in rows" :key="row.id" :command="row.id">{{ row.name }}</el-dropdown-item></el-dropdown-menu></template></el-dropdown>
    <DraggableFormDialog v-model="swapVisible" title="互换任务位置" class="technical-task-dialog" width="min(600px, calc(100vw - 32px))" :before-close="closeMove">
      <p>将 {{ swapRow?.task_no }} {{ swapRow?.name }} 与下方任务互换位置。任务内容、进度和记录跟随原任务，编号按新位置调整。</p>
      <el-select v-model="swapTarget" filterable placeholder="选择要互换的任务" style="width:100%"><el-option v-for="item in rows.filter(item => item.id !== swapRow?.id)" :key="item.id" :value="item.id" :label="item.task_no + ' ' + item.name" /></el-select>
      <template #footer><el-button :disabled="moving" @click="swapVisible = false">取消</el-button><el-button type="primary" :loading="moving" :disabled="!swapTarget" @click="swapTasks">确认互换</el-button></template>
    </DraggableFormDialog>
    <DevelopmentReportDialog v-if="reportTaskId" :task-id="reportTaskId" :initial-progress="reportProgressContent" @close="reportTaskId = null; reportProgressContent=undefined" />
    <DraggableFormDialog v-model="subtaskProjectVisible" title="选择项目／上级任务" width="min(640px, calc(100vw - 32px))" class="technical-task-dialog" append-to-body :close-on-click-modal="false" @closed="!editorVisible && emit('close')">
      <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link :loading="loading" @click="load">重试</el-button></el-alert>
      <el-form-item label="项目／上级任务">
        <el-select v-model="subtaskParentId" filterable clearable :loading="loading" placeholder="搜索任务编号、名称，选择所属项目／上级任务" aria-label="选择项目／上级任务" style="width:100%">
          <el-option v-for="item in parentOptions" :key="item.id" :value="item.id" :label="`${item.task_no} · ${item.name}`" />
        </el-select>
      </el-form-item>
      <p>选择一级任务可添加二级子任务；选择二级任务可添加三级子任务。</p>
      <template #footer><el-button @click="subtaskProjectVisible=false">取消</el-button><el-button type="primary" :disabled="loading || !!error || !subtaskParentId" @click="openChatSubtask">添加子任务</el-button></template>
    </DraggableFormDialog>

    <TaskAllocationEditor v-if="allocationEditorVisible" :key="editing?.id || 'new-task'" :people="executorOptions" :selected="selectedExecutorIds" :allocations="allocationDrafts" :default-due="form.due_at" @cancel="cancelAllocations" @confirmed="confirmAllocations" />
    <TaskAllocationViewer v-if="allocationViewerTask" :task="allocationViewerTask" @close="allocationViewerId = null" @changed="load" />
    <TaskCompletionEditor v-if="completionEditor" :key="completionEditor.taskId + ':' + completionEditor.mode" :task-id="completionEditor.taskId" :initial-mode="completionEditor.mode" :initial-date="completionEditor.date" :require-date="!!completionEditor.requireDate" @close="completionEditor = null" @changed="completionChanged" />
  </el-card>
  </el-config-provider>
</template>

<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { matchesSearchFields } from '@/utils/searchMatching'
import ColumnHeaderFilter from '@/components/common/ColumnHeaderFilter.vue'
import {filterAndSortRows} from '@/utils/mainTableTransforms'
import { defineAsyncComponent, computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import ProjectListRowActions from '@/components/common/ProjectListRowActions.vue'
import TaskProgressSections from './TaskProgressSections.vue'
import TaskProgressTaskPicker from './TaskProgressTaskPicker.vue'
import ResearchModelCards from './ResearchModelCards.vue'
import ResearchTaskNamePicker from './ResearchTaskNamePicker.vue'
import {beginUnsavedModel,pauseUnsavedModel,forgetUnsavedModel,acknowledgeUnsavedModel} from '@/utils/windowUnsavedState'
import {manageSavedModelSync} from '@/utils/savedDataRegistry'
import {getRawErrorDetail,safeUserMessage} from '@/utils/errorMessages'
import ProgressTestTable from './ProgressTestTable.vue'
import TechnicalTaskFiles from '@/components/common/TechnicalTaskFiles.vue'
import BatchDeleteToolbar from '@/components/common/BatchDeleteToolbar.vue'
import { useBatchDelete } from '@/composables/useBatchDelete'
import DevelopmentReportDialog from './DevelopmentReportDialog.vue'
import TaskCompletionEditor from './TaskCompletionEditor.vue'
import TaskCompletionHistory from './TaskCompletionHistory.vue'
import TaskAllocationEditor from './TaskAllocationEditor.vue'
import TaskAllocationViewer from './TaskAllocationViewer.vue'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import { useTableColumns } from '@/composables/useTableColumns'
import { formatBusinessDateTimeMinute as formatTime, businessDateTimeInputValue } from '@/utils/dateTime'
import { canMoveTask, taskTree } from '@/utils/technicalDevelopment'
import * as api from '@/api/technicalDevelopment'
import { useRoute, useRouter } from 'vue-router'
import { getRequirementTask, saveRequirementTask } from '@/api/technicalRequirementTasks'
import { generateFeedbackSheet } from '@/api/developmentFeedback'
import { useProjectChatDock } from '@/composables/useProjectChatDock'
import { useAnnotationFollowed } from '@/composables/useAnnotationFollowed'
import { useChatSessionCategories } from '@/composables/useChatSessionCategories'

const WorkReportHelp=defineAsyncComponent(()=>import('@/views/schedule/components/WorkReportHelp.vue'))
const reportHelpVisible=ref(false)
const props = defineProps({ dialogOnly: Boolean, subtaskMode: Boolean, initialTask:{type:Object,default:null}, dialogZIndex:{type:Number,default:100004}, progressMode:Boolean,researchMode:Boolean,otherResearchMode:Boolean,initialRoomId:{type:String,default:''},initialChatSources:{type:Array,default:()=>[]}, initialContent: { type: String, default: '' } })
const emit = defineEmits(['close', 'saved'])
const moduleKey=props.otherResearchMode?'technical-other-research':props.researchMode?'technical-research':'technical-development'
const moduleTitle=props.otherResearchMode?'其他研究与测试':props.researchMode?'模型与Agent':'技术开发'
const researchNames=['模型研究与测试','模型研究','模型测试','Agent研究与测试','Agent研究','Agent测试']
const researchDraft=computed(()=>form.research)
const researchLabel=computed(()=>(researchChildName.value ? researchDraft.value.task_type || form.name : form.name).startsWith('Agent')?'Agent':'模型')
const editorTaskLevel=computed(()=>editing.value?.level || (form.parent_id ? (rows.value.find(row=>row.id===form.parent_id)?.level || 1)+1 : 1))
const researchChildName=computed(()=>!!form.parent_id || (!!editing.value?.research?.task_type && !researchNames.includes(editing.value.name)))
const editorTitle=computed(()=>(editing.value?'编辑':'新增')+moduleTitle+(form.parent_id?'子任务':'任务'))

function taskActions(row) {
  return [
    ...(row.level < 3 ? [{ command: 'add-child', label: '添加子任务' }] : []),
    { command: 'swap-position', label: '互换位置' },
    { command: 'conversation', label: creatingConversation.value === row.id ? '正在打开会话…' : row.conversation?.created ? '打开会话' : '创建会话', disabled: !!creatingConversation.value },
    { command: 'add-report', label: '加至工作报告' },
    { command: 'generate-feedback', label: generatingFeedback.value === row.id ? '生成反馈表中…' : '生成反馈表', disabled: !!generatingFeedback.value },
  ]
}

function handleTaskAction(command, row) {
  if (command === 'add-child') openEditor(null, row)
  else if (command === 'swap-position') { swapRow.value = row; swapTarget.value = null; swapVisible.value = true }
  else if (command === 'conversation') openConversation(row)
  else if (command === 'add-report') openTaskReport(row)
  else if (command === 'generate-feedback' && !generatingFeedback.value) generateFeedback(row)
}
const router = useRouter(), route = useRoute(), generatingFeedback = ref('')
const creatingConversation = ref('')
const dock = useProjectChatDock()
const { sessions: chatSessions, refresh: refreshChatSessions } = useAnnotationFollowed()
const { refresh: refreshChatCategories } = useChatSessionCategories()
async function openConversation(row) {
  if (creatingConversation.value) return
  creatingConversation.value = row.id
  try {
    const result = await api.openDevelopmentConversation(row.id)
    await Promise.allSettled([refreshChatSessions({ force: true }), refreshChatCategories()])
    const key = `discussion:${result.room_id}`
    const session = { ...chatSessions.value.find(item => item.key === key), key, projectId: result.room_id, projectType: 'discussion', title: result.title, subtitle: '群聊' }
    dock.revealSession(session); dock.openChat(session)
    row.conversation = { room_id: result.room_id, created: true }
  } catch(e) { ElMessage.error(message(e, '创建／打开会话失败')) }
  finally { creatingConversation.value = '' }
}
async function generateFeedback(row) {
  if (generatingFeedback.value) return
  generatingFeedback.value = row.id
  try { await generateFeedbackSheet(row.id); await router.push({ name: 'DevelopmentFeedback', query: { taskId: row.id } }) }
  catch (e) { ElMessage.error(message(e, '生成反馈表失败')) }
  finally { generatingFeedback.value = '' }
}

const rows = ref([]), loading = ref(false), enabled = ref(true), error = ref(''), keyword = ref(''), appliedKeyword = ref('')
useFilterSession("views/technology/" + moduleKey, { keyword, appliedKeyword })

const people = reactive({ arrangers: [], executors: [] })
const reportTaskId = ref(null), reportProgressContent=ref(undefined)
const savedProgressContents=new Map()
function openProgressReport(){
  if(!activity.value || reportTaskId.value)return
  openTaskReport(activity.value)
  if(reportTaskId.value)reportProgressContent.value=progress.content || savedProgressContents.get(activity.value.id) || ''
}
const completionEditor = ref(null)
const allocationViewerId = ref(null)
const allocationViewerTask = computed(() => rows.value.find(row => row.id === allocationViewerId.value))
function openTaskReport(row) {
  reportProgressContent.value=undefined
  if (!row.has_allocations) { reportTaskId.value = row.id; return }
  const mine = row.allocations.find(item => item.executor_id === localStorage.getItem('user_id'))
  if (mine) reportTaskId.value = mine.task_id
  else allocationViewerId.value = row.id
}
const completionPickers = new Map()
function requestCompletionDate(row, value) {
  if (value === row.completed_on) return
  completionPickers.get(row.id)?.handleClose?.()
  completionPickers.get(row.id)?.blur?.()
  completionEditor.value = { taskId: row.id, mode: 'date', date: value }
}
function completionChanged(value) {
  const fields = Object.fromEntries(['completed_on', 'on_time', 'completion_revision', 'incentive'].map(key => [key, value[key]]))
  const row = rows.value.find(row => row.id === value.task_id)
  if (row) Object.assign(row, fields)
  if (editing.value?.id === value.task_id) Object.assign(editing.value, fields)
  detail.value = null
  void load()
}
const columns = [{ key: 'task_no', label: '任务编号' }, { key: 'name', label: '任务名称' }, { key: 'content', label: '具体任务与进度' }, { key: 'arranger', label: '安排人' }, { key: 'executor', label: '执行人' }, { key: 'due_at', label: '预定完成时间' }, { key: 'completed_on', label: '完成日期' }, { key: 'on_time', label: '是否按时完成' }, { key: 'feedback', label: '反馈意见' }, { key: 'adjustment', label: '反馈后调整' }, { key: 'notes', label: '备注' }]
const { selectedKeys: columnKeys, isVisible, reset: resetColumns } = useTableColumns(moduleKey, columns, ['task_no', 'name', 'content', 'arranger', 'executor', 'due_at', 'completed_on', 'on_time', 'feedback'], { legacyDefaultKeys: [['name', 'content', 'arranger', 'executor', 'due_at', 'progress', 'feedback'], ['task_no', 'name', 'content', 'arranger', 'executor', 'due_at', 'progress', 'feedback']] })
const columnFilters=reactive({}), appliedColumnFilters=ref({}), taskSort=reactive({field:'task_no',direction:'descending'})
useFilterSession("views/technology/" + moduleKey, { columnFilters, appliedColumnFilters })

let columnTimer,lastColumnFilters={}
function applyColumnFilters(){clearTimeout(columnTimer);appliedColumnFilters.value={...columnFilters};page.value=1}
watch(columnFilters,()=>{clearTimeout(columnTimer);const cleared=Object.keys(lastColumnFilters).some(key=>lastColumnFilters[key]&&!columnFilters[key]);lastColumnFilters={...columnFilters};if(cleared||Object.values(columnFilters).every(v=>!v))applyColumnFilters();else columnTimer=setTimeout(applyColumnFilters,400)},{deep:true})
function sortTasks({prop,order}){taskSort.field=order?prop:'';taskSort.direction=order;page.value=1}
const tree = computed(() => {
 const conditions=Object.entries(appliedColumnFilters.value).map(([field,value])=>({field,value}))
 const value=(row,key)=>key==='due_at'?formatTime(row[key]):key==='on_time'?(row.on_time==null?'待完成':row.on_time?'是':'否'):key==='feedback'?row.feedback_text||'':row[key]
 const visit=nodes=>{
  const filtered=nodes.flatMap(row=>{const children=visit(row.children||[]);return filterAndSortRows([row],conditions,'','',value).length||children.length?[{...row,children}]:[]})
  return filterAndSortRows(filtered,[],taskSort.field,taskSort.direction,value)
 }
 return visit(taskTree(rows.value, appliedKeyword.value))
})
const page = ref(1), pageSize = ref(10)
useFilterSession("views/technology/" + moduleKey, { page, pageSize })

const pagedTree = computed(() => tree.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value))
function changePage(value) {
  if (deleting.value || moving.value) return
  exitDeleteMode(); page.value = value
}
function changePageSize(value) {
  if (deleting.value || moving.value) return
  exitDeleteMode(); pageSize.value = value; page.value = 1
}
watch(() => tree.value.length, total => { page.value = Math.min(page.value, Math.max(1, Math.ceil(total / pageSize.value))) })
const tableRef = ref(null)
const { deleteMode, deleting, selectedRows, enterDeleteMode, exitDeleteMode, handleDeleteSelectionChange, confirmBatchDelete } = useBatchDelete({
  rows: () => { const flatten = nodes => nodes.flatMap(row => [row, ...flatten(row.children || [])]); return flatten(pagedTree.value) },
  tableRef, entityName: '开发任务', getLabel: row => `${row.task_no} ${row.name}`,
  deleteRow: row => api.deleteDevelopmentTask(row.id, row.revision), reload: load,
  onDeleted: () => { detail.value = null },
})
function deleteSelected() { selectedRows.value.sort((a,b) => b.level-a.level); return confirmBatchDelete() }
const swapVisible = ref(false), swapRow = ref(null), swapTarget = ref(null)
async function swapTasks() {
  const target = rows.value.find(item => item.id === swapTarget.value)
  if (!target || moving.value) return
  moving.value = true
  try { await api.swapDevelopmentTasks(swapRow.value.id, { target_id: target.id, revision: swapRow.value.revision, target_revision: target.revision }); swapVisible.value = false; detail.value = null; await load(); ElMessage.success('任务位置已互换') }
  catch(e) { ElMessage.error(message(e, '互换失败，请刷新后重试')) }
  finally { moving.value = false }
}

const countNodes = items => items.reduce((count, item) => count + 1 + countNodes(item.children), 0)
const visibleCount = computed(() => countNodes(pagedTree.value))
let controller, sequence = 0, timer, alive = true
const message = (e, fallback) => typeof e?.detail === 'string' ? e.detail : e?.message || fallback
async function load() {
  const current = ++sequence
  controller?.abort(); controller = new AbortController(); loading.value = true; error.value = ''
  try { const result = await api.getDevelopmentTasks(controller.signal, props.progressMode ? 'all' : props.otherResearchMode ? 'other' : props.researchMode ? 'research' : 'development'); if (alive && current === sequence) { rows.value = result.items; enabled.value = result.enabled } }
  catch (e) { if (alive && current === sequence && e.code !== 'ERR_CANCELED') error.value = message(e, '加载任务失败') }
  finally { if (alive && current === sequence) loading.value = false }
}
function search() { if (deleting.value) return; if (deleteMode.value) exitDeleteMode(); clearTimeout(timer); page.value = 1; appliedKeyword.value = keyword.value }
watch(keyword, value => { clearTimeout(timer); if (!value) search(); else timer = setTimeout(search, 400) })
async function loadPeople() { Object.assign(people, await api.getDevelopmentPeople()) }
const progressKeyword=ref(''), progressExecutor=ref(''), progressTarget=ref(''), activityRootId=ref('')
const activityDrafts=new Map()
useFilterSession("views/technology/" + moduleKey, { progressKeyword })

const progressExecutors=computed(()=>{
 const people=new Map()
 const currentUser=localStorage.getItem('user_id')
 if(currentUser)people.set(currentUser,{id:currentUser,name:localStorage.getItem('full_name')||localStorage.getItem('user_name')||localStorage.getItem('username')||'本账号'})
 for(const row of rows.value){
  if(row.executor_id)people.set(row.executor_id,{id:row.executor_id,name:row.executor_name})
  for(const person of row.allocations||[])people.set(person.executor_id,{id:person.executor_id,name:person.executor_name})
 }
 return [...people.values()]
})
const progressTaskOptions=computed(()=>{
 const scope=new Set(activityRootId.value?[activityRootId.value]:[])
 if(activityRootId.value)for(let level=0;level<3;level++)for(const row of rows.value)if(scope.has(row.parent_id))scope.add(row.id)
 return rows.value.filter(row=>(!activityRootId.value||scope.has(row.id))&&(row.id===progressTarget.value||row.id===activityRootId.value||(
 matchesSearchFields([row.task_no,row.name,row.content,row.executor_name,row.research?.subtask],progressKeyword.value)&&
 (!progressExecutor.value||row.executor_id===progressExecutor.value||(row.executor_ids||[]).includes(progressExecutor.value))
 )))
})
async function selectProgressTask(id){
 if(saving.value||activityLoading.value||testUploading.value)return
 const row=rows.value.find(item=>item.id===id)
 if(!row){activitySequence++;activity.value=null;activityLoading.value=false;return}
 if(activity.value)activityDrafts.set(activity.value.id,{...progress})
 if(!activityRootId.value)activityRootId.value=id
 progressTarget.value=id
 await openActivity(row,'progress',true)
 if(activity.value?.id===id)Object.assign(progress,activityDrafts.get(id)||{percentage:activity.value.progress||1,content:props.initialContent,reason:'',test_details:[]})
}
onMounted(async () => {
  await load()
  if (props.dialogOnly) { if(props.subtaskMode){subtaskProjectVisible.value=true;return} if(props.progressMode){
    activityMode.value='progress';activityVisible.value=true;progress.content=props.initialContent
    progressExecutor.value=localStorage.getItem('user_id')||''
    progressKeyword.value=''
    const linked=rows.value.find(row=>props.initialTask ? row.id===props.initialTask.id : String(row.conversation?.room_id||'')===props.initialRoomId && props.initialRoomId)
    if(linked){progressTarget.value=linked.id;await selectProgressTask(linked.id)}
    return
  }openEditor(props.initialTask); if(!props.initialTask)form.content = props.initialContent; return }
  try { await loadPeople() } catch (e) { error.value = message(e, '人员目录加载失败') }
})
onBeforeUnmount(() => { forgetUnsavedModel(form);saveController?.abort();alive = false; sequence++; controller?.abort(); clearTimeout(timer); clearTimeout(columnTimer) })

const editorVisible = ref(false), editing = ref(null), editorForm = ref(null), editorBody = ref(null), saving = ref(false), saveError = ref('')
let editingRevision=null
const { fieldSearchRef, fieldSearchKeyword, fetchFieldSuggestions, locateDialogField, clearFieldSearch } = useDialogFieldSearch(editorBody)
const form = reactive({ name: '', parent_id: null, content: '', arranger_id: '', executor_id: '', due_at: '', adjustment: '', notes: '', research:{vendor:'',subject_name:'',parameters:'',description:'',subtask:'',test_environment:'',test_notes:'',task_type:'',models:[]} })
const taskEditorDialog=ref(null)
function modelWindowWidth(count){return `min(${720+220*Math.max(0,Math.min(5,count)-1)}px, calc(100vw - 32px))`}
manageSavedModelSync(form)
function ensureResearchDraft(){
 if(!form.research || typeof form.research!=='object')form.research={}
 const info=form.research
 for(const key of ['vendor','subject_name','parameters','description','subtask','test_environment','test_notes','task_type'])if(typeof info[key]!=='string')info[key]=String(info[key]??'')
 if(!Array.isArray(info.models))info.models=['vendor','subject_name','parameters','description'].some(key=>info[key])?[Object.fromEntries(['vendor','subject_name','parameters','description'].map(key=>[key,info[key]]))]:[]
 delete info.task_path
}
watch(()=>form.research,ensureResearchDraft,{flush:'sync'})
watch(editorVisible,visible=>{if(!visible)pauseUnsavedModel(form)})
watch(()=>researchDraft.value.models?.length,()=>{if(editorVisible.value && !editorBody.value?.closest('.el-dialog')?.classList.contains('is-maximized'))taskEditorDialog.value?.resetPosition?.()})
watch(()=>form.executor_id,id=>{if(!allocationEditorVisible.value && selectedExecutorIds.value.length<2)selectedExecutorIds.value=id?[id]:[]})
watch(()=>[form.name,form.executor_id],([name,executor])=>{if(name?.trim() && executor && saveError.value.startsWith('请补充填写'))saveError.value=''})
function rowResearchPath(row){
 const info=row.research||{},parent=rows.value.find(item=>item.id===row.parent_id)
 const type=info.task_type || (researchNames.includes(row.name)?row.name:parent?.research?.task_type||parent?.name||researchNames[0])
 return row.parent_id?[type,parent?.research?.subtask||info.subtask||'',row.name].filter(Boolean):[row.name,info.subtask].filter(Boolean)
}
const researchTaskPath=computed(()=>{
 const info=researchDraft.value,parent=rows.value.find(row=>row.id===form.parent_id)
 if(!form.parent_id)return [form.name,info.subtask].filter(Boolean)
 return [info.task_type||parent?.research?.task_type||parent?.name||researchNames[0],info.subtask||parent?.research?.subtask||'',form.name].filter(Boolean)
})
const researchTaskPaths=computed(()=>[
 ...researchNames.flatMap(type=>['不可编辑处理','PPT处理等子任务','笔译','口译'].map(name=>[type,name])),
 ...rows.value.filter(row=>row.research?.category!=='other').map(rowResearchPath)
])
function setResearchTaskPath(path){
 ensureResearchDraft()
 if(!form.parent_id){form.name=path[0]||'';researchDraft.value.subtask=path[1]||''}
 else {researchDraft.value.task_type=path[0]||'';researchDraft.value.subtask=path[1]||'';form.name=path[2]||''}
 void editorForm.value?.validateField('name')?.catch(()=>{})
}
function addResearchModel(){
  if(researchDraft.value.models.length>=100){ElMessage.warning('最多添加100个模型／Agent');return}
  researchDraft.value.models.push({vendor:'',subject_name:'',parameters:'',description:''})
}
function removeResearchModel(index){researchDraft.value.models.splice(index,1)}
const requirementContext = ref(null), sourceSuffix = ref('')
const selectedExecutorIds = ref([]), allocationDrafts = ref([]), confirmedExecutorIds = ref([]), allocationEditorVisible = ref(false), executorSelect = ref(null)
function executorsChanged(ids) {
  if (ids.length > 1 || editing.value?.has_allocations) { executorSelect.value?.blur?.(); allocationEditorVisible.value = true; return }
  form.executor_id = ids[0] || ''; confirmedExecutorIds.value = [...ids]; allocationDrafts.value = []
}
function confirmAllocations(items) { allocationDrafts.value = items; selectedExecutorIds.value = items.map(item => item.executor_id); confirmedExecutorIds.value = [...selectedExecutorIds.value]; form.executor_id = selectedExecutorIds.value[0] || ''; allocationEditorVisible.value = false }
function cancelAllocations() { selectedExecutorIds.value = [...confirmedExecutorIds.value]; form.executor_id = selectedExecutorIds.value[0] || ''; allocationEditorVisible.value = false }
const sourceBaseName = computed(() => requirementContext.value?.source_name || editing.value?.source?.base_name || '')
const rules = { name: [{ required: true, whitespace: true, message: '请填写任务名称', trigger: 'blur' }], executor_id: [{ required: true, message: '请选择执行人', trigger: 'change' }],due_at:[{validator:(_,value,done)=>done(!value||businessDateTimeInputValue(value)?undefined:new Error('请重新选择有效的预定完成时间')),trigger:'change'}] }
const parentOptions = computed(() => rows.value.filter(row => canMoveTask(rows.value, '__new__', row.id) && (!row.parent_id || !rows.value.find(parent => parent.id === row.parent_id)?.parent_id)))
function historicalOptions(options, key, nameKey) { const row = editing.value; return row && !options.some(person => person.id === row[key]) ? [...options, { id: row[key], name: row[nameKey] + '（原人员）' }] : options }
const arrangerOptions = computed(() => historicalOptions(people.arrangers, 'arranger_id', 'arranger_name'))
const executorOptions = computed(() => { const values = [...(editing.value?.has_allocations ? people.executors : historicalOptions(people.executors, 'executor_id', 'executor_name'))]; for (const item of editing.value?.allocations || []) if (!values.some(person => person.id === item.executor_id)) values.push({ id:item.executor_id, name:item.executor_name + '（原人员）' }); return values })
function openEditor(row = null, parent = null) {
  requirementContext.value = null; sourceSuffix.value = row?.source?.suffix || ''
  const research=JSON.parse(JSON.stringify(row?.research||{}))
  if(!Array.isArray(research.models))research.models=['vendor','subject_name','parameters','description'].some(key=>research[key])?[Object.fromEntries(['vendor','subject_name','parameters','description'].map(key=>[key,research[key]||'']))]:[]
  Object.assign(researchDraft.value,{vendor:'',subject_name:'',parameters:'',description:'',subtask:'',test_environment:'',test_notes:'',task_type:'',models:[]},research)
  if(parent){researchDraft.value.task_type=parent.research?.task_type || parent.name;researchDraft.value.subtask=parent.research?.subtask || ''}
  editing.value = row;editingRevision=row?.revision??null; saveError.value = ''; clearFieldSearch()
  Object.assign(form, { name: row?.name || (props.researchMode && !props.otherResearchMode ? (parent ? '' : researchNames[0]) : ''), parent_id: row?.parent_id || parent?.id || null, content: row?.content || '', arranger_id: row?.arranger_id || '', executor_id: row?.executor_id || '', due_at: row?.due_at ? businessDateTimeInputValue(row.due_at) : '', adjustment: row?.adjustment || '', notes: row?.notes || '' })
  selectedExecutorIds.value = row?.has_allocations ? row.allocations.map(item => item.executor_id) : row?.executor_id ? [row.executor_id] : []
  confirmedExecutorIds.value = [...selectedExecutorIds.value]
  allocationDrafts.value = (row?.allocations || (row ? [row] : [])).map(item => ({ executor_id:item.executor_id, content:item.content, due_at:item.due_at ? businessDateTimeInputValue(item.due_at) : '', completed_on:item.completed_on }))
  editorVisible.value = true; loadPeople().catch(e => { saveError.value = message(e, '人员目录加载失败') })
  nextTick(() => editorForm.value?.clearValidate())
  beginUnsavedModel(form,form,{creating:!row,trackAllChanges:true,excludeFields:['task_no'],root:()=>editorBody.value})
}
const subtaskProjectVisible=ref(false),subtaskParentId=ref('')
function openChatSubtask(){
  const parent=parentOptions.value.find(row=>row.id===subtaskParentId.value)
  if(!parent){ElMessage.warning('请先选择项目／上级任务');return}
  openEditor(null,parent)
  form.content=props.initialContent
  subtaskProjectVisible.value=false
}
function closeEditor(done) { if (!saving.value) done() }
function clearEditor() {
  if (saving.value) return
  Object.assign(form, { name: sourceBaseName.value || '', content: '', arranger_id: '', executor_id: '', due_at: '', adjustment: '', notes: '' })
  Object.assign(researchDraft.value, { vendor: '', subject_name: '', parameters: '', description: '', subtask: '', test_environment: '', test_notes: '', task_type: '', models: [] })
  sourceSuffix.value = ''
  selectedExecutorIds.value = []; confirmedExecutorIds.value = []; allocationDrafts.value = []
  allocationEditorVisible.value = false; saveError.value = ''; clearFieldSearch()
  editorForm.value?.clearValidate()
}
let saveController
async function saveTask() {
  if(saving.value)return
  saving.value=true;saveError.value='';let deadline,expired=false
  try {
  ensureResearchDraft()
  form.executor_id=selectedExecutorIds.value[0]||''
  if(!await editorForm.value.validate()){saveError.value='请补充填写必填项';return}
  if(selectedExecutorIds.value.length>1 && allocationDrafts.value.length!==selectedExecutorIds.value.length){saveError.value='请完成并确认每位执行人的分工';allocationEditorVisible.value=true;return}
  const {parent_id}=form
  const payload={name:sourceBaseName.value ? sourceBaseName.value+(sourceSuffix.value.trim()?' · '+sourceSuffix.value.trim():'') : form.name,content:form.content,arranger_id:form.arranger_id||null,executor_id:form.executor_id,due_at:form.due_at?businessDateTimeInputValue(form.due_at).replace(' ','T')+'+08:00':null,adjustment:form.adjustment,notes:form.notes}
  if(props.researchMode){
    payload.research={...Object.fromEntries(['vendor','subject_name','parameters','description','subtask','test_environment','test_notes','task_type'].map(key=>[key,researchDraft.value[key]||''])),category:props.otherResearchMode?'other':'research'}
    if(!props.otherResearchMode){
      payload.research.task_type=researchChildName.value ? researchDraft.value.task_type : form.name
      payload.research.models=researchDraft.value.models.map(item=>Object.fromEntries(['vendor','subject_name','parameters','description'].map(key=>[key,key==='parameters'&&researchLabel.value!=='模型'?'':item?.[key]||''])))
      for(const key of ['vendor','subject_name','parameters','description'])payload.research[key]=payload.research.models[0]?.[key]||''
    }else delete payload.research.models
  }
  if (selectedExecutorIds.value.length > 1 || editing.value?.has_allocations) payload.allocations = allocationDrafts.value.map(item => ({ executor_id:item.executor_id, content:item.content, due_at:item.due_at ? businessDateTimeInputValue(item.due_at).replace(' ', 'T') + '+08:00' : null }))
    saveController=new AbortController()
    const requestController=saveController
    const limit=new Promise((_,reject)=>{deadline=setTimeout(()=>{expired=true;requestController.abort();reject(new Error('保存请求超时'))},selectedExecutorIds.value.length>1?65000:30000)})
    let savedTask
    if (requirementContext.value) {
      const { name, ...sourceFields } = payload
      savedTask = await Promise.race([saveRequirementTask(requirementContext.value.room_id, { ...sourceFields, source_revision: requirementContext.value.source_revision, task_revision: editingRevision, suffix: sourceSuffix.value }),limit])
      await router.replace({ path: route.path, query: { ...route.query, technicalRoomId: undefined }, hash: route.hash })
    }
    else if (editing.value) savedTask = await Promise.race([api.updateDevelopmentTask(editing.value.id, { ...payload, revision: editingRevision },{signal:requestController.signal}),limit])
    else savedTask = await Promise.race([api.createDevelopmentTask({ ...payload, parent_id: parent_id || null },{signal:requestController.signal}),limit])
    acknowledgeUnsavedModel(form);editorVisible.value = false; detail.value = null; ElMessage.success('任务已保存'); emit('saved',savedTask); if (!props.dialogOnly) void load()
  } catch(e){
    if(expired)saveError.value='保存请求超时，结果尚未确认，请刷新核对后再操作，避免重复新增。'
    else if(e && typeof e==='object' && !e.message && !e.response && !e.detail){saveError.value='请补充填写：'+Object.keys(e).map(key=>({name:'任务名称',executor_id:'执行人',due_at:'预定完成时间'}[key]||'相关字段')).join('、')}
    else {
      saveError.value=message(e,'保存任务失败，请稍后重试')
      const issues=getRawErrorDetail(e)
      if(Array.isArray(issues))saveError.value=issues.map(issue=>{
        const path=(issue.loc||[]).filter(part=>part!=='body'),labels={name:'任务名称',executor_id:'执行人',arranger_id:'安排人',content:'具体任务',research:'研究资料',models:'模型资料',vendor:'厂商',subject_name:'模型名称',parameters:'模型参数',description:'简要说明',subtask:'二级任务',task_type:'一级任务',test_environment:'测试环境',test_notes:'测试说明',due_at:'预定完成时间'}
        return path.map(part=>typeof part==='number'?`第${part+1}项`:labels[part]||String(part)).join('／')+'：'+(issue.type==='extra_forbidden'?'包含不支持的旧版字段，请重新打开窗口后重试':issue.type==='missing'?'请补充填写':safeUserMessage(issue.msg,'请检查填写内容'))
      }).join('；')
      if(editorForm.value)await editorForm.value.applyServerErrors(e,{}, {message:saveError.value})
    }
  }finally{clearTimeout(deadline);saveController=null;saving.value=false}
}
async function openRequirement(roomId) {
  if (!roomId) return
  try {
    const value = await getRequirementTask(String(roomId))
    openEditor(value.task || null)
    requirementContext.value = value
    sourceSuffix.value = value.task?.source?.suffix || ''
    form.name = value.task?.name || value.source_name
    form.content = value.requirements
    if (!value.task) { form.arranger_id = value.arranger_id; form.executor_id = value.default_executor_id; selectedExecutorIds.value = [value.default_executor_id]; confirmedExecutorIds.value = [...selectedExecutorIds.value] }
  } catch (e) { ElMessage.error(message(e, '技术需求带入失败')) }
}
watch(() => route?.query?.technicalRoomId, value => { if (!props.dialogOnly) openRequirement(value) }, { immediate: true })

const detail = ref(null), detailLoading = ref(false), detailError = ref('')
let detailSequence = 0
async function loadDetail(id) {
  const current = ++detailSequence; detail.value = null; detailLoading.value = true; detailError.value = ''
  try { const result = await api.getDevelopmentTask(id); if (current === detailSequence) detail.value = result }
  catch (e) { if (current === detailSequence) detailError.value = message(e, '详情加载失败') }
  finally { if (current === detailSequence) detailLoading.value = false }
}
const detailFields = computed(() => { const d = detail.value || {}; return [{ label: '任务编号', value: d.task_no }, { label: '任务名称', value: d.name }, { label: '上级任务', value: rows.value.find(row => row.id === d.parent_id)?.name || '一级任务' }, ...(d.research && d.research.category!=='other' ? [...((d.research.task_type||d.name)?.startsWith('Agent')?[{label:'Agent厂商',value:d.research.vendor},{label:'Agent名称',value:d.research.subject_name}]:[{label:'模型厂商',value:d.research.vendor},{label:'模型名称',value:d.research.subject_name},{label:'模型参数',value:d.research.parameters}]),{label:'简要说明',value:d.research.description}] : []), { label: '具体任务', value: d.content }, { label: '安排人', value: d.arranger_name }, { label: '执行人', value: d.executor_name }, { label: '预定完成时间', value: formatTime(d.due_at) }, { label: '完成日期', value: d.completed_on }, { label: '是否按时完成', value: d.on_time == null ? '待完成' : d.on_time ? '是' : '否' }, { label: '具体进度', value: `${d.progress}%` }, { label: '进度修改时间', value: formatTime(d.progress_updated_at) }, { label: '反馈后调整', value: d.adjustment }, { label: '备注', value: d.notes }, { label: '创建时间', value: formatTime(d.created_at) }, { label: '更新时间', value: formatTime(d.updated_at) }] })

const activityVisible = ref(false), activity = ref(null), activityMode = ref('progress'), activityLoading = ref(false), activityError = ref(''), progressForm = ref(null), feedbackForm = ref(null)
const progressSectionsRef=ref(null)
function updateFileCount({id,count}) { if(activity.value?.id===id)activity.value.file_count=count; const row=rows.value.find(item=>item.id===id); if(row)row.file_count=count }
const showResearchChildFields=computed(()=>props.researchMode && (!!form.parent_id || ['subtask','test_environment','test_notes'].some(key=>editing.value?.research?.[key])))
const researchSubtasks=computed(()=>[...new Set(['不可编辑处理','PPT处理等子任务','笔译','口译',...rows.value.map(row=>row.research?.subtask),researchDraft.value.subtask].filter(Boolean))])
const progress = reactive({ percentage: 1, content: '', reason: '',test_details:[] }), feedback = reactive({ content: '' })
const testDetailsVisible=ref(false),testUploading=ref(false)
const testBody=ref(null)
const {fieldSearchRef:testFieldSearchRef,fieldSearchKeyword:testFieldKeyword,fetchFieldSuggestions:fetchTestFields,locateDialogField:locateTestField,clearFieldSearch:clearTestFields}=useDialogFieldSearch(testBody)
const testModels=computed(()=>{
 let task=activity.value;const visited=new Set()
 while(task && !visited.has(task.id)){
  visited.add(task.id)
  if(task.research?.models?.length)return task.research.models
  if(task.research?.subject_name)return [{...task.research}]
  task=rows.value.find(row=>row.id===task.parent_id)
 }
 return []
})
function closeTests(done){if(!testUploading.value)done()}
watch(testDetailsVisible,visible=>{
 if(visible && !progress.test_details.length)progress.test_details=testModels.value.map(model=>({model_name:model.subject_name||'',vendor:model.vendor||'',parameters:model.parameters||'',description:model.description||'',test_project:'',performance:null}))
})
const progressRules = { percentage: [{ required: true, type: 'number', min: 1, max: 100, message: '请输入1—100的整数', trigger: 'change' }] }
const feedbackRules = { content: [{ required: true, whitespace: true, message: '请填写反馈意见', trigger: 'blur' }] }
let activitySequence = 0
async function openActivity(row, mode, keepRoot = false) {
  if(mode==='progress'){if(!keepRoot){activityRootId.value=row.id;activityDrafts.clear();progressKeyword.value='';progressExecutor.value=''}progressTarget.value=row.id}
  const current = ++activitySequence; activityMode.value = mode; activity.value = null; activityVisible.value = true; activityLoading.value = true; activityError.value = ''; feedback.content = ''; progress.content = ''; progress.reason = '';progress.test_details=[];testDetailsVisible.value=false
  try { const result = await api.getDevelopmentTask(row.id); if (current === activitySequence) { activity.value = result; progress.percentage = result.progress || 1 } }
  catch (e) { if (current === activitySequence) activityError.value = message(e, '记录加载失败') }
  finally { if (current === activitySequence) activityLoading.value = false }
}
function closeActivity(done) { if (!saving.value && !testUploading.value) done() }
async function saveActivity() {
  if(activityMode.value==='progress')await progressSectionsRef.value?.openUpdate()
  const target = activityMode.value === 'progress' ? progressForm : feedbackForm
  if (saving.value || testUploading.value || !activity.value || !await target.value.validate().catch(() => false)) return
  saving.value = true; activityError.value = ''
  try {
    const previousProgress = activity.value.progress
    if(activityMode.value==='progress' && progress.percentage < previousProgress && !progress.reason.trim()){
      try{const {value}=await ElMessageBox.prompt('请说明本次进度回退原因，将随更新记录保存。','进度回退原因',{inputType:'textarea',inputValidator:value=>!!value?.trim() && value.length<=3000 || '请填写1—3000字的回退原因',confirmButtonText:'确认保存',cancelButtonText:'取消',zIndex:props.dialogZIndex+10});progress.reason=value.trim()}
      catch(action){if(action==='cancel'||action==='close')return;throw action}
    }
    const result = activityMode.value === 'progress' ? await api.saveDevelopmentProgress(activity.value.id, { ...progress, chat_sources:props.initialChatSources.map(source=>({project_type:source.projectType,project_id:source.projectId,message_id:source.messageId})),revision: activity.value.revision }) : await api.addDevelopmentFeedback(activity.value.id, { content: feedback.content })
    if(activityMode.value==='progress'){savedProgressContents.set(result.id,progress.content);if(result.progress_notification?.sent===false)ElMessage.warning('进度已保存，群消息未发送：'+result.progress_notification.reason)}
    if (activityMode.value === 'progress' && result.progress === 100 && (previousProgress !== 100 || !result.completed_on) && !result.has_allocations) {
      activityVisible.value = false
      completionEditor.value = { taskId: result.id, mode: 'date', date: result.completed_on || businessDateTimeInputValue().slice(0,10), requireDate: true }
    }
    activity.value = result; activityDrafts.delete(result.id); progress.percentage = result.progress || 1; progress.content = ''; progress.reason = '';progress.test_details=[]; feedback.content = ''; detail.value = null; ElMessage.success('记录已保存'); await load()
  } catch (e) { activityError.value = message(e, '记录保存失败') } finally { saving.value = false }
}

const draggingId = ref(null), dropTarget = ref(null), moving = ref(false), moveVisible = ref(false), moveRow = ref(null), moveParent = ref(null)
function startDrag(event, row) { if (moving.value || deleteMode.value) { event.preventDefault(); return } draggingId.value = row.id; event.dataTransfer.effectAllowed = 'move'; event.dataTransfer.setData('text/plain', row.id) }
function endDrag() { draggingId.value = null; dropTarget.value = null }
async function dropTask(parentId) { const row = rows.value.find(item => item.id === draggingId.value); endDrag(); if (row) await performMove(row, parentId) }
const moveOptions = computed(() => rows.value.filter(row => canMoveTask(rows.value, moveRow.value?.id, row.id)))
function openMove(id) { moveRow.value = rows.value.find(row => row.id === id); moveParent.value = moveRow.value.parent_id; moveVisible.value = true }
function closeMove(done) { if (!moving.value) done() }
async function performMove(row, parentId) {
  parentId = parentId || null
  if (!row || moving.value || row.parent_id === parentId) { moveVisible.value = false; return }
  if (!canMoveTask(rows.value, row.id, parentId)) { ElMessage.warning('不能移入自身或子任务，且任务最多三级'); return }
  moving.value = true
  try { await api.moveDevelopmentTask(row.id, { parent_id: parentId, revision: row.revision }); moveVisible.value = false; detail.value = null; await load(); ElMessage.success('任务层级已调整') }
  catch (e) { ElMessage.error(message(e, '层级调整失败')) } finally { moving.value = false }
}
</script>

<style>
.technical-task-dialog .dialog-field-search-header{flex-wrap:wrap;min-width:0}
.technical-task-dialog .dialog-field-search-header__heading{min-width:0;flex:1 1 260px}
.technical-task-dialog .dialog-field-search-header__title{white-space:normal;overflow-wrap:anywhere}
.technical-task-dialog .dialog-field-search-header__search{min-width:0;flex:1 1 280px}
.technical-task-dialog.research-editor-compact .dialog-field-search-header{flex-direction:column;align-items:stretch;gap:10px}
.technical-task-dialog.research-editor-compact .dialog-field-search-header__heading,.technical-task-dialog.research-editor-compact .dialog-field-search-header__search{flex:0 0 auto;width:100%;max-width:100%}
@media(max-width:768px){.technical-task-dialog .dialog-field-search-header{flex-direction:column;align-items:stretch;gap:10px}.technical-task-dialog .dialog-field-search-header__heading,.technical-task-dialog .dialog-field-search-header__search{flex:0 0 auto;width:100%}}
.task-progress-tall-dialog.el-dialog{height:85vh;max-height:90vh;display:flex;flex-direction:column;overflow:hidden}.task-progress-tall-dialog>.el-dialog__header,.task-progress-tall-dialog>.el-dialog__footer{flex-shrink:0}.task-progress-tall-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}
</style>
<style scoped>
.research-editor-compact .task-form{grid-template-columns:1fr}.research-name-levels{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.research-name-levels>.el-form-item{min-width:0}.research-models-toolbar{display:flex;gap:12px;margin-bottom:12px}.task-name-edit.el-button{height:auto;white-space:normal;text-align:left;justify-content:flex-start}.task-name-edit :deep(>span){white-space:normal;overflow-wrap:anywhere}@media(max-width:680px){.research-name-levels{grid-template-columns:1fr}}
.task-content-preview{display:block;width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;text-align:left;border:0;padding:0;background:transparent;color:inherit;font:inherit;cursor:pointer}.task-content-preview:hover{color:var(--el-color-primary)}.task-content-preview:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:2px}

.progress-task-picker{display:grid;grid-template-columns:2fr 1fr;gap:12px;margin-bottom:16px}.progress-task-picker>.el-select:last-of-type,.progress-task-picker>p{grid-column:1/-1}@media(max-width:680px){.progress-task-picker{grid-template-columns:1fr}}
.page-title{font-size:18px;font-weight:600}.page-header,.actions,.filters{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.page-header{justify-content:space-between}.filters{margin-bottom:12px}.filters>.el-input{width:450px;max-width:100%}.notice{margin-bottom:12px}.tree-help{padding:10px;margin-bottom:12px;border:1px dashed var(--el-border-color);color:var(--el-text-color-secondary);font-size:13px}.tree-help.is-dragging,.drop-target{background:var(--el-color-primary-light-9);outline:1px dashed var(--el-color-primary)}.task-name{display:inline-flex;align-items:center;gap:6px;min-width:120px;max-width:100%;overflow-wrap:anywhere}.drag-handle{border:0;background:transparent;color:var(--el-text-color-secondary);cursor:grab;font-size:20px;padding:0 4px}.drag-handle:active{cursor:grabbing}.progress-button{display:block;width:100%;border:0;background:transparent;cursor:pointer;text-align:left;padding:4px 0}.progress-button small{display:block;color:var(--el-text-color-secondary);margin-top:5px}.task-pagination{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:12px;overflow-x:auto}.task-pagination .count{margin-top:0}.count{font-size:13px;color:var(--el-text-color-secondary);margin-top:12px}.task-detail{max-height:560px;overflow-y:auto;white-space:pre-wrap;overflow-wrap:anywhere}.task-form{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 20px}.full{grid-column:1/-1}.task-form :deep(.el-select),.task-form :deep(.el-date-editor){width:100%}.task-form small{color:var(--el-text-color-secondary)}.history-record{border:1px solid var(--el-border-color);border-radius:6px;padding:12px;margin:10px 0}.history-record>div{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}.history-record span{color:var(--el-text-color-secondary);font-size:12px}.history-record p,.activity-name{white-space:pre-wrap;overflow-wrap:anywhere}.move-entry{margin-top:12px}@media(max-width:680px){.task-form{grid-template-columns:1fr}}
</style>

<style>
.technical-task-dialog.el-dialog{display:flex;flex-direction:column;max-width:calc(100vw - 32px)!important;max-height:90vh;overflow:hidden}.technical-task-dialog>.el-dialog__header,.technical-task-dialog>.el-dialog__footer{flex-shrink:0}.technical-task-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.technical-task-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}
</style>
