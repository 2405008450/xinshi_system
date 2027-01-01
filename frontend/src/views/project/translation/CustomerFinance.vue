<template>
  <el-card class="customer-finance" :class="{'finance-editor-only':editorOnly,'statement-client-finance':statementClientView,'finance-collapsed':isCollapsed}" shadow="never">
    <template #header>
      <div v-if="!statementClientView" class="finance-heading">
        <SectionToggleTitle v-if="collapsible" :expanded="!isCollapsed" @toggle="toggleFinancePanel"><strong>{{clientScope?'笔译项目':'笔译'}}</strong></SectionToggleTitle>
        <strong v-else-if="!embeddedProjects">{{clientScope?'笔译项目':'笔译'}}</strong>
        <div class="finance-heading-actions">
          <template v-if="!isCollapsed">
            <el-button v-if="!editorOnly" :disabled="loading||editorLoading" @click="toggleChildOrders">{{childOrdersExpanded?'折叠子订单':'展开子订单'}}</el-button>
            <el-button @click="quotationVisible=true">报价单</el-button>
            <el-button @click="openStandardStatement()">对账单</el-button>
            <el-button @click="openPaymentManagement">发票</el-button>
            <el-button @click="openSpecialStatement()">特殊结算</el-button>
            <TableColumnSettings v-model="selectedKeys" settings-key="translation-customer-finance" :columns="columns" @reset="resetColumns" />
          </template>
        </div>
      </div>
      <strong v-else>{{subClientId?'子客户项目':'客户项目'}}</strong>
    </template>
    <MonthlyPaymentProjectsDialog v-if="paymentProjectsContext" :context="paymentProjectsContext" :can-write="canWrite"
      :save-method="saveTablePaymentMethod" :prepare="tableEditing.flush" @close="paymentProjectsContext=null" />
    <FinanceInvoiceWorkspace v-if="paymentVisible" :query="activeManagerQuery" module="translation" v-model="paymentVisible" :scope-order="paymentScopeOrder" :can-review-invoice="canWrite" @edit="editPaymentProject" @invoice-saved="onInvoiceSaved" @review-invoice="reviewInvoicePricing" @statement="openInvoiceStatement" />
    <FinanceInvoiceWorkspace v-if="linkedPaymentVisible" :query="activeManagerQuery" module="translation" v-model="linkedPaymentVisible" :scope-order="{id:editor.rootId,clientId:editor.clientId}" :can-review-invoice="canWrite" @edit="editPaymentProject" @invoice-saved="onInvoiceSaved" @review-invoice="reviewInvoicePricing" />
    <FinanceInvoiceWorkspace v-if="invoiceVisible&&!invoiceSpecial" :query="activeManagerQuery" v-model="invoiceVisible" module="translation" :scope-order="invoiceContext.order" @saved="onInvoiceSaved"/><ProjectInvoiceDialog v-else-if="invoiceVisible" v-model="invoiceVisible" :context="invoiceContext" :special="invoiceSpecial" @saved="onInvoiceSaved"/>
    <CustomerQuotationDialog v-model="quotationVisible" :projects="rows" :query="financeParams()" />
    <CustomerQuotationDialog v-model="linkedQuotationVisible" :draft="editor.quotationDraft" :draft-project="editorDocumentProject" defer-save @update:draft="value=>{editor.quotationDraft=value;editor.quotationDraftDirty=true}" />
    <CustomerStatementDialog v-model="statementVisible" settlement-scope="standard" :client-context="statementContext" :billing-month="filters.month"
      v-bind="statementContext?.statementManagers || {managerLabel,managerQuery:activeManagerQuery}" />
    <CustomerStatementDialog v-model="specialStatementVisible" :client-context="specialStatementContext" settlement-scope="special" title="特殊结算" :billing-month="filters.month"
      v-bind="specialStatementContext?.statementManagers || {managerLabel,managerQuery:activeManagerQuery}" />
    <div v-if="specialSettlementView" v-loading="loading" class="finance-preview-actions">
      <strong>客户原始总价（财务主表）</strong>
      <span>不含税 {{formatAmounts(subtotals[0]?.totalsExclTax,subtotals[0]||clientId,'subtotal')}}</span>
      <span>含税 {{formatAmounts(subtotals[0]?.totalsInclTax,subtotals[0]||clientId,'subtotal')}}</span>
    </div>
    <div v-if="statementClientView" class="finance-preview-actions"><el-button v-if="!hideStatementPreview" :loading="previewLoading" :disabled="loading" @click="previewProjects">{{specialSettlementView?'特殊结算预览':'对账单预览'}}</el-button><span v-if="requireStatementForSelection">已选 {{statementSelected.length}} 项。未勾选时使用筛选结果中标记为「需」的项目。「无需」项目可在对账单列重新确认。</span><span v-else>已选 {{statementSelected.length}} 项；未勾选时使用全部筛选结果</span></div>
    <AppForm data-auto-draft="off" v-if="statementClientView" :inline="true" :model="filters" @submit.prevent="search">
      <el-form-item v-if="!readOnlyPreview" label="关键词">
        <el-input v-model="filters.keyword" class="finance-keyword" placeholder="项目号、派稿单号、项目或客户" clearable style="width:245px;max-width:100%" @input="queueSearch" @keydown.enter.prevent="search" />
      </el-form-item>
      <el-form-item label="项目状态"><ListFilterSelect v-model="filters.projectStatus" collapse-tags collapse-tags-tooltip clearable placeholder="全部状态" style="width:260px;max-width:100%" @change="search"><el-option v-for="status in statuses" :key="status.value" :value="status.value" :label="status.label" /></ListFilterSelect></el-form-item>
      <el-form-item v-if="!readOnlyPreview"><el-button native-type="submit">查询</el-button></el-form-item>
      <el-form-item><el-button native-type="button" :disabled="loading||!statementParentIds.optional.length" @click="toggleStatementChildren">{{hasOptionalExpanded?'折叠子订单':'展开子订单'}}</el-button></el-form-item>
    </AppForm>
    <AppForm data-auto-draft="off" v-if="!statementClientView" :inline="true" :disabled="editorLoading" :model="filters" class="finance-search" @submit.prevent="search">
      <slot name="project-type-filter" />
      <el-form-item label="关键词"><el-input class="finance-keyword" v-model="filters.keyword" clearable placeholder="项目号、派稿单号、项目或客户" @input="queueSearch" @keydown.enter.prevent="search" /></el-form-item>
      <FinanceBillingFilters :month="filters.month" :period="filters.billingPeriod" @update:month="setBillingMonth" @update:period="filters.billingPeriod=$event" @change="search">
        <StatementPeriodSelect :model-value="filters.billingPeriod" :month="filters.month" :client-id="clientId" allow-unassigned @update:model-value="value=>{filters.billingPeriod=value;search()}" />
      </FinanceBillingFilters>
      <el-form-item label="客户经理"><FinanceManagerControl><el-button :class="{'manager-filter-active':managerScope!=='all'}" :title="managerLabel" @click="managerPickerVisible=true">{{managerLabel}}</el-button></FinanceManagerControl><FinanceCustomerExclusion v-model="excludedCustomers" @change="search"/></el-form-item>
      <el-form-item label="订单客户"><el-select v-model="filters.clientOrderCount" style="width:150px" placeholder="全部客户" aria-label="订单客户" @change="search"><el-option label="全部客户" value="" /><el-option label="单订单客户" value="single" /><el-option label="多订单客户" value="multiple" /></el-select></el-form-item>
      <el-form-item><el-button type="primary" @click="search">查询</el-button><el-button @click="resetSearch">重置</el-button><AdvancedFilterPopover v-model:visible="advancedVisible" :count="advancedCount" @clear="clearAdvanced" @reset="resetSearch"><el-form-item label="项目状态"><ListFilterSelect v-model="filters.projectStatus" collapse-tags collapse-tags-tooltip clearable placeholder="全部状态" @change="search"><el-option v-for="status in statuses" :key="status.value" :value="status.value" :label="status.label" /></ListFilterSelect></el-form-item>
        <el-form-item label="客户" class="finance-customer-filter">
          <div class="finance-customer-filter-inputs">
            <el-input v-model="filters.client" aria-label="客户全称或简称" clearable placeholder="客户全称或简称" @input="queueFilterSearch" @keyup.enter="search" />
            <label class="finance-sub-client-filter">
              <span>子客户</span>
              <el-input v-model="filters.subClient" clearable placeholder="子客户全称、简称或编号" @input="queueFilterSearch" @keyup.enter="search" />
            </label>
          </div>
        </el-form-item>
        <el-form-item label="选择客户"><FinanceCustomerMultiSelect v-model="filters.selectedClientIds" :options="customerChoices.clients" :loading="customerChoicesLoading" @change="search" /></el-form-item>
        <el-form-item label="选择子客户"><FinanceCustomerMultiSelect v-model="filters.selectedSubClientIds" :options="customerChoices.subClients" :loading="customerChoicesLoading" placeholder="选择当前筛选结果中的子客户（可多选）" @change="search" /></el-form-item>
        <el-form-item label="工作量统计"><el-checkbox v-model="filters.missingWordCount" @change="search">我司、客户统计均未填写</el-checkbox></el-form-item><el-form-item label="客户单价"><el-checkbox v-model="filters.missingUnitPrice" @change="search">未填写单价（固定收费除外）</el-checkbox></el-form-item><el-form-item label="总价"><el-select v-model="filters.missingTotal" clearable placeholder="全部" @change="search"><el-option label="不含税总价为空" value="excl" /><el-option label="含税总价为空" value="incl" /><el-option label="两种总价均为空" value="both" /><el-option label="任一种总价为空" value="either" /><el-option label="固定收费金额为空" value="fixed" /></el-select></el-form-item><CollapsibleHint><p class="finance-help">按母订单汇总结果筛选；零值视为已填写，预统计不视为我司或客户统计。</p></CollapsibleHint></AdvancedFilterPopover></el-form-item>
    </AppForm>
    <DraggableFormDialog ref="managerPicker" v-model="managerPickerVisible" title="客户经理筛选" append-to-body :class="['finance-manager-dialog',{'has-manager-select':managerDraftScope==='name'}]" width="min(560px, calc(100vw - 32px))" top="10vh" :close-on-click-modal="false">
      <FinanceManagerFilterFields v-model:scope="managerDraftScope" v-model:basis="managerDraftBasis"
        v-model:ids="managerDraftIds" :self-name="selfName" scope-key="translation.main" @options="cacheManagers" />
      <CollapsibleHint><p class="finance-help">点击“确定”应用筛选，取消或关闭保留原条件。</p></CollapsibleHint>
      <template #footer><el-button @click="cancelManagerPicker">取消</el-button><el-button type="primary" :disabled="!managerDraftValid" @click="applyManager">确定</el-button></template>
    </DraggableFormDialog>
    <p v-if="!statementClientView" class="finance-help">默认优先采用客户统计，客户未填时采用我司统计。单价保存后自动更新客户管理中对应的参考价。同步其他订单需另选范围并确认。清空单价不触发订单同步。工作量计价时父级汇总下级金额，固定收费采用登记的一口价。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false">
      <el-button link type="primary" :disabled="loading" @click="load()">重试</el-button>
    </el-alert>
    <p v-if="overviewRows && !error" class="finance-help" role="status">已显示项目基本信息，正在加载工作量、计价、付款状态和订单总数…</p>
    <p v-else-if="canWrite&&!statementClientView&&!overviewRows" class="finance-help">
      <span role="status">
        <template v-if="tableStatus.saving">正在保存… </template>
        <template v-if="tableStatus.pending">{{ tableStatus.pending }} 个订单待保存 </template>
        <template v-if="tableStatus.failed">{{ tableStatus.failed }} 个订单保存失败</template>
        <template v-if="!tableStatus.saving&&!tableStatus.pending&&!tableStatus.failed">{{ tableSaved ? '修改已保存' : '结束单元格编辑后，停止输入 3 秒自动保存' }}</template>
      </span>
      <el-button link type="primary" :disabled="!!tableStatus.saving" @click="saveTableNow">立即保存 (Ctrl+S)</el-button>
    </p>
    <el-alert v-if="tableError" type="error" :closable="false" :title="tableError"><el-button link type="primary" @click="tableEditing.flush()">重试保存</el-button><el-button link type="primary" :disabled="!!tableStatus.saving" @click="discardTableDrafts">放弃未保存内容并重新加载</el-button></el-alert>
    <div v-if="filters.clientOrderCount==='multiple'" class="finance-client-group-toolbar"><span>按当前筛选结果统计：{{total}} 个多订单客户，共 {{groupOrderTotal}} 个母订单；每页 10 个客户。</span><el-button link @click="collapseClientGroups(false)">全部展开</el-button><el-button link @click="collapseClientGroups(true)">全部收起</el-button></div>
    <AppForm :model="tableEditing.states" label-position="top" class="finance-sheet-form" data-auto-draft="off" @input.capture="tableSaved=false;tableEditing.activity()" @keydown.ctrl.s.prevent.stop="saveTableNow">
    <el-table v-loading="(loading&&!overviewRows)||editorLoading" ref="statementTableRef" @selection-change="onStatementSelection" @sort-change="sortFinanceRows" @expand-change="onStatementExpandChange" :data-native-table-scroll="statementClientView?true:undefined" :height="statementClientView?'min(440px, 50vh)':undefined" class="finance-project-table" :class="{'finance-project-table--order-controls':!statementClientView}" :data="tableRows" :span-method="clientGroupSpan" :row-class-name="({row})=>row._clientGroup?'finance-client-group-row':keepsSplitChildren(row)?'finance-order-split-row':''" row-key="id" border :default-expand-all="!statementClientView" :expand-row-keys="statementClientView?statementExpandedIds:undefined" scrollbar-always-on empty-text="暂无笔译项目">
      <OrderedTableColumns settings-key="translation-customer-finance" preserve-fixed>
      <el-table-column v-if="statementClientView" type="selection" :selectable="canSelectStatementProject" reserve-selection width="44" />
      <el-table-column type="index" :label="statementClientView?'序号 / 账期':'序号'" class-name="finance-order-index-cell" :fixed="fixedColumns.length?'left':false" :width="statementClientView?142:orderTree.width" :index="index => (page-1)*listPageSize+index+1">
        <template #default="{row,$index}">
          <div v-if="row._clientGroup" class="finance-client-group-header">
            <button type="button" class="finance-client-group-toggle" :aria-expanded="!row.collapsed" @click="toggleClientGroup(row.groupKey)">{{row.collapsed?'▶':'▼'}} {{row.clientName}}</button>
            <small>共 {{row.pageCount}} 页，{{row.orderTotal}} 条</small>
            <el-pagination v-if="!row.collapsed && row.orderTotal>0" small layout="sizes, prev, pager, next" :pager-count="5"
              :aria-label="`${row.clientName}订单分页`" :current-page="row.currentPage" v-model:page-size="clientOrderPageSize" :page-sizes="[10, 20, 50]" @size-change="clientOrderPages={}" :total="row.orderTotal"
              @update:current-page="changeClientOrderPage(row.groupKey,$event)" />
          </div>
          <div v-else class="finance-order-index" :style="orderTree.indents.get(row.id)">
            <span>{{filters.clientOrderCount==='multiple'||childPagination?displayIndexes.get(row.id):((page-1)*listPageSize+$index+1)}}</span>
            <div v-if="statementClientView" class="statement-order-period">
              <small>{{row.billingMonth || initialMonth}}{{row.settlementPeriodNumber ? ` · 第${row.settlementPeriodNumber}期` : ' · 整月'}}</small>
              <el-button v-if="canWrite && row.id===row.rootId" link type="primary" :loading="tableBillingPeriodLoading===row.id" @click.stop="openTableBillingPeriod(row)">调整账期</el-button>
              <small v-else-if="row.id!==row.rootId">随母订单</small>
            </div>
            <TableExpandButton v-if="!statementClientView && !keepsSplitChildren(row) && (row.childOrderCount || (row.hasChildren ?? !!row.children?.length))"
              :expanded="isOrderExpanded(row.id)" :count="row.childOrderCount"
              :expand-label="financeChildOrdersLabel(row,'展开')"
              :collapse-label="financeChildOrdersLabel(row,'收起')" @click="toggleOrderExpansion(row.id)" />
          </div>
        </template>
      </el-table-column>
      <el-table-column v-for="column in visibleColumns" :key="column.key" :label="column.label" show-sub-client :width="statementClientView && column.statementWidth || column.width" :fixed="fixedColumns.includes(column.key)?'left':false" :prop="column.key" :sortable="!statementClientView && ['clientShortName','clientManager'].includes(column.key) ? 'custom' : false">
        <template #header><div class="finance-column-heading"><ConfiguredColumnHeaderFilter v-if="headerFilterDefinitions[column.key] && !(requireStatementForSelection && column.key==='statementRequired')" :definition="headerFilterDefinitions[column.key]" :model-value="filters[column.key]" @update:model-value="filters[column.key]=$event" @change="search" @clear="search" /><span v-else>{{column.key==='statementRequired' && statementClientView ? '对账单' : column.label}}</span><button v-if="['orderNo','projectName'].includes(column.key)" type="button" class="finance-pin-toggle" :aria-label="`${fixedColumns.includes(column.key)?'取消固定':'固定'}${column.label}`" :title="`${fixedColumns.includes(column.key)?'取消固定':'固定'}${column.label}`" :aria-pressed="fixedColumns.includes(column.key)" @click.stop="toggleFixedColumn(column.key)">{{fixedColumns.includes(column.key)?'◆':'◇'}}</button></div></template>
        <template #default="{row}"><span v-if="row._clientGroup" />
          <template v-else-if="overviewRows">
            <span v-if="overviewFields.has(column.key)" class="finance-cell">{{cell(row,column.key)}}</span>
            <span v-else class="finance-pending">{{error?'待重试':'加载中…'}}</span>
          </template>
          <IncomingStatus v-else-if="column.key==='paymentStatus'" :row="row">{{cell(row,column.key)}}</IncomingStatus><span v-else-if="readOnlyPreview">{{cell(row,column.key)}}</span>
          <div v-else-if="specialSettlementView && ['totalPrice','totalInclTax'].includes(column.key)">
            {{cell(row,column.key)}}<OrderPriceDetails :order="row" :side="column.key==='totalPrice'?'excl':'incl'" />
          </div>
          <div v-else-if="column.key==='paymentMethod'" class="finance-statement-payment">
            <DeferredFinanceSelect v-if="canWrite && row.id===row.rootId && !specialSettlementView" :model-value="paymentMethodFor(row)" size="small"
              :defer-editor="progressive" :display-label="settlementModeLabels[paymentMethodFor(row)]"
              :disabled="savingTableDocuments.has(row.id)" :aria-label="`${row.orderNo} 结算模式`"
              @change="saveTablePaymentMethod(row,$event)">
              <el-option v-for="method in paymentMethods" :key="method.value" :value="method.value" :label="method.label"
                :disabled="settlementModeDisabled(row,method.value)" />
            </DeferredFinanceSelect>
            <span v-else>{{row.id!==row.rootId?'随母订单：':''}}{{settlementModeLabels[paymentMethodFor(row)]}}</span>
            <small v-if="row.subClientShortName">{{row.subClientShortName}} · {{row.subClientCode}}</small>
            <el-button v-if="isGroupedSettlement(paymentMethodFor(row)) && row.clientId" link type="primary"
              @click="openPaymentProjects(row,paymentMethodFor(row))">查看汇总项目</el-button>
            <small v-if="row.customerDocumentSources?.paymentMethod">来自客户管理</small>
            <el-button v-if="row.clientId&&row.id===row.rootId&&!specialSettlementView" link type="primary"
                @click="row.subClientId&&row.settlementParty!=='client' ? openSubClientSettings(row) : openCustomerFinanceSettings('settings',row.clientId)">客户结算设置</el-button>
          </div>
          <div v-else-if="column.key==='statementRequired'" class="finance-statement-payment">
            <div v-if="!statementClientView" class="finance-document-flag">
              <span>报价单：</span>
              <el-checkbox v-if="canWrite&&row.id===row.rootId" :model-value="row.quotationRequired"
                :disabled="savingTableDocuments.has(row.id)" :aria-label="`${row.orderNo} 是否需报价单`"
                @change="saveTableQuotationRequired(row,$event)">{{row.quotationRequired?'需':'无需'}}</el-checkbox>
              <span v-else>{{row.id!==row.rootId?'随母订单：':''}}{{row.quotationRequired?'需':'无需'}}</span>
            </div>
            <div class="finance-document-flag">
              <span v-if="!statementClientView">对账单：</span>
              <el-checkbox v-if="specialSettlementView" :model-value="true"
                :disabled="true" :aria-label="`${row.orderNo} 是否需对账单`"
                @change="changeSpecialSettlement(row,{statement_required:$event})">{{row.statementRequired?'需':'无需'}}</el-checkbox>
              <CustomerStatementRequiredToggle v-else :row="row" :allow-month-sync="!requireStatementForSelection" :prepare="tableEditing.flush" @saved="onTableStatementSaved(row,$event)" />
            </div>
            <div v-if="statementClientView" class="finance-statement-membership"><ProjectStatementStatus :value="row.statementStatus||[]" detailed empty-label="未入对账单" /><small v-if="!row.statementStatus?.length">{{row.settlementPeriodNumber?`第 ${row.settlementPeriodNumber} 期`:'未分账期'}}</small></div>
            <div v-if="specialSettlementView" class="finance-document-flag">
              <BillingTaxModeSelect size="small" :aria-label="`${row.orderNo} 计费口径`"
                :model-value="row.subClientId && row.settlementParty==='client' ? row.specialTaxMode : row.specialTaxModeOverride"
                :effective-mode="row.specialTaxMode"
                :disabled="!canWrite || savingTableDocuments.has(row.rootId) || !!(row.subClientId && row.settlementParty==='client')"
                @change="changeSpecialSettlement(row,{tax_mode:$event})" />
              <span>发票</span><el-select :model-value="row.invoiceRequired==null?'unknown':row.invoiceRequired?'yes':'no'" :disabled="!canWrite||savingTableDocuments.has(row.rootId)" @change="value=>changeSpecialSettlement(row,{invoice_required:value==='yes'})"><el-option label="需" value="yes" /><el-option label="无需" value="no" /><el-option v-if="row.invoiceRequired==null" label="待判断" value="unknown" disabled /></el-select>
            </div>
            <template v-if="!statementClientView">
              <div class="finance-document-flag finance-document-flag--invoice">
                <span>发票：</span>
                <DeferredFinanceSelect v-if="canWrite&&row.id===row.rootId" :model-value="(usesSubClientDocumentSettings(row)?row.subClientInvoiceRequired:row.invoiceRequirementOverride) ?? 'auto'" size="small"
                  :defer-editor="progressive" :display-label="invoiceRequirementLabel(row)"
                  :disabled="savingTableDocuments.has(row.id)" :aria-label="`${row.orderNo} 是否需发票`"
                  @change="saveTableInvoiceRequired(row,$event)">
                  <el-option label="需" :value="true" />
                  <el-option label="无需" :value="false" />
                  <el-option v-if="(usesSubClientDocumentSettings(row)?row.subClientInvoiceRequired:row.invoiceRequirementOverride)==null" :label="row.invoiceRequired==null?'待判断':row.invoiceRequired?'需（按计费口径）':'无需（按计费口径）'" value="auto" disabled />
                </DeferredFinanceSelect>
                <span v-else>{{row.invoiceRequired==null?'待判断':row.invoiceRequired?'需':'无需'}}</span>
              </div>
              <small v-if="row.customerDocumentSources?.quotationRequired||row.customerDocumentSources?.statementRequired||row.customerDocumentSources?.invoiceRequired">部分单据设置来自客户管理</small>
              <el-button v-if="row.clientId&&row.id===row.rootId" link type="primary" @click="openCustomerFinanceSettings('settings',row.clientId)">客户单据设置</el-button>
            </template>
          </div>
          <FinanceAmountCell :defer-editor="progressive" :client-id="row.clientId||clientId" v-else-if="column.key==='totalPrice'" :excl="pricingAmounts(row).totalsExclTax" :incl="pricingAmounts(row).totalsInclTax" :project="pricingAmounts(row).billingTotals"><template #default="{camelField}"><CustomerFinanceTableCell :defer-editor="progressive" :key="camelField" :field="camelField" :row="row" :state="tableEditing.stateFor(row)" :readonly="!canWrite" @commit="tableEditing.commit(row,$event)" @saved="onTablePriceSaved" /></template></FinanceAmountCell>
          <FinanceManagerRolesCell v-else-if="column.key==='clientManager'" :row="row"/><CustomerFinanceTableCell :defer-editor="progressive" v-else-if="!specialSettlementView&&tableFields.includes(column.key)&&(canWrite||['totalPrice','totalInclTax','explanation'].includes(column.key)||column.key==='unitPrice'&&row.priceAggregate)" :field="column.key" :row="row" :billing-editable="canWrite" :billing-loading="tableBillingPeriodLoading===row.id" @billing-period="openTableBillingPeriod(row)" @retry-certificate="retryCertificate" :state="tableEditing.stateFor(row)" :prepare="tableEditing.flush" :readonly="!canWrite || (!!row.fixedPricingFrom && !['totalPrice','totalInclTax','adjustedTotal'].includes(column.key))" @edit-order="openAggregateOrder(row.rootId,$event)" @saved="onTablePriceSaved" @commit="tableEditing.commit(row,$event)" />
          <FinanceOrderNumbers v-else-if="column.key==='orderNo'" :row="row" :visible-order-ids="visibleOrderIds" />
          <el-button v-else-if="column.key==='wordCount'" @click.stop="openWordCount(row, $event)" link type="primary" :aria-label="`${row.orderNo} 工作量统计`" :title="getWordCountSummary(row).title"><span>{{getWordCountSummary(row).primary}}</span><el-tag v-if="getWordCountSummary(row).extraCount" size="small" type="info" class="finance-word-count-extra">+{{getWordCountSummary(row).extraCount}}</el-tag><el-tag v-if="getWordCountSummary(row).sourceLabel" size="small" type="info">子订单累计</el-tag></el-button>
          <div v-else-if="column.key==='languagePair'" class="finance-language-directions">
            <span class="finance-direction-text" :title="certificateDirection(row.languagePair,isCertificateClient(row))">{{languageDirections(certificateDirection(row.languagePair,isCertificateClient(row)))[0]||'—'}}</span>
            <template v-if="languageDirections(certificateDirection(row.languagePair,isCertificateClient(row))).length>1">
              <small v-if="row.fixedPricingFrom" :title="certificateDirection(row.languagePair,isCertificateClient(row))">+{{languageDirections(certificateDirection(row.languagePair,isCertificateClient(row))).length-1}}</small>
              <el-popover v-else title="翻译方向" trigger="click" placement="bottom-start" :width="320" :persistent="false" popper-class="finance-price-settings-popper">
                <template #reference><el-button link type="primary" aria-label="查看全部翻译方向">+{{languageDirections(certificateDirection(row.languagePair,isCertificateClient(row))).length-1}}</el-button></template>
                <ul class="finance-direction-details"><li v-for="(direction,index) in languageDirections(certificateDirection(row.languagePair,isCertificateClient(row)))" :key="index">{{direction}}</li></ul>
              </el-popover>
            </template>
          </div>
          <div v-else-if="column.key==='unitPrice'"><div v-if="showCertificateField(row)">文件类型二级：<OrderCertificateField v-if="row.certificateReadState" :row="row" disabled @retry="retryCertificate"/><template v-else>{{row.certificateCategory||'—'}}</template></div><div v-for="(price,index) in row.prices||[]" :key="price.id||index" class="finance-language-price"><strong>{{certificateDirection(price.languagePair||row.languagePair,isCertificateClient(row))||'待选择语种方向'}}</strong><span class="finance-cell">{{taxPriceSummary(price.taxPrices,price.currency,price.unitSize+'计价单位',false,value=>formatFinanceUnitPrice(value,'translation','-',row.clientId||clientId))||'税口径未填写'}}</span><CustomerPriceFields :client-id="row.clientId||clientId" v-if="!price.taxPrices" readonly :amount="price.amount" :currency="price.currency" :unit-size="price.unitSize" :metric-type="price.metric" /></div><span v-if="row.pricingMode==='fixed'">固定收费（不涉及单价）</span><span v-else-if="!row.prices?.length">未设置单价</span><AdditionalFeesPopover v-if="!specialSettlementView && row.additionalFeeLines?.length" :row="row" disabled/></div><span v-else class="finance-cell">{{ cell(row,column.key) }}</span>
          <FinancePageSplitHint v-if="column.key==='orderNo'" :row="row" />
          <details v-if="column.key==='unitPrice' && row.priceDirectionMismatches?.length">
            <summary style="color:var(--el-color-danger)">{{row.priceDirectionMismatches.length}} 个子订单单价方向不一致</summary>
            <el-button v-for="no in row.priceDirectionMismatches" :key="no" link type="primary" @click="openMissingChild(row,no)">{{no}} · 打开核实</el-button>
          </details>
          <div v-if="missingOrders(row,column.key).length" class="finance-missing-orders">
            <el-popover :title="`未填${column.label}的子订单`" trigger="click" placement="bottom-start" :width="260" :persistent="false">
              <template #reference>
                <el-button link type="warning" :aria-label="`查看${column.label}缺填的子订单`">{{missingOrders(row,column.key).length}} 个未填</el-button>
              </template>
              <ul class="finance-missing-order-list">
                <li v-for="orderNo in missingOrders(row,column.key)" :key="orderNo"><el-button link type="primary" @click="openMissingChild(row,orderNo)">{{orderNo}} · 打开填写</el-button></li>
              </ul>
            </el-popover>
          </div>
        </template>
      </el-table-column>
      <el-table-column v-if="statementClientView&&!specialSettlementView" label="操作" width="90" align="center" fixed="right"><template #default="{row}"><el-button v-if="!row._clientGroup" link type="primary" @click="openStatementProjectInvoice(row)">发票</el-button></template></el-table-column>
      <el-table-column v-if="!statementClientView" label="操作" width="68" align="center" fixed="right">
        <template #default="{row}">
          <ProjectListRowActions v-if="!row._clientGroup && !overviewRows" :editable="false" :show-start-request="false"
            :extra-actions="financeRowActions(row)" @extra-command="handleFinanceRowAction(row,$event)" />
        </template>
      </el-table-column>
      </OrderedTableColumns>
    </el-table>

    </AppForm>
    <WordCountMatrixPopover v-if="wordCountTarget" :key="wordCountTarget.key"
      :anchor="wordCountTarget.anchor" :entity-type="wordCountTarget.type" :entity-id="wordCountTarget.id"
      :model-value="wordCountTarget.matrix" :bank-order="wordCountTarget.bankOrder"
      title="项目工作量统计" :read-only="wordCountTarget.readOnly" @dismiss="wordCountTarget=null" />
    <el-pagination v-show="!overviewRows" :disabled="editorLoading" :current-page="page" :page-size="listPageSize" :page-sizes="[10, 20, 50]" @update:page-size="changeTablePage(1,$event)" :total="total" layout="slot, sizes, prev, pager, next, jumper" @update:current-page="changeTablePage($event)"><span v-if="!statementClientView">{{appliedBillingMonth||'全部月份'}} · </span><span>{{filters.clientOrderCount==='multiple'?`共 ${total} 个客户（${groupOrderTotal} 个母订单）`:`共 ${total} 条`}}</span></el-pagination>
    <section v-if="statementClientView&&projectPreview" class="finance-project-preview">
      <h3>对账单预览</h3>
      <div v-for="preview in projectPreview.settlement_previews || [projectPreview]" :key="`${preview.sub_client_code||preview.client_code}:${preview.month}`">
        <p>客户编号：{{preview.client_code||'—'}}<template v-if="preview.sub_client_code">　子客户编号：{{preview.sub_client_code}}</template>（仅系统可见）</p>
        <CustomerStatementPaper :client-id="clientId" :statement="presentStatementPreview(preview)" />
      </div>
    </section>
    <SpecialSettlementPayment v-if="specialSettlementView&&!hideSpecialPayment" :client-id="String(clientId)" :month="initialMonth"
      :period-number="periodNumber" @saved="emit('special-payment-saved')" />
    <details v-if="!statementClientView && !embeddedProjects" class="client-subtotals" @toggle="toggleSubtotals">
      <summary>客户金额小计 <small>当前筛选条件下的全部匹配母订单；不重复累加下级订单</small></summary>
      <p v-if="subtotalError" role="alert">{{subtotalError}} <el-button link type="primary" @click="loadSubtotals">重试</el-button></p>
      <p v-else-if="subtotalOpen && progressive && !subtotalReady" role="status">{{error?'请先重试加载主表':'正在汇总当前筛选结果…'}}</p>
      <template v-else-if="subtotalOpen">
      <el-table :data="subtotalPageRows" border row-key="clientId" empty-text="暂无客户金额">
        <el-table-column prop="clientName" label="客户" min-width="180" />
        <el-table-column prop="projectCount" label="母订单数" width="110" />
        <el-table-column label="总价／项目计费金额" min-width="230"><template #default="{row}"><FinanceAmountCell :client-id="row.clientId||clientId" kind="subtotal" :excl="row.totalsExclTax" :incl="row.totalsInclTax" :project="row.billingTotals"/></template></el-table-column>
        <el-table-column label="统计情况" min-width="180">
          <template #default="{row}">{{row.incomplete?'部分订单缺少数量或单价，当前为已计算金额小计':'完整'}}</template>
        </el-table-column>
      </el-table>
      <el-pagination v-model:current-page="subtotalPage" v-model:page-size="subtotalPageSize" :page-sizes="[10, 20, 50]" @size-change="subtotalPage=1" :total="subtotals.length"
        aria-label="客户金额小计分页" layout="slot, sizes, prev, pager, next, jumper">
        <span>共 {{subtotalPageCount}} 页，{{subtotals.length}} 条</span>
      </el-pagination>
      </template>
    </details>
    <DraggableFormDialog :key="editor.id" v-model="editorVisible" price-opening-notice destroy-on-close help-scope="module" class="customer-finance-dialog" data-auto-draft="off" width="min(1280px, calc(100vw - 32px))" top="5vh" append-to-body :close-on-click-modal="false" :before-close="closeEditor" @opened="locateInvoiceRequirement" @closed="emit('editor-closed')">
      <template #header>
        <DialogFieldSearchHeader class="finance-editor-heading" ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="editorTitle" copyable-title :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch">
          <template #actions>
            <span class="finance-editor-meta">
              <span class="finance-editor-project-name">{{ editor.sourceFileName || editor.projectName || '-' }}</span>
              <span class="finance-editor-manager" @mousedown.stop>
                客户简称：<ClientManagementLink :value="editor.clientShortName || editor.clientName" :row="editor" show-sub-client />
              </span>
              <FinanceWindowManagers :rows="[editor]"/>
            </span>
            <ProjectBillingPeriods v-if="editor" :value="editor"/>
            <SubClientPeriodProjects v-if="editorVisible && editor.subClientId && editor.rootId && !localTarget"
              :project-id="editor.rootId" :period-key="`${editor.billingMonth}:${editor.settlementPeriodNumber ?? editor.billingPeriod?.number ?? ''}`" />
          </template>
        </DialogFieldSearchHeader>
        <div v-if="orderNavigation && !localTarget && financeModule === 'translation'" class="finance-sibling-actions" role="group" aria-label="子订单导航">
          <el-button size="small" :title="orderNavigation.previous?.orderNo" :disabled="orderNavigationDisabled || !orderNavigation.previous" @click="navigateOrder(-1)">‹ 上一个同级子订单</el-button>
          <el-button size="small" :title="orderNavigation.next?.orderNo" :disabled="orderNavigationDisabled || !orderNavigation.next" @click="navigateOrder(1)">下一个同级子订单 ›</el-button>
          <el-button size="small" :title="orderNavigation.parent.orderNo" :disabled="orderNavigationDisabled" @click="navigateOrder('parent')">返回上一级订单</el-button>
        </div>
      </template>
      <div ref="editorBody" v-loading="saving || editorLoading" :class="{'finance-invoice-review': invoiceReview}">
        <CustomerFinanceModuleTabs :key="editor.id" v-model="financeModule" module="translation" :client-id="editor.clientId"><template #translation>
        <AppForm ref="formRef" :model="editor" :rules="documentRules" label-position="top" :disabled="saving||!!editor.fixedPricingFrom" class="finance-pricing-form">
          <FinancePageSplitHint :row="editor" />
          <el-tabs :model-value="showMergedSettlement?'merged':'order'" :class="{'finance-settlement-tabs--single':!hasSettlementTab||settlementChild}"
            aria-label="订单结算信息" @update:model-value="settlementTab=$event">
          <el-tab-pane label="本订单情况" name="order">
          <div ref="orderSettlementBody">
          <div class="finance-order-config">
            <section class="finance-pricing-region" data-dialog-field-search-group>
              <FinanceSettingsDisclosure :title="regionTitle('结算模式')" :reset-key="`${editor.id}:${editorVisible}`">
              <el-radio-group :model-value="editor.paymentMethod" aria-label="结算模式" class="finance-payment-methods" @update:model-value="changeEditorSettlementMode">
                <div v-for="method in paymentMethods" :key="method.value" :data-dialog-field-search-label="method.label">
                  <el-radio :value="method.value" :disabled="settlementModeDisabled(editor,method.value)">{{method.label}}</el-radio>
                  <p class="finance-payment-method-hint">{{method.hint}}</p>
                </div>
              </el-radio-group>
              <div v-if="editor.clientId && editor.paymentMethod!=='sub_client'">
                <el-button link type="primary" @click="openCustomerFinanceSettings('settings')">{{editor.customerDocumentSources?.paymentMethod && !changedPaymentMethod()?'来自客户管理 → 财务信息 → 客户财务设置':'查看客户结算模式设置'}}</el-button>
                <el-tag v-if="editor.customerDocumentSources?.paymentMethod && !changedPaymentMethod()" size="small" type="info">已从客户管理带入</el-tag>
              </div>
                          <el-form-item label="账单月份">
                <div class="finance-billing-period">
                  <ReadonlyField :model-value="billingPeriodLabel(editor)" source="auto" />
                  <el-button v-if="canWrite && editor.rootId && editor.clientId && !localTarget" @click="billingPeriodVisible=true">调整账期</el-button>
                </div>
                <small>按母订单设置，适用于各级子订单。</small>
              </el-form-item>
            </FinanceSettingsDisclosure>
            <FinanceSettingsDisclosure class="finance-pricing-controls" :title="regionTitle('计价方式')" :reset-key="`${editor.id}:${editorVisible}`">
              <el-form-item data-dialog-field-search-label="计价方式">
                <el-radio-group aria-label="计价方式" :model-value="editor.priceAggregate ? 'aggregate' : editor.pricingMode" :disabled="pricingModeSwitching||!!editor.fixedPricingFrom" @update:model-value="changePricingMode">
                  <el-radio-button v-if="aggregatesOrderPrices(editor)" value="aggregate">子订单汇总</el-radio-button>
                  <el-radio-button v-else value="metric">工作量</el-radio-button>
                  <el-radio-button v-if="!isSplitSummary(editor)" value="fixed">固定收费</el-radio-button>
                </el-radio-group>
                <small v-if="editor.fixedPricingFrom">随上级订单 {{editor.fixedPricingFrom}} 固定收费</small>
              </el-form-item>
            </FinanceSettingsDisclosure>
            </section>

            <FinanceSettingsDisclosure class="finance-pricing-region" :title="regionTitle('客户结算设置')" :reset-key="`${editor.id}:${editorVisible}`">
              <TranslationFinanceSubject v-if="editor.rootId&&!localTarget&&editor.paymentMethod!=='special'" :project-id="String(editor.rootId)" :disabled="!canWrite||saving" />
              <TranslationDocumentRequirements :model-value="editor" :editable-invoice="true" :persist-statement="localTarget?undefined:saveEditorStatementRequirement"
                @customer-settings="usesSubClientDocumentSettings(editor)?openSubClientSettings(editor):openCustomerFinanceSettings('settings')"
                @update:model-value="updateEditorDocuments" @quotation="linkedQuotationVisible=true" @statement="openEditorStatement" @invoice="openEditorInvoice" />
              <SubClientFinancePreferences default-collapsed :reset-key="`${editor.id}:${editorVisible}`" v-if="editor.subClientId && !localTarget"
                :sub-client-id="editor.subClientId" :month="editor.billingMonth"
                :period="editor.settlementPeriodNumber ?? editor.billingPeriod?.number" :can-write="canWrite && !saving">
                <template #document-action="{kind}">
                  <el-button v-if="kind==='quotation' && editor.quotationRequired" link type="primary" @click="linkedQuotationVisible=true">打开报价单</el-button>
                  <el-button v-if="kind==='statement' && editor.statementRequired" link type="primary" @click="openEditorStatement">打开对账单</el-button>
                  <el-button v-if="kind==='invoice' && editor.invoiceRequired" link type="primary" @click="openEditorInvoice">开具</el-button>
                </template>
                <template #settings-link>
                  <div><el-button link type="primary" @click="openSubClientSettings(editor)">客户管理 · 子客户结算设置</el-button>
                    <CollapsibleHint><small class="finance-help">修改后自动同步</small></CollapsibleHint>
                  </div>
                </template>
              </SubClientFinancePreferences>

            </FinanceSettingsDisclosure>
          </div>

          <ParentChargeBreakdown v-if="editor.priceAggregate" :children="editor.children||[]" :billing="editor.billingTotals" saved/>
          <component v-if="reviewTitle || isSplitSource(editor) || showMotherBillingTotal"
            :is="reviewTitle ? FinanceSettingsDisclosure : 'section'"
            v-bind="reviewTitle ? {title:reviewTitle,resetKey:`${editor.id}:${editorVisible}`} : {}"
            class="finance-pricing-region" data-dialog-field-search-group>
            <div class="finance-document-review">
            <el-form-item v-if="showMotherBillingTotal" :label="motherBillingTotal.label">
              <ReadonlyField type="textarea" autosize :model-value="formatAmounts(motherBillingTotal.amounts,editor)" source="auto" />
            </el-form-item>
            <el-alert v-if="reviewApplicable || taxAmountPending" :type="orderReviewType" :closable="false">
              <template #title>{{orderReviewMessage}}</template>
              <div v-if="orderReviewIssues.length" class="finance-review-orders">
                <div v-for="{order, reason} in orderReviewIssues" :key="order.id">
                  <el-button v-if="canWrite && !order.fixedPricingFrom" link type="primary" :disabled="saving || editorLoading"
                    @click="openOrderPricing(order)">{{order.orderNo}}</el-button>
                  <span v-else>{{order.orderNo}}</span>
                  <span> · {{reason}}</span>
                </div>
              </div>
            </el-alert>

            <details v-if="reviewApplicable || editor.priceAggregate || isSplitSource(editor)" :key="editor.id" :open="!!reviewSnapshot.length">
              <summary>{{reviewApplicable ? '查看各级订单单据与价格' : '查看各级订单计价明细'}}</summary>
              <el-table :data="orderPricingReviewRows" row-key="id" size="small" border max-height="360"
                class="finance-order-pricing-review" aria-label="各级订单计价明细">
                <el-table-column prop="orderNo" label="订单号" min-width="160">
                  <template #default="{row}">{{row.orderNo}}<FinancePageSplitHint :row="row" /></template>
                </el-table-column>
                <template v-if="reviewApplicable">
                  <el-table-column v-for="column in reviewColumns" :key="column.key" :label="column.label" min-width="86">
                    <template #default="{row}">
                      <el-tag v-if="row[column.key]!==reviewRows[0]?.[column.key]" type="warning">{{documentRequirementLabel(row[column.key])}}</el-tag>
                      <span v-else>{{documentRequirementLabel(row[column.key])}}</span>
                    </template>
                  </el-table-column>
                </template>
                <el-table-column label="计费口径" min-width="120">
                  <template #default="{row}">
                    <el-tag v-if="reviewApplicable && row.tax!==reviewRows[0]?.tax" type="warning">{{billingTaxLabel(row.tax)}}</el-tag>
                    <span v-else>{{billingTaxLabel(row.tax)}}</span>
                  </template>
                </el-table-column>
                <el-table-column label="客户单价" min-width="200">
                  <template #default="{row}">
                    <span v-if="row.fixedPricingFrom">随上级收费</span>
                    <span v-else-if="row.pricingMode==='fixed'">固定收费</span>
                    <el-popover title="汇总单价" v-else-if="row.priceAggregate && row.prices?.length" trigger="click" :width="320">
                      <template #reference><el-button link type="primary">查看汇总单价</el-button></template>
                      <CustomerAggregatePrices :client-id="row.clientId||editor.clientId" :prices="row.prices" :can-edit="canWrite"
                        @edit-order="openAggregateOrder(editor.rootId,$event)" />
                    </el-popover>
                    <span v-else class="finance-pricing-review-unit">{{reviewUnitPrice(row)}}</span>
                  </template>
                </el-table-column>
                <el-table-column :label="serverDocumentReview?'拟保存总价／项目计费金额':'已保存总价／项目计费金额'" min-width="230"><template #default="{row}"><FinanceAmountCell :client-id="row.clientId||editor.clientId" tabs project-follows-basis :billing-basis="effectiveBillingTaxMode(row)" :reset-key="row.id" :excl="pricingAmounts(row).totalsExclTax" :incl="pricingAmounts(row).totalsInclTax" :project="pricingAmounts(row).billingTotals"/></template></el-table-column>
                <el-table-column label="操作" min-width="100">
                  <template #default="{row}">
                    <span v-if="row.id===editor.id">当前订单</span>
                    <el-button v-else-if="canWrite" link type="primary" @click="openAggregateOrder(editor.rootId,row.id)">打开订单</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </details>
            <template v-if="reviewSnapshot.length">
              <div v-if="editor.paymentMethod==='special' && reviewRows.some(row=>row.invoice!==reviewRows[0].invoice)" class="finance-document-review-actions">
                <span>统一母订单及各级子订单的发票需求</span>
                <el-button size="small" @click="setUnifiedInvoice(true)">统一为需发票</el-button>
                <el-button size="small" @click="setUnifiedInvoice(false)">统一为无需发票</el-button>
              </div>
              <el-form-item label="保留差异的理由" :error="reviewReasonError">
                <el-input ref="reviewReasonInput" v-model="editor.documentReviewReason" type="textarea" :rows="2" maxlength="2000" show-word-limit placeholder="如需保留差异，请说明原因" />
              </el-form-item>
            </template>
            </div>
          </component>
          <p v-if="localTarget" class="finance-help">本次财务填写随项目表单一起保存。</p>
          <strong v-if="editor.prices?.some(p=>p.needsPriceReview)" role="alert" style="color:var(--el-color-danger)">原单价待核实，请展开“单价与总价”，核实原价或直接修改。</strong>
          <strong v-else-if="editor.priceChangeNotice" style="color:var(--el-color-danger)">{{editor.priceChangeNotice}}</strong>
          <FinancePriceTotalPanel :reset-key="`${editor.id}:${editorVisible}`"><template #unit>          <WordCountDeadlineHint v-if="editorVisible && (editor.pricingMode!=='fixed' || editor.rootId)"
            kind="unit_price" :history-only="editor.pricingMode==='fixed' && editor.id===editor.rootId" :project-id="editor.rootId"
            :matrix="localPaymentParent?.wordCountMatrix || editor.wordCountMatrix"
            :received-at="localPaymentParent?.customerReceptionTime" :manager-id="localPaymentParent?.clientManagerId" :revision="editor.prices" />
          <template v-if="!editor.priceAggregate && !editor.fixedPricingFrom">
          <el-form-item v-if="showCertificateField(editor)" label="文件类型二级">
            <span v-if="localTarget || projectFormTarget">{{ [editor.certificateCategory,editor.certificate?.variant].filter(Boolean).join(' · ') || '请在项目工作量区域选择' }}</span>
            <template v-else>
              <OrderCertificateField :row="editor" :disabled="!canWrite || saving" />
              <small v-if="canWrite" class="finance-help">选择后立即保存到订单，自动匹配空白单价，保留已保存的金额。</small>
            </template>
          </el-form-item>
          <CustomerTranslationPriceEditor :certificate-order="editor" :certificate-client="isCertificateClient(editor)" :section-prefix="regionPrefix" compact-actions hide-calculation-summary v-if="editor.pricingMode!=='fixed'" v-model="editor.prices"  :project-subtypes="editor.projectSubtypes||[]" :language-pair="editor.languagePair" :matrix="editor.wordCountMatrix" :disabled="saving" :reference-prices="referencePrices"><template #before-prices="{row}">
            <template v-for="quote in [certificateQuote(editor,row)]" :key="row?.languagePair">
              <el-form-item v-if="quote" label="客户含税单价" class="finance-reference-item">
                <div class="finance-reference-content">
                  <strong>{{ quote.hint }}</strong>
                  <span v-if="row.certificateAuto && row.amount != null">已自动匹配 {{ formatFinanceUnitPrice(row.amount,'translation','-',editor) }} 元/{{ certificateUnit(row) }}</span>
                  <span v-else-if="quote.choices.length > 1">请先在文件类型二级下方选择流水版本</span>
                  <el-button v-for="rule in (quote.choices.length === 1 && !row.certificateAuto ? quote.choices : [])" :key="rule.key" :disabled="saving" plain type="primary"
                    @click="applyCertificateRate(row,rule)">采用{{ rule.variant }} {{ formatFinanceUnitPrice(rule.amount,'translation','-',editor) }} 元/{{ certificateUnit(rule) }}</el-button>
                </div>
              </el-form-item>
            </template>
            <el-form-item label="客户参考价" class="finance-reference-item">
              <div class="finance-reference-content">
                <CustomerRateStatus v-for="candidate in row?[row]:expectedOrderPrices([],editor.languagePair)" :key="candidate.languagePair"
                  :price="candidate" :matrix="editor.wordCountMatrix" :references="referencePrices"
                  :disabled="!editor.clientId||saving" @choose="adoptReference(candidate,$event)" />
                <el-button :disabled="!editor.clientId" :type="row?.referenceId?'success':undefined" :plain="!!row?.referenceId" @click="adoptReference(row)">{{hasCustomerRateConflict(row,referencePrices,editor.wordCountMatrix)?'比较并选择参考价':editor.subClientId?'选择子客户参考价':row?.referenceId?'重新选择客户参考价':'选择客户参考价'}}</el-button>
                <el-button v-if="editor.subClientId" @click="adoptReference(row, true)">选择客户参考价</el-button>
                <small v-if="editor.subClientId">默认采用子客户匹配单价。</small>
                <el-button v-if="row?.referenceId" link @click="stopUsingReference(row)">改用人工单价</el-button>
              </div>
            </el-form-item></template><template #price-actions="{row}">
          <div v-if="editor.pricingMode!=='fixed' && !certificateQuote(editor,row)" class="finance-sync-actions">
            <el-form-item label="同步单价">
              <div class="finance-order-sync-controls">
                <SyncSameMonthPrices v-if="editorVisible" :project-id="editor.rootId" :order-id="editor.id" :source-order-no="editor.orderNo" :hide-child-sync="isSplitSource(editor)"
                  :client-id="editor.clientId" :sub-client-id="editor.subClientId" :version="treeVersion" :month="editor.billingMonth"
                  :disabled="saving||!canSyncEditorPrices||!!localTarget" :prepare="prepareEditorSync" @synced="onSameMonthSynced" />
                <PublishTranslationOrderRates v-if="editor.clientId && !localTarget" :sub-client-id="editor.subClientId"
                  :prepare="prepareEditorRatePublish" :disabled="saving || editorLoading" @synced="onSameMonthSynced" />
              </div>
            </el-form-item>
          </div>
</template></CustomerTranslationPriceEditor>


</template><p v-else>单价按子订单汇总或随上级订单设置。</p><p v-if="editor.pricingMode==='fixed'&&!editor.priceAggregate">当前采用固定收费，在下方总价区域填写金额。</p></template><template #fees><AdditionalServicePrices :client-id="editor.clientId" v-model="editor.additionalFees" :matrix="editor.wordCountMatrix" :tax-basis="editor.billingTaxMode||editor.effectiveBillingTaxMode||'excl_tax'" :readonly="!canWrite||saving"/>
<AdditionalFeeSync v-if="editorVisible&&canWrite&&!localTarget&&!saving&&original" :key="editor.id+treeVersion" :row="editor" :version="treeVersion" :dirty="editorSignature()!==original" @synced="refreshAfterFeeSync"/>
</template><template #total><template v-if="!editor.priceAggregate&&!editor.fixedPricingFrom">          <section class="finance-settlement-section">
            <div class="finance-settlement-heading"><h4>{{regionTitle(editor.pricingMode==='fixed'?'固定收费':'总价与说明')}}</h4><BillingTaxModeField :model-value="editor.billingTaxMode" :order="editor" :disabled="saving || !!editor.fixedPricingFrom || (editor.subClientId && editor.settlementParty==='client')" @update:model-value="changeEditorBillingTax" /></div>
            <div class="finance-settlement-row" :class="{'finance-settlement-row--fixed':editor.pricingMode==='fixed'}">
            <FinanceAmountCell :client-id="editor.clientId" tabs project-follows-basis :billing-basis="effectiveBillingTaxMode(editor)" :reset-key="`${editor.id}:${editorVisible}`" :excl="Object.fromEntries(paymentDraftTotals(editor,calculatedTotals).filter(item=>item.key.startsWith('excl:')).map(item=>[item.currency,item.amount]))" :incl="Object.fromEntries(paymentDraftTotals(editor,calculatedTotals).filter(item=>item.key.startsWith('incl:')).map(item=>[item.currency,item.amount]))" :project="Object.fromEntries(paymentDraftTotals(editor,calculatedTotals).filter(item=>item.key.startsWith('billing:')).map(item=>[item.currency,item.amount]))"><template #default="{basis}"><div class="finance-settlement-grid" :class="{'finance-settlement-grid--fixed':editor.pricingMode==='fixed'}">
              <el-form-item v-if="editor.pricingMode==='fixed'" label="货币"><el-select v-model="editor.currency" :disabled="!!editor.fixedPricingFrom"><el-option v-for="currency in ['CNY','USD','HKD','EUR','GBP','JPY']" :key="currency" :value="currency" /></el-select></el-form-item>
              <el-form-item v-show="basis==='excl'" :label="projectTotalLabel('不含税')" prop="adjustedTotal" :rules="[{validator:(_rule,_value,callback)=>callback(!editor.fixedPricingFrom&&editor.pricingMode==='fixed'&&!isClearedFinanceForm(editor)&&!hasFixedFeeAmount(editor)&&editor.totalAdjustmentExcl==null&&editor.totalAdjustmentIncl==null?new Error('请填写不含税或含税固定收费'):undefined),trigger:'change'}]"><template #label><span class="finance-total-heading" :class="{'finance-total-heading--filled':hasTotalAmount('excl')}">{{projectTotalLabel('不含税')}}<small>{{editor.pricingMode==='fixed'?editor.currency:calculatedCurrency('excl')}}</small></span></template><div class="finance-total-line"><div v-if="editor.pricingMode!=='fixed'" class="finance-calculated-amount"><small>自动计算</small><ReadonlyField :class="{'finance-amount-filled':Object.keys(calculatedTotals.excl.totals).length>0}" :model-value="calculatedTotal('excl')" source="auto" /></div><div v-if="editor.pricingMode!=='fixed' && !localTarget"><small>折扣</small><OrderDiscountField :preview="orderDiscountPreview(editor,'excl',calculatedTotals.excl.totals)" v-model="editor.discountExcl" label="不含税折扣" :disabled="saving" /></div><div class="finance-adjusted-amount"><small v-if="editor.pricingMode!=='fixed'">调整后金额</small><FinanceNumberInput module="translation" :client-id="editor.clientId" v-model="editor.adjustedTotal" :class="{'finance-amount-filled':editor.adjustedTotal!=null&&editor.adjustedTotal!==''}" :disabled="!!editor.fixedPricingFrom || editor.pricingMode!=='fixed' && new Set((editor.prices||[]).map(row=>row.currency)).size>1" :min="0" :precision="2" :controls="false" :placeholder="editor.pricingMode==='fixed'?'请输入不含税固定收费':'选填'" /></div></div></el-form-item>
              <el-form-item v-show="basis==='incl'" :label="projectTotalLabel('含税')"><template #label><span class="finance-total-heading" :class="{'finance-total-heading--filled':hasTotalAmount('incl')}">{{projectTotalLabel('含税')}}<small>{{editor.pricingMode==='fixed'?editor.currency:calculatedCurrency('incl')}}</small></span></template><div class="finance-total-line"><div v-if="editor.pricingMode!=='fixed'" class="finance-calculated-amount"><small>自动计算</small><ReadonlyField :class="{'finance-amount-filled':Object.keys(calculatedTotals.incl.totals).length>0}" :model-value="calculatedTotal('incl')" source="auto" /></div><div v-if="editor.pricingMode!=='fixed' && !localTarget"><small>折扣</small><OrderDiscountField :preview="orderDiscountPreview(editor,'incl',calculatedTotals.incl.totals)" v-model="editor.discountIncl" label="含税折扣" :disabled="saving" /></div><div class="finance-adjusted-amount"><small v-if="editor.pricingMode!=='fixed'">调整后金额</small><FinanceNumberInput module="translation" :client-id="editor.clientId" v-model="editor.adjustedTotalInclTax" :disabled="!!editor.fixedPricingFrom" :class="{'finance-amount-filled':editor.adjustedTotalInclTax!=null&&editor.adjustedTotalInclTax!==''}" :min="0" :precision="2" :controls="false" :placeholder="editor.pricingMode==='fixed'?'请输入含税固定收费':'选填'" /></div></div></el-form-item>
<template v-if="editor.pricingMode==='fixed'&&!localTarget"><el-form-item label="折扣"><OrderDiscountField :preview="orderDiscountPreview(editor,basis)" :model-value="basis==='incl'?editor.discountIncl:editor.discountExcl" :label="basis==='incl'?'含税折扣':'不含税折扣'" :disabled="saving" @update:model-value="value=>{if(basis==='incl')editor.discountIncl=value;else editor.discountExcl=value}"/></el-form-item><el-form-item label="调整后金额"><FinanceNumberInput module="translation" :client-id="editor.clientId" :model-value="basis==='incl'?editor.totalAdjustmentIncl:editor.totalAdjustmentExcl" :disabled="saving" :min="0" :precision="2" :controls="false" placeholder="采用登记金额" @update:model-value="value=>{if(basis==='incl')editor.totalAdjustmentIncl=value;else editor.totalAdjustmentExcl=value}"/></el-form-item></template>
            </div>
            </template></FinanceAmountCell><div class="finance-notes-grid"><el-form-item label="内部说明"><el-input v-model="editor.explanation" type="textarea" :rows="2" maxlength="5000" show-word-limit /></el-form-item><el-form-item label="客户说明"><el-input v-model="editor.customerExplanation" type="textarea" :rows="2" maxlength="5000" show-word-limit /></el-form-item></div>
            </div>
          </section></template><CustomerFinanceAggregateSummary v-if="!localTarget && editor.priceAggregate"
            :order="editor" :disabled="saving || !canWrite"
            v-model:excl="editor.totalAdjustmentExcl" v-model:incl="editor.totalAdjustmentIncl"
            v-model:discount-excl="editor.discountExcl" v-model:discount-incl="editor.discountIncl" /></template></FinancePriceTotalPanel>
          <el-alert v-if="hasSettlementTab" class="finance-pricing-region" type="info" :closable="false">
            <template v-if="settlementChild">
              在{{settlementModeLabels[editor.paymentMethod]}}模式下，子订单不直接结算，请查看母订单的
              <el-button link type="primary" @click="openMotherSettlement">{{settlementModeLabels[editor.paymentMethod]}}</el-button>。
            </template>
            <template v-else>
              请在 <el-button link type="primary" @click="openMergedSettlementTab">{{settlementModeLabels[editor.paymentMethod]}}</el-button>
              查看结算情况和登记付款。
            </template>
          </el-alert>
          <el-alert v-else-if="independentSettlementChild" class="finance-pricing-region" type="info" :closable="false">
            在母子订单项目中，子订单不直接结算/付款，请在母订单号查看结算情况
            <el-button v-if="editor.rootId" link type="primary" @click="openMotherSettlement">{{editor.documentOrderNo || '打开母订单'}}</el-button>
          </el-alert>
          <el-alert v-if="paymentSummaryError" class="finance-pricing-region" :title="paymentSummaryError" type="warning" :closable="false">
            <el-button link @click="loadPaymentSummary">重新加载</el-button>
          </el-alert>
          <PaymentRegistrationFields :client-id="editor.clientId"
            v-if="!hasSettlementTab && !independentSettlementChild && !paymentSummaryLoading && !paymentSummaryError"
            :key="`${editor.id}:${editorVisible}`"
            class="finance-pricing-region"
            :section-prefix="isSplitSource(editor) ? '含拆页结算 · ' : regionPrefix"
            v-model="editor"
            :draft-totals="projectPaymentTotals"
            :project-id="editor.rootId"
            :match-orders="settlementChild ? [] : paymentMatchOrders(editor)"
            :match-label="isSplitSource(editor) ? '匹配原单及拆页子单金额' : '匹配子订单金额'"
            prefix="paymentConfirmation"
          >
            <template v-if="editor.paymentMethod==='special'" #plan-entry>
              <FinanceSettingsDisclosure title="特殊结算 · 付款计划" :reset-key="editor.rootId">
                <p>按特殊结算的实际结算金额设置付款计划。请先保存本订单的修改。</p>
                <el-button :disabled="!editor.rootId||saving||editorDirty" @click="handleFinanceRowAction(editor,'special')">打开特殊结算</el-button>
              </FinanceSettingsDisclosure>
            </template>
            <template #actions><el-button :disabled="!editor.rootId||saving" @click="openLinkedPayment">打开发票</el-button></template>
            <template v-if="!editor.rootId" #footer><CollapsibleHint><p class="finance-help">保存项目后可打开完整付款情况。</p></CollapsibleHint></template>
          </PaymentRegistrationFields>
          </div>
          </el-tab-pane>
          <el-tab-pane v-if="hasSettlementTab && !settlementChild" :label="settlementModeLabels[editor.paymentMethod]" name="merged" lazy>
        <section v-loading="paymentSummaryLoading" class="finance-pricing-region finance-order-summary" data-dialog-field-search-group>
            <h3 class="finance-pricing-region-title" data-dialog-field-search-group-title>{{ editor.paymentMethod==='sub_client'?'子客户·费用汇总':'多订单·费用汇总' }}</h3>
            <el-alert v-if="paymentSummaryError" :title="paymentSummaryError" type="warning" :closable="false">
              <el-button link @click="loadPaymentSummary">重新加载</el-button>
            </el-alert>
            <div v-if="!paymentSummaryError" class="finance-merged-totals">
              <el-alert v-if="paymentSummary?.pending" title="汇总金额待核对" type="warning" :closable="false">
                <MergedReviewPreview v-if="mergedAmountIssues.length" :items="mergedAmountIssues" v-slot="{visible}">
                  <ul class="finance-merged-issues">
                    <li v-for="issue in visible" :key="issue.order.id">
                      <el-button link type="primary" class="finance-amount-issue-link" :disabled="!!amountIssueTarget"
                        @click="openAmountIssue(issue.order)">{{ issue.order.orderNo }} · {{ issue.reasons.join('；') }}</el-button>
                    </li>
                  </ul>
                </MergedReviewPreview>
                <div v-else>{{ paymentSummary.message || '请打开下方订单核对汇总金额。' }}</div>
              </el-alert>
              <div class="finance-merged-summary-row">
                <div class="finance-settlement-grid finance-payment-totals">
                  <FinanceAmountCell :client-id="editor.clientId" project-label="应收金额" :excl="paymentSummary?.totalsExclTax" :incl="paymentSummary?.totalsInclTax" :project="paymentSummary?.billingTotals"/>
                </div>
                <div class="finance-merged-summary-actions">
                  <el-button :disabled="!editor.rootId || saving" @click="openLinkedPayment">打开发票</el-button>
                  <el-button :disabled="!editor.rootId || saving" @click="openEditorStatement">打开对账单窗口</el-button>
                </div>
              </div>
              <el-alert v-if="paymentSummaryDifferences.length" class="finance-calculation-hint" type="info" title="费用总价与含税总价存在差额" :closable="false" show-icon>
                <div v-for="difference in paymentSummaryDifferences" :key="difference.currency">
                  {{ difference.currency }}：费用总价比含税总价{{ difference.direction }} {{ formatFinanceGap(difference.amount,'translation',editor) }}
                </div>
                <div>费用总价按各订单所选的计费口径汇总，可作为全款登记的参考金额。</div>
              </el-alert>
              <div v-if="paymentSummary?.internalNotes?.length || paymentSummary?.customerNotes?.length" class="finance-settlement-grid finance-summary-notes">
                <el-form-item v-if="paymentSummary.internalNotes?.length" :label="`${paymentSummaryTitle}内部说明`"><ReadonlyField type="textarea" :autosize="{minRows:1,maxRows:5}" :model-value="paymentSummary.internalNotes.join('\n')" source="auto" /></el-form-item>
                <el-form-item v-if="paymentSummary.customerNotes?.length" :label="`${paymentSummaryTitle}客户说明`"><ReadonlyField type="textarea" :autosize="{minRows:1,maxRows:5}" :model-value="paymentSummary.customerNotes.join('\n')" source="auto" /></el-form-item>
              </div>
            </div>
            <el-alert v-if="!paymentSummaryError && !paymentSummaryLoading && (mergedReviewIssue || mergedReviewOrders.length > 1)"
              :type="mergedReviewIssue ? 'warning' : 'success'" :closable="false"
              :title="mergedReviewIssue ? '单据需求或计费口径待核对' : '参与合并结算的各订单，单据需求及计费口径一致。'">
              <MergedReviewPreview v-if="mergedReviewIssue" :items="mergedReviewIssues" v-slot="{visible}">
                <ul class="finance-merged-issues">
                  <li v-for="issue in visible" :key="issue.key">
                    <strong>{{ issue.label }}</strong>
                    <span v-for="group in issue.groups" :key="group.label"> · {{ group.label }}（<MergedReviewPreview
                      :items="group.orders" unit="个订单" v-slot="{visible: orders}">{{ orders.join('、') }}</MergedReviewPreview>）</span>
                  </li>
                </ul>
              </MergedReviewPreview>
            </el-alert>
            <el-alert v-if="mergedEditError" type="error" :title="mergedEditError" :closable="false" />
            <MergedOrderDetails v-if="!paymentSummaryError" :key="editor.id + editor.paymentMethod"
              :orders="mergedReviewRows" class="finance-merged-details" v-slot="{ rows: visibleOrders }">
              <small v-if="canWrite && !localTarget" class="finance-help">下拉选项更改后立即保存；汇总订单的计费口径随子订单更新。</small>
            <el-table :data="visibleOrders" row-key="id" border max-height="360"
              class="finance-merged-orders" aria-label="合并结算订单">
              <el-table-column prop="orderNo" label="订单号" min-width="145">
                <template #default="{row}">{{row.orderNo}}<FinancePageSplitHint :row="row" /></template>
              </el-table-column>
              <el-table-column prop="projectName" label="项目名称" min-width="165" show-overflow-tooltip />
              <el-table-column v-for="column in mergedReviewColumns" :key="column.key" :label="column.label"
                :min-width="column.key==='tax' ? 155 : 105">
                <template #default="{ row }">
                  <BillingTaxModeSelect v-if="column.key==='tax' && canEditMergedField(row,column)"
                    size="small" :model-value="row.billingTaxModeOverride" :effective-mode="row.tax"
                    :aria-label="`${row.orderNo} 计费口径`"
                    :class="{'finance-merged-difference':isMergedDifference(row,column)}"
                    :disabled="saving || paymentSummaryLoading" @change="saveMergedField(row,column,$event)" />
                  <el-select v-else-if="canEditMergedField(row,column)" size="small" :model-value="row[column.key]"
                    :placeholder="column.format(row[column.key])"
                    :aria-label="`${row.orderNo} ${column.label}`"
                    :class="{'finance-merged-difference':isMergedDifference(row,column)}"
                    :disabled="saving || paymentSummaryLoading"
                    @change="saveMergedField(row,column,$event)">
                    <el-option v-for="value in [true,false]" :key="String(value)"
                      :value="value" :label="column.format(value)" />
                  </el-select>
                  <template v-else>
                    <el-tag v-if="isMergedDifference(row,column)" type="warning">{{column.format(row[column.key])}}</el-tag>
                    <span v-else>{{column.format(row[column.key])}}</span>
                    <el-button v-if="column.key==='tax' && canWrite && !localTarget && !row.fixedPricingFrom &&
                      !row.priceAggregate && (mergedReviewIssue || row.tax==null)"
                      link type="primary" :disabled="saving" @click="openOrderPricing(row)">修改价格</el-button>
                  </template>
                </template>
              </el-table-column>
              <el-table-column label="总价／项目计费金额" min-width="230"><template #default="{row}"><FinanceAmountCell :client-id="row.clientId||editor.clientId" :excl="pricingAmounts(row).totalsExclTax" :incl="pricingAmounts(row).totalsInclTax" :project="pricingAmounts(row).billingTotals"/></template></el-table-column>
              <el-table-column label="付款状态" min-width="105"><template #default="{row}"><IncomingStatus v-if="row.id===row.rootId" :row="row">{{paymentStatusLabel(row)}}</IncomingStatus><template v-else>—</template></template></el-table-column>
              <el-table-column label="实收金额" min-width="130">
                <template #default="{row}">{{row.id!==row.rootId||row.paymentStatus==='unpaid'||row.paymentActualTotal==null?'—':row.paymentReceivedTotals?Object.entries(row.paymentReceivedTotals).map(([code,value])=>code+' '+formatFinanceAmount(value,'translation',2,'-','total',row.clientId||editor.clientId)).join(' / '):`${row.paymentCurrency} ${formatFinanceAmount(row.paymentActualTotal,'translation',2,'-','total',row.clientId||editor.clientId)}`}}</template>
              </el-table-column>
            </el-table>
            </MergedOrderDetails>
          </section>
          <PaymentRegistrationFields :client-id="editor.clientId"
            v-if="paymentSummary && !paymentSummaryLoading && !paymentSummaryError"
            :key="`${editor.id}:${editorVisible}`"
            class="finance-pricing-region"
            :section-prefix="editor.paymentMethod==='sub_client'?'子客户 · ':'多订单 · '"
            v-model="editor"
            :draft-totals="mergedSettlement ? paymentSummaryTotals : projectPaymentTotals"
            :summary-label="mergedSettlement ? '订单汇总' : undefined"
            :project-id="editor.rootId"
            :match-orders="mergedSettlement ? paymentSummary.orders : paymentMatchOrders(editor)"
            :match-label="mergedSettlement ? '匹配各订单金额' : isSplitSource(editor) ? '匹配原单及拆页子单金额' : '匹配子订单金额'"
            prefix="paymentConfirmation"
          >
          </PaymentRegistrationFields>
          </el-tab-pane>
          </el-tabs>
        </AppForm>

        <el-alert v-if="saveError" :title="saveError" type="error" :closable="false" />
        </template></CustomerFinanceModuleTabs>
      </div>
      <CustomerFinance v-if="amountIssueTarget" ref="amountIssueEditor" editor-only
        @editor-closed="amountIssueTarget=null" @saved="loadPaymentSummary(); emit('saved')" />
      <template #footer><el-button v-if="canWrite&&financeModule==='translation'&&!editor.fixedPricingFrom&&!showMergedSettlement" type="danger" plain :disabled="saving||editorLoading" @click="clearAllFinance">清空</el-button><el-button :disabled="saving" @click="closeEditor()">取消</el-button><el-button v-if="financeModule==='translation'" :type="editorDirty?'primary':'default'" :disabled="editorLoading" :loading="saving" @click="save()">保存</el-button></template>
    </DraggableFormDialog>
    <OrderBillingPeriodDialog v-if="editorVisible && billingPeriodVisible" :project-id="editor.rootId"
      :month="editor.billingMonth" :version="treeVersion" @close="billingPeriodVisible=false" @saved="onBillingPeriodSaved" />
    <OrderBillingPeriodDialog v-if="tableBillingPeriod" :project-id="tableBillingPeriod.projectId"
      :month="tableBillingPeriod.month" :version="tableBillingPeriod.version" @close="tableBillingPeriod=null" @saved="onTableBillingPeriodSaved" />
    <CustomerReferencePriceDialog v-if="editorVisible" ref="referencePickerRef" :client-id="editor.clientId" :sub-client-id="editor.subClientId" :client-name="editor.clientShortName" :prices="editor.prices" :matrix="editor.wordCountMatrix" :language-pair="editor.languagePair" :refresh-project="rebaseEditorAfterLibrary" />
    <SubOrderStructureDialog v-model="structureVisible" :project-id="structureProjectId" :selected-order-no="structureOrderNo" />
    <DraggableFormDialog v-model="historyVisible" append-to-body class="customer-finance-dialog" width="min(1000px, calc(100vw - 32px))" top="5vh" :title="`财务修改记录 · ${historyOrder?.orderNo||''}`"><TranslationFinanceHistory :client-id="historyOrder?.clientId||clientId" v-if="historyVisible&&historyOrder" :project-id="historyOrder.rootId" :order-id="historyOrder.id" /><template #footer><el-button @click="historyVisible=false">关闭</el-button></template></DraggableFormDialog>
    <SavedPriceSync ref="savedPriceSync" @synced="onSameMonthSynced" />
  </el-card>
</template>

<script setup>
import FinanceNumberInput from '@/components/common/FinanceNumberInput.vue'
import {orderDiscountPreview} from '@/utils/discountPreview'
import IncomingStatus from '@/components/common/IncomingStatus.vue'
import SectionToggleTitle from '@/components/common/SectionToggleTitle.vue'
import FinanceCustomerExclusion from '@/components/common/FinanceCustomerExclusion.vue'

import FinanceManagerFilterFields from '@/components/common/FinanceManagerFilterFields.vue'
import FinanceManagerControl from '@/components/common/FinanceManagerControl.vue'
import {financeManagerBasisLabel,incomingStatementQuery} from '@/utils/financeManagerSelection'
import FinancePriceTotalPanel from '@/components/common/FinancePriceTotalPanel.vue'
import FinanceSettingsDisclosure from '@/components/common/FinanceSettingsDisclosure.vue'
import FinanceWindowManagers from '@/components/common/FinanceWindowManagers.vue'
import {parseTranslationServiceContent} from '@/utils/translationServiceContent'
import FinanceAmountCell from '@/components/common/FinanceAmountCell.vue'
import DeferredFinanceSelect from '@/components/common/DeferredFinanceSelect.vue'
import MergedOrderDetails from '@/components/common/MergedOrderDetails.vue'
import MergedReviewPreview from '@/components/common/MergedReviewPreview.vue'
import FinanceManagerRolesCell from '@/components/common/FinanceManagerRolesCell.vue'
import {financeManagerRoleText} from '@/utils/financeManagerRoles'
import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'

import ProjectBillingPeriods from '@/components/common/ProjectBillingPeriods.vue'
import {formatFinanceAmount,formatFinanceUnitPrice} from '@/utils/financeAmountDisplay'
import {formatFinanceGap} from '@/utils/financeGap'
import { useFilterSession } from '@/composables/useFilterSession'


import AdditionalFeesPopover from '@/components/common/AdditionalFeesPopover.vue'
import AdditionalFeeSync from '@/components/common/AdditionalFeeSync.vue'
import AdditionalServicePrices from '@/components/common/AdditionalServicePrices.vue'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

const listPageSize=ref(10)
import { translationSettlementModeLabels as settlementModeLabels, translationSettlementMode as paymentMethodFor, isGroupedSettlement, settlementModeDisabled } from '@/utils/settlementModes'
import SubClientFinancePreferences from '@/components/common/SubClientFinancePreferences.vue'
import {connectInvoiceParties,invoicePartiesEvent,notifyInvoiceParties} from '@/api/invoiceParties'
import TranslationFinanceSubject from '@/components/common/TranslationFinanceSubject.vue'
import {useProjectStatusSync} from '@/composables/useProjectStatusSync'
import CustomerStatementPaper from '@/components/common/CustomerStatementPaper.vue'
import {useStatementDisplayOptions} from '@/composables/useStatementDisplayOptions'
import {statementPresentation} from '@/utils/statementPresentation'
import {statementPrecisionParams} from '@/utils/financeAmountDisplay'
import FinanceBillingFilters from '@/components/common/FinanceBillingFilters.vue'
import FinanceCustomerMultiSelect from '@/components/common/FinanceCustomerMultiSelect.vue'
import StatementPeriodSelect from '@/components/common/StatementPeriodSelect.vue'
import WordCountDeadlineHint from './components/WordCountDeadlineHint.vue'
import {previewStatementProjects,getStatementPreference} from '@/api/customerStatements'
import {clientManagementTarget} from '@/utils/clientManagementWindow'
import ClientManagementLink from '@/components/common/ClientManagementLink.vue'
import {serviceFeePayload} from '@/utils/additionalServiceFees'
import {calculateTaxOrderPriceTree} from '@/utils/translationQuantityBasis'
import CustomerFinanceModuleTabs from '@/components/common/CustomerFinanceModuleTabs.vue'
import SubClientPeriodProjects from '@/components/common/SubClientPeriodProjects.vue'
import PublishTranslationOrderRates from '@/components/common/PublishTranslationOrderRates.vue'
import FinanceInvoiceWorkspace from '@/components/common/FinanceInvoiceWorkspace.vue'
import ProjectPaymentDialog from '@/components/common/ProjectPaymentDialog.vue'
import ProjectInvoiceDialog from '@/components/common/ProjectInvoiceDialog.vue'
import FinanceOrderNumbers from './components/FinanceOrderNumbers.vue'
import CustomerFinanceTableCell from '@/components/common/CustomerFinanceTableCell.vue'
import {getProject} from '@/api/projects'
import BillingTaxModeField from '@/components/common/BillingTaxModeField.vue'
import BillingTaxModeSelect from '@/components/common/BillingTaxModeSelect.vue'
import {requestPricingModeSwitch} from '@/utils/pricingModeSwitch'
import {billingTaxLabel,effectiveBillingTaxMode,hasFixedFeeAmount} from '@/utils/billingTaxMode'
import {saveCustomerFinanceTable} from '@/api/translationCustomerFinance'
import ParentChargeBreakdown from '@/components/common/ParentChargeBreakdown.vue'
import {parentChargeChoice} from '@/utils/parentCharge'
import {useFinanceTableEditing} from '@/composables/useFinanceTableEditing'
import {createFinanceOrderViews} from '@/utils/financeOrderViews'
import {onPageInvalidated} from '@/utils/sharedPageReads'
import {onFinanceDirection} from '@/utils/financeDirectionSync'
import {financeDisplayIndexes,financeOrderPageRows,financeParentOrderRows,indexFinanceClientOrders,sliceFinanceClientOrders} from '@/utils/financeClientOrderPagination'
import TableExpandButton from '@/components/common/TableExpandButton.vue'
import WordCountMatrixPopover from '@/components/common/WordCountMatrixPopover.vue'
import { getWordCountMatrixListSummary } from '@/utils/wordCountMatrix'
import PaymentRegistrationFields from '@/components/common/PaymentRegistrationFields.vue'
import SpecialSettlementPayment from '@/components/common/SpecialSettlementPayment.vue'
import MonthlyPaymentProjectsDialog from '@/components/common/MonthlyPaymentProjectsDialog.vue'
import {paymentDetailsForm,paymentDetailsPayload,paymentDetailsSignature} from '@/utils/paymentDetails'
import {paymentStatusLabel,paymentStatusFilterOptions,paymentConfirmationForm,paymentConfirmationPayload,paymentChangeEvent,notifyPaymentChanged,connectPaymentSync} from '@/utils/paymentConfirmation'
import {paymentDraftTotals,settlementDraftTotals} from '@/utils/paymentDraftTotals'
import {paymentMatchOrders} from '@/utils/paymentOrderMatching'
import {aggregatesOrderPrices,isSplitSource,isSplitSummary,keepsSplitChildren,pricingAmounts} from '@/utils/financePageSplit'
import FinancePageSplitHint from '@/components/common/FinancePageSplitHint.vue'
import {clearFinanceForm,hasIncomingPayment,isClearedFinanceForm} from '@/utils/clearFinanceForm'
import CustomerQuotationDialog from '@/components/common/CustomerQuotationDialog.vue'
import TranslationDocumentRequirements from '@/components/common/TranslationDocumentRequirements.vue'
import {notifyStatementCustomerSync} from '@/utils/confirmStatementRequirement'
import {documentNotesForm,invoiceRequirement,documentConsistencyRows,documentConsistencySnapshot,documentRequirementLabel,usesSubClientDocumentSettings} from '@/utils/documentRequirements'
import CustomerStatementDialog from '@/components/common/CustomerStatementDialog.vue'
import {taxPriceForm,taxPriceSummary} from '@/utils/taxPrices'
import {copySavedValue} from '@/utils/savedDataMerge'
import { computed, onMounted, onBeforeUnmount, reactive, ref, shallowRef, watch, nextTick } from 'vue'
import { useManagerFilterDraft } from '@/composables/useManagerFilterDraft'
import { isBlankFilter } from '@/utils/listFieldFilters'
import { loadedStatementOrderIds } from '@/utils/statementLoadedSelection'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import ProjectListRowActions from '@/components/common/ProjectListRowActions.vue'
import SubOrderStructureDialog from './components/SubOrderStructureDialog.vue'
import { customerFinanceSort, getCustomerTranslationRates, getCustomerFinanceProject, getCustomerFinancePage, getFinancePaymentSummary, getFinanceRowFilterOptions, saveCustomerFinanceProject, setProjectStatementRequired, saveSpecialSettlement } from '@/api/translationCustomerFinance'
import { getProjectStatusLabel, getProjectStatusOptions } from '@/utils/projectStatus'
import { hasPermission } from '@/utils/permission'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { financeSaveError } from '@/utils/financeSaveError'
import { useTableColumns } from '@/composables/useTableColumns'
import OrderedTableColumns from '@/components/common/OrderedTableColumns.vue'
import ListFilterSelect from '@/components/common/ListFilterSelect.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import { revealFormTarget, scrollFormTarget } from '@/utils/formNavigation'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import AdvancedFilterPopover from '@/components/common/AdvancedFilterPopover.vue'
import CustomerPriceFields from './components/CustomerPriceFields.vue'
import CustomerTranslationPriceEditor from '@/components/common/CustomerTranslationPriceEditor.vue'
import TranslationFinanceHistory from '@/components/common/TranslationFinanceHistory.vue'
import {orderStatementMonth} from '@/utils/statementRequirementMonth'
import {customerStatementContext} from '@/utils/customerStatementContext'
import {financeOrderLevel} from '@/utils/financeOrderLevel'
import CustomerFinanceAggregateSummary from '@/components/common/CustomerFinanceAggregateSummary.vue'
import OrderDiscountField from '@/components/common/OrderDiscountField.vue'
import {totalAdjustmentDraft,totalAdjustmentPatchKeys} from '@/utils/financeTableDraft'
import CustomerAggregatePrices from '@/components/common/CustomerAggregatePrices.vue'
import CustomerStatementRequiredToggle from '@/components/common/CustomerStatementRequiredToggle.vue'
import ProjectStatementStatus from '@/components/common/ProjectStatementStatus.vue'
import CustomerReferencePriceDialog from '@/components/common/CustomerReferencePriceDialog.vue'
import CustomerRateStatus from '@/components/common/CustomerRateStatus.vue'
import OrderBillingPeriodDialog from '@/components/common/OrderBillingPeriodDialog.vue'
import {expectedOrderPrices,replaceMatchedReference,fillCustomerReferencePrice,customerPricesForDirections,hasCustomerRateConflict,preferredCustomerRates} from '@/utils/customerRateMatching'
import SyncSameMonthPrices from '@/components/common/SyncSameMonthPrices.vue'
import SavedPriceSync from '@/components/common/SavedPriceSync.vue'
import {basisLabel,calculateOrderPriceTree,resolveRateQuantity} from '@/utils/translationQuantityBasis'
import { certificateDirection, isCertificateClient } from '@/utils/translationCertificate'
import { applyOrderCertificate, onOrderCertificateSaved, readCertificateRows } from '@/utils/orderCertificateSync'
import { syncStatementCertificates } from '@/utils/statementCertificates'
import OrderCertificateField from '@/components/common/OrderCertificateField.vue'
import {certificateQuote, certificateUnit, applyCertificateRate, fillCertificatePrice, newCertificatePrices, showCertificateField} from '@/utils/certificatePricing'
import {syncedOrderDirection,newOrderRate,newCustomerRate,ratePayload,referenceDraft,defaultRateMetric} from '@/utils/customerTranslationRates'

const columns = [
  {key:'orderNo',label:'订单号',width:140,statementWidth:210},
  {key:'clientShortName',label:'客户简称',width:185},
  {key:'clientManager',label:'客户经理/项目登记经理',width:230},
  {key:'projectName',label:'项目名称',width:160,statementWidth:240},
  {key:'projectStatus',label:'项目状态',width:110},
  {key:'languagePair',label:'翻译方向',width:136},
  {key:'pricingMode',label:'计价方式',width:110},
  {key:'paymentMethod',label:'结算模式',width:170},
  {key:'statementRequired',label:'客户单据',width:148},
  {key:'billingMonth',label:'账单月份',width:96},
  {key:'unitPrice',label:'客户单价',width:160},
  {key:'wordCount',label:'工作量统计',width:140},
  {key:'totalPrice',label:'总价／项目计费金额',width:230},
  {key:'explanation',label:'内部/客户说明',width:150},
  {key:'paymentStatus',label:'付款状态',width:88},
]
const defaultColumnKeys=columns.map(item=>item.key)
const previousColumnKeys=defaultColumnKeys.filter(key=>!['clientManager','paymentMethod'].includes(key))
const {selectedKeys,isVisible,reset:resetColumns}=useTableColumns('translation-customer-finance',columns,defaultColumnKeys,{
  keyAliases:{totalInclTax:'totalPrice'},
  legacyDefaultKeys:[
    defaultColumnKeys.filter(key=>key!=='paymentMethod'),
    previousColumnKeys,
    previousColumnKeys.filter(key=>key!=='paymentStatus'),
    previousColumnKeys.filter(key=>!['statementRequired','paymentStatus'].includes(key)),
  ],
})
const tableFields=['pricingMode','billingMonth','unitPrice','totalPrice','totalInclTax','explanation']
const visibleColumns=computed(()=>columns.filter(item=>props.statementClientView?!['clientManager','languagePair','wordCount','billingMonth','paymentMethod'].includes(item.key):isVisible(item.key)))
const fixedStorageKey=`finance-fixed-columns:${localStorage.getItem('user_id')||localStorage.getItem('user_name')||'anonymous'}`
const fixedColumns=ref((()=>{try{return JSON.parse(localStorage.getItem(fixedStorageKey)||'[]').filter(key=>['orderNo','projectName'].includes(key))}catch{return []}})())
function toggleFixedColumn(key){fixedColumns.value=fixedColumns.value.includes(key)?fixedColumns.value.filter(value=>value!==key):[...fixedColumns.value,key];localStorage.setItem(fixedStorageKey,JSON.stringify(fixedColumns.value))}

const statuses=getProjectStatusOptions('translation'),canWrite=hasPermission('projects:write'),canWriteClients=hasPermission('clients:write')
const canSelectBankVariant = canWrite && hasPermission('project_files:read') && hasPermission('project_files:write')
const emit=defineEmits(['saved','editor-closed','document-requirements-saved','special-payment-saved','statement-selection-change','statement-preview-change'])
// 财务列表刷新可能移除当前行，统计任务和保存目标应独立于单元格的生命周期。
const wordCountTarget = shallowRef(null)
function openWordCount(row, event) {
  const rect = event.currentTarget.getBoundingClientRect()
  wordCountTarget.value = {
    key: Symbol(), anchor: { getBoundingClientRect: () => rect },
    type: row.id === row.rootId ? 'project' : 'suborder', id: row.id,
    matrix: row.wordCountMatrix || {},
    bankOrder: canSelectBankVariant && showCertificateField(row) ? row : null,
    readOnly: !canWrite || props.statementClientView || row.wordCountMatrixSource === 'suborder_aggregate',
  }
}
const props=defineProps({progressive:Boolean,statementRootFilter:Array,embeddedProjects:Boolean,hideSpecialPayment:Boolean,clientId:{type:[String,Number],default:''},subClientId:String,clientIds:{type:Array,default:()=>[]},statementPreview:Function,readOnlyPreview:Boolean,editorOnly:Boolean,clientScope:Boolean,collapsible:Boolean,statementClientView:Boolean,hideStatementPreview:Boolean,periodNumber:Number,settlementScope:String,requireStatementForSelection:Boolean,previewMode:String,previewMonths:Array,initialMonth:String,managerQuery:{type:Object,default:()=>({})}})
const statementTableRef=ref(),statementSelected=ref([]),projectPreview=ref(null),previewLoading=ref(false)
const statementDisplay=useStatementDisplayOptions('translation',()=>props.clientId)
const presentStatementPreview=statement=>({...statementPresentation(statement,statementDisplay.clientNameMode,statementDisplay.subClientDisplay),hidden_columns:statementDisplay.hiddenColumns,...statementPrecisionParams('translation',statementDisplay,props.clientId||statement.client_id)})
const specialSettlementView=computed(()=>props.statementClientView&&props.settlementScope==='special')
const financeCollapsed=ref(props.collapsible)
const isCollapsed=computed(()=>props.collapsible&&financeCollapsed.value)
async function toggleFinancePanel(){
  if(!isCollapsed.value&&!await tableEditing.flush())return
  financeCollapsed.value=!financeCollapsed.value
  if(!isCollapsed.value){
    await nextTick()
    statementTableRef.value?.doLayout()
  }else{
    advancedVisible.value=false
    managerPickerVisible.value=false
    resetSearch()
  }
}
function onStatementSelection(rows){const changed=JSON.stringify(statementSelected.value.map(row=>row.id))!==JSON.stringify(rows.map(row=>row.id));statementSelected.value=rows;if(changed&&!preservePreviewRefresh)projectPreview.value=null}
function canSelectStatementProject(row){return !row.fixedPricingFrom&&(!props.requireStatementForSelection||row.statementRequired===true)}
async function statementSelection({flush=true,signal}={}){
  if(flush&&!await tableEditing.flush())throw new Error('请先处理未保存的内容')
  if(statementSelected.value.length)return statementSelected.value.filter(canSelectStatementProject).map(row=>row.id)
  const requiredFilter = {settlement_scope:props.settlementScope,statement_required:props.requireStatementForSelection?true:undefined}
  const ids=new Set()
  const months=props.previewMonths?.length?props.previewMonths:[filters.month]
  for(const month of months){let skip=0;while(true){const data=await getCustomerFinancePage({...financeParams(),...requiredFilter,first_billing_months:true,period_number:undefined,billing_months:undefined,billing_month:month||undefined,skip,limit:100},{signal});for(const row of data.items||[])ids.add(row.id);skip+=100;if(skip>=data.total||!data.items?.length)break}}
  return [...ids]
}
async function previewProjects(){
  if(loading.value||previewLoading.value)return
  previewLoading.value=true
  projectPreview.value=null
  try{const order_ids=await statementSelection();const preview=props.statementPreview?await props.statementPreview(order_ids):await previewStatementProjects({period_number:props.periodNumber,settlement_scope:props.settlementScope,client_id:props.clientId,sub_client_id:props.subClientId,month:filters.month,months:props.previewMonths,mode:props.previewMode||'children',order_ids});projectPreview.value=preview;emit('statement-preview-change',{orderIds:[...order_ids]})}
  catch(e){ElMessage.error(getLocalizedErrorMessage(e,'对账单预览失败'))}
  finally{previewLoading.value=false}
}
const financeModule=ref('translation')
const financePaymentSource=`finance-editor-${Math.random().toString(36).slice(2)}`
const paymentContextId=ref('')
const paymentVisible=ref(false),quotationVisible=ref(false),statementVisible=ref(false),statementContext=ref(null)
const specialStatementVisible=ref(false),specialStatementContext=ref(null)
const invoiceVisible=ref(false),invoiceContext=ref({}),invoiceSpecial=ref(false)
const paymentScopeOrder=ref(null)
const structureVisible = ref(false)
const structureProjectId = ref('')
const structureOrderNo = ref('')

function openOrderStructure(row) {
  structureProjectId.value = row.rootId || row.id
  structureOrderNo.value = row.orderNo
  structureVisible.value = true
}

function financeRowActions(row){
  const structure = {command:'structure',label:'子订单结构'}
  if(paymentMethodFor(row)==='special')return [
    {command:'special',label:'特殊结算',disabled:!row.clientId},
    {command:'history',label:'修改记录'},structure,
  ]
  if(row.fixedPricingFrom)return [structure,{command:'history',label:'修改记录'}]
  const actions = [
    {command:'statement',label:'对账单',disabled:!row.clientId},
    {command:'invoice',label:'发票'},
    {command:'history',label:'修改记录'},
    structure,
  ]
  if(canWrite)actions.unshift({command:'price',label:'价格与付款'})
  return actions
}
function handleFinanceRowAction(row,command){
  if(command==='structure')return openOrderStructure(row)
  if(command==='history'){historyOrder.value=row;historyVisible.value=true;return}
  if(command==='special'){
    const context=customerStatementContext(row)
    if(!context){ElMessage.warning('请先确认客户及账单月份');return}
    return openSpecialStatement({...context,month:row.billingMonth||context.month,period:row.settlementPeriodNumber})
  }
  if(row.fixedPricingFrom)return
  if(command==='price')return openEditor(row)
  if(command==='statement')return openRowStatement(row)
  if(command==='invoice'){paymentScopeOrder.value=row;paymentVisible.value=true}
}
function openStatementProjectInvoice(row){
  invoiceSpecial.value=specialSettlementView.value||paymentMethodFor(row)==='special'
  invoiceContext.value={projectId:row.rootId||row.id,orderId:row.id,order:row,level:financeOrderLevel(row),preview:{orderNo:row.orderNo,clientName:row.clientShortName||row.clientName}}
  invoiceVisible.value=true
}
function openEditorInvoice(){
  const order=editor.value
  invoiceSpecial.value=paymentMethodFor(order)==='special'
  invoiceContext.value={
    projectId:order.rootId,orderId:localTarget.value?undefined:order.id,
    order:localTarget.value?undefined:order,level:financeOrderLevel(order),
    preview:{orderNo:order.orderNo,clientId:order.clientId,clientName:order.clientShortName,required:invoiceRequirement(order),totals:Object.fromEntries(settlementDraftTotals(order,calculatedTotals.value).filter(item=>item.key.startsWith('billing:')).map(item=>[item.currency,item.amount])),note:order.documentNotes?.invoice||''},
  }
  invoiceVisible.value=true
}
function onInvoiceSaved(result){if(editor.value.rootId===result.projectId&&editor.value.paymentVersion===result.previousPaymentVersion)editor.value.paymentVersion=result.paymentVersion;emit('saved');if(!props.editorOnly)void load()}
function openStandardStatement(context=null){
  specialStatementVisible.value=false
  statementContext.value=context
  statementVisible.value=true
}
function openSpecialStatement(context=null){
  statementVisible.value=false
  specialStatementContext.value=context
  specialStatementVisible.value=true
}
function openRowStatement(row){
  const context=customerStatementContext(row)
  if(!context){ElMessage.warning('请先确认客户及账单月份');return}
  openStandardStatement(context)
  if(row.statementRequired===false){
    ElMessage.warning(`${row.orderNo} 已标为「无需对账单」。如需纳入，请在客户项目的对账单列重新确认。`)
  }
}
function openInvoiceStatement(row){
  const context=customerStatementContext(row)
  if(!context){ElMessage.warning('请先确认客户及账单月份');return}
  const links=(row.statementStatus||[]).filter(board=>board.clientId===row.clientId&&board.months?.includes(context.month))
  const period=row.settlementPeriodNumber??row.billingPeriod?.number
  const samePeriod=links.filter(board=>board.periodNumber===period)
  const board=row.statementBoardId?(row.statementStatus||[]).find(item=>item.boardId===row.statementBoardId):samePeriod.length===1?samePeriod[0]:links.length===1?links[0]:null
  const target={...context,period:board?.periodNumber??period,boardId:board?.boardId||row.statementBoardId,rootIds:row.roots}
  if(row.fromIncoming)target.statementManagers={managerLabel:'不指定人（全部订单）',managerQuery:incomingStatementQuery(activeManagerQuery.value)}
  if(row.auditStatementMode==='special')openSpecialStatement(target);else openStandardStatement(target)
}
const filters=reactive({clientOrderCount:'',keyword:'',projectStatus:[],paymentStatus:'',statementRequired:[],paymentMethod:'',billingPeriod:undefined,pricingMode:'',client:'',subClient:'',selectedClientIds:[],selectedSubClientIds:[],month:props.initialMonth||'',manager:'',missingWordCount:false,missingUnitPrice:false,missingTotal:''}),rows=ref([]),subtotals=ref([]),page=ref(1),total=ref(0),loading=ref(false),error=ref(''),advancedVisible=ref(false)
useFilterSession("views/project/translation/CustomerFinance.vue", { page })

const statementBoardOptions=ref([])
const overviewRows=ref(null)
const overviewFields=new Set(['orderNo','projectName','projectStatus','clientShortName','languagePair'])
const subtotalOpen=ref(false),subtotalReady=ref(false),subtotalError=ref('')
let subtotalQuery=null,subtotalController=null
function toggleSubtotals(event){
  subtotalOpen.value=event.target.open
  if(subtotalOpen.value)void loadSubtotals()
  else subtotalController?.abort()
}
function resetSubtotals(){
  subtotalController?.abort()
  subtotalController=null
  subtotalQuery=null
  subtotalReady.value=false
  subtotalError.value=''
  subtotals.value=[]
}
async function loadSubtotals(){
  if(!props.progressive||!subtotalOpen.value||!subtotalQuery||subtotalReady.value||
      (subtotalController&&!subtotalController.signal.aborted))return
  const request=new AbortController()
  subtotalController=request
  subtotalError.value=''
  try{
    const result=await getCustomerFinancePage({...subtotalQuery,load_stage:'subtotals'},{signal:request.signal})
    if(request.signal.aborted||request!==subtotalController)return
    subtotals.value=result.clientSubtotals||[]
    subtotalReady.value=true
  }catch(e){
    if(!request.signal.aborted&&request===subtotalController)subtotalError.value=getLocalizedErrorMessage(e,'客户金额小计加载失败')
  }finally{
    if(subtotalController===request)subtotalController=null
  }
}
onBeforeUnmount(()=>subtotalController?.abort())
const subtotalPageSize = ref(10)
const subtotalPage = ref(1)
const subtotalPageCount = computed(() => Math.ceil(subtotals.value.length / subtotalPageSize.value))
const subtotalPageRows = computed(() => {
  const start = (subtotalPage.value - 1) * subtotalPageSize.value
  return subtotals.value.slice(start, start + subtotalPageSize.value)
})
watch(subtotalPageCount, count => {
  subtotalPage.value = Math.min(subtotalPage.value, Math.max(1, count))
})
const appliedBillingMonth=ref(filters.month)
const clientFilterOptions=ref([]),directionFilterOptions=ref([])
Object.assign(filters,{clientShortName:'',languagePair:''})
useFilterSession("views/project/translation/CustomerFinance.vue", { filters })
filters.selectedClientIds=Array.isArray(filters.selectedClientIds)?filters.selectedClientIds:[]
filters.selectedSubClientIds=Array.isArray(filters.selectedSubClientIds)?filters.selectedSubClientIds:[]
filters.billingPeriod=undefined

const headerFilterDefinitions={
  ...(!props.statementClientView?{
    clientShortName:{key:'clientShortName',label:'客户简称',type:'select',multiple:false,options:()=>clientFilterOptions.value},
    languagePair:{key:'languagePair',label:'翻译方向',type:'select',multiple:false,headerWidth:320,options:()=>directionFilterOptions.value},
  }:{}),
  paymentStatus:{key:'paymentStatus',label:'付款状态',type:'select',multiple:false,options:paymentStatusFilterOptions},
  statementRequired:{key:'statementRequired',label:props.statementClientView?'对账单':'客户单据',type:'select',allowEmpty:!props.statementClientView,options:()=>[
    {value:'required',label:'需对账单'},{value:'not_required',label:'无需对账单'},
    ...(props.statementClientView?[{value:'has_statement',label:'已入对账单'},{value:'no_statement',label:'未入对账单'},{value:'has_period',label:'已分账期'},{value:'no_period',label:'未分账期'}]:[]),
    ...(props.statementClientView?statementBoardOptions.value:[]),
    ...(!props.statementClientView?[
      {value:'invoice_required',label:'需发票'},{value:'invoice_not_required',label:'无需发票'},
      {value:'quotation_required',label:'需报价单'},{value:'quotation_not_required',label:'无需报价单'},
    ]:[]),
  ]},
  paymentMethod:{key:'paymentMethod',label:'结算模式',type:'select',multiple:false,applyOnChange:true,options:()=>paymentMethods},
  projectStatus:{key:'projectStatus',label:'项目状态',type:'select',options:statuses},
  pricingMode:{key:'pricingMode',label:'计价方式',type:'select',multiple:false,options:[{value:'metric',label:'工作量'},{value:'fixed',label:'固定收费'},{value:'aggregate',label:'子订单汇总'}]},
}
const tableSaved=ref(false)
const tableEditing=useFinanceTableEditing(result=>onTablePriceSaved(result,false),{
  debounce:true,
  afterBatch:async()=>{
    tableSaved.value=true
    await load({fromTable:true})
  }
})
const tableStatus=tableEditing.status
async function saveTableNow(){
  if(tableStatus.value.saving)return
  if(!await tableEditing.flush())ElMessage.warning('有单元格尚未保存，请检查提示')
}
function warnUnsavedTable(event){
  if(!tableEditing.hasChanges())return
  event.preventDefault()
  event.returnValue=''
}
onMounted(()=>window.addEventListener('beforeunload',warnUnsavedTable))
onBeforeUnmount(()=>{
  window.removeEventListener('beforeunload',warnUnsavedTable)
  tableEditing.dispose()
})
async function changeTablePage(nextPage,nextSize=listPageSize.value){
  if(!await tableEditing.flush())return
  page.value=nextPage
  listPageSize.value=nextSize
  await load({pageChanged:true})
}
// 保存同步也会原地替换订单或子订单，渲染新行前必须准备好单元格编辑状态。
function financeRowIdentities(items) {
  return items.map(row => [row, row.id, financeRowIdentities(row.children || [])])
}
watch(() => financeRowIdentities(rows.value), () => tableEditing.syncRows(rows.value), {flush:'sync'})
const clientGroups=ref([]),groupOrderTotal=ref(0),collapsedClients=ref([]),childPagination=ref(false)
const orderDisplayOffset = ref(0)
const orderViews=createFinanceOrderViews()
let directionTimer
const stopDirectionSync=props.editorOnly?null:onFinanceDirection(({id,languagePair})=>{
  orderViews.reset()
  const row=rows.value.map(root=>findFinanceOrder(root,id)).find(Boolean)?.order
  if(!row||row.languagePair===languagePair)return
  clearTimeout(directionTimer)
  directionTimer=setTimeout(()=>{
    if(tableEditing.hasChanges()||document.activeElement?.closest('.sheet-price')||editorVisible.value){
      ElMessage.warning('翻译方向已变更，当前输入已保留，请核对后重新加载。')
      return
    }
    void load({fromTable:true})
  },150)
})
onBeforeUnmount(()=>{stopDirectionSync?.();clearTimeout(directionTimer)})
const stopViewInvalidation=onPageInvalidated(orderViews.reset)
window.addEventListener('finance-page-invalidated',orderViews.reset)
document.addEventListener('visibilitychange',orderViews.reset)
onBeforeUnmount(()=>{
  stopViewInvalidation()
  window.removeEventListener('finance-page-invalidated',orderViews.reset)
  document.removeEventListener('visibilitychange',orderViews.reset)
  orderViews.reset()
})
const childOrdersExpanded=ref(false)
const orderExpansionOverrides=ref(new Set())
const isOrderExpanded=id=>childOrdersExpanded.value!==orderExpansionOverrides.value.has(id)
const financeChildOrdersLabel=(row,action)=>`${action} ${row.orderNo} 的子订单${row.childOrderCount ? `（${row.childOrderCount} 条）` : ''}`
const clientOrderPageSize=ref(10),clientOrderPages=ref({})
const clientOrderGroups=computed(()=>{
  const rootsByClient=new Map()
  for(const row of rows.value){
    const roots=rootsByClient.get(row.clientGroupKey)||[]
    roots.push(row)
    rootsByClient.set(row.clientGroupKey,roots)
  }
  return clientGroups.value.map(group=>{
    const roots=rootsByClient.get(group.key)||[]
    return {...group,...indexFinanceClientOrders(roots,isOrderExpanded)}
  })
})
const tableRows=computed(()=>{
  if(overviewRows.value)return overviewRows.value
  if(filters.clientOrderCount!=='multiple'){
    if(props.statementClientView)return rows.value
    return childPagination.value?financeOrderPageRows(rows.value):financeParentOrderRows(rows.value)
  }
  return clientOrderGroups.value.map(group=>{
    const orderTotal=group.total
    const pageCount=Math.ceil(orderTotal/clientOrderPageSize.value)
    const currentPage=Math.min(clientOrderPages.value[group.key]||1,pageCount||1)
    const collapsed=collapsedClients.value.includes(group.key)
    const displayOffset=(currentPage-1)*clientOrderPageSize.value
    const children=collapsed?[]:financeOrderPageRows(sliceFinanceClientOrders(group.orders,currentPage,clientOrderPageSize.value))
    return {id:'client-group:'+group.key,_clientGroup:true,groupKey:group.key,clientName:group.name,
      orderTotal,pageCount,currentPage,collapsed,displayOffset,children}
  })
})
const displayIndexes = computed(() => {
  if(filters.clientOrderCount!=='multiple') return financeDisplayIndexes(tableRows.value, orderDisplayOffset.value)
  const indexes = new Map()
  for(const group of tableRows.value) financeDisplayIndexes(group.children, group.displayOffset, indexes)
  return indexes
})
const statementExpandAll = ref(true)
const statementExpansionOverrides = ref(new Set())
const statementParentIds = computed(() => {
  const ids = {required:[],optional:[]}
  function visit(nodes) {
    for (const node of nodes) {
      if (!node.children?.length) continue
      if(keepsSplitChildren(node))ids.required.push(node.id)
      else ids.optional.push(node.id)
      visit(node.children)
    }
  }
  if (props.statementClientView) visit(tableRows.value)
  return ids
})
const statementExpandedIds = computed(() => [
  ...statementParentIds.value.required,
  ...statementParentIds.value.optional.filter(id => statementExpandAll.value !== statementExpansionOverrides.value.has(id)),
])
const visibleOrderIds = computed(() => {
  if (!props.statementClientView) return displayIndexes.value
  const expanded = new Set(statementExpandedIds.value)
  const visible = new Set()
  function visit(nodes) {
    for (const node of nodes) {
      visible.add(node.id)
      if (expanded.has(node.id)) visit(node.children || [])
    }
  }
  visit(tableRows.value)
  return visible
})
const hasOptionalExpanded = computed(() => statementExpandedIds.value.length > statementParentIds.value.required.length)
function toggleStatementChildren() {
  statementExpandAll.value = !hasOptionalExpanded.value
  statementExpansionOverrides.value.clear()
}
function onStatementExpandChange(row, expanded) {
  if (!props.statementClientView || typeof expanded !== 'boolean') return
  if(keepsSplitChildren(row)){
    if(!expanded)statementTableRef.value?.toggleRowExpansion(row,true)
    return
  }
  if (expanded === statementExpandAll.value) statementExpansionOverrides.value.delete(row.id)
  else statementExpansionOverrides.value.add(row.id)
}
const orderTree = computed(() => {
  const indents = new Map()
  let width = 64
  const step = 10
  function visit(rows, level = 0) {
    for (const row of rows) {
      if (row._clientGroup) {
        visit(row.children, level)
        continue
      }
      indents.set(row.id, { paddingInlineStart: `${step * level}px` })
      width = Math.max(width, 44 + step * level)
      if (row.children?.length) visit(row.children, level + 1)
    }
  }
  if (!props.statementClientView) visit(tableRows.value)
  return { indents, width }
})
async function changeClientOrderPage(key,nextPage){
  if(await tableEditing.flush())clientOrderPages.value={...clientOrderPages.value,[key]:nextPage}
}
function clientGroupSpan({row,columnIndex}){if(row._clientGroup)return columnIndex===0?[1,visibleColumns.value.length+2]:[0,0]}
async function toggleClientGroup(key){if(!await tableEditing.flush())return;collapsedClients.value=collapsedClients.value.includes(key)?collapsedClients.value.filter(value=>value!==key):[...collapsedClients.value,key]}
async function collapseClientGroups(collapse){if(!await tableEditing.flush())return;collapsedClients.value=collapse?clientGroups.value.map(group=>group.key):[]}

const tableError=computed(()=>[...tableEditing.states.values()].find(state=>state.error)?.error||'')
async function discardTableDrafts(){try{await ElMessageBox.confirm('放弃尚未保存的单元格内容并重新加载？','重新加载',{type:'warning'})}catch{return}if(tableStatus.value.saving)return;tableEditing.discard();await load({fromTable:true})}
const selfName=localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前用户'
const defaultManagerScope=()=>props.clientScope?'all':'self'
const managerPicker=ref()
const excludedCustomers=ref('')
const managerScope=ref(defaultManagerScope()),managerIds=ref([]),managerNames=ref({}),managerBasis=ref('customer')
useFilterSession('views/project/translation/CustomerFinance.vue', { managerScope, managerIds, managerNames, managerBasis, excludedCustomers })
function cacheManagers(people){managerNames.value={...managerNames.value,...Object.fromEntries(people.map(person=>[person.id,`${person.name}${person.username&&person.username!==person.name?`（${person.username}）`:''}`]))}}
const managerBasisSuffix=computed(()=>managerScope.value!=='all'?'｜'+financeManagerBasisLabel(managerBasis.value):'')
const managerLabel=computed(()=>managerBaseLabel.value+managerBasisSuffix.value)
const managerBaseLabel=computed(()=>managerScope.value==='self'?`本人（${selfName}）`:managerScope.value==='name'?`指定（${managerIds.value.length}人）：${managerIds.value.map(id=>managerNames.value[id]||'已选人员').join('、')}`:'不指定人（全部订单）')
const activeManagerQuery = computed(() => ({
  manager_ids: managerScope.value === 'name' ? managerIds.value : undefined,
  only_mine: managerScope.value === 'self',
  manager_basis:managerBasis.value,excluded_customers:excludedCustomers.value,
}))
const { managerDraftBasis, managerDraftValid, managerPickerVisible, managerDraftScope, managerDraftIds, resetManagerDraft, cancelManagerPicker, getManagerSelection } = useManagerFilterDraft(() => activeManagerQuery.value)
function applyManager(){
  const selection = getManagerSelection()
  if(!selection)return
  const { scope, ids } = selection
  if(scope!==managerScope.value||managerDraftBasis.value!==managerBasis.value||ids.length!==managerIds.value.length||ids.some(id=>!managerIds.value.includes(id)))clearRowFilters()
  managerScope.value=scope
  managerIds.value=ids
  managerBasis.value=managerDraftBasis.value
  resetManagerDraft()
  filters.manager=''
  search()
  managerPickerVisible.value=false
}
function clearRowFilters(){filters.clientShortName='';filters.languagePair=''}
watch(()=>JSON.stringify([filters.month,activeManagerQuery.value,props.clientId,props.clientIds]),async (_key,_prev,onCleanup)=>{
  if(props.editorOnly||props.statementClientView)return
  const month=filters.month,manager=activeManagerQuery.value,clientId=props.clientId,clientIds=props.clientIds
  const request=new AbortController()
  onCleanup(()=>request.abort())
  clientFilterOptions.value=[]
  directionFilterOptions.value=[]
  try{
    const data=await getFinanceRowFilterOptions({
      billing_month:month||undefined,client_id:clientId||undefined,
      client_ids:clientIds.length?clientIds:undefined,...manager,
    },request.signal)
    if(request.signal.aborted)return
    clientFilterOptions.value=data.clients.map(({id,name,code})=>({value:id,label:code?`${name}（${code}）`:name}))
    directionFilterOptions.value=data.directions.map(direction=>({value:direction,label:direction}))
  }catch(e){
    if(!request.signal.aborted)ElMessage.error(getLocalizedErrorMessage(e,'客户和翻译方向选项加载失败'))
  }
},{immediate:true})
const advancedCount=computed(()=>Number(isBlankFilter(filters.projectStatus)||filters.projectStatus.length>0)+Number(!!filters.client.trim())+Number(!!filters.subClient.trim())+Number(filters.missingWordCount)+Number(filters.missingUnitPrice)+Number(!!filters.missingTotal)+Number(filters.selectedClientIds.length>0)+Number(filters.selectedSubClientIds.length>0))
function clearAdvanced(){filters.selectedClientIds=[];filters.selectedSubClientIds=[];filters.projectStatus=[];filters.client='';filters.subClient='';filters.missingWordCount=false;filters.missingUnitPrice=false;filters.missingTotal='';search()}
let timer,controller,sequence=0,disposed=false
const financeSort=ref()
function documentFilterValue(required, notRequired){
  const selected=filters.statementRequired
  if(!Array.isArray(selected))return undefined
  return selected.includes(required)===selected.includes(notRequired)?undefined:selected.includes(required)
}
function financeParams(){
  const invoiceRequired=documentFilterValue('invoice_required','invoice_not_required')
  const value = key => isBlankFilter(filters[key]) ? undefined : filters[key] || undefined
  const clientIds=value('clientShortName')?[value('clientShortName')]:props.clientIds
  const blankFields=Object.keys(headerFilterDefinitions).filter(key=>isBlankFilter(filters[key]))
  const statementPresence=documentFilterValue('has_statement','no_statement')
  const statementPeriod=documentFilterValue('has_period','no_period')
  const statementFilters=Array.isArray(filters.statementRequired)?filters.statementRequired:[]
  return {
    period_number:props.periodNumber??(typeof filters.billingPeriod==='number'?filters.billingPeriod:undefined),
    unassigned_period:filters.billingPeriod==='unassigned'||undefined,
    settlement_scope:props.settlementScope,sub_client_id:props.subClientId,sort:financeSort.value,include_payment_status:true,
    blank_fields:blankFields.length?blankFields.map(key=>key.replace(/[A-Z]/g, letter=>`_${letter.toLowerCase()}`)):undefined,
    payment_status:value('paymentStatus'),statement_required:documentFilterValue('required','not_required'),
    statement_presence:statementPresence===undefined?undefined:statementPresence?'present':'absent',statement_period_state:statementPeriod===undefined?undefined:statementPeriod?'assigned':'unassigned',
    statement_board_ids:statementFilters.filter(value=>value.startsWith('board:')).map(value=>value.slice(6)),
    quotation_required:documentFilterValue('quotation_required','quotation_not_required'),
    invoice_required:invoiceRequired===undefined?undefined:invoiceRequired?'yes':'no',
    settlement_mode:value('paymentMethod'),pricing_mode:value('pricingMode'),
    client_order_count:filters.clientOrderCount||undefined,
    client_id:props.statementClientView?undefined:props.clientId||undefined,
    client_ids:props.statementClientView&&props.clientId?[props.clientId]:clientIds.length?clientIds:undefined,
    statement_root_filter:props.statementRootFilter,keyword:filters.keyword.trim()||undefined,project_statuses:filters.projectStatus.length?filters.projectStatus:undefined,
    filter_client_ids:filters.selectedClientIds.length?filters.selectedClientIds:undefined,sub_client_ids:filters.selectedSubClientIds.length?filters.selectedSubClientIds:undefined,
    client:filters.client.trim()||undefined,sub_client:filters.subClient.trim()||undefined,language_direction:value('languagePair'),
    billing_month:props.statementClientView&&Array.isArray(props.previewMonths)?undefined:filters.month||undefined,
    billing_months:props.statementClientView&&props.previewMonths?.length?[...new Set(props.previewMonths)].sort():undefined,
    first_billing_months:props.statementClientView||undefined,
    ...activeManagerQuery.value,...(props.statementClientView?props.managerQuery:{}),
    missing_word_count:filters.missingWordCount||undefined,missing_unit_price:filters.missingUnitPrice||undefined,
    missing_total:filters.missingTotal||undefined,
  }
}
const customerChoices=ref({clients:[],subClients:[]}),customerChoicesLoading=ref(false)
let customerChoicesRequest,customerChoicesSequence=0
watch(advancedVisible,async visible=>{
  if(!visible)return
  const sequence=++customerChoicesSequence
  customerChoicesRequest?.abort();const request=new AbortController();customerChoicesRequest=request
  customerChoicesLoading.value=true
  try{const data=await getCustomerFinancePage({...loadedSelectionQuery||financeParams(),customer_options:true},{signal:request.signal});if(sequence===customerChoicesSequence)customerChoices.value=data}
  catch(e){if(!request.signal.aborted)ElMessage.error(getLocalizedErrorMessage(e,'客户候选加载失败'))}
  finally{if(sequence===customerChoicesSequence)customerChoicesLoading.value=false}
})
onBeforeUnmount(()=>{customerChoicesSequence++;customerChoicesRequest?.abort()})
let financeLoadTask,loadedSelectionQuery=null
function certificateOrders(root) {
  const orders = [root]
  for (const order of orders) orders.push(...(order.children || []))
  return orders
}

// 旧版主表需要按母订单补读分类。仅合并本次未读的行，保留表内草稿及其他窗口刚保存的分类。
async function loadLegacyCertificates(root, signal) {
  const requestSequence = sequence
  const missing = certificateOrders(root).filter(row => showCertificateField(row) && !('certificateCategory' in row))
  if (!missing.length || signal.aborted) return
  for (const row of missing) row.certificateReadState = 'loading'
  let detail
  try {
    detail = await getCustomerFinanceProject(root.id, {signal})
  } catch {
    // 补读失败不阻断主表，下方把未读行标记为可重试。
  }
  if (signal.aborted || requestSequence !== sequence || disposed) return
  const sources = new Map(detail?.item?.id === root.id ? certificateOrders(detail.item).map(row => [row.id, row]) : [])
  for (const row of missing) {
    const source = sources.get(row.id)
    if (source && ('certificateCategory' in source || 'certificate' in source)) {
      if (!('certificateCategory' in row)) applyOrderCertificate(row, source)
      if (detail.referencePrices?.certificateRates) row.certificateRates ??= detail.referencePrices.certificateRates
    }
    if ('certificateCategory' in row) delete row.certificateReadState
    else row.certificateReadState = 'failed'
  }
}
function retryCertificate(rootId) {
  const root = rows.value.find(item => item.id === rootId)
  if (!root || loading.value || disposed || editorLoading.value) return
  const failed = certificateOrders(root).filter(row => row.certificateReadState === 'failed')
  if (!failed.length) return
  // 打开价格编辑器也会取消旧查询，关闭后仍可单独重试本组分类。
  if (!controller || controller.signal.aborted) controller = new AbortController()
  const { signal } = controller
  const reset = () => {
    for (const row of failed) if (row.certificateReadState === 'loading') row.certificateReadState = 'failed'
  }
  signal.addEventListener('abort', reset, { once:true })
  return loadLegacyCertificates(root, signal).finally(() => signal.removeEventListener('abort', reset))
}
async function load(options={}){
  const task=loadRows(options)
  financeLoadTask=task
  try{return await task}
  finally{if(financeLoadTask===task)financeLoadTask=null}
}
async function loadRows(options={}){
  // 项目页仅借用编辑弹窗。保存、付款同步等事件无需刷新隐藏的财务列表。
  if(props.editorOnly||editorLoading.value)return
  // 列表查询只读取数据；编辑草稿由各单元格自己的保存动作提交。
  const current=++sequence;controller?.abort();controller=new AbortController();if(!options?.fromTable)loading.value=true;error.value='';loadedSelectionQuery=null
  overviewRows.value=null
  try{
    const params=financeParams()
    const paginateChildren=(childOrdersExpanded.value||orderExpansionOverrides.value.size>0)&&!props.statementClientView&&filters.clientOrderCount!=='multiple'
    const signal = controller.signal
    const query={...params,paginate_children:paginateChildren,count_parent_orders:paginateChildren,
      expand_all_orders:paginateChildren?childOrdersExpanded.value:undefined,
      order_expansion_ids:paginateChildren?[...orderExpansionOverrides.value]:undefined,
      skip:(page.value-1)*listPageSize.value,limit:listPageSize.value}
    const view=props.progressive?orderViews.begin(query,!!options?.switchOrders,!!options?.pageChanged):null
    if(props.progressive&&!view.same)resetSubtotals()
    // 与详情并行，只预览可直接在 SQL 中确定的母单。详情先到或查询失效时丢弃预览。
    if(props.progressive&&!view.data&&!options?.fromTable&&!paginateChildren&&canPreviewParents(params)){
      void getCustomerFinancePage({...query,load_stage:'overview'},{signal}).then(result=>{
        if(current===sequence&&!signal.aborted&&loading.value&&result.items?.length)overviewRows.value=result.items
      }).catch(()=>{ /* 预览失败时仍以完整查询为准。 */ })
    }
    const data = view?.data ?? await readCertificateRows(async () => {
      const result=await getCustomerFinancePage(props.progressive?{...query,load_stage:'details'}:query,{signal})
      for (const root of result.items || []) {
        if (signal.aborted || current !== sequence) break
        const references=result.priceReferencesByScope?.[root.subClientId||root.clientId]
        if(references)for(const order of certificateOrders(root))order.priceReferences=references
        if (!isCertificateClient(root)) continue
        const rates = result.certificateRatesByClient?.[root.clientId]
        if (rates) for (const row of certificateOrders(root)) row.certificateRates = rates
        if (!('certificateCategory' in root)) await loadLegacyCertificates(root, signal)
      }
      return result
    })
    if(current===sequence && !signal.aborted){
      // 读取整页期间可能收到其他窗口刚保存的分类，优先使用已同步的值。
      for (const root of data.items || []) if (isCertificateClient(root)) {
        for (const row of certificateOrders(root)) if ('certificateCategory' in row) delete row.certificateReadState
      }
      view?.save(data)
      loadedSelectionQuery=JSON.parse(JSON.stringify(params))
      overviewRows.value=null
      appliedBillingMonth.value=params.billing_month||''
      childPagination.value=data.paginationUnit==='child_orders'
      orderDisplayOffset.value=data.displayOffset ?? 0
      rows.value=data.items||[];if(!view?.same)subtotals.value=data.clientSubtotals||[];total.value=data.total||0;clientGroups.value=data.clientGroups||[];groupOrderTotal.value=data.orderTotal||0
      if(props.progressive){
        subtotalQuery=JSON.parse(JSON.stringify(query))
        void loadSubtotals()
      }
      if(props.statementClientView&&rows.value.length){const options=new Map();for(const row of rows.value)for(const board of [...(row.customerStatements||[]),...(row.statementStatus||[])]){if(!board.boardId)continue;options.set(board.boardId,{value:'board:'+board.boardId,label:`${board.boardName} · ${(board.months||[]).join('、')}${board.periodNumber?` · 第 ${board.periodNumber} 期`:''}`})}statementBoardOptions.value=[...options.values()]}
    }
  }
  catch(e){if(current===sequence&&e.code!=='ERR_CANCELED')error.value=getLocalizedErrorMessage(e,'客户财务列表加载失败')}
  finally{if(current===sequence)loading.value=false}
}
function canPreviewParents(params){
  return !['blank_fields','payment_status','statement_required','statement_presence','statement_period_state',
    'statement_board_ids','quotation_required','invoice_required','settlement_mode','pricing_mode',
    'client_order_count','language_direction','period_number','unassigned_period','settlement_scope',
    'missing_word_count','missing_unit_price','missing_total'].some(key=>{
      const value=params[key]
      return Array.isArray(value)?value.length>0:value!=null
    })
}
function search(){if(props.statementClientView){statementTableRef.value?.clearSelection();projectPreview.value=null}clearTimeout(timer);page.value=1;subtotalPage.value=1;clientOrderPages.value={};void load()}
function toggleChildOrders(){return switchChildOrders()}
function toggleOrderExpansion(id){return switchChildOrders(id)}
async function switchChildOrders(id){
  if(loading.value||editorLoading.value||!await tableEditing.flush())return
  clearTimeout(timer)
  const all=id==null
  const overrides=orderExpansionOverrides.value
  if(all){
    childOrdersExpanded.value=!childOrdersExpanded.value
    overrides.clear()
    page.value=1
    clientOrderPages.value={}
  }else if(!overrides.delete(id))overrides.add(id)
  if(filters.clientOrderCount==='multiple'&&loadedSelectionQuery&&
     JSON.stringify(loadedSelectionQuery)===JSON.stringify(financeParams())&&rows.value.length&&
     (!all||props.progressive&&total.value<=listPageSize.value))return
  await load({switchOrders:true})
}
function sortFinanceRows(change){
  financeSort.value=customerFinanceSort(change)
  search()
}
function setBillingMonth(month){
  if((month||'')!==filters.month){
    if(typeof filters.billingPeriod==='number')filters.billingPeriod=undefined
    clearRowFilters()
  }
  filters.month=month||''
}
function queueSearch(){clearTimeout(timer);controller?.abort();sequence++;if(!filters.keyword.trim())search();else timer=setTimeout(search,400)}
function queueFilterSearch(value){clearTimeout(timer);controller?.abort();sequence++;if(!String(value||'').trim())search();else timer=setTimeout(search,400)}
function resetSearch(){excludedCustomers.value='';filters.selectedClientIds=[];filters.selectedSubClientIds=[];clearRowFilters();filters.clientOrderCount='';collapsedClients.value=[];filters.missingWordCount=false;filters.missingUnitPrice=false;filters.missingTotal='';filters.keyword='';filters.projectStatus=[];filters.paymentStatus='';filters.statementRequired=[];filters.paymentMethod='';filters.billingPeriod=undefined;filters.pricingMode='';filters.client='';filters.subClient='';filters.month=props.initialMonth||'';filters.manager='';managerBasis.value='customer';managerIds.value=[];managerScope.value=defaultManagerScope();resetManagerDraft();search()}
const formatAmounts=(values,client,kind='total')=>Object.entries(values||{}).map(([currency,value])=>`${currency} ${formatFinanceAmount(value,'translation',2,'-',kind,client)}`).join('\n')||'-'
const languageDirections=value=>String(value||'').split('；').map(direction=>direction.trim()).filter(Boolean)
function invoiceRequirementLabel(row){
  const value=usesSubClientDocumentSettings(row)?row.subClientInvoiceRequired:row.invoiceRequirementOverride
  if(value!=null)return value?'需':'无需'
  return row.invoiceRequired==null?'待判断':row.invoiceRequired?'需（按计费口径）':'无需（按计费口径）'
}
function cell(row,key){
  if(key==='clientManager')return financeManagerRoleText(row)
  if(key==='paymentStatus')return paymentStatusLabel(row)
  if(key==='pricingMode')return row.priceAggregate?'子订单汇总':row.pricingMode==='fixed'?'固定收费':'工作量'
  if(key==='projectName')return row.sourceFileName||row.projectName||'-'
  if(key==='projectStatus')return getProjectStatusLabel('translation',row.projectStatus)
  if(key==='wordCount')return getWordCountSummary(row).primary
  if(key==='totalInclTax')return formatAmounts(pricingAmounts(row).totalsInclTax,row.clientId||props.clientId)
  if(key==='totalPrice'||key==='adjustedTotal'){
    const amounts=pricingAmounts(row)
    const values=key==='totalPrice'?amounts.totalsExclTax:amounts.adjustedTotals
    return formatAmounts(values,row.clientId||props.clientId)+(amounts.incomplete?'\n待补录数量或单价':'')
  }
  return row[key]||'-'
}
const localTarget=ref(null),localPaymentParent=ref(null),linkedPaymentVisible=ref(false)
const projectFormTarget=ref(null),pendingFormFinance=new WeakMap()
const documentParent=ref(null),linkedQuotationVisible=ref(false)
const documentRules={statementRequired:[{required:true,type:'boolean',message:'请选择是否需对账单',trigger:'change'}]}
const paymentMethods=[
  {value:'individual',label:settlementModeLabels.individual,hint:'每个项目单独结算。'},
  {value:'monthly',label:settlementModeLabels.monthly,hint:'合并该客户及各子客户的同期项目，已单独指定其他结算模式的项目按各自设置结算。'},
  {value:'sub_client',label:settlementModeLabels.sub_client,hint:'同一子客户的同期订单一起结算，只有一笔时独立收款。'},
  {value:'special',label:settlementModeLabels.special,hint:'可分别设置各订单的计费口径与发票需求。'},
]
const savingTableDocuments=reactive(new Set())
const paymentProjectsContext=ref(null)
const paymentMethodSignatureIndex=21

function openPaymentProjects(row,type,summary=null) {
  paymentProjectsContext.value={
    type, clientId:row.clientId, clientName:row.subClientShortName||row.clientShortName, subClientId:row.subClientId,
    projectId:row.rootId || row.id, periodNumber:row.settlementPeriodNumber,
    month:customerStatementContext(row)?.month || summary?.month || filters.month || undefined,
    boardName:summary?.boardName, statementProjects:summary?.statementProjects,
  }
}

function updateEditorDocuments(next) {
  editor.value=next
}

async function showSettlementModeNotice(result){
 const notice=result?.settlementModeNotice
 if(!notice?.boards?.length)return
 const bills=notice.boards.map(board=>[board.number,board.name].filter(Boolean).join(' · ')).join('\n')
 await ElMessageBox.alert(`结算模式已切换。\n已生成的有效对账单：\n${bills}\n\n上述有效对账单未相应调整，需要重新生成对账单。`,'请重新生成对账单',{type:'warning',confirmButtonText:'知道了',customClass:'settlement-mode-change-message',closeOnClickModal:false,closeOnPressEscape:false})
}

async function saveTablePaymentMethod(row, method) {
  if (method===paymentMethodFor(row)) return
  return saveTableDocument(row,{payment_method:method},'paymentMethod','结算模式')
}

async function changeSpecialSettlement(row, fields) {
  if(!canWrite||savingTableDocuments.has(row.rootId))return
  savingTableDocuments.add(row.rootId)
  try {
    let applyToOrder=true
    if(row.id!==row.rootId||row.children?.length){
      try{
        await ElMessageBox.confirm('请选择调整范围。应用整单会覆盖母订单和各级子订单在此字段的设置。',
          '调整特殊结算',{confirmButtonText:'应用整单',cancelButtonText:'仅当前订单',distinguishCancelAndClose:true})
      }catch(action){
        if(action!=='cancel')return
        applyToOrder=false
      }
    }
    await saveSpecialSettlement(row.rootId,{order_id:row.id,apply_to_order:applyToOrder,...fields})
    notifyInvoiceParties({kind:'special-settlement',clientId:row.clientId,projectId:row.rootId})
    if(usesSubClientDocumentSettings(row) && fields.statement_required!==undefined){
      notifyInvoiceParties({kind:'sub-client-finance',clientId:row.clientId,subClientId:row.subClientId})
    }
    projectPreview.value=null
    await load()
    window.dispatchEvent(new CustomEvent('translation-statements-changed'))
  }catch(error){
    ElMessage.error(getLocalizedErrorMessage(error,'特殊结算设置保存失败'))
  }finally{
    savingTableDocuments.delete(row.rootId)
  }
}

function saveTableQuotationRequired(row, required) {
  if (required===row.quotationRequired)return
  return saveTableDocument(row,{quotation_required:required},'quotationRequired','报价单需求')
}

function saveTableInvoiceRequired(row, required) {
  const field=usesSubClientDocumentSettings(row)?'subClientInvoiceRequired':'invoiceRequirementOverride'
  if(typeof required!=='boolean'||required===row[field])return
  return saveTableDocument(row,{invoice_required:required},field,'发票需求')
}

async function saveTableDocument(row, patch, field, label) {
  if (!canWrite || savingTableDocuments.has(row.id)) return
  savingTableDocuments.add(row.id)
  try {
    if (!await tableEditing.flush()) {
      ElMessage.warning('有单元格尚未保存，请先处理提示')
      return
    }
    const current=await getCustomerFinanceProject(row.id)
    if (current.item[field] !== row[field]) {
      await load({fromTable:true})
      ElMessage.warning(`${label}已更新，请核对后重试`)
      return
    }
    const saved=await saveCustomerFinanceProject(row.id,{
      version:current.version,order_id:row.id,documents_only:true,...patch,
    })
    syncSavedFinanceRows(saved.item)
    if(usesSubClientDocumentSettings(saved.item) && (patch.quotation_required!==undefined || patch.invoice_required!==undefined)){
      notifyInvoiceParties({kind:'sub-client-finance',clientId:saved.item.clientId,subClientId:saved.item.subClientId})
    }
    const financeFields=[['invoiceRequirementOverride','subClientInvoiceRequired'].includes(field)?'invoiceRequired':field]
    window.dispatchEvent(new CustomEvent('translation-statements-changed',{
      detail:{projectId:row.id,financeItem:saved.item,financeFields},
    }))
    notifyCustomerFinanceHistory(row.clientId)
    emit('saved',saved.item)
    await showSettlementModeNotice(saved)
    return saved.item
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error,`${label}保存失败`))
  } finally {
    savingTableDocuments.delete(row.id)
  }
}
const editorDocumentProject=computed(()=>({...editor.value,id:editor.value.rootId,orderNo:editor.value.documentOrderNo||editor.value.orderNo,clientShortName:editor.value.documentClientShortName||editor.value.clientShortName}))
function openEditorStatement(){
  const context=customerStatementContext(editorDocumentProject.value)
  if(!context)return ElMessage.warning('请先选择或保存客户，并确认订单号所属月份')
  openStandardStatement(context)
}
function documentDraft(root,order=root){
  const special=paymentMethodFor(root)==='special'
  return {quotationRequired:!!root.quotationRequired,invoiceRequirementOverride:usesSubClientDocumentSettings(root)?root.subClientInvoiceRequired:special?order.invoiceRequirementOverride:undefined,
    statementRequired:(special?order.statementRequired:root.statementRequired)!==false,
    statementUpdatedAt:root.updatedAt,quotationDraft:copySavedValue(root.quotationDraft||null),
    statementRequiredDirty:false,quotationDraftDirty:false,documentNotes:documentNotesForm(root.documentNotes),
    documentNotesDirty:false,documentOrderNo:root.orderNo,documentClientShortName:root.clientShortName,
    clientManager:root.clientManager,clientPrimaryManagerNames:root.clientPrimaryManagerNames||[],subClientShortName:root.subClientShortName,subClientName:root.subClientName,
    settlementParty:root.settlementParty,documentSubClientId:root.documentSubClientId,settlementPeriodNumber:root.settlementPeriodNumber,
    paymentMethod:paymentMethodFor(root),customerDocumentDefaults:root.customerDocumentDefaults||{},
    customerDocumentSources:root.customerDocumentSources||{},customerPreferenceRevision:root.customerPreferenceRevision}
}
function openCustomerFinanceSettings(financeSection,clientId=editor.value.clientId){
  if(clientId)clientManagementTarget.value={client_id:clientId,...(canWriteClients?{financeSection}:{})}
}
function openSubClientSettings(row){
  clientManagementTarget.value={client_id:row.clientId,sub_client_id:row.subClientId,financeSection:'settings'}
}
function onTableStatementSaved(row,result){
  notifyCustomerFinanceHistory(row.clientId)
  emit('saved',result)
}
function notifyCustomerFinanceHistory(clientId){
  if(clientId){window.dispatchEvent(new CustomEvent('customer-order-finance-saved',{detail:{clientId:String(clientId)}}));notifyInvoiceParties({kind:'translation-finance',clientId:String(clientId)})}
}
async function saveEditorStatementRequirement(value,confirmation){
  if(saving.value)return
  saving.value=true
  const draft=editor.value
  const baseline=JSON.parse(original.value)
  try{
    const saved=await setProjectStatementRequired(draft.rootId,{
      statement_required:value,
      expected_statement_required:baseline[11],
      expected_updated_at:draft.statementUpdatedAt||null,
      statement_sync:confirmation.scope,
      statement_customer_sync:confirmation.customerScope,
    })
    editor.value.statementRequired=saved.statementRequired
    editor.value.statementRequiredDirty=false
    editor.value.statementSync=null
    editor.value.statementCustomerSync=null
    editor.value.statementUpdatedAt=saved.updatedAt
    baseline[11]=saved.statementRequired
    baseline[paymentMethodSignatureIndex]=paymentMethodFor({...draft,...saved})
    original.value=JSON.stringify(baseline)
    if(documentParent.value?.id===draft.rootId){
      documentParent.value.statementRequired=saved.statementRequired
      documentParent.value.paymentMethod=baseline[paymentMethodSignatureIndex]
    }
    window.dispatchEvent(new CustomEvent('translation-statements-changed',{
      detail:{projectId:draft.rootId,syncScope:confirmation.scope||confirmation.customerScope},
    }))
    if(usesSubClientDocumentSettings(draft))notifyInvoiceParties({kind:'sub-client-finance',clientId:draft.clientId,subClientId:draft.subClientId})
    notifyStatementCustomerSync(confirmation.customerScope)
    notifyCustomerFinanceHistory(draft.clientId)
    await rebaseEditorAfterLibrary().catch(error=>{
      saveError.value=getLocalizedErrorMessage(error,'对账单需求已保存，请重新打开价格与付款读取最新数据')
    })
    emit('saved',saved)
    ElMessage.success(confirmation.customerScope?'已保存并同步客户管理':'是否需对账单已保存')
  }finally{
    saving.value=false
  }
}
function changedPaymentMethod(){
  const previous=JSON.parse(original.value||'[]')[paymentMethodSignatureIndex]
  return editor.value.paymentMethod!==previous?editor.value.paymentMethod:undefined
}
function changeEditorSettlementMode(mode){
  const order=editor.value
  order.paymentMethod=mode
}
function statementPayload(){
  const draft=editor.value
  if(!draft.statementRequiredDirty)return {}
  return {statement_required:draft.statementRequired,statement_sync:draft.statementSync,statement_customer_sync:draft.statementCustomerSync}
}
const changedCustomerDocuments=computed(()=>{
  if(!original.value)return []
  const baseline=JSON.parse(original.value)
  return [
    editor.value.quotationRequired!==baseline[10]&&'quotationRequired',
    editor.value.statementRequired!==baseline[11]&&'statementRequired',
    (editor.value.invoiceRequirementOverride??null)!==baseline[22]&&'invoiceRequired',
  ].filter(Boolean)
})
const documentRequirementsChanged=computed(()=>changedCustomerDocuments.value.some(field=>field!=='statementRequired'))
function documentPayload(){
  const draft=editor.value
  const baseline=JSON.parse(original.value||'[]')
  return {quotation_required:draft.quotationRequired!==baseline[10]?draft.quotationRequired:undefined,
    invoice_required: (draft.invoiceRequirementOverride??null)!==baseline[22]?draft.invoiceRequirementOverride:undefined,
    ...statementPayload(),quotation_draft:draft.quotationDraftDirty?draft.quotationDraft:undefined,
    document_notes:draft.documentNotesDirty?draft.documentNotes:undefined,documents_only:!!(draft.priceAggregate||draft.fixedPricingFrom)}
}
function applyDocumentDraft(persisted){
  const parent=documentParent.value||localPaymentParent.value
  const value={id:editor.value.rootId,quotationRequired:editor.value.quotationRequired,statementRequired:editor.value.statementRequired,statementRequiredChanged:!settlementChild.value&&editor.value.statementRequiredDirty,quotationDraft:editor.value.quotationDraft,quotationDraftChanged:editor.value.quotationDraftDirty,documentNotes:documentNotesForm(editor.value.documentNotes),documentNotesChanged:editor.value.documentNotesDirty,persisted}
  if(parent){parent.quotationRequired=value.quotationRequired;if(value.statementRequiredChanged){parent.statementRequired=value.statementRequired;parent.statementRequiredExplicit=true}if(value.quotationDraftChanged)parent.quotationDraft=value.quotationDraft;if(value.documentNotesChanged)parent.documentNotes=value.documentNotes}
  emit('document-requirements-saved',value)
}
const originalPaymentConfirmation=ref(''),originalPaymentDetails=ref('[]')
const editorVisible=ref(false),editorLoading=ref(false),saving=ref(false),saveError=ref(''),editor=ref({}),formRef=ref(),editorBody=ref()
watch(editorLoading,(busy,_,cleanup)=>{
  if(!busy||editorVisible.value)return
  const message=ElMessage.info({message:'正在加载价格与付款，请稍候…',duration:0})
  cleanup(()=>message.close())
})
const billingPeriodVisible=ref(false)
const tableBillingPeriod=ref(null),tableBillingPeriodLoading=ref('')
async function openTableBillingPeriod(row){
  if(!canWrite||tableBillingPeriodLoading.value)return
  tableBillingPeriodLoading.value=row.id
  try{
    if(!await tableEditing.flush())return
    const latest=await getCustomerFinanceProject(row.rootId)
    tableBillingPeriod.value={projectId:row.rootId,month:latest.item.billingMonth||props.initialMonth,version:latest.version}
  }catch(error){ElMessage.error(getLocalizedErrorMessage(error,'账期读取失败'))}
  finally{tableBillingPeriodLoading.value=''}
}
async function onTableBillingPeriodSaved(){
  const projectId=tableBillingPeriod.value?.projectId
  tableBillingPeriod.value=null
  projectPreview.value=null
  emit('saved',{id:projectId})
  window.dispatchEvent(new CustomEvent('translation-statements-changed',{detail:{projectId,clientId:props.clientId}}))
  ElMessage.success('账单月份与期次已更新')
  await load({fromTable:true})
}
watch(editorVisible,visible=>{if(!visible)billingPeriodVisible.value=false})
function billingPeriodLabel(order){
  if(!order.billingMonth)return '保存项目后自动生成'
  const linked=(order.statementStatus || []).filter(board=>board.months?.includes(order.billingMonth))
  const number=order.settlementPeriodNumber || order.billingPeriod?.number || (linked.length===1 ? linked[0].periodNumber : null)
  return number ? `${order.billingMonth} 第${number}期` : order.billingMonth
}
async function onBillingPeriodSaved(){
  billingPeriodVisible.value=false
  const projectId=editor.value.rootId
  try{
    await rebaseEditorAfterLibrary()
  }catch(error){
    saveError.value=getLocalizedErrorMessage(error,'账期已保存，请重新打开价格与付款查看')
  }
  window.dispatchEvent(new CustomEvent('translation-statements-changed',{detail:{projectId,syncScope:true}}))
  window.dispatchEvent(new CustomEvent('customer-statement-history-refresh'))
  ElMessage.success('账期已保存')
}
const invoiceReview = ref(false)
watch(editorVisible, visible => { if (!visible) invoiceReview.value = false })
function locateInvoiceRequirement() {
  if (invoiceReview.value) scrollFormTarget(editorBody.value?.querySelector('[data-field-key="invoiceRequired"]'), editorBody.value)
}
const orderNavigation = ref(null)
const editorHasChildren = computed(() => {
  const {children, childOrderCount, hasChildren} = editor.value
  return Boolean(children?.length || childOrderCount || hasChildren)
})
const editorLevelLabel = computed(() => financeOrderLevel(editor.value))
const showMotherBillingTotal = computed(() => editorLevelLabel.value === '母订单')
const motherBillingTotal = computed(() => {
  const {billingTotals, totalsInclTax, totalsExclTax} = editor.value
  if (!Object.keys(billingTotals || {}).length) {
    if (Object.keys(totalsInclTax || {}).length) return {label:'母订单含税总价', amounts:totalsInclTax}
    if (Object.keys(totalsExclTax || {}).length) return {label:'母订单不含税总价', amounts:totalsExclTax}
  }
  return {label:'母订单项目计费金额', amounts:billingTotals}
})
const editorTitle = computed(() => {
  const baseTitle = `价格与付款 · ${editor.value.orderNo || ''}`
  return editorLevelLabel.value ? `${baseTitle}（${editorLevelLabel.value}）` : baseTitle
})
const regionPrefix = computed(() => isSplitSource(editor.value) ? '原单剩余部分 · ' : editorHasChildren.value ? `${editorLevelLabel.value} · ` : '')
const regionTitle = title => regionPrefix.value + title
const switchingOrder = ref(false)
const orderNavigationDisabled = computed(() => switchingOrder.value || editorLoading.value || saving.value || pricingModeSwitching.value  || !!editor.value.fixedPricingFrom)
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(editorBody)
const original=ref(''), pricingModeOnlySignature=ref(null)
let pricingModeBeforeSwitch=null
let treeVersion=''
const referencePrices=ref([]),referencePickerRef=ref()
const historyVisible=ref(false),historyOrder=ref(null)
const getWordCountSummary=row=>getWordCountMatrixListSummary(row.wordCountMatrix||{},{source:row.wordCountMatrixSource})
const paymentConfirmationDirty=computed(()=>JSON.stringify(paymentConfirmationInput(editor.value.paymentConfirmation))!==JSON.stringify(paymentConfirmationInput(JSON.parse(originalPaymentConfirmation.value||'null'))))
const paymentDetailsDirty=computed(()=>paymentDetailsSignature(editor.value.paymentDraft)!==originalPaymentDetails.value)
const originalPrices=ref([])
const editorDirty=computed(()=>editorVisible.value&&!editorLoading.value&&!!original.value&&editorSignature()!==original.value)
const calculatedTotals=computed(()=>calculateTaxOrderPriceTree(editor.value,originalPrices.value))
// 单笔子客户结算与逐笔结算共用项目计费金额。子订单汇总计价由付款组件读取已保存的项目总价。
const projectPaymentTotals=computed(()=>!editor.value.priceAggregate && (editor.value.id===editor.value.rootId || localTarget.value)
  ? settlementDraftTotals(editor.value,calculatedTotals.value) : null)
const settlementTab=ref('order')
const orderSettlementBody=ref()
const settlementChild=computed(()=>editor.value.id!==editor.value.rootId||!!(localTarget.value&&localTarget.value!==localPaymentParent.value))
const independentSettlementChild=computed(()=>settlementChild.value&&!hasSettlementTab.value)
const mergedSettlement=computed(()=>isGroupedSettlement(editor.value.paymentMethod) && (paymentSummary.value?.orderCount||0)>1)
const hasSettlementTab=computed(()=>mergedSettlement.value ||
  (!localTarget.value && !!editor.value.rootId && editor.value.paymentMethod==='sub_client'))
const showMergedSettlement=computed(()=>hasSettlementTab.value&&!settlementChild.value&&settlementTab.value==='merged')
const settlementAmountColumns=[
  {key:'totalsExclTax',label:'不含税总价'},
  {key:'totalsInclTax',label:'含税总价'},
  {key:'billingTotals',label:'项目计费金额'},
]
watch(()=>[editorVisible.value,editor.value.id],()=>{settlementTab.value='order'},{flush:'sync'})
const reviewRoot = ref(null)
const savedDocumentReview = ref(null)
const serverDocumentReview = ref(null)
const reviewReasonInput = ref()
async function locateReviewReason() {
  await nextTick()
  const field = reviewReasonInput.value?.$el
  if (!field) return
  await revealFormTarget(field)
  scrollFormTarget(field, editorBody.value)
  reviewReasonInput.value?.focus()
}
const reviewReasonError = ref('')
const reviewColumns = [{key:'quotation',label:'报价单'},{key:'statement',label:'对账单'},{key:'invoice',label:'发票'}]
const mergedReviewColumns = [
  {key:'quotation',label:'报价单',field:'quotation_required',sourceKey:'quotationRequired',format:documentRequirementLabel},
  {key:'statement',label:'对账单',field:'statement_required',sourceKey:'statementRequired',format:documentRequirementLabel},
  {key:'invoice',label:'发票',field:'invoice_required',sourceKey:'invoiceRequired',format:documentRequirementLabel},
  {key:'tax',label:'计费口径',field:'billing_tax_mode',sourceKey:'effectiveBillingTaxMode',format:billingTaxLabel},
]
const mergedEditError=ref('')
watch(()=>[editorVisible.value,editor.value.rootId],()=>{mergedEditError.value=''})
const mergedReviewRows = computed(() => {
  const mapOrder=(order,rootId)=>({
    ...order,rootId,
    ...order.documentRequirements,
    children:(order.children||[]).map(child=>mapOrder(child,rootId)),
  })
  return (paymentSummary.value?.orders || []).map(order=>mapOrder(order,order.id))
})
const mergedTotalLabel = computed(() => {
  const modes = new Set(mergedReviewRows.value.map(row => row.tax))
  if (modes.size === 1 && modes.has('incl_tax')) return '费用总价（含税）'
  if (modes.size === 1 && modes.has('excl_tax')) return '费用总价（不含税）'
  if (modes.has('mixed') || (modes.has('incl_tax') && modes.has('excl_tax'))) return '费用总价（按各订单口径汇总）'
  return '费用总价'
})
const mergedReviewOrders = computed(() => {
  const orders = []
  function visit(order) {
    if (order.fixedPricingFrom) return
    orders.push(order)
    order.children.forEach(visit)
  }
  mergedReviewRows.value.forEach(visit)
  return orders
})
const mergedReviewIssues = computed(() => mergedReviewColumns.flatMap(column => {
  const values = new Map()
  for (const order of mergedReviewOrders.value) {
    const value = order[column.key] ?? null
    const orders = values.get(value) || []
    orders.push(order.orderNo)
    values.set(value, orders)
  }
  if (values.size < 2 && !values.has(null) && !values.has('mixed')) return []
  return [{
    label:column.label, key:column.key,
    groups:[...values].map(([value, orders])=>({label:value==null?'待核对':column.format(value), orders})),
  }]
}))
const mergedReviewIssue = computed(() => mergedReviewIssues.value.length > 0)
const mergedAmountIssues = computed(() => {
  const issues = []
  function visit(order) {
    if (order.fixedPricingFrom) return false
    const childIssue = isSplitSource(order) && order.children.map(visit).some(Boolean)
    const amounts = pricingAmounts(order)
    const hasBillingTotal = Object.keys(amounts.billingTotals||{}).length > 0
    if (!amounts.incomplete && !order.billingTaxPending && hasBillingTotal) return childIssue
    if (order.priceAggregate && order.children.map(visit).some(Boolean)) return true
    const tax = order.tax
    const label = tax==='incl_tax' || tax==='excl_tax' ? billingTaxLabel(tax) : ''
    const reasons = new Set()
    if (!label && tax!=='mixed') reasons.add('待确定计费口径')
    if (order.pricingMode==='fixed' && (!hasBillingTotal || order.billingTaxPending)) {
      reasons.add(`缺少${label}固定收费金额`)
    } else if (order.pricingMode!=='fixed' && !order.priceAggregate) {
      if (!order.prices?.length) reasons.add(`缺少${label}单价或金额`)
      for (const price of order.prices || []) {
        const values = price.taxPrices || {}
        const direct = label && values[tax==='incl_tax'?'totalInclTax':'totalExclTax']!=null
        if (direct) continue
        const unitPrice = label ? values[tax==='incl_tax'?'unitPriceInclTax':'unitPriceExclTax'] : price.amount
        const direction = price.languagePair ? `${certificateDirection(price.languagePair,isCertificateClient(order))}：` : ''
        if (unitPrice==null) reasons.add(`${direction}缺少${label}单价`)
        if (price.quantity==null) reasons.add(`${direction}${price.quantityError || '缺少计费数量'}`)
      }
    }
    if (!reasons.size) reasons.add(`${label || '所选口径的'}计费金额待核对`)
    issues.push({order,reasons:[...reasons]})
    return true
  }
  mergedReviewRows.value.forEach(visit)
  return issues
})
function isMergedDifference(row,column){
  if (row.fixedPricingFrom) return false
  return row[column.key]==null || row[column.key]==='mixed' ||
    mergedReviewIssues.value.some(issue=>issue.key===column.key)
}
function canEditMergedField(row,column){
  if(!canWrite || localTarget.value || row.fixedPricingFrom)return false
  if(column.key==='invoice'||column.key==='statement')return false
  return column.key==='tax' ? !row.priceAggregate && !row.billingTaxLocked : row.id===row.rootId
}
async function confirmBillingTaxChange(mode, merged){
  const label=billingTaxLabel(mode)
  const scope=merged?'参与本次合并结算的全部订单及各级子订单':'本订单及各级子订单'
  try{
    await ElMessageBox.confirm(
      mode == null
        ? '清除本次合并结算的手动计费口径，恢复按订单设置判断。按子客户结算时，该子客户共用的计费口径也会清除。请重新核对金额和发票需求。'
        : `将${scope}的计费口径统一为「${label}」，发票需求会随之更新。缺少该口径金额的订单需补录。`,
      '确认统一计费口径',{type:'warning',confirmButtonText:'确认调整',cancelButtonText:'取消'},
    )
    return true
  }catch{return false}
}
async function changeEditorBillingTax(mode){
  const order=editor.value
  if(mode===effectiveBillingTaxMode(order))return
  if(order.paymentMethod!=='special'){
    if(!await confirmBillingTaxChange(mode,isGroupedSettlement(order.paymentMethod)&&mergedSettlement.value) || editor.value!==order)return
    order.unifiedBillingTaxMode=mode
  }
  order.billingTaxMode=mode
}
async function saveMergedField(row,column,value){
  const selected=column.key==='tax' ? row.billingTaxModeOverride : row[column.key]
  if(saving.value || !canEditMergedField(row,column) || selected===value)return
  if(editorDirty.value && editor.value.rootId===row.rootId){
    mergedEditError.value='请先保存或取消当前订单的未保存修改，再在此处调整。'
    return
  }
  saving.value=true
  mergedEditError.value=''
  try{
    if(column.key==='tax' && !await confirmBillingTaxChange(value,true))return
    const current=await getCustomerFinanceProject(row.rootId)
    const order=findFinanceOrder(current.item,row.id)?.order
    if(!order || order[column.sourceKey]!==row[column.key]){
      await loadPaymentSummary()
      mergedEditError.value='订单设置已更新，请核对后重试。'
      return
    }
    if(column.key==='tax' && (order.priceAggregate || order.fixedPricingFrom || order.billingTaxLocked ||
      order.billingTaxModeOverride!==row.billingTaxModeOverride)){
      await loadPaymentSummary()
      mergedEditError.value='该订单的计费口径已变化，请核对可选口径。'
      return
    }
    const saved=await saveCustomerFinanceProject(row.rootId,{
      version:current.version,order_id:row.id,documents_only:true,[column.field]:value,
    })
    syncSavedFinanceRows(saved.item)
    const financeFields=column.key==='tax'?[column.sourceKey,'statementRequired']: [column.sourceKey]
    syncMergedFinanceForm(saved.item,financeFields)
    window.dispatchEvent(new CustomEvent('translation-statements-changed',{
      detail:{projectId:row.rootId,clientId:saved.item.clientId,source:financePaymentSource,
        financeItem:saved.item,financeFields,syncScope:column.key==='tax'},
    }))
    notifyCustomerFinanceHistory(saved.item.clientId)
    notifyPaymentChanged(saved.item.id,saved.item.paymentConfirmation,financePaymentSource)
    emit('saved',saved.item)
    if(editor.value.rootId===row.rootId || column.key==='tax'){
      try{
        const latest=editor.value.rootId===row.rootId?saved:await getCustomerFinanceProject(editor.value.rootId)
        await rebaseEditorAfterLibrary(latest)
        if(column.key==='tax')syncMergedFinanceForm(latest.item,financeFields)
      }
      catch(error){mergedEditError.value=getLocalizedErrorMessage(error,'已保存，请重新打开价格与付款查看最新设置。')}
    }
    await loadPaymentSummary()
    if(column.key==='tax'&&!props.editorOnly)await load({fromTable:true})
    ElMessage.success(`${column.label}已保存`)
  }catch(error){
    if(error.response?.status===409)await loadPaymentSummary()
    mergedEditError.value=getLocalizedErrorMessage(error,`${column.label}保存失败`)
  }finally{
    saving.value=false
  }
}
async function openOrderPricing(row){
  try{
    if(editor.value.id===row.id || await openEditor({id:row.id,rootId:row.rootId})){
      settlementTab.value='order'
      await nextTick()
      const target=orderSettlementBody.value?.querySelector('[data-dialog-field-search-label="计费口径"]')
      if(target)scrollFormTarget(target,editorBody.value)
    }
  }catch(error){
    const message=getLocalizedErrorMessage(error,'订单价格加载失败')
    if(showMergedSettlement.value)mergedEditError.value=message
    else ElMessage.error(message)
  }
}
const amountIssueTarget=ref(null), amountIssueEditor=ref()
async function openAmountIssue(order){
  if(amountIssueTarget.value)return
  amountIssueTarget.value=order.id
  await nextTick()
  if(!await amountIssueEditor.value?.openOrderPricing(order))amountIssueTarget.value=null
}
const reviewApplicable = computed(() => !localTarget.value && !!reviewRoot.value?.children?.length && isGroupedSettlement(editor.value.paymentMethod))
const draftReviewRows = computed(() => reviewApplicable.value ? documentConsistencyRows(reviewRoot.value,editor.value) : [])
const reviewRows = computed(() => reviewApplicable.value ? serverDocumentReview.value?.rows || draftReviewRows.value : [])
const orderPricingReviewRows = computed(() => {
  if (!reviewApplicable.value && !editor.value.priceAggregate && !isSplitSource(editor.value)) return []
  const pricing = new Map()
  function collect(order) {
    // 明细已逐行展开，保留 children 会让表格再渲染一次原始子订单。
    const {children, ...fields} = order.id===editor.value.id ? editor.value : order
    pricing.set(order.id, fields)
    for (const child of order.children || []) collect(child)
  }
  const root = reviewApplicable.value ? reviewRoot.value : editor.value
  collect(root)
  if (reviewApplicable.value) {
    return reviewRows.value.map(row => ({...pricing.get(row.id),...row}))
  }
  return [...pricing.values()].map(order => ({...order,tax:order.effectiveBillingTaxMode}))
})
function reviewUnitPrice(row) {
  return (row.prices || []).map(price => {
    const unit = `${price.unitSize || 1} ${basisLabel(price.metric)}`
    const amount = taxPriceSummary(price.taxPrices,price.currency,unit,false,value=>formatFinanceUnitPrice(value,'translation','-',row.clientId||editor.value.clientId)) ||
      (price.amount==null ? '待填写' : `${price.currency} ${formatFinanceUnitPrice(price.amount,'translation','-',row.clientId||editor.value.clientId)} / ${unit}`)
    return [certificateDirection(price.languagePair,isCertificateClient(row)),amount].filter(Boolean).join(' · ')
  }).join('\n') || '—'
}
const reviewSnapshot = computed(() => documentConsistencySnapshot(reviewRows.value))
const reviewTitle = computed(() => {
  if (reviewApplicable.value) return regionTitle('订单单据核对与收费明细')
  if (editor.value.priceAggregate) return regionTitle('子订单收费明细')
  return taxAmountPending.value ? regionTitle('收费核对') : ''
})
const taxAmountPending = computed(() => editor.value.paymentMethod!=='special' && !!editor.value.billingTaxPending)
const orderReviewIssues = computed(() => {
  const issues = new Map()
  function add(order, reason) {
    const entry = issues.get(order.id)
    if(entry)entry.reason += '、'+reason
    else issues.set(order.id,{order,reason})
  }
  function collectMissingAmounts(order) {
    if(order.fixedPricingFrom)return
    if(isSplitSource(order))for(const child of order.children || [])collectMissingAmounts(child)
    if(order.priceAggregate){
      for(const child of order.children || [])collectMissingAmounts(child)
    }else if(order.billingTaxPending){
      add(order,`缺少${billingTaxLabel(order.effectiveBillingTaxMode)}金额`)
    }
  }
  if(taxAmountPending.value)collectMissingAmounts(editor.value)
  const [mother,...children]=reviewRows.value
  for(const order of children){
    const differences=reviewColumns.filter(({key})=>order[key]!==mother[key]).map(({label})=>label)
    if(order.tax!==mother.tax)differences.push('计费口径')
    if(differences.length)add({...order,rootId:editor.value.rootId},`${differences.join('、')}与母订单不同`)
  }
  return [...issues.values()]
})
const orderReviewType=computed(()=>taxAmountPending.value || documentReviewOutstanding.value
  ? 'warning' : reviewSnapshot.value.length ? 'info' : 'success')
const orderReviewMessage=computed(()=>{
  const missing=taxAmountPending.value
  const different=reviewSnapshot.value.length>0
  if(missing && different)return '部分订单的单据需求或计费口径有差异，且有订单缺少所选税口径的金额。'
  if(missing && reviewApplicable.value)return '单据需求及计费口径一致，但部分订单缺少对应金额。请打开下方订单补录。'
  if(missing)return '部分订单缺少所选税口径的金额，请打开对应订单补录。'
  if(different)return documentReviewOutstanding.value
    ? '单据需求或计费口径不一致，请打开对应订单核对，或填写保留差异的理由。'
    : '单据需求或计费口径存在差异，已记录保留差异的理由。'
  return '母订单与各级子订单的单据需求及计费口径一致。'
})
const reviewKey = computed(() => JSON.stringify([editor.value.paymentMethod,reviewSnapshot.value]))
const documentReviewOutstanding = computed(() => reviewSnapshot.value.length > 0 &&
  reviewKey.value!==JSON.stringify([savedDocumentReview.value?.method,savedDocumentReview.value?.snapshot]))
watch(() => JSON.stringify([editor.value.id,editor.value.paymentMethod,editor.value.quotationRequired,editor.value.statementRequired,
  editor.value.invoiceRequirementOverride,editor.value.pricingMode,editor.value.billingTaxMode,editor.value.adjustedTotal,
  editor.value.adjustedTotalInclTax,editor.value.prices?.map(ratePayload),editor.value.clearedAll]), () => {
  serverDocumentReview.value=null
})
watch(reviewKey, () => {
  const saved=savedDocumentReview.value
  editor.value.documentReviewReason=reviewKey.value===JSON.stringify([saved?.method,saved?.snapshot]) ? saved.reason : ''
  reviewReasonError.value=''
}, {flush:'sync'})
watch(() => editor.value.documentReviewReason, () => {reviewReasonError.value=''})
async function setUnifiedInvoice(required){
  const currentOrderId=editor.value.id
  try{
    await ElMessageBox.confirm(`将母订单与各级子订单统一设置为「${required?'需':'无需'}发票」，点击保存后生效。`,
      '统一发票需求',{type:'warning',confirmButtonText:'确定',cancelButtonText:'取消'})
  }catch{return}
  if(editorVisible.value && editor.value.id===currentOrderId)editor.value.invoiceRequirementOverride=required
}
function loadDocumentReview(data){
  serverDocumentReview.value=null
  savedDocumentReview.value=data.documentConsistencyReview||null
  reviewRoot.value=data.item
  editor.value.documentReviewReason=documentReviewOutstanding.value ? '' : savedDocumentReview.value?.reason||''
}
const paymentSummaryTitle='订单汇总'
function projectTotalLabel(tax){
  const prefix=isSplitSource(editor.value)?'原单剩余部分':mergedSettlement.value?'本项目':''
  return prefix+tax+(editor.value.pricingMode==='fixed'?'固定收费':'总价')
}
const paymentSummary=ref(null),paymentSummaryLoading=ref(false),paymentSummaryError=ref('')
const paymentSummaryDifferences=computed(()=>{
  const summary=paymentSummary.value
  if(!summary||summary.pending)return []
  return Object.entries(summary.billingTotals||{}).flatMap(([currency,billing])=>{
    const inclusive=summary.totalsInclTax?.[currency]
    if(billing==null||inclusive==null||billing===''||inclusive==='')return []
    const cents=value=>Math.round(Number(Number(value).toFixed(2))*100)
    const difference=cents(billing)-cents(inclusive)
    if(!Number.isFinite(difference)||!difference)return []
    return [{currency,direction:difference>0?'高':'低',amount:(Math.abs(difference)/100).toFixed(2)}]
  })
})
const paymentSummaryTotals=computed(()=>paymentSummary.value?.pending?[]:Object.entries(paymentSummary.value?.billingTotals||{}).map(([currency,amount])=>({
  key:`monthly:${currency}`,label:'费用汇总',currency,amount:Number(amount).toFixed(2),
})))
let paymentSummaryRequest
async function loadPaymentSummary(){
  paymentSummaryRequest?.abort()
  paymentSummaryError.value=''
  paymentSummaryLoading.value=false
  const {rootId,clientId,paymentMethod}=editor.value
  if(!editorVisible.value||!isGroupedSettlement(paymentMethod)||!rootId||!clientId){
    paymentSummary.value=null
    return
  }
  if(paymentSummary.value?.rootId!==rootId)paymentSummary.value=null
  const request=new AbortController()
  paymentSummaryRequest=request
  paymentSummaryLoading.value=true
  try{
    const result=await getFinancePaymentSummary(rootId,paymentMethod,{signal:request.signal})
    if(!request.signal.aborted)paymentSummary.value={...result,rootId}
  }catch(error){
    if(!request.signal.aborted)paymentSummaryError.value=getLocalizedErrorMessage(error,'汇总金额加载失败')
  }finally{
    if(!request.signal.aborted)paymentSummaryLoading.value=false
  }
}
watch(()=>[editorVisible.value,editor.value.rootId,editor.value.clientId,editor.value.paymentMethod],loadPaymentSummary)
onBeforeUnmount(()=>paymentSummaryRequest?.abort())
function hasTotalAmount(kind){const value=kind==='excl'?editor.value.adjustedTotal:editor.value.adjustedTotalInclTax;return (value!=null&&value!=='')||(editor.value.pricingMode!=='fixed'&&Object.keys(calculatedTotals.value[kind].totals).length>0)}
function calculatedCurrency(kind){const currencies=Object.keys(calculatedTotals.value[kind].totals);return (currencies.length?currencies:[...new Set((editor.value.prices||[]).map(row=>row.currency||'CNY'))]).join('\n')||editor.value.currency||'CNY'}
function calculatedTotal(kind){const result=calculatedTotals.value[kind];return (Object.values(result.totals).map(value=>formatFinanceAmount(value,'translation',2,'-','total',editor.value)).join('\n')||'-')+(result.incomplete?'（待补录）':'')}
function syncSavedFinanceRows(item){
  if(!item?.id||!rows.value.some(row=>row.id===item.id))return
  function merge(previous,saved){
    if(childPagination.value){
      const savedChildren=new Map((saved.children||[]).map(row=>[row.id,row]))
      return {...previous,...saved,children:(previous.children||[]).map(row=>savedChildren.has(row.id)?merge(row,savedChildren.get(row.id)):row)}
    }
    const previousChildren=new Map((previous?.children||[]).map(row=>[row.id,row]))
    return {...previous,...saved,children:(saved.children||[]).map(child=>merge(previousChildren.get(child.id),child))}
  }
  rows.value=rows.value.map(row=>row.id===item.id?merge(row,item):row)
}
function syncMergedFinanceForm(item,fields=[]){
  const parent=documentParent.value
  if(parent?.id!==item.id)return
  Object.assign(parent,{
    invoiceRequired:item.invoiceRequired,
    paymentConfirmation:copySavedValue(item.paymentConfirmation),
  })
  if(fields.includes('quotationRequired'))parent.quotationRequired=item.quotationRequired
  if(fields.includes('statementRequired'))Object.assign(parent,{
    statementRequired:item.statementRequired,statementRequiredExplicit:item.statementRequiredExplicit,
  })
  if(fields.includes('invoiceRequired'))parent.invoiceRequirementOverride=item.invoiceRequirementOverride
  const target=projectFormTarget.value
  const order=target && findFinanceOrder(item,target.id)?.order
  if(order){
    target.billingTaxMode=order.billingTaxMode
    target.effectiveBillingTaxMode=order.effectiveBillingTaxMode
  }
}
const savedPriceSync=ref(null)
function offerPriceSync(result){
  if(!result?.priceChange)return
  const order=findFinanceOrder(result.item,result.priceChange.orderId)?.order
  savedPriceSync.value?.show(result,order && {...order,clientId:order.clientId||result.item.clientId})
}
async function onTablePriceSaved(result,reload=true){
  const item=result?.item
  if(item){
    syncSavedFinanceRows(item)
    offerPriceSync(result)
    notifyCustomerFinanceHistory(item.clientId)
    if(editorVisible.value&&!saving.value&&!localTarget.value&&editor.value.rootId===item.id){
      try{await rebaseEditorAfterLibrary(result)}
      catch(e){saveError.value=getLocalizedErrorMessage(e,'价格与付款同步失败，当前输入已保留')}
    }
    notifyPaymentChanged(item.id,item.paymentConfirmation,financePaymentSource)
    window.dispatchEvent(new CustomEvent('translation-statements-changed',{
      detail:{projectId:item.id,clientId:item.clientId,source:financePaymentSource,financeItem:item},
    }))
  }
  emit('saved')
  if(props.progressive && result?.priceChange?.cleared && !result.priceChange.priceIds?.length){
    orderViews.reset()
    const query=subtotalQuery
    resetSubtotals()
    subtotalQuery=query
    if(subtotalOpen.value)void loadSubtotals()
    return
  }
  if(reload)await load({fromTable:true})
}
async function refreshAfterFeeSync(){
  await rebaseEditorAfterLibrary()
  await onTablePriceSaved()
}
function onSameMonthSynced(){emit('saved')}
function paymentConfirmationInput(value){
  if(!value)return null
  const {revision,incomingMatched,possibleDepositRefund,depositAmount,priorReceived,fullPaymentTotalKey,fullReferenceLabel,fullReferenceAmount,fullMatchStatus,fullPaymentConfirmedByName,fullPaymentConfirmedAt,...input}=value
  return input
}
function paymentWritePayload(value){
  const payload=paymentConfirmationPayload(value)
  if(paymentDetailsDirty.value||!('payment_plan' in payload))return payload
  const {paymentPlan,...details}=paymentConfirmationInput(value)||{}
  const {paymentPlan:before,...previous}=paymentConfirmationInput(JSON.parse(originalPaymentConfirmation.value||'null'))||{}
  if(JSON.stringify(previous)!==JSON.stringify(details)||JSON.stringify(before)===JSON.stringify(paymentPlan))return payload
  // 只修改计划时不提交实收字段，保留已核对的银行收款、凭证及确认记录。
  const {revision,payment_plan_version,payment_plan}=payload
  return {revision,payment_plan_version,payment_plan}
}
function editorSignature(){return JSON.stringify([editor.value.pricingMode,editor.value.currency,(editor.value.prices||[]).map(ratePayload),editor.value.adjustedTotal,editor.value.adjustedTotalInclTax,editor.value.explanation,editor.value.billingMonth,null,paymentConfirmationInput(editor.value.paymentConfirmation),editor.value.customerExplanation||'',editor.value.quotationRequired,editor.value.statementRequired,editor.value.quotationDraft,editor.value.statementRequiredDirty,editor.value.quotationDraftDirty,editor.value.billingTaxMode||null,paymentDetailsPayload(editor.value.paymentDraft),editor.value.documentNotes,editor.value.documentNotesDirty,editor.value.statementSync||null,editor.value.statementCustomerSync||null,editor.value.paymentMethod,editor.value.invoiceRequirementOverride??null,editor.value.unifiedBillingTaxMode??null,editor.value.documentReviewReason||'',...Object.keys(totalAdjustmentPatchKeys).map(key=>editor.value[key]??null),editor.value.additionalFees||{}])}
function stopUsingReference(row){
  Object.assign(row,{referenceId:null,referenceRevision:null,amount:undefined,taxPrices:taxPriceForm(),manualReference:true})
}
async function adoptReference(target, clientOnly = false){
  const choice=await referencePickerRef.value?.confirm({prices:target?[target]:undefined,clientOnly})
  if(!choice)return
  try{
    const draft=editor.value
    const values=expectedOrderPrices(draft.prices,draft.languagePair,draft.wordCountMatrix).map(row=>({...row}))
    const targetIndex=target?draft.prices.indexOf(target):-1
    const index=targetIndex>=0?targetIndex:replaceMatchedReference(values,choice.price,draft.wordCountMatrix)
    replaceMatchedReference([values[index]],choice.price,draft.wordCountMatrix)
    values[index]={...referenceDraft(choice.price),id:values[index].id,metric:values[index].metric}
    draft.prices=values
    const client=(!clientOnly&&draft.subClientId ? draft.subClientShortName||'子客户' : draft.clientShortName||draft.clientName)||'当前客户'
    const order=draft.orderNo?`订单 ${draft.orderNo}`:'当前订单'
    ElMessage.info(`已将客户管理中${client}的笔译报价带入${order}，保存后生效`)
  }catch(e){ElMessage.warning(e.message)}
}
let editorSequence=0,editorReadSequence=0
onBeforeUnmount(onOrderCertificateSaved(change => {
  let projectId
  for (const root of rows.value) {
    if (!isCertificateClient(root) || (change.rootId && root.id !== change.rootId)) continue
    const order = findFinanceOrder(root, change.id)?.order
    if (!showCertificateField(order)) continue
    applyOrderCertificate(order, change)
    if (order) delete order.certificateReadState
    if (order && root.certificateRates) projectId = root.id
  }
  if (editorVisible.value && showCertificateField(editor.value) && editor.value.id === change.id) {
    applyOrderCertificate(editor.value, change)
    projectId = editor.value.rootId
  }
  if (projectId) refreshStatementStatus({detail:{projectId, preserveStatementPreview:true}})
  const statement = projectPreview.value
  if (statement) {
    for (const preview of statement.settlement_previews || [statement]) syncStatementCertificates(preview, change)
  }
}))

function findFinanceOrder(order, id, parent = null, index = -1){
  if(order.id === id) return {order, parent, index}
  const children = order.children || []
  for(const [childIndex, child] of children.entries()){
    const match = findFinanceOrder(child, id, order, childIndex)
    if(match) return match
  }
  return null
}

function updateOrderNavigation({parent, index}){
  orderNavigation.value = parent && {
    parent,
    previous: parent.children[index - 1],
    next: parent.children[index + 1],
  }
}

let pendingEditorOpen,tableFlushForOpen
function waitForEditorSave(signal){
  return new Promise(resolve=>{
    const finish=()=>{
      stop()
      signal.removeEventListener('abort',finish)
      resolve()
    }
    const stop=watch(saving,busy=>{if(!busy)finish()},{flush:'sync'})
    signal.addEventListener('abort',finish,{once:true})
  })
}

async function navigateOrder(direction){
  if(orderNavigationDisabled.value)return
  switchingOrder.value = true
  try{
    await openEditor(editor.value, direction)
  }finally{
    switchingOrder.value = false
  }
}

async function openEditor(row, direction = 0, reviewInvoice = false){
  if(!canWrite){ElMessage.warning('当前账号没有价格与付款编辑权限');return false}
  if(disposed)return false
  if(editorLoading.value&&editorVisible.value){ElMessage.warning('正在切换订单，请稍候');return false}
  // 只取消上一次打开的读取，表格和窗口的保存必须正常完成。
  pendingEditorOpen?.abort()
  const request=new AbortController()
  pendingEditorOpen=request
  const {signal}=request
  let waiting
  try{
    waiting=setTimeout(()=>{
      if(!signal.aborted)ElMessage.info('正在等待表格自动保存，完成后将打开所选订单')
    },500)
    tableFlushForOpen??=tableEditing.flush().finally(()=>{tableFlushForOpen=null})
    const flushed=await tableFlushForOpen
    clearTimeout(waiting)
    if(signal.aborted||disposed)return false
    if(!flushed){ElMessage.warning('有单元格尚未保存，请先处理提示');return false}
    if(saving.value){
      ElMessage.info('正在保存上一单，保存完成后将打开所选订单')
      await waitForEditorSave(signal)
      if(signal.aborted||disposed||saveError.value||editorVisible.value)return false
    }
    if(direction){
      const title = direction === 'parent' ? '返回上一级订单' : '切换同级子订单'
      if(!await confirmEditorDiscard(title))return false
    }else if(editorVisible.value){
      await closeEditor()
      if(editorVisible.value)return false
    }
    if(disposed||signal.aborted||saving.value)return false
    const current=++editorSequence
    clearTimeout(timer);controller?.abort();sequence++;loading.value=false
    editorLoading.value=true
    const data=await getCustomerFinanceProject(row.rootId,{signal})
    if(disposed||signal.aborted||current!==editorSequence)return false
    const match = findFinanceOrder(data.item, row.id)
    if(!match)throw new Error('订单已变化，请刷新')
    const selected = direction === 'parent' ? match.parent
      : direction ? match.parent?.children[match.index + direction] : match.order
    if(!selected){
      updateOrderNavigation(match)
      return ElMessage.warning(direction === 'parent' ? '当前订单没有上一级订单' : '该方向已没有同级子订单')
    }
    if(selected.fixedPricingFrom)return ElMessage.warning(`随上级订单 ${selected.fixedPricingFrom} 固定收费，请在上级订单操作`)
    financeModule.value='translation'
    paymentContextId.value=row.rootId
    localTarget.value=null;localPaymentParent.value=null;linkedQuotationVisible.value=false
    if(!direction){projectFormTarget.value=null;documentParent.value=null}
    updateOrderNavigation(direction ? findFinanceOrder(data.item, selected.id) : match)
    originalPrices.value=copySavedValue(selected.prices||[])
    editor.value={...copySavedValue(selected),certificateRates:data.referencePrices?.certificateRates,...totalAdjustmentDraft(selected),...documentDraft(data.item,selected),clientId:data.item.clientId,clientShortName:data.item.clientShortName,paymentConfirmation:paymentConfirmationForm(data.item.paymentConfirmation),paymentDraft:paymentDetailsForm(data.payment?.payments),paymentVersion:data.payment?.version||'',prices:(selected.prices||[]).map(price=>({...price,taxPrices:taxPriceForm(price.taxPrices),amount:price.amount==null?undefined:Number(price.amount),unitSize:Number(price.unitSize||1)})),adjustedTotalInclTax:selected.adjustedTotalInclTax==null?undefined:Number(selected.adjustedTotalInclTax),adjustedTotal:selected.adjustedTotal==null?undefined:Number(selected.adjustedTotal),billingMonth:selected.billingMonth||orderStatementMonth(selected.orderNo)||null}
    referencePrices.value=preferredCustomerRates(data.referencePrices?.items, data.subClientReferencePrices?.items)
    if(!editor.value.prices.length){
      // 空单价代表尚未填写或已清空，客户参考价必须由用户明确采用。
      editor.value.clearedAll=true
    }
    treeVersion=data.version;saveError.value='';pricingModeBeforeSwitch=null;pricingModeOnlySignature.value=null;original.value='';clearFieldSearch()
    invoiceReview.value = reviewInvoice
    editorVisible.value=true
    loadDocumentReview(data)
    await nextTick()
    original.value=editorSignature();originalPaymentConfirmation.value=JSON.stringify(editor.value.paymentConfirmation);originalPaymentDetails.value=paymentDetailsSignature(editor.value.paymentDraft)
    if(direction)editorBody.value?.closest('.el-dialog__body')?.scrollTo({top:0})
    return true
  }catch(e){
    if(!disposed&&!signal.aborted)ElMessage.error(getLocalizedErrorMessage(e,'收费明细加载失败，请重新点击价格与付款'))
    return false
  }finally{
    clearTimeout(waiting)
    if(pendingEditorOpen===request){pendingEditorOpen=null;editorLoading.value=false}
  }
}

async function rebaseEditorAfterLibrary(saved,{preserveDraft=true}={}){
  if(!editor.value.rootId||localTarget.value||!original.value)return
  const readSequence=++editorReadSequence
  const rootId=editor.value.rootId,orderId=editor.value.id,current=editorSequence
  const data=saved??await getCustomerFinanceProject(rootId)
  if(disposed||readSequence!==editorReadSequence||current!==editorSequence||editor.value.rootId!==rootId||editor.value.id!==orderId)return
  const match = findFinanceOrder(data.item, orderId)
  if(!match)throw new Error('订单已变化，请重新打开')
  const selected = match.order
  const before=JSON.parse(original.value),draft=editor.value,currentSignature=editorSignature(),signature=JSON.parse(currentSignature)
  const previousReviewKey=reviewKey.value
  const previousReviewReason=draft.documentReviewReason
  const modeOnly=pricingModeOnlySignature.value===currentSignature
  if(preserveDraft&&selected.pricingMode!==before[0]&&[0,1,2,3,4,15].some(index=>JSON.stringify(signature[index])!==JSON.stringify(before[index]))){
    throw new Error('计价方式已在另一处修改，当前价格草稿已保留，请核对后重新打开')
  }
  updateOrderNavigation(match)
  const fresh={...copySavedValue(selected),certificateRates:data.referencePrices?.certificateRates,...totalAdjustmentDraft(selected),...documentDraft(data.item,selected),clientId:data.item.clientId,clientShortName:data.item.clientShortName,prices:(selected.prices||[]).map(price=>({...price,taxPrices:taxPriceForm(price.taxPrices),amount:price.amount==null?undefined:Number(price.amount),unitSize:Number(price.unitSize||1)})),adjustedTotal:selected.adjustedTotal==null?undefined:Number(selected.adjustedTotal),adjustedTotalInclTax:selected.adjustedTotalInclTax==null?undefined:Number(selected.adjustedTotalInclTax),paymentConfirmation:paymentConfirmationForm(data.item.paymentConfirmation),paymentDraft:paymentDetailsForm(data.payment?.payments),paymentVersion:data.payment?.version||''}
  if(preserveDraft&&JSON.stringify(signature.at(-1)||{})!==JSON.stringify(before.at(-1)||{})){
    if(JSON.stringify(fresh.additionalFees||{})!==JSON.stringify(before.at(-1)||{})&&JSON.stringify(fresh.additionalFees||{})!==JSON.stringify(draft.additionalFees||{}))throw new Error('其他费用已在其他窗口修改，请核对后重新保存')
  }
  if(preserveDraft&&draft.clearedAll)fresh.clearedAll=true
  editor.value=fresh;loadDocumentReview(data);await nextTick();original.value=editorSignature();originalPaymentConfirmation.value=JSON.stringify(fresh.paymentConfirmation);originalPaymentDetails.value=paymentDetailsSignature(fresh.paymentDraft)
  originalPrices.value=copySavedValue(selected.prices||[]);treeVersion=data.version
  referencePrices.value=preferredCustomerRates(data.referencePrices?.items, data.subClientReferencePrices?.items)
  if(!preserveDraft){
    pricingModeBeforeSwitch=null
    pricingModeOnlySignature.value=null
    return
  }
  if(modeOnly)pricingModeBeforeSwitch=pricingModeSnapshot(fresh)
  if(JSON.stringify(signature.at(-1)||{})!==JSON.stringify(before.at(-1)||{})){
    fresh.additionalFees=copySavedValue(draft.additionalFees||{})
  }
  const fields=['pricingMode','currency','prices','adjustedTotal','adjustedTotalInclTax','explanation','billingMonth']
  fields.forEach((field,index)=>{if(JSON.stringify(signature[index])!==JSON.stringify(before[index]))fresh[field]=draft[field]})
  Object.keys(totalAdjustmentPatchKeys).forEach((key,index)=>{if(signature[25+index]!==before[25+index])fresh[key]=draft[key]})
  if(signature[0]!==before[0])fresh.priceAggregate=draft.priceAggregate
  if(JSON.stringify(signature[8])!==JSON.stringify(before[8]))fresh.paymentConfirmation=draft.paymentConfirmation
  if(paymentDetailsSignature(signature[16]||[])!==paymentDetailsSignature(before[16]||[])){fresh.paymentDraft=draft.paymentDraft;fresh.paymentVersion=draft.paymentVersion}
  if(JSON.stringify(signature[9])!==JSON.stringify(before[9]))fresh.customerExplanation=draft.customerExplanation
  if(signature[15]!==before[15] || signature[23]!==before[23]){
    fresh.billingTaxMode=draft.billingTaxMode
    fresh.unifiedBillingTaxMode=draft.unifiedBillingTaxMode
  }
  for(const [field,index] of [['quotationRequired',10],['statementRequired',11],['quotationDraft',12],['statementRequiredDirty',13],['quotationDraftDirty',14]]){if(JSON.stringify(signature[index])!==JSON.stringify(before[index]))fresh[field]=draft[field]}
  if(JSON.stringify(signature[17])!==JSON.stringify(before[17])){fresh.documentNotes=draft.documentNotes;fresh.documentNotesDirty=draft.documentNotesDirty}
  if(draft.statementRequiredDirty){fresh.statementSync=draft.statementSync;fresh.statementCustomerSync=draft.statementCustomerSync}
  if(signature[paymentMethodSignatureIndex]!==before[paymentMethodSignatureIndex]){
    fresh.paymentMethod=draft.paymentMethod
  }
  if(signature[22]!==before[22]){
    fresh.invoiceRequirementOverride=draft.invoiceRequirementOverride
    if(usesSubClientDocumentSettings(fresh))fresh.subClientInvoiceRequired=draft.invoiceRequirementOverride
  }
  editor.value={...fresh}
  if(previousReviewKey===reviewKey.value)editor.value.documentReviewReason=previousReviewReason
  pricingModeOnlySignature.value=modeOnly?editorSignature():null
}
const canSyncEditorPrices=computed(()=>!!editor.value.prices?.length&&editor.value.prices.every(row=>!row.needsPriceReview&&row.languagePair&&row.currency&&Number(row.unitSize||1)>0&&resolveRateQuantity(editor.value.wordCountMatrix,row.metric).metric&&(row.taxPrices?.unitPriceExclTax!=null||row.taxPrices?.unitPriceInclTax!=null)))
async function prepareEditorSync(){await rebaseEditorAfterLibrary();if(!canSyncEditorPrices.value){ElMessage.warning('请填写语种方向、币种、明确计量单位及至少一个单价');return false}return {order_id:editor.value.id,version:treeVersion,billing_month:editor.value.billingMonth,prices:editor.value.prices.map(row=>ratePayload({...row,reviewConfirmed:false}))}}
async function prepareEditorRatePublish(){
  const {rootId,id}=editor.value
  const savedPrices=JSON.parse(original.value||'[]')[2]
  if(JSON.stringify(editor.value.prices.map(ratePayload))!==JSON.stringify(savedPrices)){
    throw new Error('请先保存当前单价，再同步到客户管理')
  }
  const data=await getCustomerFinanceProject(rootId)
  const node=findFinanceOrder(data.item,id)?.order
  if(!node || data.version!==treeVersion)throw new Error('订单已变化，请刷新后再同步')
  return {data,node}
}

function missingOrders(row,key){
  const missing=row.missingChildOrders?.[key]||[]
  return key==='unitPrice'&&row.priceDirectionMismatches?.length?missing.filter(no=>!row.priceDirectionMismatches.includes(no)):missing
}
async function openMissingChild(row,orderNo){
  const rootId=row.rootId||row.root_id||row.id
  const find=node=>(node.orderNo||node.order_no)===orderNo?node:(node.children||[]).map(find).find(Boolean)
  try{const target=find(row)||find((await getCustomerFinanceProject(rootId)).item);if(target)await openAggregateOrder(rootId,target.id)}catch(e){ElMessage.error(getLocalizedErrorMessage(e,'子订单加载失败'))}
}
async function openAggregateOrder(rootId,id){
  return openEditor({rootId,id})
}
async function openMotherSettlement(){
  const rootId=editor.value.rootId
  const openMerged=hasSettlementTab.value
  if(rootId&&await openAggregateOrder(rootId,rootId)&&openMerged){
    openMergedSettlementTab()
  }
}
function openMergedSettlementTab(){
  settlementTab.value='merged'
  editorBody.value?.closest('.el-dialog__body')?.scrollTo({top:0})
}
async function confirmEditorDiscard(title){
  if(!editorDirty.value)return true
  try{
    await ElMessageBox.confirm('放弃后，本次对计价方式、价格和付款信息的修改均不会保存。',title,{type:'warning',confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})
    return true
  }catch{return false}
}
async function closeEditor(done){
  if(saving.value||editorLoading.value||switchingOrder.value||!await confirmEditorDiscard('关闭编辑'))return
  pricingModeBeforeSwitch=null
  pricingModeOnlySignature.value=null
  if(typeof done==='function')done();else editorVisible.value=false
}
async function clearAllFinance(){
  const payments=hasIncomingPayment(editor.value)?'。本单已关联进账核对，保留付款信息':'及付款信息'
  try{await ElMessageBox.confirm('将清空当前窗口可填写的单价、金额、内部说明、客户说明、单据需求'+payments+'。保存时也会清除客户管理中对应的参考价。订单号、关联项目、工作量统计和下级汇总信息保留。原数据保留在修改记录中。是否继续？','清空价格与付款',{type:'warning',confirmButtonText:'确认清空',cancelButtonText:'取消',closeOnClickModal:false})}catch{return}
  editor.value=clearFinanceForm(editor.value,newCustomerRate)
  saveError.value='';formRef.value?.clearValidate()
}
async function save(){
  if(saving.value||!canWrite)return
  const reviewReason=editor.value.documentReviewReason?.trim()||''
  if(reviewApplicable.value && reviewSnapshot.value.length && !reviewReason){
    settlementTab.value='order'
    reviewReasonError.value='请填写保留差异的理由，或先统一单据需求和计费口径'
    await locateReviewReason()
    return
  }
  const activeForm=formRef.value
  if((localTarget.value||pricingModeOnlySignature.value!==editorSignature())&&!await activeForm?.validate().catch(()=>false)){
    if(showMergedSettlement.value&&orderSettlementBody.value?.querySelector('.is-error')){
      settlementTab.value='order'
      await nextTick()
      await activeForm?.locateFirstError()
    }
    return
  }
  const signature=editorSignature()
  const modeOnly=!localTarget.value&&pricingModeOnlySignature.value===signature
  const paymentChanged=paymentConfirmationDirty.value||paymentDetailsDirty.value
  const draft=editor.value
  const paymentMethod=changedPaymentMethod()
  const baseline=JSON.parse(original.value||'[]')
  const totalAdjustment=Object.fromEntries(Object.entries(totalAdjustmentPatchKeys)
    .filter(([key],index)=>(draft[key]??null)!==(baseline[25+index]??null))
    .map(([key,field])=>[field,draft[key]??null]))
  const taxChange=(draft.billingTaxMode!==baseline[15] || (draft.unifiedBillingTaxMode??null)!==baseline[23]) && draft.billingTaxMode!=null
    ? draft.billingTaxMode : undefined
  let paymentOnly=false
  const feesChanged=JSON.stringify(draft.additionalFees||{})!==JSON.stringify(baseline.at(-1)||{})
  const reviewChanged=reviewApplicable.value && (documentReviewOutstanding.value ||
    reviewReason!==(savedDocumentReview.value?.reason||''))
  if(!localTarget.value&&(paymentChanged||paymentMethod||taxChange||documentRequirementsChanged.value||reviewChanged||feesChanged)&&original.value){
    // These two positions in editorSignature represent the payment confirmation and details.
    paymentOnly=JSON.parse(signature).every((value,index)=>
      index===8||index===15||index===16||index===paymentMethodSignatureIndex||index===baseline.length-1||
      (!draft.quotationRequired&&index===12&&value==null)||
      [10,22,23,24].includes(index)||
      ([11,13,19,20].includes(index)&&draft.statementRequiredDirty)||
      JSON.stringify(value)===JSON.stringify(baseline[index]))
  }
  if(!modeOnly&&!paymentOnly&&!editor.value.priceAggregate&&editor.value.pricingMode!=='fixed'&&editor.value.prices.some(p=>p.needsPriceReview))return ElMessage.warning('计价条件已变化，请先核实或修改标红单价')
  if(!modeOnly&&!paymentOnly&&!editor.value.priceAggregate&&editor.value.pricingMode!=='fixed'&&!editor.value.prices.length&&!isClearedFinanceForm(editor.value))return ElMessage.warning('请至少填写一条语种单价')
  if(!modeOnly&&!paymentOnly&&!editor.value.fixedPricingFrom&&!editor.value.priceAggregate&&editor.value.pricingMode==='fixed'&&editor.value.adjustedTotal==null&&editor.value.adjustedTotalInclTax==null&&editor.value.totalAdjustmentExcl==null&&editor.value.totalAdjustmentIncl==null&&!isClearedFinanceForm(editor.value))return ElMessage.warning('请填写固定收费金额')
  if(saving.value||!editorVisible.value||activeForm!==formRef.value)return
  if(localTarget.value){saving.value=true;try{await saveLocalFinance()}catch(e){saveError.value=getLocalizedErrorMessage(e,'付款保存失败，当前输入已保留')}finally{saving.value=false}return}
  let committed=false
  saving.value=true;saveError.value=''
  try{
    const mode=draft.pricingMode||'metric'
    const orderMode=!isSplitSource(draft)&&draft.children?.length&&mode!==JSON.parse(original.value)[0]?mode:undefined
    const cleared=isClearedFinanceForm(draft)
    const paymentPayload={
      version:treeVersion,order_id:draft.id,
      payment_method:paymentMethod,
      payment_draft:paymentDetailsDirty.value?paymentDetailsPayload(draft.paymentDraft):undefined,
      payment_version:paymentDetailsDirty.value?draft.paymentVersion:undefined,
      payment_confirmation:paymentChanged?paymentWritePayload(draft.paymentConfirmation):undefined,
    }
    const documents=documentPayload()
    const taxPayload={billing_tax_mode:!draft.priceAggregate&&!draft.fixedPricingFrom?taxChange:undefined}
    const reviewPayload=reviewApplicable.value||savedDocumentReview.value
      ? {document_consistency_review:{snapshot:reviewSnapshot.value,reason:reviewReason}} : {}
    const reset=reviewRoot.value&&draft.id!==draft.rootId&&(!paymentOnly||feesChanged||taxChange)
      ?await parentChargeChoice(reviewRoot.value,draft.id):[]
    if(reset==null)return
    const parentPatch=reset.length?{reset_parent_amounts:reset}:{}
    const savedFinance=modeOnly
      ?await saveCustomerFinanceTable(draft.rootId,{version:treeVersion,order_id:draft.id,pricing_mode:mode,...reviewPayload,...parentPatch})
      :await saveCustomerFinanceProject(draft.rootId,paymentOnly?{...parentPatch,...documents,...paymentPayload,...reviewPayload,...taxPayload,additional_fees:feesChanged?serviceFeePayload(draft.additionalFees):undefined,documents_only:true}:{
        ...documents,
        ...paymentPayload,
        ...reviewPayload,
        ...parentPatch,order_pricing_mode:orderMode,clear_finance:cleared,
        total_adjustment:Object.keys(totalAdjustment).length?totalAdjustment:undefined,
        ...taxPayload,
        additional_fees:serviceFeePayload(draft.additionalFees),pricing_mode:draft.priceAggregate?'metric':mode,currency:draft.currency||'CNY',
        prices:draft.priceAggregate||mode==='fixed'||cleared?null:draft.prices.map(ratePayload),
        adjusted_total:draft.adjustedTotal??null,adjusted_total_incl_tax:draft.adjustedTotalInclTax??null,
        explanation:draft.explanation||'',customer_explanation:draft.customerExplanation||'',billing_month:draft.billingMonth||null,
      })
    committed=true
    syncSavedFinanceRows(savedFinance.item)
    if(paymentPayload.payment_method||draft.statementRequiredDirty||taxChange){
      const savedOrder=findFinanceOrder(savedFinance.item,draft.id)?.order||savedFinance.item
      draft.paymentMethod=savedFinance.item.paymentMethod
      draft.statementRequired=savedOrder.statementRequired
      draft.statementUpdatedAt=savedFinance.item.updatedAt
      if(documentParent.value?.id===draft.rootId){
        documentParent.value.paymentMethod=draft.paymentMethod
        documentParent.value.statementRequired=savedFinance.item.statementRequired
        documentParent.value.statementRequiredExplicit=savedFinance.item.statementRequiredExplicit
      }
    }
    notifyStatementCustomerSync(documents.statement_customer_sync)
    if(paymentOnly && !paymentChanged){
      applyDocumentDraft(true)
    }else{
      await updateProjectFormFinance(savedFinance.item.paymentConfirmation,savedFinance.savedChargeItems)
    }
    if(!paymentOnly)applyDocumentDraft(true)
    draft.paymentConfirmation=paymentConfirmationForm(savedFinance.item.paymentConfirmation)
    draft.paymentDraft=paymentDetailsForm(savedFinance.payment?.payments)
    draft.paymentVersion=savedFinance.payment?.version||''
    original.value=editorSignature()
    originalPaymentConfirmation.value=JSON.stringify(draft.paymentConfirmation)
    originalPaymentDetails.value=paymentDetailsSignature(draft.paymentDraft)
    pricingModeOnlySignature.value=null
    editorVisible.value=false
    offerPriceSync(savedFinance)
    ElMessage.success('价格与付款已保存')
    notifyCustomerFinanceHistory(draft.clientId)
    if(usesSubClientDocumentSettings(draft) && (taxChange||documents.quotation_required!==undefined||documents.invoice_required!==undefined))notifyInvoiceParties({kind:'sub-client-finance',clientId:draft.clientId,subClientId:draft.subClientId})
    const financeFields=[
      documents.quotation_required!==undefined && 'quotationRequired',
      documents.statement_required!==undefined && 'statementRequired',
      (taxChange||paymentPayload.payment_method) && 'statementRequired',
      documents.invoice_required!==undefined && 'invoiceRequired',
    ].filter(Boolean)
    if(financeFields.length || paymentPayload.payment_method || taxChange || draft.statementRequiredDirty || !paymentOnly){
      window.dispatchEvent(new CustomEvent('translation-statements-changed',{
        detail:{projectId:draft.rootId,clientId:savedFinance.item.clientId,source:financePaymentSource,
          financeItem:savedFinance.item,financeFields,syncScope:!!taxChange&&isGroupedSettlement(draft.paymentMethod)},
      }))
    }
    notifyPaymentChanged(draft.rootId,editor.value.paymentConfirmation,financePaymentSource)
    emit('saved')
    if(!props.editorOnly)void load({fromTable:true})
    if(savedFinance.settlementModeNotice)await showSettlementModeNotice(savedFinance)
  }
  catch(e){
    const review=e.rawDetail||e.response?.data?.detail
    if(committed||review?.code==='finance_saved_refresh_failed'){
      editorVisible.value=false
      ElMessage.warning('价格与付款已保存，但页面同步失败。请重新打开项目核实，勿重复提交。')
      if(!props.editorOnly)void load({fromTable:true})
      return
    }
    if(review?.code==='document_consistency_review'){
      serverDocumentReview.value=review
      reviewReasonError.value=review.message
      await locateReviewReason()
    }else{
      saveError.value=financeSaveError(e,getLocalizedErrorMessage(e,'保存失败，请检查收费明细；如项目已被其他人修改，请重新打开后编辑'))
      ElMessage.error(saveError.value)
    }
  }
  finally{saving.value=false}
}

watch(()=>[editor.value.pricingMode,editor.value.adjustedTotal,editor.value.adjustedTotalInclTax],()=>{if(isClearedFinanceForm(editor.value)||editor.value.pricingMode==='fixed'&&hasFixedFeeAmount(editor.value))formRef.value?.clearValidate('adjustedTotal')})
const pricingModeSwitching=ref(false)
function pricingModeSnapshot(order){
  const fields=['pricingMode','priceAggregate','prices','adjustedTotal','adjustedTotalInclTax','totalAdjustment','billingTaxMode','effectiveBillingTaxMode','totalsExclTax','totalsInclTax','billingTotals']
  return Object.fromEntries(fields.map(field=>[field,copySavedValue(order[field])]))
}
async function changePricingMode(next){
  if(pricingModeSwitching.value||saving.value||editor.value.fixedPricingFrom||next===editor.value.pricingMode)return
  const priorSignature=editorSignature()
  const clean=!editorDirty.value
  const modeOnly=clean||pricingModeOnlySignature.value===priorSignature
  if(modeOnly&&pricingModeBeforeSwitch&&pricingModeOnlySignature.value===priorSignature&&next===pricingModeBeforeSwitch.pricingMode){
    Object.assign(editor.value,pricingModeBeforeSwitch)
    pricingModeBeforeSwitch=null
    pricingModeOnlySignature.value=null
    formRef.value?.clearValidate()
    return
  }
  const snapshot=clean?pricingModeSnapshot(editor.value):pricingModeBeforeSwitch
  pricingModeSwitching.value=true
  try{
    const switched=await requestPricingModeSwitch(editor.value,next,{
      hasChildren:aggregatesOrderPrices(editor.value),
      createRate:()=>newOrderRate(editor.value),
      confirm:message=>ElMessageBox.confirm(message,'切换计价方式',{type:'warning',confirmButtonText:'继续并清除',cancelButtonText:'取消',closeOnClickModal:false}),
    })
    if(switched){
      pricingModeBeforeSwitch=modeOnly?snapshot:null
      pricingModeOnlySignature.value=modeOnly?editorSignature():null
      formRef.value?.clearValidate()
    }
  }finally{pricingModeSwitching.value=false}
}
async function updateProjectFormFinance(paymentConfirmation,savedChargeItems){
  const target=projectFormTarget.value?.id===editor.value.id?projectFormTarget.value:null
  if(!target){
    if(documentParent.value)documentParent.value.paymentConfirmation=copySavedValue(paymentConfirmation)
    return
  }
  if(Array.isArray(savedChargeItems)){
    target.customerChargeItems=copySavedValue(savedChargeItems)
    if(documentParent.value)documentParent.value.paymentConfirmation=copySavedValue(paymentConfirmation)
    return
  }
  const project=await getProject(editor.value.rootId,{timeout:60000})
  const owner=target.id===project.id?project:(project.subOrders||[]).find(row=>row.id===target.id)
  if(!owner)throw new Error('已保存价格，但项目表单关联订单已变化，请重新打开项目')
  target.customerChargeItems=copySavedValue(owner.customerChargeItems||[])
  if(documentParent.value)documentParent.value.paymentConfirmation=copySavedValue(project.paymentConfirmation)
}
async function persistForForm(target,saved,parent=saved){
  const draft=pendingFormFinance.get(target)
  if(!draft)return
  const rootId=saved.parentProjectId||parent.id||saved.id
  const data=await getCustomerFinanceProject(rootId)
  const find=node=>node.id===saved.id?node:(node.children||[]).map(find).find(Boolean)
  const owner=find(data.item)
  if(!owner)throw new Error('项目已保存，请重新打开价格与付款补充客户说明')
  const payload={version:data.version,order_id:owner.id,record_initial_finance:true,additional_fees:serviceFeePayload(draft.additionalFees),customer_explanation:draft.customerExplanation}
  if(!owner.priceAggregate&&draft.pricingMode!=='fixed'&&draft.prices.length)payload.prices=draft.prices.map((row,index)=>ratePayload({...row,id:owner.prices?.[index]?.id||null}))
  await saveCustomerFinanceTable(rootId,payload)
  if(draft.statementChanged||draft.paymentMethod||Object.keys(draft.documents||{}).length||draft.billingTaxMode){
    const latest=await getCustomerFinanceProject(rootId)
    await saveCustomerFinanceProject(rootId,{
      version:latest.version,order_id:owner.id,documents_only:true,record_initial_finance:true,
      ...draft.documents,
      payment_method:draft.paymentMethod,
      billing_tax_mode:!owner.priceAggregate&&!owner.fixedPricingFrom&&draft.billingTaxMode?draft.billingTaxMode:undefined,
      statement_required:draft.statementChanged?draft.statementRequired:undefined,
      statement_sync:draft.statementSync,
    })
    window.dispatchEvent(new CustomEvent('translation-statements-changed',{detail:{projectId:rootId}}))
  }
  notifyCustomerFinanceHistory(draft.clientId)
  pendingFormFinance.delete(target)
}
async function openForForm(target,parent=target,motherType,motherVariant){
  const certificate = target===parent ? (motherType ? {category:motherType,variant:motherVariant} : null) : target.certificate
  if(target.id){
    if(await openEditor({id:target.id,rootId:parent.id||target.id})){
      documentParent.value=parent;projectFormTarget.value=target
    }
    return
  }
  financeModule.value='translation'
  if(!canWrite)return
  localTarget.value=target;localPaymentParent.value=parent;documentParent.value=parent;linkedQuotationVisible.value=false
  const rootPayment=parent.id?await getCustomerFinanceProject(parent.id):null
  const charges=target.customerChargeItems||[],first=charges[0]
  const prices=charges.filter(row=>row.pricingMode==='metric').map(row=>({id:row.id,projectSubtype:row.projectSubtype||null,languagePair:row.languagePair||target.languagePair||parent.languagePair||'',amount:row.unitPriceExclTax??row.unitPriceInclTax,taxPrices:taxPriceForm(row),currency:row.currency||'CNY',metric:row.quantityBasis||row.metricType,unitSize:Number(row.unitSize||1)}))
  editor.value={...documentDraft(parent),certificate,certificateCategory:certificate?.category,clientShortName:parent.clientShortName,paymentPlanStatementTotals:rootPayment?.item.paymentPlanStatementTotals,paymentConfirmation:paymentConfirmationForm(rootPayment?.item.paymentConfirmation||parent.paymentConfirmation),paymentDraft:paymentDetailsForm(rootPayment?.payment?.payments||parent.paymentDraft||[]),paymentVersion:rootPayment?.payment?.version||parent.paymentVersion||'',id:target.id||'',rootId:parent.id||'',orderNo:target.orderNo||target.subOrderNo||'新增项目',projectName:target.sourceFileName||target.projectName||target.subProjectName||'',projectSubtypes:parseTranslationServiceContent(target.serviceContent||parent.serviceContent).selected,languagePair:target.languagePair||parent.languagePair||'',clientId:parent.clientId,wordCountMatrix:JSON.parse(JSON.stringify(target.wordCountMatrix||{})),children:[],pricingMode:first?.pricingMode||'metric',currency:first?.currency||'CNY',prices:prices.length?prices:[newOrderRate({languagePair:target.languagePair||parent.languagePair,projectSubtypes:parseTranslationServiceContent(target.serviceContent||parent.serviceContent).selected})],adjustedTotal:first?.totalExclTax==null?undefined:Number(first.totalExclTax),adjustedTotalInclTax:first?.totalInclTax==null?undefined:Number(first.totalInclTax),billingMonth:orderStatementMonth(target.orderNo||target.subOrderNo||parent.orderNo)||first?.billingMonth||null,explanation:first?.remarks||'',customerExplanation:pendingFormFinance.get(target)?.customerExplanation||'',billingTaxMode:pendingFormFinance.get(target)?.billingTaxMode||null}
  if(pendingFormFinance.has(target)){editor.value.prices=copySavedValue(pendingFormFinance.get(target).prices);editor.value.additionalFees=copySavedValue(pendingFormFinance.get(target).additionalFees||{})}
  const pendingDocuments=pendingFormFinance.get(target)?.documents||{}
  editor.value.clientName=parent.clientName
  editor.value.subClientId=parent.subClientId
  editor.value.subClientShortName=parent.subClientShortName
  if(rootPayment){
    editor.value.customerDocumentDefaults=rootPayment.item.customerDocumentDefaults||{}
    editor.value.customerDocumentSources=rootPayment.item.customerDocumentSources||{}
  }
  if(pendingDocuments.invoice_required!=null)editor.value.invoiceRequirementOverride=pendingDocuments.invoice_required
  const pendingPaymentMethod=pendingFormFinance.get(target)?.paymentMethod
  if(rootPayment){
    editor.value.statementRequired=rootPayment.item.statementRequired
    editor.value.paymentMethod=paymentMethodFor(rootPayment.item)
  }
  if(pendingPaymentMethod)editor.value.paymentMethod=pendingPaymentMethod
  if(pendingFormFinance.get(target)?.statementChanged)editor.value.statementRequired=pendingFormFinance.get(target).statementRequired
  editor.value.statementSync=pendingFormFinance.get(target)?.statementSync||null
  editor.value.statementCustomerSync=pendingFormFinance.get(target)?.statementCustomerSync||null
  editor.value.statementRequiredDirty=!!pendingFormFinance.get(target)?.statementChanged
  originalPrices.value=JSON.parse(JSON.stringify(editor.value.prices));referencePrices.value=[];saveError.value='';pricingModeOnlySignature.value=null;original.value='';clearFieldSearch();editorVisible.value=true;await nextTick();original.value=editorSignature();originalPaymentConfirmation.value=JSON.stringify(editor.value.paymentConfirmation);originalPaymentDetails.value=paymentDetailsSignature(editor.value.paymentDraft)
  if(parent.clientId){
    editorLoading.value=true
    try{await loadNewOrderCustomerSettings(target,parent)}
    finally{editorLoading.value=false}
  }
}
async function loadNewOrderCustomerSettings(target,parent){
  const draft=editor.value
  const clientId=parent.clientId
  const baseline=editorSignature()
  const subClientId=parent.subClientId
  const [preference,rates,subRates]=await Promise.allSettled([
    getStatementPreference(clientId),getCustomerTranslationRates(clientId),
    subClientId ? getCustomerTranslationRates(clientId,{params:{sub_client_id:subClientId}}) : null,
  ])
  if(!editorVisible.value||localTarget.value!==target||editor.value!==draft||parent.clientId!==clientId||parent.subClientId!==subClientId)return
  const dirty=editorSignature()!==baseline||baseline!==original.value
  if(preference.status==='fulfilled'){
    const data=preference.value
    const defaults={
      quotationRequired:data.quotation_required,
      statementRequired:['required','not_required'].includes(data.statement_default)?data.statement_default==='required':null,
      invoiceRequired:data.invoice_required,
      paymentMethod:data.payment_method?paymentMethodFor({paymentMethod:data.payment_method}):null,
    }
    const fields={quotationRequired:'quotationRequired',statementRequired:'statementRequired',invoiceRequired:'invoiceRequirementOverride',paymentMethod:'paymentMethod'}
    const explicit={quotationRequired:parent.quotationRequired===true||pendingFormFinance.get(target)?.documents?.quotation_required!=null,statementRequired:parent.statementRequiredExplicit,
      invoiceRequired:typeof draft.invoiceRequirementOverride==='boolean',paymentMethod:!!pendingFormFinance.get(target)?.paymentMethod}
    draft.customerDocumentDefaults=defaults
    draft.customerPreferenceRevision=data.revision
    if(!dirty&&!parent.id){
      const full= draft.paymentConfirmation?.isPaid && draft.paymentConfirmation?.paymentOption==='full'
      for(const [field,key] of Object.entries(fields)){
        if(defaults[field]==null||explicit[field])continue
        if(full && field==='statementRequired'&&defaults[field]===true)continue
        draft[key]=defaults[field]
        draft.customerDocumentSources[field]=true
      }
      if(!draft.customerDocumentSources.paymentMethod)draft.paymentMethod=paymentMethodFor(draft)
    }
  }
  if(rates.status==='fulfilled' || subRates.value){
    draft.certificateRates=rates.value?.certificateRates
    referencePrices.value=preferredCustomerRates(rates.value?.items,subRates.value?.items)
    if(!dirty&&draft.pricingMode!=='fixed'){
      const empty = !target.customerChargeItems?.length && !pendingFormFinance.has(target)
      const matched = empty ? newCertificatePrices(draft) : []
      const inherited = empty && !matched.length ? customerPricesForDirections(draft.languagePair?.split('；')[0],referencePrices.value,draft.wordCountMatrix,draft.projectSubtypes) : []
      if(matched.length)draft.prices=matched
      else if(inherited.length){
        if(!inherited[0].projectSubtype&&draft.projectSubtypes?.length===1)inherited[0].projectSubtype=draft.projectSubtypes[0]
        draft.prices=inherited
      }
      else for(const price of draft.prices) {
        if (!fillCertificatePrice(draft,price)) fillCustomerReferencePrice(price,referencePrices.value,draft.wordCountMatrix)
      }
    }
  }
  if(!dirty)original.value=editorSignature()
  const failure=[preference,rates,subRates].find(result=>result.status==='rejected')
  if(failure)saveError.value=getLocalizedErrorMessage(failure.reason,'客户笔译财务设置加载失败')
}
async function saveLocalFinance(){
  if(editor.value.rootId&&(paymentDetailsDirty.value||paymentConfirmationDirty.value)){
    const fresh=await getCustomerFinanceProject(editor.value.rootId)
    const saved=await saveCustomerFinanceProject(editor.value.rootId,{version:fresh.version,order_id:editor.value.rootId,documents_only:true,payment_draft:paymentDetailsDirty.value?paymentDetailsPayload(editor.value.paymentDraft):undefined,payment_version:editor.value.paymentVersion,payment_confirmation:paymentWritePayload(editor.value.paymentConfirmation)})
    editor.value.paymentConfirmation=paymentConfirmationForm(saved.item.paymentConfirmation)
    editor.value.paymentDraft=paymentDetailsForm(saved.payment?.payments);editor.value.paymentVersion=saved.payment?.version||''
    notifyPaymentChanged(editor.value.rootId,editor.value.paymentConfirmation,financePaymentSource)
  }
  const paymentMethod=changedPaymentMethod()||pendingFormFinance.get(localTarget.value)?.paymentMethod
  const previous=pendingFormFinance.get(localTarget.value)
  const documents={...previous?.documents}
  if(changedCustomerDocuments.value.includes('quotationRequired'))documents.quotation_required=editor.value.quotationRequired
  if(changedCustomerDocuments.value.includes('invoiceRequired'))documents.invoice_required=editor.value.invoiceRequirementOverride
  pendingFormFinance.set(localTarget.value,{additionalFees:copySavedValue(editor.value.additionalFees||{}),prices:copySavedValue(editor.value.prices),customerExplanation:editor.value.customerExplanation||'',pricingMode:editor.value.pricingMode,billingTaxMode:editor.value.billingTaxMode||null,statementSync:editor.value.paymentMethod==='special'?editor.value.statementSync:undefined,statementCustomerSync:editor.value.paymentMethod==='special'?editor.value.statementCustomerSync:undefined,statementRequired:editor.value.statementRequired,statementChanged:editor.value.statementRequiredDirty||previous?.statementChanged,paymentMethod,documents,clientId:editor.value.clientId})
  applyDocumentDraft(false)
  localPaymentParent.value.paymentConfirmation=JSON.parse(JSON.stringify(editor.value.paymentConfirmation))
  localPaymentParent.value.paymentDraft=paymentDetailsPayload(editor.value.paymentDraft)
  localPaymentParent.value.paymentVersion=editor.value.paymentVersion
  if(editor.value.pricingMode!=='fixed'&&editor.value.prices.some(row=>row.syncDirectionFrom!=null)){
    localTarget.value.languagePair=syncedOrderDirection(editor.value.languagePair,editor.value.prices)
  }
  const old=localTarget.value.customerChargeItems||[]
  if(editor.value.pricingMode==='fixed')localTarget.value.customerChargeItems=[{id:old.length===1&&old[0].pricingMode==='fixed'?old[0].id:null,sequenceNo:1,itemName:'翻译费',pricingMode:'fixed',currency:editor.value.currency||'CNY',totalExclTax:editor.value.adjustedTotal??null,totalInclTax:editor.value.adjustedTotalInclTax??null,unitPriceExclTax:null,unitPriceInclTax:null,unitSize:null,metricType:null,billingMonth:editor.value.billingMonth||null,remarks:editor.value.explanation||''}]
  else localTarget.value.customerChargeItems=editor.value.prices.map((price,index)=>({id:price.id||null,sequenceNo:index+1,itemName:'翻译费',pricingMode:'metric',metricType:resolveRateQuantity(editor.value.wordCountMatrix,price.metric).metric,quantityBasis:price.metric,languagePair:price.languagePair,projectSubtype:price.projectSubtype||null,unitSize:price.unitSize||1,unitPriceExclTax:price.taxPrices?.unitPriceExclTax??null,unitPriceInclTax:price.taxPrices?.unitPriceInclTax??null,currency:price.currency||'CNY',totalExclTax:index===0?editor.value.adjustedTotal??null:price.taxPrices?.totalExclTax??null,totalInclTax:index===0?editor.value.adjustedTotalInclTax??null:price.taxPrices?.totalInclTax??null,billingMonth:editor.value.billingMonth||null,remarks:editor.value.explanation||''}))
  original.value=editorSignature();originalPaymentConfirmation.value=JSON.stringify(editor.value.paymentConfirmation);originalPaymentDetails.value=paymentDetailsSignature(editor.value.paymentDraft);editorVisible.value=false;emit('saved');ElMessage.success('财务填写已保留，保存项目后生效')
}
async function editPaymentProject(row){const rootId=row.rootId||row.root_id||row.id;if(editorVisible.value&&editor.value.id===row.id)return;await openAggregateOrder(rootId,row.id)}
async function reviewInvoicePricing(row) {
  if (editorVisible.value && editor.value.id === row.id) {
    financeModule.value = 'translation'
    invoiceReview.value = true
  } else if (!await openEditor({ ...row, rootId: row.rootId || row.id }, 0, true)) {
    return
  }
  paymentVisible.value = false
  linkedPaymentVisible.value = false
  await nextTick()
  locateInvoiceRequirement()
}
function openPaymentManagement(){paymentScopeOrder.value=null;paymentVisible.value=true}
async function openLinkedPayment(){if(editor.value.rootId)linkedPaymentVisible.value=true}
function onPaymentSaved(result){
  paymentContextId.value=String(result.project_id||result.projectId||paymentContextId.value)
  if(editor.value.rootId===paymentContextId.value){
    if(!paymentConfirmationDirty.value&&!paymentDetailsDirty.value)void onLinkedPaymentSaved(result)
    else {
      saveError.value='该订单付款已在另一窗口保存，当前付款草稿保留，请打开付款情况核对'
      // 付款草稿冲突不应阻止其他已保存价格字段同步。
      if(editorVisible.value)void rebaseEditorAfterLibrary().catch(e=>{saveError.value=getLocalizedErrorMessage(e,'关联价格同步失败，当前输入已保留')})
    }
  }
  if(!props.editorOnly)void load()
}
function onPaymentChanged(event){
  if(!event.detail?.projectId||[financePaymentSource,`${financePaymentSource}-management`,`${financePaymentSource}-linked`].includes(event.detail.source))return
  if(paymentSummary.value?.orders?.some(order=>order.id===event.detail.projectId))void loadPaymentSummary()
  onPaymentSaved({project_id:event.detail?.projectId,confirmation:event.detail?.confirmation})
}

async function onLinkedPaymentSaved(result){
  if(!original.value||!editor.value.rootId)return
  saveError.value=''
  const before=JSON.parse(original.value)
  editor.value.paymentConfirmation=paymentConfirmationForm(result.confirmation)
  originalPaymentConfirmation.value=JSON.stringify(editor.value.paymentConfirmation)
  before[8]=paymentConfirmationInput(editor.value.paymentConfirmation)
  if(result.payments){
    editor.value.paymentDraft=paymentDetailsForm(result.payments)
    editor.value.paymentVersion=result.version
    before[16]=paymentDetailsPayload(editor.value.paymentDraft)
  }
  originalPaymentDetails.value=paymentDetailsSignature(editor.value.paymentDraft)
  original.value=JSON.stringify(before)
  for(const parent of new Set([documentParent.value,localPaymentParent.value]))if(parent)parent.paymentConfirmation=JSON.parse(originalPaymentConfirmation.value)
  try{await rebaseEditorAfterLibrary()}catch(e){saveError.value=getLocalizedErrorMessage(e,'付款已保存，价格版本读取失败，请重新打开价格与付款核对')}
  void loadPaymentSummary()
  emit('saved')
}
watch(()=>JSON.stringify([filters.projectStatus,props.initialMonth,props.previewMonths,props.previewMode,props.managerQuery]),()=>{projectPreview.value=null})
watch(projectPreview,value=>{if(!value)emit('statement-preview-change',null)},{flush:'sync'})
let preservePreviewRefresh=false
watch(rows,(value,old)=>{if(projectPreview.value&&!preservePreviewRefresh&&JSON.stringify(value)!==JSON.stringify(old))projectPreview.value=null},{flush:'sync'})
watch([statementSelected,rows],()=>{if(props.statementClientView)emit('statement-selection-change')},{flush:'post'})
watch(()=>props.clientIds.join(','),()=>{if(props.statementClientView)search()})
const clientSummary = computed(() => ({
  loading: loading.value, error: error.value,
  ...subtotals.value.find(row => String(row.clientId) === String(props.clientId)),
}))
defineExpose({editPaymentProject,openInvoiceStatement,clientSummary,specialOriginalTotals:computed(()=>subtotals.value[0]),openForForm,persistForForm,openOrderPricing:openEditor,statementSelection,previewProjects,reloadProjects:load,flushTableEdits:()=>tableEditing.flush()})

watch(()=>[props.clientId,props.subClientId],search)
watch(()=>JSON.stringify([props.initialMonth,props.periodNumber,props.previewMonths||[],props.managerQuery]),()=>{if(props.statementClientView){filters.month=props.initialMonth||'';search()}})
onBeforeUnmount(()=>pendingEditorOpen?.abort())
onMounted(()=>{if(!props.editorOnly)void load()})
function showsCustomer(clientId){
  return !!clientId&&((editorVisible.value&&String(editor.value.clientId)===String(clientId))||
    (!props.editorOnly&&rows.value.some(row=>String(row.clientId)===String(clientId))))
}
function onCustomerRatesSaved(event){
  refreshStatementStatus(event)
  if(event.detail?.fromCustomer&&showsCustomer(event.detail?.clientId)){
    ElMessage.info('客户参考价已按确认范围同步至匹配订单。')
  }
}
function refreshStatementStatus(event){
  void loadPaymentSummary()
  if(event?.detail?.source===financePaymentSource)return
  if(!props.editorOnly){if(event?.detail?.preserveStatementPreview){preservePreviewRefresh=true;void load({fromTable:true}).finally(async()=>{await nextTick();preservePreviewRefresh=false})}else void load({fromTable:true})}
  if(event?.detail?.financeItem)syncMergedFinanceForm(event.detail.financeItem,event.detail.financeFields)
  const {projectId,clientId,subClientId}=event?.detail||{}
  if(!editorVisible.value||saving.value||localTarget.value||!original.value)return
  if(clientId&&String(editor.value.clientId)!==String(clientId))return
  if(subClientId&&editor.value.subClientId!==subClientId)return
  if(projectId&&editor.value.rootId!==projectId&&!event.detail?.syncScope)return
  const refresh=async()=>{
    if(event?.detail?.syncScope===true && editor.value.rootId!==projectId){
      const latest=await getCustomerFinanceProject(editor.value.rootId)
      await rebaseEditorAfterLibrary(latest)
      syncMergedFinanceForm(latest.item,event.detail.financeFields)
      return
    }
    await rebaseEditorAfterLibrary()
  }
  void refresh().catch(error=>{
    saveError.value=getLocalizedErrorMessage(error,'项目财务刷新失败，当前填写已保留')
  })
}
function onCustomerStatementPreferenceSaved(event){
  if(!event.detail?.fromProject&&showsCustomer(event.detail?.clientId)){
    ElMessage.info('客户管理已更新单据和结算设置，请核对同步结果')
  }
  if(localTarget.value&&editorVisible.value&&String(event.detail?.clientId)===String(editor.value.clientId)){
    void loadNewOrderCustomerSettings(localTarget.value,localPaymentParent.value)
  }
  if(!event.detail?.fromProject||!saving.value)refreshStatementStatus(event)
}
function refreshWordCounts(event){
  const {entityType,entityId}=event.detail||{}
  refreshStatementStatus({detail:{projectId:entityType==='project'?entityId:undefined}})
}
function refreshSubClientFinance(event){
  if(event.detail?.kind==='billing-period'&&event.detail?.module==='translation')refreshStatementStatus({detail:{...event.detail,syncScope:true}})
  if(event.detail?.kind==='translation-finance')refreshStatementStatus(event)
  if(event.detail?.kind==='customer-statement-settings')onCustomerStatementPreferenceSaved(event)
  if(event.detail?.kind==='sub-client-finance')refreshStatementStatus({detail:{
    clientId:event.detail.clientId,subClientId:event.detail.subClientId,syncScope:true,
    financeFields:['quotationRequired','statementRequired','invoiceRequired'],
  }})
}
connectInvoiceParties()
window.addEventListener(invoicePartiesEvent,refreshSubClientFinance)
onBeforeUnmount(()=>window.removeEventListener(invoicePartiesEvent,refreshSubClientFinance))
onMounted(()=>window.addEventListener('translation-word-count-saved',refreshWordCounts))
onBeforeUnmount(()=>window.removeEventListener('translation-word-count-saved',refreshWordCounts))
onMounted(()=>{connectPaymentSync();window.addEventListener('customer-statement-preference-saved',onCustomerStatementPreferenceSaved);window.addEventListener('translation-statements-changed',refreshStatementStatus);window.addEventListener('translation-finance-changed',onCustomerRatesSaved);window.addEventListener(paymentChangeEvent,onPaymentChanged)})
async function guardEditor(){if(!await tableEditing.flush())return false;if(!editorVisible.value)return true;if(saving.value)return false;await closeEditor();return !editorVisible.value}
onBeforeRouteLeave(guardEditor)
onBeforeRouteUpdate((to,from)=>to.params.module!==from.params.module||to.query.section!==from.query.section?guardEditor():true)
onBeforeUnmount(()=>{window.removeEventListener('customer-statement-preference-saved',onCustomerStatementPreferenceSaved);window.removeEventListener('translation-statements-changed',refreshStatementStatus);window.removeEventListener('translation-finance-changed',onCustomerRatesSaved);window.removeEventListener(paymentChangeEvent,onPaymentChanged);disposed=true;clearTimeout(timer);sequence++;controller?.abort()})
useProjectStatusSync('translation',rows,{enabled:()=>!props.editorOnly,onChanged:()=>{if(!loading.value&&!editorLoading.value)void load({fromTable:true})}})
usePrimaryManagerRefresh(search,()=>!props.editorOnly)
</script>

<style scoped>
@media print {
  .finance-keyword, :global(.dispatch-order-popover) { display: none !important; }
}
.statement-order-period{display:flex;flex-direction:column;align-items:flex-start;gap:4px;white-space:normal}.statement-order-period small{font-size:11px;line-height:1.5;color:var(--el-text-color-secondary)}.statement-client-finance .finance-order-index{flex-wrap:wrap;align-items:flex-start}

.finance-reference-content>.finance-reference-conflict{color:var(--el-color-warning-dark-2)}
.finance-settlement-tabs--single > :deep(.el-tabs__header) { display: none; }
.finance-order-index{display:flex;align-items:center;gap:4px;min-height:20px;line-height:20px;white-space:nowrap}
.finance-project-table--order-controls :deep(td.finance-order-index-cell > .cell){overflow:visible;padding-inline:4px}
.finance-project-table--order-controls .finance-order-index{gap:2px;flex-wrap:wrap}
.finance-project-table--order-controls .finance-order-index :deep(.table-expand-button){padding-inline:2px;gap:1px}
.finance-project-table--order-controls :deep(.el-table__expand-icon){display:none}
.statement-client-finance :deep(.finance-order-split-row .el-table__expand-icon){visibility:hidden;pointer-events:none}
.finance-client-group-header{display:inline-flex;align-items:center;gap:12px;white-space:nowrap}.finance-client-group-header small{color:var(--el-text-color-secondary)}.finance-client-group-header .el-pagination{margin:0}
.finance-language-directions{display:flex;align-items:center;gap:4px;min-width:0}.finance-direction-text{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.finance-language-directions .el-button{flex:none;padding:0}.finance-direction-details{max-height:min(360px,calc(100vh - 160px));overflow-y:auto;margin:0;padding-inline-start:20px;overflow-wrap:anywhere}
.finance-missing-orders{margin-top:4px}.finance-missing-orders :deep(.el-button){padding:0}.finance-missing-order-list{max-height:min(340px,calc(100vh - 150px));overflow:auto;margin:0;padding-inline-start:20px;overflow-wrap:anywhere;user-select:text}
.finance-settlement-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:12px}.finance-settlement-heading>h4{margin:0}
:global(.main-content:has(.finance-workspace)){padding-bottom:0!important;scroll-padding-bottom:0}
:global(.el-dialog.draggable-form-dialog.customer-statement-dialog>.el-dialog__body){padding-bottom:0;scroll-padding-bottom:0}
.customer-finance>:deep(.el-card__body){padding-bottom:0}
.finance-invoice-review :deep([data-field-key="invoiceRequired"]) {
  outline: 2px solid var(--el-color-primary);
  outline-offset: 4px;
  border-radius: 4px;
}
.finance-invoice-review :deep(.price-amount-filled .el-input-number .el-input__wrapper),
.finance-invoice-review :deep(.finance-adjusted-amount .finance-amount-filled .el-input__wrapper) {
  outline: 2px solid var(--el-color-primary);
}
.finance-total-heading.finance-total-heading--filled{background:#111;color:#fff;font-weight:400;border:1px solid #111;border-radius:4px;padding:2px 8px;box-sizing:border-box}.finance-total-heading.finance-total-heading--filled>small{color:#fff;font-weight:400}
.finance-settlement-row{--finance-total-caption-height:18px}.finance-settlement-row--fixed{--finance-total-caption-height:0px}@media(min-width:1001px){.finance-settlement-row .finance-notes-grid :deep(.el-textarea__inner){height:calc(5mm + var(--finance-total-caption-height) + var(--el-component-size,32px));min-height:calc(5mm + var(--finance-total-caption-height) + var(--el-component-size,32px))}}
.finance-total-line>.finance-calculated-amount,.finance-total-line>.finance-adjusted-amount{display:flex;flex-direction:column;gap:4px;align-self:flex-start}.finance-total-line>.finance-calculated-amount>small,.finance-total-line>.finance-adjusted-amount>small{position:static;display:block;height:14px;line-height:14px}.finance-amount-filled :deep(.el-input__inner){color:#111;font-weight:700;-webkit-text-fill-color:#111}
.finance-pricing-region{margin:16px 0;padding:16px;border:1px solid var(--el-border-color);border-radius:8px}.finance-pricing-region-title{font-size:14px;font-weight:700;margin:0 0 12px}
.finance-order-config{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:12px;margin:16px 0}
.finance-order-config>.finance-pricing-region{margin:0;min-width:0}

.finance-order-config :deep(.el-form-item:last-child){margin-bottom:0}
@media(max-width:880px){.finance-order-config{grid-template-columns:minmax(0,1fr)}.finance-order-config>.finance-pricing-region:first-child{grid-row:auto}}
.finance-statement-payment{display:flex;flex-direction:column;align-items:flex-start}
.finance-document-flag{display:flex;align-items:center;gap:2px;flex-wrap:wrap}
.finance-document-flag .el-checkbox{height:24px}
.finance-document-flag .el-select{width:100%;max-width:126px}
.finance-document-flag--invoice{width:100%;flex-wrap:nowrap;gap:4px}
.finance-document-flag--invoice>span:first-child{flex:none;white-space:nowrap}
.finance-document-flag--invoice .el-select{flex:1;min-width:0;width:auto}
.finance-payment-methods{display:grid;grid-template-columns:minmax(0,1fr);gap:8px;width:100%}
.finance-payment-method-hint{margin:4px 0;color:var(--el-text-color-secondary);line-height:1.5;font-size:13px}
.finance-editor-heading :deep(.dialog-field-search-header__heading){flex:1 1 auto;min-width:0}
.finance-editor-heading :deep(.dialog-field-search-header__extra){flex:1 1 180px;min-width:0;display:flex;align-items:center;flex-wrap:wrap;gap:8px 16px}
.finance-editor-meta{min-width:0}
.finance-order-sync-controls{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.finance-order-sync-controls :deep(.el-button){margin-left:0}
.finance-editor-project-name{display:block;user-select:text;cursor:text;overflow-wrap:anywhere;font-size:14px;line-height:1.5;color:var(--el-text-color-regular)}
.finance-editor-manager{display:block;user-select:text;cursor:text;overflow-wrap:anywhere;font-size:13px;color:var(--el-text-color-secondary)}
.finance-sibling-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
.finance-sibling-actions :deep(.el-button + .el-button){margin-left:0}
.finance-document-review{display:grid;gap:12px;min-width:0}.finance-document-review-actions{display:flex;align-items:center;flex-wrap:wrap;gap:8px}.finance-document-review-actions .el-button+.el-button{margin:0}
.finance-document-review summary{cursor:pointer}
.finance-review-orders{display:grid;gap:4px;max-height:180px;overflow:auto}
.finance-billing-period{display:flex;gap:8px;align-items:center;width:100%}
.finance-billing-period :deep(.readonly-field){flex:1;min-width:0}
.finance-order-pricing-review{margin-top:8px}
.finance-pricing-review-unit{white-space:pre-line}
.finance-order-summary-heading{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px}
.finance-order-summary-heading h4{margin:0;font-size:14px}
.finance-order-summary :deep(.el-alert + .el-alert){margin-top:8px}
.finance-merged-orders{margin:10px 0 16px}
.finance-merged-issues{margin:4px 0 0;padding-inline-start:18px;overflow-wrap:anywhere}
.finance-amount-issue-link{white-space:normal;text-align:start;height:auto;min-height:24px}
.finance-merged-totals{margin-bottom:16px}
.finance-merged-summary-row{display:flex;align-items:center;flex-wrap:wrap;gap:8px 20px;margin-top:12px}
.finance-merged-summary-row .finance-payment-totals{flex:1 1 min(100%, 540px);min-width:0}
.finance-merged-summary-actions{display:flex;align-items:center;justify-content:flex-end;flex-wrap:wrap;gap:8px;margin-left:auto}
.finance-merged-summary-actions .el-button{margin-left:0}
.finance-merged-details{margin-top:12px}
.finance-merged-details .finance-merged-orders{margin-bottom:0}
.finance-merged-total :deep(.el-form-item__label),.finance-merged-total :deep(.el-textarea__inner){font-weight:700}
.finance-merged-difference :deep(.el-select__wrapper){box-shadow:0 0 0 1px var(--el-color-warning) inset}
.finance-order-summary .finance-payment-totals{grid-template-columns:repeat(3,minmax(0,1fr))}
.finance-summary-notes,.finance-summary-breakdown{margin-top:12px}
.finance-summary-breakdown{padding-top:8px;border-top:1px solid var(--el-border-color-lighter)}
@media(max-width:720px){.finance-order-summary .finance-payment-totals{grid-template-columns:minmax(0,1fr)}}
.finance-settlement-row{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:16px;align-items:start}.finance-settlement-row>*{min-width:0}@media(max-width:1000px){.finance-settlement-row{grid-template-columns:minmax(0,1fr)}}
.finance-calculated-amount{position:relative}.finance-calculated-amount>small{position:absolute;bottom:100%;left:2px;font-size:10px;line-height:14px;color:var(--el-text-color-secondary);white-space:nowrap}.finance-calculated-amount :deep(.readonly-field){width:100%}
.finance-settlement-section .finance-total-line{margin-top:5mm}
.finance-total-heading{display:inline-flex;align-items:baseline;gap:8px}.finance-total-heading>small{font-size:12px;font-weight:400;color:var(--el-text-color-secondary);white-space:pre-line}.finance-adjusted-amount{position:relative}.finance-adjusted-amount>small{position:absolute;bottom:100%;left:2px;font-size:10px;line-height:14px;color:var(--el-text-color-secondary);white-space:nowrap}
.finance-notes-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.finance-notes-grid>*{min-width:0}.finance-notes-grid--single{grid-template-columns:minmax(0,1fr)}@media(max-width:680px){.finance-notes-grid{grid-template-columns:minmax(0,1fr)}}
.finance-sheet-form :deep(.el-table__cell){vertical-align:top;padding:5px 0}
.finance-sheet-form :deep(.cell){padding:0 5px}
.finance-column-heading{display:flex;align-items:center;gap:4px;white-space:normal;overflow-wrap:anywhere}
.finance-pin-toggle{border:0;background:transparent;color:var(--el-color-primary);font:inherit;cursor:pointer;padding:0;font-size:12px}
.customer-finance { overflow: visible; }
.customer-finance > :deep(.el-card__body) { overflow: visible; }
.finance-collapsed > :deep(.el-card__header) { border-bottom: 0; }
.finance-collapsed > :deep(.el-card__body) { display: none; }
.finance-project-table { overflow: visible; }
.finance-project-table :deep(.el-table__body-wrapper),
.finance-project-table :deep(.el-table__body-wrapper > .el-scrollbar) { overflow: visible; }
.finance-project-table :deep(.el-table__body-wrapper > .el-scrollbar > .el-scrollbar__bar.is-horizontal) {
  position: sticky;
  bottom: 0;
  width: calc(100% - 4px);
  height: 14px;
  z-index: 5;
  background: var(--el-fill-color-light);
}
.finance-project-table :deep(.el-table__body-wrapper > .el-scrollbar > .el-scrollbar__bar.is-horizontal > .el-scrollbar__thumb) {
  opacity: 0.7;
}
.finance-project-table :deep(.el-table__body-wrapper > .el-scrollbar > .el-scrollbar__bar.is-horizontal > .el-scrollbar__thumb:hover) {
  opacity: 0.9;
}
.finance-project-table :deep(.el-table__header-wrapper:not(.app-table-persistent-header)) {
  position: sticky;
  top: -12px;
  z-index: 4;
  background: var(--el-table-header-bg-color);
}
.finance-word-count-extra { margin-left: 6px; }
.finance-editor-only { display:none; }
:global(.finance-manager-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.el-dialog.draggable-form-dialog.finance-manager-dialog.has-manager-select > .el-dialog__body){min-height:min(440px,55vh)}
:global(.finance-manager-dialog .el-dialog__header),:global(.finance-manager-dialog .el-dialog__footer){flex-shrink:0}
:global(.finance-manager-dialog .el-dialog__footer){border-top:1px solid #dbe3ec;background:#f8fafc}
.manager-filter-actions{display:flex;justify-content:flex-end;gap:8px;margin-top:12px}.manager-filter-active{background:#f1f5f9;border-color:#94a3b8}
.manager-basis-choice{margin-top:12px}.manager-basis-choice :deep(.el-radio-group){display:flex;flex-wrap:wrap;gap:12px 20px}.manager-basis-choice :deep(.el-radio){height:auto;min-height:24px;margin-right:0;white-space:normal;align-items:flex-start}.manager-basis-choice :deep(.el-radio__label){white-space:normal;line-height:1.6}.manager-basis-choice :deep(.el-radio__input){margin-top:4px}.manager-basis-help{margin-top:10px;font-size:12px;line-height:1.7;color:var(--el-text-color-secondary)}.manager-basis-help p{margin:6px 0}
.customer-finance{min-width:0}.finance-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}.finance-heading-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.finance-search{display:flex;flex-wrap:wrap;align-items:flex-start;gap:10px 12px;max-width:100%;padding-bottom:8px}
.finance-search :deep(.el-form-item){flex:0 0 auto;max-width:100%;margin:0}
.finance-search :deep(.el-form-item__content:has(> .finance-manager-control)){align-items:flex-start}
.finance-search :deep(.finance-billing-filters){display:contents}.finance-search :deep(.el-form-item__label){white-space:nowrap}.finance-search .el-input{width:220px;max-width:100%}.finance-billing-filters{display:flex;flex-wrap:wrap;gap:0 8px;max-width:100%}.finance-search .finance-keyword{width:220px}
.finance-customer-filter-inputs{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;width:100%;min-width:0}
.finance-customer-filter-inputs>.el-input{flex:1 1 145px;min-width:0}
.finance-sub-client-filter{display:flex;align-items:center;gap:8px;flex:1 1 205px;min-width:0}
.finance-sub-client-filter>span{flex:none}
.finance-sub-client-filter>.el-input{min-width:0;width:100%}
/* 常用条件由高级筛选移入，单独横排，避免在“订单客户”和查询按钮之间被压窄。 */
.finance-search :deep(> .advanced-filter-pinned-row){
  order:1;
  flex:0 0 100%;
  align-items:center;
  gap:10px 16px;
  box-sizing:border-box;
}
.finance-search :deep(.advanced-filter-pinned-row > .advanced-filter-pinned-field.el-form-item){
  flex:0 1 300px;
  flex-direction:row!important;
  align-items:center;
  margin:0!important;
}
.finance-search :deep(.advanced-filter-pinned-row > .finance-customer-filter.el-form-item){flex-basis:530px}
.finance-search :deep(.advanced-filter-pinned-field > .el-form-item__label){align-items:center;justify-content:flex-start}
.finance-search :deep(.advanced-filter-pinned-field > .el-form-item__content){flex:1 1 0;min-width:0}
.finance-search :deep(.finance-month){width:160px;max-width:100%}.finance-search .el-select{width:180px}.finance-help{color:#64748b;font-size:12px;margin:0 0 12px}.finance-cell{white-space:pre-wrap;overflow-wrap:anywhere}.el-pagination{margin-top:16px;justify-content:flex-end;flex-wrap:wrap}
:global(.customer-finance-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.customer-finance-dialog .el-dialog__header),:global(.customer-finance-dialog .el-dialog__footer){flex-shrink:0}:global(.customer-finance-dialog .el-dialog__body){flex:1;min-height:0;overflow:auto}:global(.customer-finance-dialog .el-dialog__footer){border-top:1px solid #e2e8f0;background:#f8fafc}
.finance-pricing-config{padding:14px 16px;border:1px solid var(--el-border-color);border-radius:8px;margin-bottom:16px}.finance-config-grid,.finance-settlement-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.finance-config-grid :deep(.el-form-item){margin-bottom:0}.finance-pricing-form :deep(.el-date-editor),.finance-pricing-form :deep(.el-input-number),.finance-pricing-form :deep(.el-select){width:100%;max-width:100%}.finance-reference-item{margin:0 0 12px}.finance-reference-content{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.finance-reference-content>span{font-size:12px;color:var(--el-text-color-secondary);line-height:1.6}.finance-calculation-hint{margin-top:10px}.finance-settlement-section{margin-top:16px;padding-top:14px;border-top:1px solid var(--el-border-color-lighter)}.finance-settlement-section h4{font-size:14px;margin:0 0 12px}.finance-settlement-grid{gap:0 16px}.finance-total-line{display:flex;align-items:center;gap:8px;width:100%;min-width:0}.finance-total-line>*{flex:1;min-width:0}.finance-total-line :deep(.readonly-field){min-width:0}.finance-settlement-grid--fixed{grid-template-columns:repeat(3,minmax(0,1fr))}.finance-sync-actions{margin-top:12px;padding-top:12px;border-top:1px solid var(--el-border-color-lighter);display:flex;gap:24px;align-items:flex-start;flex-wrap:wrap}.finance-sync-actions :deep(.el-form-item){margin-bottom:8px}@media(max-width:720px){.finance-config-grid,.finance-settlement-grid,.finance-settlement-grid--fixed{grid-template-columns:minmax(0,1fr)}.finance-pricing-config{padding:12px}.finance-sync-actions{gap:8px}}
.statement-client-finance .finance-project-table :deep(.el-table__header-wrapper:not(.app-table-persistent-header)){top:0}.statement-client-finance{margin:12px 0}
</style>

<style scoped>
.finance-language-directions{display:flex;align-items:center;gap:4px;min-width:0}.finance-direction-text{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.finance-language-directions .el-button{flex:none;padding:0}.finance-direction-details{max-height:min(360px,calc(100vh - 160px));overflow-y:auto;margin:0;padding-inline-start:20px;overflow-wrap:anywhere}
.finance-client-group-toolbar{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:8px 0;color:var(--el-text-color-secondary);font-size:12px}.finance-client-group-toggle{display:flex;gap:12px;align-items:center;border:0;background:transparent;font:inherit;font-weight:700;color:var(--el-color-primary);cursor:pointer;padding:6px 4px;white-space:nowrap}.finance-client-group-toggle small{font-weight:400;color:var(--el-text-color-secondary)}.finance-project-table :deep(.finance-client-group-row td){background:#e8eef5!important;border-top:2px solid #b9c9dc;border-bottom:1px solid #cbd5e1}.finance-project-table :deep(.finance-client-group-row .cell){overflow:visible}
</style>

<style scoped>.client-subtotals>summary{cursor:pointer;font-weight:600;padding:10px 0}.client-subtotals>summary small{font-weight:400}.finance-pending{color:var(--el-text-color-secondary);font-size:12px}</style>

<style>.settlement-mode-change-message .el-message-box__message{white-space:pre-line;overflow-wrap:anywhere}
.finance-pricing-controls{min-width:0;margin-top:20px;padding-top:16px;border-top:1px solid var(--el-border-color-lighter)}
</style>

<style scoped>
.statement-client-finance .finance-project-table{overflow:hidden}
.statement-client-finance .finance-project-table :deep(.el-table__body-wrapper),.statement-client-finance .finance-project-table :deep(.el-table__body-wrapper>.el-scrollbar){overflow:hidden}
.statement-client-finance .finance-project-table :deep(.el-table__body-wrapper>.el-scrollbar>.el-scrollbar__bar.is-horizontal){position:absolute;bottom:2px;width:auto;left:2px;right:2px}
.statement-client-finance .finance-project-table :deep(.el-table__header-wrapper){position:relative;top:auto;transform:none}
</style>
