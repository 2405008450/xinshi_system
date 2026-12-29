<template>
  <BusinessSpecialSettlementDialog v-if="initialMode==='special'&&!embedded" :model-value="modelValue" :module="module" :project-id="projectId" :projects="projects" :query="effectiveManagerQuery" :initial-months="initialMonths" :focus-board-id="focusBoardId" @update:model-value="emit('update:modelValue',$event)" @saved="emit('saved')"/>
  <BusinessStatementWorkspace v-else-if="!projectId" :model-value="modelValue" :module="module" :query="effectiveManagerQuery" :initial-mode="initialMode" @update:model-value="emit('update:modelValue',$event)" @saved="emit('saved')"/>
  <component :is="embedded?'section':DraggableFormDialog" v-else :model-value="modelValue" class="interpretation-statement-dialog" :class="{'statement-embedded':embedded}" :before-close="beforeStatementClose" width="min(1450px, calc(100vw - 32px))" top="4vh" append-to-body destroy-on-close @update:model-value="emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="moduleLabel+(initialMode==='special'?'特殊结算':'对账单')" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template #actions><FinanceManagerFilterButton v-if="!embedded" v-model="effectiveManagerQuery" :scope-key="module+'.statement'" :before-change="allowStatementClose" @change="load"/><FinanceWindowManagers hide-owner :rows="state?.candidates||projects"/></template></DialogFieldSearchHeader></template>
    <div ref="body" v-loading="loading||saving">
      <ClientSettlementSettings v-if="state?.client_id" :client-id="state.client_id" :module="module" />
      <h3 v-if="initialMode!=='special'">对账单管理</h3><BusinessFinanceScopePicker v-if="!projectId" v-model="filters.id" :module="module" :query="effectiveManagerQuery" @select="selectScope"/>
      <DispatchCycle v-if="state?.dispatch_cycle" :cycle="state.dispatch_cycle"/>
      <details class="oral-customer-projects" :open="!!state?.dispatch_cycle||initialMode==='special'" >
        <summary>客户项目（{{filteredCandidates.length}}）</summary>
      <div v-if="!state?.dispatch_cycle" class="statement-toolbar project-month-toolbar"><span>项目月份（可合并查看）</span><el-date-picker v-model="filters.months" aria-label="客户项目合并月份" type="months" value-format="YYYY-MM" :clearable="false" @change="load" /><el-button @click="resetProjectFilters">重置</el-button><template v-if="state"><el-button link @click="historyTab='documents';historyVisible=true">查看历史对账单</el-button><el-button link :disabled="!canWrite||selectedBoards.length<2" @click="change('merge',null,{board_ids:selectedBoards},statementMergePrompt(visibleBoards.filter(board=>selectedBoards.includes(board.id)))+'原单自动废除并保留历史。')">合并月份</el-button><slot name="client-actions" /></template></div>
      <AppForm :model="filters" inline class="statement-generation-toolbar" data-auto-draft="off" @submit.prevent="load">
        <el-form-item v-if="!state?.dispatch_cycle" label="账单月份"><el-date-picker v-model="billingMonthsModel" type="months" value-format="YYYY-MM" :clearable="false" /></el-form-item>
        <el-form-item v-if="!state?.dispatch_cycle && filters.mode!=='special'" label="选择账期" ><el-select v-model="filters.period" clearable placeholder="保留项目账期" style="width:170px"><el-option label="未分账期（整月）" :value="0" /><el-option v-for="period in periods" :key="period" :value="period" :label="`第${period}期`" /></el-select></el-form-item>
        <el-form-item v-if="state"><el-button :loading="previewing" @click="previewStatement">{{filters.mode==='special'?'特殊结算预览':'对账单预览'}}</el-button><el-button type="primary" :disabled="!canWrite" @click="generate">{{generationLabel}}</el-button><el-button @click="historyTab='versions';historyVisible=true">查看历史版本</el-button><StatementDisplaySettings :key="state.client_id" v-model="displayOptionsModel" :module="module" /></el-form-item>
      </AppForm>
      <el-alert v-if="error" type="error" :title="error" :closable="false"><el-button link @click="load">重新加载</el-button></el-alert>
        <template v-if="state">
        <div class="statement-toolbar statement-output-toolbar"><BatchDeleteToolbar v-if="filters.mode==='special'&&canWrite" :active="deleteMode" :selected-count="selectedBoards.length" :loading="saving" confirm-label="废除所选" @enter="deleteMode=true;selectedBoards=[]" @exit="deleteMode=false;selectedBoards=[]" @confirm="voidSelected"/><el-button v-else-if="state.documents.length" type="danger" plain :disabled="!canWrite||!selectedBoards.length" @click="voidSelected">删除管理（废除所选）</el-button><el-select v-model="scale" aria-label="对账单缩放" style="width:100px"><el-option v-for="value in [50,75,100]" :key="value" :value="value" :label="value+'%'" /></el-select><el-dropdown trigger="click" :disabled="exporting||!visibleBoards.length" @command="exportAll"><el-button :loading="exporting" :disabled="exporting||!visibleBoards.length">导出 / 打印 ▾</el-button><template #dropdown><el-dropdown-menu><el-dropdown-item command="excel">全部下载 Excel</el-dropdown-item><el-dropdown-item command="pdf">全部下载 PDF</el-dropdown-item><el-dropdown-item command="print" divided>全部打印</el-dropdown-item></el-dropdown-menu></template></el-dropdown></div>
<el-input v-if="filters.mode==='special'" v-model="projectKeyword" clearable placeholder="搜索客户、订单号或项目名称" style="max-width:420px;margin:8px 0" @input="queueProjectFilter" @keyup.enter="applyProjectFilter"/><AppForm :model="filters" inline data-auto-draft="off"><el-form-item label="项目状态"><el-select v-model="filters.statuses" multiple clearable filterable collapse-tags collapse-tags-tooltip placeholder="全部项目状态" aria-label="客户项目状态" style="width:320px"><el-option v-for="option in getProjectStatusOptions(module)" :key="option.value" v-bind="option"/></el-select></el-form-item></AppForm><StatementProjectFinanceTable :rows="filteredCandidates" :module="module" :can-write="canWrite" @selection-change="candidateIds=$event" @saved="load" @invoice="openProjectInvoice"/>
        </template>
      <template v-if="state">
        <CollapsibleHint><p class="statement-hint">{{state?.dispatch_cycle?'按结算单元内的全部子订单生成对账单。':modeHint}}</p></CollapsibleHint>
        <details v-if="uncovered.length" class="oral-uncovered"><summary><strong>本月尚未入对账单的项目（{{uncovered.length}}）</strong><span class="uncovered-toggle">展开 / 收起</span></summary><p>可拖入对应对账单，或在客户项目中勾选后添加。</p><div v-for="row in uncovered" :key="row.id" draggable="true" class="oral-drag-project" @dragstart="dragProject($event,row.id,null)">⠿ {{row.order_no}} · {{row.project_name}} · {{row.billing_month}}</div></details>
        <div v-if="visiblePending.length" class="oral-pending"><strong>待入账项目（{{visiblePending.length}}）</strong><div v-for="item in visiblePending" :key="item.id">{{item.rows[0]?.order_no}} · {{item.rows[0]?.project_name}} → {{item.month}} {{item.period_number?`第${item.period_number}期`:'整月'}} <el-button link :disabled="!canWrite" @click="change('cancel_pending',item.source_board_id,{pending_id:item.id},'撤销待入账并恢复原单？')">撤销待入账</el-button></div></div>
        <StatementCanvas v-if="visibleBoards.length||historicalBoards.length" ref="statementCanvas" class="oral-statement-canvas"
          :key="[module,filters.id,filters.mode].join(':')" :boards="visibleBoards" :history="historicalBoards" :client-id="displayClientId"
          :scale="scale/100" :board-width="980" :board-height="740" :initial-position="initialBoardPosition"
          :save-position="canWrite?saveBoardPosition:undefined" :disabled="saving||loading||deleteMode"
          @remove="key=>historicalBoards=historicalBoards.filter(board=>board.displayKey!==key)">
          <template #default="{board}">
          <section :data-statement-board="board.id" class="oral-statement-board" @dragover.prevent @drop.prevent="dropProject($event,board)">
            <header class="statement-board-header"><button type="button" class="board-position-handle" data-board-drag-handle :disabled="saving||deleteMode">⠿ 拖动整张</button><el-checkbox :model-value="selectedBoards.includes(board.id)" @update:model-value="toggleBoard(board.id,$event)" /><strong>{{board.name}} · {{statementPeriodLabel(board)}} {{board.periods_merged?'（合并账期）':''}}</strong><el-select :model-value="board.status" style="width:90px" :disabled="!canWrite" @change="value=>change('set_status',board.id,{status:value},'将本单设为废除并保留历史？')"><el-option label="有效" value="active" /><el-option label="废除" value="void" /></el-select><span>项目 {{new Set(board.statement.rows.map(row=>row.root_id)).size}} 项</span></header>
            <p v-if="board.months.length>1" class="oral-merged">合并对账单 · 共 {{board.months.length}} 个月份：{{board.months.join('、')}}</p>
            <div class="statement-toolbar"><el-select :model-value="board.order_display||'all'" aria-label="对账单订单显示方式" style="width:210px" :disabled="!canWrite||saving" @change="value=>change('set_order_display',board.id,{value})"><el-option v-for="option in statementOrderDisplayOptions" :key="option.value" v-bind="option"/></el-select><span>{{module==='recruitment'?'人数':'工作量'}}显示</span><StatementWorkloadDisplaySelect :module="module" :model-value="board.statement.workload_display" :disabled="!canWrite" @update:model-value="value=>change('edit_header',board.id,{workload_display:value},`保存本单${module==='recruitment'?'人数':'工作量'}显示方式？预览及导出同步，金额不变。`)" /><el-button :disabled="saving||deleteMode" @click="openInline(board)">{{canWrite?'放大 / 直接编辑':'放大查看'}}</el-button><el-button @click="maximized=board">最大化查看</el-button><el-button :disabled="!canWrite||deleteMode" @click="editHeader(board)">修改抬头／账户</el-button><el-button v-if="filters.mode!=='special'" :disabled="!canWrite" @click="setPeriod(board)">调整账期</el-button><el-button :disabled="!canWrite" @click="change('new_board',board.id,{},filters.mode==='special'?'新增独立特殊结算对账单？':'新增下一期对账单；未分期的原单调整为第1期？')">{{filters.mode==='special'?'新增对账单':'新增下一期对账单'}}</el-button><el-button :disabled="!canWrite" @click="addTo(board)">添加筛选／勾选项目</el-button><el-button :disabled="exporting" @click="download(board,'excel')">Excel</el-button><el-button :disabled="exporting" @click="download(board,'pdf')">PDF</el-button></div>
            <StatementFileDrag :client-id="displayClientId" :board-id="board.id" :revision="state.revision" :module="module" :name="`${state.client_name}-${board.name}`" :disabled="saving||!board.statement.rows.length" :display-options="displayOptions" :load-file="format=>exportFile(board,format)"/>
            <details class="oral-board-projects"><summary>项目明细／增删操作</summary><el-table :data="board.document_rows||board.statement.rows" row-key="line_id" size="small" border max-height="260" @selection-change="boardSelected[board.id]=[...new Set($event.map(row=>row.root_id))]"><el-table-column type="selection" width="40" /><el-table-column label="拖动" width="50"><template #default="{row}"><span draggable="true" @dragstart="dragProject($event,row.root_id,board.id)">⠿</span></template></el-table-column><el-table-column prop="order_no" label="订单号" min-width="145" /><el-table-column prop="project_name" label="项目名称" min-width="190" /><el-table-column v-if="module!=='interpretation'" label="结算模式" min-width="130"><template #default="{row}">{{modeLabels[noteRow(row).effective_settlement_mode||noteRow(row).settlement_mode]||'-'}}</template></el-table-column><el-table-column v-if="module!=='interpretation'" label="项目状态" min-width="120"><template #default="{row}">{{getProjectStatusLabel(module,noteRow(row).project_status)}}</template></el-table-column><el-table-column v-if="module!=='interpretation'" label="说明" min-width="250"><template #default="{row}"><FinanceNoteCell :row="noteRow(row)" :module="module" /></template></el-table-column><el-table-column label="母子订单" min-width="150"><template #default="{row}">{{row.ordinary_parent_reference?'母单汇总（不重复计费）':row.parent_project_id?'子订单':'-'}}</template></el-table-column><el-table-column label="金额" width="110"><template #default="{row}">{{formatFinanceSubtotal(row.subtotal,module,'-',displayClientId)}}</template></el-table-column><el-table-column label="编辑" width="80"><template #default="{row}"><el-button link :disabled="!canWrite" @click="editLine(board,row)">编辑</el-button></template></el-table-column></el-table><div class="statement-toolbar"><el-button :disabled="!canWrite||!boardSelected[board.id]?.length" @click="change('remove_projects',board.id,{},'仅从本单移除所选项目，可逐项恢复？',boardSelected[board.id])">移除所选项目</el-button><el-button :disabled="!canWrite||!boardSelected[board.id]?.length" @click="splitBoard(board)">分拆至新对账单</el-button><el-button :disabled="!canWrite||!boardSelected[board.id]?.length" @click="schedule(board)">设为待入账</el-button><el-button :disabled="!board.removed_projects.length" @click="removedBoard=board">已移除项目／恢复（{{board.removed_projects.length}}）</el-button></div></details>
            <InterpretationBoardPayment :client-id="displayClientId" v-if="state.dispatch_cycle || filters.mode!=='individual'&&filters.mode!=='special'" :dispatch-cycle="state.dispatch_cycle" :module="module" :project-id="filters.id" :board-id="board.id" :mode="filters.mode" :version="state.revision" :can-write="canWrite" @state-change="paymentStates[board.id]=$event" @saved="load" />
            <details data-statement-system-meta><summary>项目账单月份与账期</summary><div v-for="project in projectPeriods(board)" :key="project.id"><strong>{{project.order_no}}</strong><ProjectBillingPeriods :value="project" :module="module" :editable="canWrite&&!saving" @saved="load"/></div></details>
            <div class="statement-generated-meta"><StatementGenerationTime :value="board.generated_at" /></div><SpecialSettlementSummary :client-id="displayClientId" :module="module" v-if="filters.mode==='special'" :summary="board.fee_summary" :editable="canWrite&&!saving&&board.status==='active'" @reason="change('difference_reason',board.id)" /><div class="oral-board-scroll"><CustomerStatementPaper :client-id="displayClientId" :statement="presentStatement(board.statement)" :can-choose-payment-account="canWrite&&!saving&&state.documents.some(item=>item.id===board.id)" @collection-account="choice=>change('select_collection_account',board.id,{choice})" /></div>
          </section>
          </template>
        </StatementCanvas>
        <el-empty v-if="!visibleBoards.length&&!historicalBoards.length" description="所选月份／账期尚无有效对账单" />
      </template>
      </details>
      <section v-if="state&&filters.mode==='special'" class="special-payment-region"><h3>付款情况</h3><div v-for="board in visibleBoards.filter(item=>item.status==='active')" :key="board.id"><h4>{{board.number}} · {{board.name}}</h4><InterpretationBoardPayment section-prefix="特殊结算 · " :client-id="displayClientId" :module="module" :project-id="filters.id" :board-id="board.id" :mode="filters.mode" :version="state.revision" :can-write="canWrite" @state-change="paymentStates[board.id]=$event" @saved="load" /></div><el-empty v-if="!visibleBoards.some(item=>item.status==='active')" description="生成有效对账单后可登记付款" :image-size="60" /></section>
    </div>
    <template #footer><el-button @click="requestStatementClose">关闭</el-button></template>
  </component>
  <CustomerStatementInlineEditor :client-id="displayClientId" v-if="inlineBoard" v-model="inlineVisible" :board="inlineBoard" :can-write="canWrite" :materials-editable="materialEditingEnabled" :saving="saving" :error="error" @state-change="paymentStates.inline=$event" @save="saveInline"/>
  <InterpretationInvoiceDialog v-if="invoiceProjectId" :model-value="true" :module="module" :project-id="invoiceProjectId" :can-write="canWrite" @update:model-value="value=>{if(!value)invoiceProjectId=''}" @saved="load"/>
  <DraggableFormDialog v-model="historyVisible" title="对账单历史版本" width="min(1100px, calc(100vw - 32px))" top="5vh" append-to-body class="oral-child-dialog"><div ref="historyBody"><el-tabs v-model="historyTab"><el-tab-pane label="历史对账单" name="documents"/><el-tab-pane label="修改历史" name="versions"/></el-tabs><el-table v-if="historyTab==='documents'" ref="historyReturnTable" :data="state?.documents||[]" row-key="id" border max-height="350" @selection-change="rows=>historyReturnRows=rows"><el-table-column type="selection" width="48" :selectable="row=>row.status==='active'" /><el-table-column prop="number" label="对账单编号" min-width="180" /><el-table-column prop="name" label="名称" min-width="200" /><el-table-column label="状态" width="110"><template #default="{row}"><el-select :model-value="row.status" :disabled="!canWrite" @change="value=>change('set_status',row.id,{status:value},'调整历史账单状态？同月份／账期或项目有效归属冲突时将提示。')"><el-option label="有效" value="active" /><el-option label="废除" value="void" /></el-select></template></el-table-column><el-table-column label="查看" width="420"><template #default="{row}"><el-button link @click="maximized=row">查看</el-button><el-button v-if="row.status==='active'" link type="primary" @click="returnCurrent(row)">返回当前对账单</el-button><span v-if="historyBoardDisplayed(row)" style="color:var(--el-color-primary);margin-left:12px">正在主展示区展示</span><el-button v-else link type="primary" @click="showHistoricalInMain(row)">在主展示区展示</el-button></template></el-table-column></el-table><el-table v-if="historyTab==='versions'" :data="state?.history||[]" size="small" max-height="260"><el-table-column prop="revision" label="版本" width="65" /><el-table-column prop="action" label="操作" min-width="130" /><el-table-column prop="actor_name" label="操作人" width="100" /><el-table-column label="时间" width="180"><template #default="{row}">{{formatBusinessDateTime(row.created_at)}}</template></el-table-column><el-table-column label="恢复" width="140"><template #default="{row}"><el-button link :disabled="!canWrite" @click="change('restore_version',null,{history_id:row.id},'恢复本结算范围至该次操作前？当前状态也会留存新历史记录。')">恢复操作前版本</el-button></template></el-table-column></el-table></div><template #footer><el-button v-if="historyTab==='documents'" type="primary" :disabled="loading||!historyReturnIds.length" @click="returnCurrent(historyReturnIds)">返回所选对账单（{{historyReturnIds.length}}）</el-button><el-button @click="historyVisible=false">关闭</el-button></template></DraggableFormDialog>
  <DraggableFormDialog :model-value="!!removedBoard" title="已移除项目／恢复" width="min(900px, calc(100vw - 32px))" append-to-body @update:model-value="removedBoard=null"><el-table :data="removedBoard?.removed_projects||[]" border max-height="420"><el-table-column label="项目"><template #default="{row}">{{row.rows.map(item=>item.order_no+' · '+item.project_name).join('；')}}</template></el-table-column><el-table-column prop="actor_name" label="移除人" width="100" /><el-table-column label="恢复" width="90"><template #default="{row}"><el-button link :disabled="!canWrite" @click="restoreRemoved(row)">恢复项目</el-button></template></el-table-column></el-table><template #footer><el-button @click="removedBoard=null">关闭</el-button></template></DraggableFormDialog>
  <DraggableFormDialog :model-value="!!maximized" title="对账单预览" width="min(1400px, calc(100vw - 32px))" top="5vh" append-to-body class="oral-child-dialog" @update:model-value="maximized=null"><template v-if="maximized?.documents"><section v-for="board in maximized.documents" :key="board.id" class="statement-preview-board"><h4>{{board.name}}</h4><CustomerStatementPaper :client-id="displayClientId" :statement="presentStatement(board.statement)" :can-choose-payment-account="canWrite&&!saving&&state.documents.some(item=>item.id===board.id)" @collection-account="choice=>change('select_collection_account',board.id,{choice})" /></section></template><CustomerStatementPaper :client-id="displayClientId" v-else-if="maximized" :statement="presentStatement(maximized.statement)" /><template #footer><el-button @click="maximized=null">关闭</el-button></template></DraggableFormDialog>
  <DraggableFormDialog v-model="editVisible" :title="editingRow?'编辑单内项目':'修改单据抬头／账户'" width="min(760px, calc(100vw - 32px))" top="5vh" append-to-body class="oral-child-dialog"><template #header><DialogFieldSearchHeader ref="editFieldSearchRef" v-model="editFieldKeyword" :title="editingRow?'编辑单内项目':'修改单据抬头／账户'" :fetch-suggestions="editSuggestions" @select="editLocate" @clear="editClear" /></template><div ref="editBody"><el-alert v-if="error" :title="error" type="error" :closable="false" /><AppForm ref="editFormRef" :model="editForm" label-position="top"><el-form-item v-if="!editingRow" label="对账单主体"><el-select v-model="editForm.subject_key" :disabled="!materialEditingEnabled||subjectLoading" style="width:100%" @change="selectSubject"><el-option v-for="(label,key) in invoiceSubjectLabels" :key="key" :value="key" :label="label" /></el-select><p class="statement-hint">{{filters.mode==='special'?'仅调整本份特殊结算单据。':'保存后同步对应客户或子客户的对账单、开票主体及财务表单。'}} 公司账户取自财务设置 → 收款账户管理 → 公司账户信息，印章取自公司印章管理，公司Logo独立设置。</p></el-form-item><el-form-item v-for="field in editFields" :key="field.key" :label="field.label" :prop="field.key" :rules="field.required?[{required:true,whitespace:true,message:'请填写日期调整事由',trigger:'blur'}]:[]"><ReadonlyField v-if="!editingRow&&['company','bank_name','account_name','account_number'].includes(field.key)&&editForm.subject_key" :model-value="editForm[field.key]" source="auto" /><FinanceNumberInput v-else-if="field.key==='subtotal'" :client-id="displayClientId" :module="module" kind="subtotal" v-model="editForm[field.key]" :precision="2" :controls="false" /><el-date-picker v-else-if="field.key==='received_date'" v-model="editForm.received_date" type="date" value-format="YYYY-MM-DD" /><PlainInput v-else-if="field.key==='received_date_reason'" v-model="editForm.received_date_reason" type="textarea" :rows="3" maxlength="500" show-word-limit /><el-input v-else v-model="editForm[field.key]" :type="['remarks','received_date_reason'].includes(field.key)?'textarea':'text'" /></el-form-item></AppForm></div><template #footer><el-button @click="editVisible=false">取消</el-button><el-button type="primary" :loading="saving" :disabled="subjectLoading" @click="saveEdit">保存并记录</el-button></template></DraggableFormDialog>
</template>
<script setup>
import DispatchCycle from '@/components/common/DispatchCycle.vue'
import SpecialSettlementSummary from './SpecialSettlementSummary.vue'
import FinanceManagerFilterButton from './FinanceManagerFilterButton.vue'
import FinanceWindowManagers from './FinanceWindowManagers.vue'
import ClientSettlementSettings from './ClientSettlementSettings.vue'
import {matchesSearchFields} from '@/utils/searchMatching'
import {statementOrderDisplayOptions} from '@/utils/statementOrderDisplay'
import CustomerStatementInlineEditor from './CustomerStatementInlineEditor.vue'
import BatchDeleteToolbar from './BatchDeleteToolbar.vue'
import BusinessSpecialSettlementDialog from './BusinessSpecialSettlementDialog.vue'
import StatementFileDrag from './StatementFileDrag.vue'
import StatementProjectFinanceTable from './StatementProjectFinanceTable.vue'
import FinanceNumberInput from './FinanceNumberInput.vue'
import InterpretationInvoiceDialog from './InterpretationInvoiceDialog.vue'
import {defaultInterpretationStatementStatuses,interpretationStatementStatusOptions,matchesInterpretationStatementStatus} from '@/utils/interpretationStatementStatuses'
import {statementGenerationLabel} from '@/utils/statementGenerationLabel'
import {resolveStatementReturn,statementReturnIds,generatedStatementIds,appendHistoricalStatements,refreshHistoricalStatementStatuses} from '@/utils/statementReturnSelection'
import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import StatementWorkloadDisplaySelect from './StatementWorkloadDisplaySelect.vue'
import StatementDisplaySettings from './StatementDisplaySettings.vue'
import {useStatementDisplayOptions} from '@/composables/useStatementDisplayOptions'
import {statementPresentation} from '@/utils/statementPresentation'
import {statementPrecisionParams,formatFinanceSubtotal} from '@/utils/financeAmountDisplay'
import {statementMergePrompt,statementPeriodLabel,statementPeriods} from '@/utils/statementPeriods'

import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'
const resetRememberedFilters = useFilterSessionReset("components/common/InterpretationStatementDialog.vue")

import FinanceNoteCell from './FinanceNoteCell.vue'
import {getProjectStatusLabel,getProjectStatusOptions,normalizeProjectStatus} from '@/utils/projectStatus'
import {flattenFinance} from '@/utils/businessFinanceAmounts'
import BusinessStatementWorkspace from './BusinessStatementWorkspace.vue'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {nextTick,computed,onBeforeUnmount,reactive,ref,watch} from 'vue'
import {ElInput as PlainInput,ElMessageBox} from 'element-plus'
import api from '@/api'
import {financeSubjectKey} from '@/utils/financeSubjects'
import {getStatementSettings} from '@/api/customerStatements'
import {invoiceSubjectLabels,notifyInvoiceParties,invoicePartiesEvent,connectInvoiceParties} from '@/api/invoiceParties'
import {getInterpretationFinancePage} from '@/api/interpretationCustomerFinance'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import StatementGenerationTime from './StatementGenerationTime.vue'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {translationSettlementModeLabels as modeLabels} from '@/utils/settlementModes'
import {hasPermission} from '@/utils/permission'
import BusinessFinanceScopePicker from './BusinessFinanceScopePicker.vue'
import ReadonlyField from './ReadonlyField.vue'
import CustomerStatementPaper from './CustomerStatementPaper.vue'
import StatementCanvas from './StatementCanvas.vue'
import InterpretationBoardPayment from './InterpretationBoardPayment.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import AppForm from './AppForm.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
const props=defineProps({modelValue:Boolean,projectId:String,projects:{type:Array,default:()=>[]},query:{type:Object,default:()=>({})},initialMode:String,embedded:Boolean,initialMonths:{type:Array,default:()=>[]},initialProjectStatuses:Array,focusBoardId:String,module:{type:String,default:'interpretation'}})
const managerOverride=ref(null)
const effectiveManagerQuery=computed({get:()=>managerOverride.value||props.query,set:value=>managerOverride.value=value})
watch(()=>props.query,()=>{managerOverride.value=null;if(props.embedded&&props.modelValue)void load()},{deep:true})

const moduleLabel=computed(()=>({interpretation:'口译',annotation:'标注',recruitment:'招聘', development:'开发/AI'}[props.module]))
const emit=defineEmits(['update:modelValue','saved','payment-state','loaded'])
const body=ref(),options=ref([]),state=ref(null),loading=ref(false),saving=ref(false),searching=ref(false),error=ref(''),exporting=ref(false)
const displayClientId=computed(()=>state.value?.client_id)
const displayOptions=useStatementDisplayOptions(()=>props.module,displayClientId)
const precision=computed(()=>statementPrecisionParams(props.module,displayOptions,displayClientId.value))
const displayOptionsModel=computed({get:()=>displayOptions,set:value=>Object.assign(displayOptions,value)})
const presentStatement=statement=>({...statementPresentation(statement,displayOptions.clientNameMode,displayOptions.subClientDisplay),module:props.module,hidden_columns:displayOptions.hiddenColumns})
const filters=reactive({billingMonths:null,id:'',months:[],mode:'individual',period:undefined,statuses:Array.isArray(props.initialProjectStatuses)?[...props.initialProjectStatuses]:[]}),candidateIds=ref([]),selectedBoards=ref([]),boardSelected=reactive({}),scale=ref(75),historyVisible=ref(false),historyBody=ref(),removedBoard=ref(null),maximized=ref(null)
useFilterSession("components/common/InterpretationStatementDialog.vue", { filters })
if(Array.isArray(props.initialProjectStatuses))filters.statuses=[...props.initialProjectStatuses]
else if(!Array.isArray(filters.statuses))filters.statuses=[]
watch(()=>props.initialProjectStatuses,value=>{if(Array.isArray(value))filters.statuses=[...value]},{deep:true})

const projectKeyword=ref(''),appliedProjectKeyword=ref('')
let projectFilterTimer
function applyProjectFilter(){clearTimeout(projectFilterTimer);appliedProjectKeyword.value=projectKeyword.value;candidateIds.value=[];generationPreview.value=null}
function queueProjectFilter(){clearTimeout(projectFilterTimer);if(!projectKeyword.value.trim())applyProjectFilter();else projectFilterTimer=setTimeout(applyProjectFilter,400)}
const filteredCandidates=computed(()=>(state.value?.candidates||[]).filter(row=>(!filters.statuses.length||filters.statuses.includes(normalizeProjectStatus(props.module,row.project_status)))&&matchesSearchFields([row.client_short_name,row.sub_client_name,row.order_no,row.project_name],appliedProjectKeyword.value)))
watch(()=>JSON.stringify(filters.statuses),()=>{const allowed=new Set(filteredCandidates.value.map(row=>row.id));candidateIds.value=candidateIds.value.filter(id=>allowed.has(id));generationPreview.value=null})

const invoiceProjectId=ref('')
function openProjectInvoice(row){invoiceProjectId.value=row.billing_root_id||row.id}

const inlineVisible=ref(false),inlineBoard=ref(null),deleteMode=ref(false)
function openInline(board){inlineBoard.value={...board,statement:{...presentStatement(board.statement),settings:{...board.statement.settings},rows:(board.document_rows||board.statement.rows).map(row=>({...row,_row_id:row.line_id}))}};inlineVisible.value=true}
async function saveInline(data){if(await change('edit_document',data.board_id,{fields:data.fields,rows:data.rows},'保存本单修改并记录？源项目财务不变。')){inlineVisible.value=false;paymentStates.inline={dirty:false,busy:false}}}
watch(inlineVisible,value=>{if(!value)paymentStates.inline={dirty:false,busy:false}})
const editBody=ref()
const {fieldSearchRef:editFieldSearchRef,fieldSearchKeyword:editFieldKeyword,fetchFieldSuggestions:editSuggestions,locateDialogField:editLocate,clearFieldSearch:editClear}=useDialogFieldSearch(editBody)
useFilterSession("components/common/InterpretationStatementDialog.vue", { editFieldKeyword })

const previewing=ref(false),subjectLoading=ref(false)
const editFormRef=ref(),editVisible=ref(false),editingRow=ref(null),editingBoard=ref(null),editForm=reactive({})
const canWrite=hasPermission('projects:write')
const paymentStates=reactive({})
const paymentState=computed(()=>({dirty:Object.values(paymentStates).some(value=>value.dirty),busy:Object.values(paymentStates).some(value=>value.busy)}))
watch(paymentState,value=>emit('payment-state',value),{immediate:true})
async function allowStatementClose(){if(paymentState.value.busy)return false;if(!paymentState.value.dirty)return true;try{await ElMessageBox.confirm('对账单单据或付款尚未保存，是否放弃？','确认关闭');return true}catch{return false}}
async function beforeStatementClose(done){if(await allowStatementClose())done()}
defineExpose({confirmClose:allowStatementClose})
async function requestStatementClose(){if(await allowStatementClose())emit('update:modelValue',false)}
onBeforeUnmount(()=>emit('payment-state',{dirty:false,busy:false}))
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const managerLabel=computed(()=>!props.projectId?'可在窗口内调整客户经理及客户':props.query.only_mine?'客户经理：本人':props.query.client_manager?`客户经理：${props.query.client_manager}`:'客户经理：全部')
const historyTab=ref('documents')
const historyReturnTable=ref(),historyReturnRows=ref([]),returnedBoardIds=ref([]),historicalBoards=ref([])
async function showHistoricalInMain(board){
  if(historyBoardDisplayed(board))return
  historicalBoards.value=appendHistoricalStatements(historicalBoards.value,{id:board.id,revision:board.name,documents:[board]})
  historyVisible.value=false
  await nextTick()
  statementCanvas.value?.revealHistory(historicalBoards.value.at(-1).displayKey)
}
function historyBoardDisplayed(board){return visibleBoards.value.some(item=>item.id===board.id)||historicalBoards.value.some(item=>item.id===board.id)}
const historyReturnIds=computed(()=>statementReturnIds(historyReturnRows.value))
watch(historyVisible,()=>{historyReturnTable.value?.clearSelection();historyReturnRows.value=[]})
watch(()=>[filters.id,filters.mode],()=>{historicalBoards.value=[]})
watch(()=>[filters.id,filters.mode,JSON.stringify(filters.months),filters.period],()=>{returnedBoardIds.value=[]})
const visibleBoards=computed(()=>(state.value?.documents||[]).filter(board=>board.status==='active'&&(returnedBoardIds.value.length?returnedBoardIds.value.includes(board.id):statementPeriods(board).some(period=>(filters.mode==='special'?outputMonths.value:filters.months).includes(period.month)&&(filters.mode==='special'||filters.period==null||period.periodNumber===filters.period)))))
const periods=computed(()=>[...new Set((state.value?.documents||[]).flatMap(board=>statementPeriods(board).map(period=>period.periodNumber)).filter(Boolean))].sort((a,b)=>a-b))
const modeHint=computed(()=>({individual:'逐笔结算：仅当前项目，保留独立账单及版本。',monthly:'多单合并：同客户、同模式项目合并出账；每月份／账期仅一份有效单。',sub_client:'子客户合并：只列当前子客户的项目和账单，独立制作。',special:'特殊结算：同月可多份有效单，同一项目仅可归入一份有效对账单，不区分账期；单据编辑不回写财务主表。'}[filters.mode]))
const uncovered=computed(()=>{const represented=new Set(visibleBoards.value.flatMap(board=>board.statement.rows.map(row=>row.root_id)));const pending=new Set((state.value?.pending||[]).map(item=>item.project_id));return filteredCandidates.value.filter(item=>!represented.has(item.id)&&!pending.has(item.id))})
const visiblePending=computed(()=>(state.value?.pending||[]).filter(item=>filters.months.includes(item.month)&&(filters.period==null||(item.period_number||0)===filters.period)))

const noteRow=row=>flattenFinance(state.value?.candidates||[]).find(item=>item.id===(row.source_project_id||row.id))||{...row,id:row.source_project_id||row.id||row.root_id}
const memberships=id=>(state.value?.documents||[]).filter(board=>board.status==='active'&&board.statement.rows.some(row=>row.root_id===id)).map(board=>board.number+(board.period_number?` 第${board.period_number}期`:'')).join('；')||'未入账'
const materialEditingEnabled=computed(()=>state.value?.private_settings_editable??editingBoard.value?.statement.private_settings_available??false)
const editFields=computed(()=>editingRow.value?[{key:'received_date',label:['annotation','recruitment','development'].includes(props.module)?'需求日期':props.module==='interpretation'?'订单日期':'来稿日期'},{key:'received_date_reason',label:(['annotation','recruitment','development'].includes(props.module)?'需求日期':props.module==='interpretation'?'订单日期':'来稿日期')+'调整事由（显示在单据中）',required:(editForm.received_date||'')!==(editingRow.value.received_date||'')||Boolean(editingRow.value.received_date_reason)},{key:'project_name',label:props.module==='recruitment'?'职位名称':'项目名称'},{key:'subtotal',label:'单内金额'},{key:'remarks',label:'单内备注'}]:[{key:'company',label:'对账单主体／公司抬头'},{key:'title',label:'标题'},{key:'issue_date',label:'账单日期'},{key:'billing_label',label:'账单月份显示（可编辑）'},{key:'bank_name',label:'开户行'},{key:'account_name',label:'账户名称'},{key:'account_number',label:'银行账号'}])
let searchController,loadController,sequence=0
async function searchProjects(keyword=''){searchController?.abort();const request=searchController=new AbortController();searching.value=true;try{const data=await (props.module==='interpretation'?getInterpretationFinancePage({...effectiveManagerQuery.value,keyword,payment_method:props.initialMode||undefined,skip:0,limit:100},request.signal):api.get(`/business-finance/${props.module}/page`,{params:{...effectiveManagerQuery.value,keyword,skip:0,limit:100},paramsSerializer:{indexes:null},signal:request.signal}));if(!request.signal.aborted){const current=options.value.find(row=>row.id===filters.id);options.value=data.items;if(current&&!options.value.some(row=>row.id===current.id))options.value.unshift(current)}}catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'项目加载失败')}finally{if(!request.signal.aborted)searching.value=false}}
function selectScope(row){state.value=null;if(!row)return;options.value=[row];filters.id=row.id;changeProject()}
function resetProjectFilters(){
  const id=filters.id
  resetRememberedFilters(['filters','editFieldKeyword'])
  filters.id=id
  filters.statuses=[...(props.initialProjectStatuses||[])]
  projectKeyword.value=''
  applyProjectFilter()
  changeProject()
}
function changeProject(){
  const row=options.value.find(item=>item.id===filters.id)
  filters.mode=props.initialMode||row?.settlement_mode||'individual'
  filters.months=props.initialMonths.length?[...props.initialMonths]:[row?.billing_month||businessDateTimeInputValue().slice(0,7)]
  filters.billingMonths=null
  // 特殊结算按首账期查项目，调账后的月份只用于出账。
  const first=row?.first_billing_period?.month
  if(filters.mode==='special' && first && filters.months.length===1 && filters.months[0]===row.billing_month && first!==row.billing_month){
    filters.months=[first]
    filters.billingMonths=[row.billing_month]
  }
  filters.period=undefined
  void load()
}
async function load(){loadController?.abort();if(!filters.id||!filters.months.length)return;const request=loadController=new AbortController(),seq=++sequence;loading.value=true;error.value='';try{const data=await api.get(`/interpretation-customer-finance/statement-workspace/project/${filters.id}`,{params:{...effectiveManagerQuery.value,module:props.module,mode:filters.mode,months:filters.months},paramsSerializer:{indexes:null},signal:request.signal,timeout:60000});if(seq===sequence){state.value=data;if(data.dispatch_cycle && data.candidates.length)filters.months=data.candidates.map(item=>item.billing_month);emit('loaded',data);if(!returnedBoardIds.value.length&&props.focusBoardId&&data.documents?.some(board=>board.id===props.focusBoardId&&board.status==='active'))returnedBoardIds.value=[props.focusBoardId];candidateIds.value=[];selectedBoards.value=[]}}catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'对账单加载失败')}finally{if(seq===sequence)loading.value=false}}
async function change(action,boardId,data={},message='',ids=[] ,extra={}){if(!canWrite||saving.value||!state.value)return false;if(message){try{await ElMessageBox.confirm(message,moduleLabel.value+'对账单修改',{type:'warning',confirmButtonText:'确认并记录',cancelButtonText:'取消',closeOnClickModal:false})}catch{return false}}saving.value=true;error.value='';try{const result=await api.post(`/interpretation-customer-finance/statement-workspace/project/${filters.id}`,{revision:state.value.revision,mode:filters.mode,action,board_id:boardId,months:filters.months,period_number:filters.period||null,project_ids:ids,data,...extra},{params:{module:props.module},timeout:120000,retryUnprocessed:true});state.value={...result,candidates:state.value.candidates};historicalBoards.value=refreshHistoricalStatementStatuses(historicalBoards.value,result.documents);selectedBoards.value=[];if(action!=='generate')generationPreview.value=null;notifyInvoiceParties({kind:'records',clientId:state.value.client_id});emit('saved');return true}catch(e){if(e.code!=='ERR_CANCELED')error.value=getLocalizedErrorMessage(e,'对账单操作失败');return false}finally{saving.value=false}}
const outputMonths=computed(()=>filters.billingMonths?.length?filters.billingMonths:filters.months)
const billingMonthsModel=computed({get:()=>[...outputMonths.value],set:value=>{filters.billingMonths=value?.length?value:null;filters.period=undefined}})
const generationPreview=ref(null)
watch(()=>[filters.id,filters.mode,JSON.stringify(filters.months),JSON.stringify(outputMonths.value),filters.period,JSON.stringify(candidateIds.value)],()=>{generationPreview.value=null})
const generationLabel=computed(()=>{const boards=(state.value?.documents||[]).filter(board=>board.first_period_selection&&JSON.stringify([...board.months].sort())===JSON.stringify([...outputMonths.value].sort())&&(board.period_number??null)===(filters.mode==='special'?null:filters.period??null));return statementGenerationLabel({previewReady:!!generationPreview.value,previewGenerated:boards.some(board=>board.generation_source==='preview'),directGenerated:boards.some(board=>board.generation_source!=='preview')})})
async function generate(){const ids=state.value?.dispatch_cycle?state.value.candidates.map(row=>row.id):generationPreview.value?.ids||(candidateIds.value.length?candidateIds.value:filteredCandidates.value.filter(row=>!row.billed_by_parent).map(row=>row.id));if(!ids.length){ElMessage.warning('当前项目状态筛选下没有可生成的项目');return}const oldIds=(state.value?.documents||[]).map(board=>board.id);++sequence;loadController?.abort();loading.value=false;const preview=generationPreview.value;const success=await change('generate',null,{},state.value?.dispatch_cycle?'按本组全部子订单生成对账单？如已有有效单据，将作废原单并保留历史。':'按所选首账单月份／账期生成一份对账单？包含这些项目的原有效对账单将自动废除并保留历史。',ids,{generation_source:generationPreview.value?'preview':'direct',project_months:[...filters.months],months:[...outputMonths.value],assign_output_period:!!filters.billingMonths?.length||filters.period!=null,unassigned_period:filters.period===0});if(success){returnedBoardIds.value=generatedStatementIds(state.value,oldIds);historyVisible.value=false;await nextTick();body.value?.querySelector('.oral-statement-canvas')?.scrollIntoView({behavior:'smooth',block:'start'})}if(success&&preview){await nextTick();generationPreview.value=preview}}
async function returnCurrent(value){const ids=Array.isArray(value)?value:[value.id];await load();if(error.value)return;const boards=resolveStatementReturn(state.value?.documents||[],ids);if(!boards.length){error.value='所选对账单已废除或发生变化，请刷新后重选';return}returnedBoardIds.value=boards.map(board=>board.id);historyVisible.value=false;requestAnimationFrame(()=>body.value?.querySelector(`[data-statement-board="${boards[0].id}"]`)?.scrollIntoView({behavior:'smooth',block:'start'}))}
function projectPeriods(board){return [...new Map(board.statement.rows.map(row=>{const id=row.source_project_id||row.root_id;return [id,(state.value.candidates||[]).find(item=>item.id===id)||{...row,id}]})).values()]}
function toggleBoard(id,value){selectedBoards.value=value?[...selectedBoards.value,id]:selectedBoards.value.filter(key=>key!==id)}
async function voidSelected(){const ids=[...selectedBoards.value];if(!ids.length)return;try{if(ids.length>1)await ElMessageBox.prompt(`将 ${ids.length} 份单据废除并移入历史版本？请输入“删除”确认。`,'删除管理',{inputValidator:value=>value==='删除'||'请输入“删除”'});else await ElMessageBox.confirm('将所选单据设为废除并进入历史版本？','删除管理')}catch{return}for(let index=0;index<ids.length;index++){if(!await change('set_status',ids[index],{status:'void'})){selectedBoards.value=ids.slice(index);return}}deleteMode.value=false}
async function addTo(board){const ids=candidateIds.value.length?candidateIds.value:filteredCandidates.value.filter(row=>!row.billed_by_parent).map(row=>row.id);if(!ids.length){ElMessage.warning('当前筛选下没有可添加项目');return}await change('add_projects',board.id,{},'勾选时添加所选项目，未勾选时添加全部筛选项目；本单已有项目跳过？',ids)}
async function setPeriod(board){try{const {value}=await ElMessageBox.prompt('填写账期正整数；留空表示整月未分期。','调整账期',{inputValue:board.period_number?String(board.period_number):'',inputValidator:value=>!value||/^[1-9]\d{0,2}$/.test(value)||'请填写1–999'});await change('set_period',board.id,{},'调整账期？有效账单冲突时将提示。',[],{period_number:value?Number(value):null})}catch{}}
async function splitBoard(board){try{const {value}=await ElMessageBox.prompt('填写分拆后的对账单名称；保留项目内容与月份。','分拆对账单',{inputValidator:value=>!!value?.trim()||'请填写名称'});const old=new Set(state.value.documents.map(item=>item.id));if(await change('split_board',board.id,{name:value},'将所选项目分拆至新对账单，并保留修改记录？',boardSelected[board.id]))returnedBoardIds.value=[...visibleBoards.value.map(item=>item.id),...state.value.documents.filter(item=>!old.has(item.id)).map(item=>item.id)]}catch{}}
async function schedule(board){try{const {value}=await ElMessageBox.prompt('填写目标月份，可附账期，例如 2026-12 或 2026-12/2。','设置待入账月份／账期',{inputValue:filters.months[0],inputValidator:value=>/^\d{4}-(0[1-9]|1[0-2])(\/[1-9]\d{0,2})?$/.test(value)||'请填写有效月份／账期'});const [month,period]=value.split('/');await change('schedule',board.id,{},'将所选项目移出本单，设为目标月份／账期待入账？',boardSelected[board.id],{months:[month],period_number:period?Number(period):null})}catch{}}
function dragProject(event,id,boardId){event.stopPropagation();event.dataTransfer.setData('application/x-oral-statement-project',JSON.stringify({id,boardId}));event.dataTransfer.effectAllowed='move'}
const statementCanvas=ref()
const initialBoardPosition=(board,index)=>board.position||{x:index*1030,y:0}
const saveBoardPosition=(board,position)=>change('move_board',board.id,position)
async function dropProject(event,board){const sourceBoard=event.dataTransfer.getData('application/x-oral-statement-board');if(sourceBoard){const ids=state.value.documents.map(item=>item.id).filter(id=>id!==sourceBoard);ids.splice(ids.indexOf(board.id),0,sourceBoard);await change('reorder',null,{board_ids:ids});return}const value=event.dataTransfer.getData('application/x-oral-statement-project');if(!value)return;try{const source=JSON.parse(value);if(source.boardId===board.id)return;await change(source.boardId?'move_projects':'add_projects',source.boardId||board.id,{target_board_id:board.id},'将该项目加入目标账单？',[source.id])}catch{}}
function editLine(board,row){editingBoard.value=board;editingRow.value=row;Object.keys(editForm).forEach(key=>delete editForm[key]);Object.assign(editForm,{received_date:row.received_date||'',received_date_reason:row.received_date_reason||'',project_name:row.project_name,subtotal:row.subtotal==null?undefined:Number(row.subtotal),remarks:row.remarks||''});editVisible.value=true}
function editHeader(board){error.value='';editingBoard.value=board;editingRow.value=null;Object.keys(editForm).forEach(key=>delete editForm[key]);for(const key of ['company','title','issue_date','billing_label'])editForm[key]=board.statement[key]||'';for(const key of ['bank_name','account_name','account_number'])editForm[key]=board.statement.settings?.[key]||'';editForm.subject_key=financeSubjectKey(board.statement.company,board.statement.subject_key)||'';editVisible.value=true;if(editForm.subject_key&&materialEditingEnabled.value)void selectSubject(editForm.subject_key)}
async function selectSubject(key){
  subjectLoading.value=true;error.value=''
  try{const settings=await getStatementSettings(key);if(editForm.subject_key!==key)return;Object.assign(editForm,{company:settings.company,bank_name:settings.bank_name,account_name:settings.account_name,account_number:settings.account_number})}
  catch(e){error.value=getLocalizedErrorMessage(e,'主体设置加载失败');editForm.subject_key=''}
  finally{subjectLoading.value=false}
}
async function previewStatement(){
  if(!filters.id||!filters.months.length)return
  previewing.value=true;error.value=''
  generationPreview.value=null
  const ids=state.value?.dispatch_cycle?state.value.candidates.map(row=>row.id):candidateIds.value.length?[...candidateIds.value]:filteredCandidates.value.filter(row=>!row.billed_by_parent).map(row=>row.id)
  if(!ids.length){previewing.value=false;ElMessage.warning('当前项目状态筛选下没有可预览的项目');return}
  try{maximized.value=await api.get(`/interpretation-customer-finance/statement-workspace/project/${filters.id}/preview`,{params:{module:props.module,mode:filters.mode,months:filters.months,project_ids:ids},paramsSerializer:{indexes:null}});generationPreview.value={ids}}
  catch(e){error.value=getLocalizedErrorMessage(e,'对账单预览失败')}
  finally{previewing.value=false}
}
async function saveEdit(){if(subjectLoading.value||!await editFormRef.value?.validate().catch(()=>false))return;const data=editingRow.value?{row_id:editingRow.value.line_id,fields:{...editForm}}:{...editForm};if(!editingRow.value&&!materialEditingEnabled.value){for(const key of ['subject_key','bank_name','account_name','account_number'])delete data[key]}if(await change(editingRow.value?'edit_row':'edit_header',editingBoard.value.id,data,filters.mode==='special'?'保存本单修改并记录？源项目财务不变。':editingRow.value?'保存修改？客户说明将同步财务主表。':'保存修改，并同步对应客户或子客户普通结算的对账单、开票主体和财务表单？'))editVisible.value=false}
async function restoreRemoved(row){const id=removedBoard.value.id;if(await change('restore_project',id,{removed_id:row.id},'恢复所选项目原内容，保留后续其他修改？'))removedBoard.value=state.value.documents.find(board=>board.id===id)}
function exportFile(board,format){return api.get(`/interpretation-customer-finance/statement-workspace/project/${filters.id}/export/${board.id}`,{params:{format,module:props.module,client_name_mode:displayOptions.clientNameMode,sub_client_display:displayOptions.subClientDisplay,hidden_columns:JSON.stringify(displayOptions.hiddenColumns),...precision.value,expected_stamp:Boolean(board.statement.stamp_image)},responseType:'blob'})}
async function download(board,format){exporting.value=true;try{const data=await exportFile(board,format);const url=URL.createObjectURL(data);const link=document.createElement('a');link.href=url;link.download=`${board.number}-${board.name}.${format==='excel'?'xlsx':'pdf'}`;link.click();URL.revokeObjectURL(url)}catch(e){error.value=getLocalizedErrorMessage(e,'导出失败')}finally{exporting.value=false}}
const printFrames=new Set()
async function exportAll(format){if(exporting.value||!visibleBoards.value.length)return;exporting.value=true;try{const blob=await api.get(`/interpretation-customer-finance/statement-workspace/project/${filters.id}/export-batch`,{params:{module:props.module,mode:filters.mode,revision:state.value.revision,board_ids:visibleBoards.value.map(board=>board.id),format:format==='print'?'pdf':format,hidden_columns:JSON.stringify(displayOptions.hiddenColumns),client_name_mode:displayOptions.clientNameMode,sub_client_display:displayOptions.subClientDisplay,...precision.value},paramsSerializer:{indexes:null},responseType:'blob'});const url=URL.createObjectURL(blob);if(format==='print'){const frame=document.createElement('iframe');frame.title='对账单打印';frame.style.cssText='position:fixed;width:1px;height:1px;border:0;bottom:0';const cleanup=()=>{frame.remove();URL.revokeObjectURL(url);printFrames.delete(cleanup)};printFrames.add(cleanup);frame.onload=()=>{frame.contentWindow.addEventListener('afterprint',cleanup,{once:true});frame.contentWindow.focus();frame.contentWindow.print()};frame.src=url;document.body.appendChild(frame)}else{const link=document.createElement('a');link.href=url;link.download=`${filters.mode==='special'?'特殊结算':'对账单'}-${state.value.client_name}.${format==='excel'?'zip':'pdf'}`;link.click();URL.revokeObjectURL(url)}}catch(e){error.value=getLocalizedErrorMessage(e,'批量导出失败')}finally{exporting.value=false}}
onBeforeUnmount(()=>{for(const cleanup of printFrames)cleanup()})
watch(()=>[props.modelValue,props.projectId,props.initialMode],async([visible])=>{if(!visible){loadController?.abort();searchController?.abort();return}clearFieldSearch();state.value=null;options.value=[...props.projects];filters.id=props.projectId||'';filters.billingMonths=null;if(filters.id)changeProject()},{immediate:true})

connectInvoiceParties()
function subjectChanged(event){if(!props.modelValue||saving.value||String(event.detail?.clientId)!==String(state.value?.client_id))return;if(editVisible.value||inlineVisible.value||paymentState.value.dirty){error.value='主体设置已在其他窗口更新，请关闭编辑窗口后重新加载';return}void load()}
window.addEventListener(invoicePartiesEvent,subjectChanged)
onBeforeUnmount(()=>window.removeEventListener(invoicePartiesEvent,subjectChanged))
onBeforeUnmount(()=>{sequence++;clearTimeout(projectFilterTimer);loadController?.abort();searchController?.abort()})
</script>
<style>
.interpretation-statement-dialog,.oral-child-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.interpretation-statement-dialog>.el-dialog__header,.interpretation-statement-dialog>.el-dialog__footer,.oral-child-dialog>.el-dialog__header,.oral-child-dialog>.el-dialog__footer{flex:none}.interpretation-statement-dialog>.el-dialog__body,.oral-child-dialog>.el-dialog__body{min-height:0;overflow-y:auto;flex:1}.interpretation-statement-dialog>.el-dialog__footer,.oral-child-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}
.board-position-handle{touch-action:none;cursor:grab;background:white;border:1px solid var(--el-border-color);border-radius:4px;padding:6px}.board-position-handle:active{cursor:grabbing}</style>
<style scoped>.oral-customer-projects,.special-payment-region{border:1px solid var(--el-border-color);border-radius:8px;padding:16px;margin:16px 0;min-width:0}.special-payment-region>h3{margin-top:0}
h3,h4{margin:8px 0}.statement-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:10px 0}.statement-toolbar .el-button+.el-button{margin-left:0}.statement-toolbar span,.statement-hint{font-size:12px;color:var(--el-text-color-secondary)}.oral-customer-projects,.oral-uncovered,.oral-pending{padding:10px;border:1px solid var(--el-border-color);border-radius:7px;margin:10px 0}summary{cursor:pointer;font-weight:600;padding:6px}.oral-drag-project{padding:6px;cursor:grab}.oral-statement-board{box-sizing:border-box;min-width:0;background:white;border:1px solid var(--el-border-color);border-radius:8px;padding:12px;width:100%;height:100%;overflow-y:scroll;overscroll-behavior-y:contain;scrollbar-gutter:stable}.oral-statement-board header{touch-action:none;display:flex;align-items:center;gap:10px;flex-wrap:wrap;cursor:grab}.oral-merged{background:var(--el-color-primary-light-9);padding:8px;color:var(--el-color-primary)}.oral-board-scroll{max-height:60vh;overflow-y:scroll;overscroll-behavior-y:contain;scrollbar-gutter:stable}.oral-board-projects{margin:8px 0}.oral-child-dialog :deep(.el-input-number){width:100%}
</style>

<style scoped>.interpretation-statement-dialog.statement-embedded{max-height:none;overflow:visible;display:block}.statement-embedded h3{font-size:14px}</style>

<style scoped>.statement-generated-meta{display:flex;justify-content:flex-end;flex-wrap:wrap;padding:8px 12px}</style>

<style scoped>.uncovered-toggle{float:right;font-size:12px;color:var(--el-text-color-secondary);font-weight:400}</style>

<style scoped>
.statement-generation-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:10px 12px;margin:8px 0 0}.statement-generation-toolbar :deep(.el-form-item){margin:0}.statement-generation-toolbar :deep(.el-date-editor){width:250px;max-width:100%}.project-month-toolbar :deep(.el-date-editor){width:320px;max-width:100%}.statement-output-toolbar{padding:8px 0;margin:10px 0;border-top:1px solid var(--el-border-color-lighter)}.statement-generation-toolbar :deep(.el-form-item__content){gap:8px}.statement-generation-toolbar :deep(.el-button+.el-button){margin-left:0}@media(max-width:640px){.project-month-toolbar :deep(.el-date-editor),.statement-generation-toolbar :deep(.el-date-editor){width:min(250px,calc(100vw - 110px))}.statement-generation-toolbar :deep(.el-form-item__content){flex-wrap:wrap}}
</style>
