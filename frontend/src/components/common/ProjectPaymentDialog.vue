<template>
  <component :is="embedded ? 'section' : DraggableFormDialog" v-bind="dialogProps" :invoice-guidance="!embedded&&!ledgerOnly"
    @update:model-value="emit('update:modelValue',$event)">
    <template v-if="!embedded" #header>
      <DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="dialogTitle" :copyable-title="!!scopeOrder"
        :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch">
        <template v-if="showFilters || mergedOrderNumbers.length || headerClientName" #actions>
          <el-popover v-if="mergedOrderNumbers.length" v-model:visible="mergedOrdersVisible"
            trigger="click" placement="bottom-start" role="dialog" :title="`${settlementGroupLabel}订单号`" :width="250">
            <template #reference>
              <el-button link type="primary">
                {{ settlementGroupLabel }}（{{ mergedOrderNumbers.length }} 单）
              </el-button>
            </template>
            <ul class="payment-merged-order-numbers">
              <li v-for="number in mergedOrderNumbers" :key="number">{{ number }}</li>
            </ul>
          </el-popover>
          <FinanceWindowManagers hide-owner :rows="options"/><span v-if="headerClientName" class="payment-manager-label">{{headerClientName}}</span>
          <FinanceManagerControl v-if="showFilters">
            <span v-if="scopeOrder" class="payment-manager-label">客户经理：{{scopeOrder.clientManager || '未分配'}}</span>
            <el-button v-else :title="managerLabel" @mousedown.stop @click="openManagerPicker">客户经理：{{managerLabel}}</el-button>
          </FinanceManagerControl>
          <FinanceCustomerExclusion v-if="showFilters" v-model="excludedCustomers" @change="applyPaymentFilters()"/>
        </template>
      </DialogFieldSearchHeader>
    </template>
    <div ref="body" v-loading="loading">
      <el-tabs v-if="!embedded&&(ledgerOnly||delegatedAllowed)" v-model="activeTab" :before-leave="beforeTabLeave" @tab-change="onPaymentTabChanged">
        <el-tab-pane v-if="!ledgerOnly" label="发票" name="invoice" />
        <el-tab-pane v-if="delegatedAllowed" label="代开发票" name="delegated_invoice" />
        <el-tab-pane v-if="ledgerOnly" label="查账" name="overview" />
        <el-tab-pane v-if="ledgerOnly" label="追账" name="collection" />
        <el-tab-pane v-if="ledgerOnly" label="财务流程查询" name="process" />
      </el-tabs>
      <DelegatedInvoiceWorkspace v-if="delegatedAllowed&&activeTab==='delegated_invoice'" module="translation"/>
      <FinanceProcessQuery v-else-if="ledgerOnly&&activeTab==='process'" module="translation" :query="specialInvoiceManagerQuery" @price="openPaymentRow" @statement="openInvoiceStatement"/>
      <template v-else>
      <AppForm data-auto-draft="off" v-if="showFilters&&activeTab!=='collection'" :model="paymentFilters" inline class="payment-filter-bar" @submit.prevent="applyPaymentFilters">
        <el-form-item label="账单月份"><ReadonlyField v-if="scopeOrder" :model-value="scopeBillingPeriod" source="auto" style="width:195px" /><el-date-picker v-else v-model="paymentFilters.months" :disabled="mismatchView" type="months" value-format="YYYY-MM" placeholder="全部时间（可多选月份）" clearable style="width:230px" @change="changeMonths" /></el-form-item>
        <el-form-item v-if="activeTab==='invoice'&&!scopeOrder&&paymentFilters.months?.length===1" label="账期">
          <StatementPeriodSelect v-model="paymentFilters.period" :month="paymentFilters.months[0]" :client-id="invoiceClientId"
            :settlement-scope="embedded?'special':'standard'" @update:model-value="applyPaymentFilters" />
        </el-form-item>
        <el-form-item :label="ledgerOnly?'客户简称':'客户'"><ReadonlyField v-if="scopeOrder || invoiceClientId" :model-value="formatClientWithSubClient(scopeOrder, scopeOrder?.clientShortName || scopeOrder?.clientName || invoiceClientName || '当前客户')" source="auto" style="width:190px" /><el-input v-else v-model="paymentFilters.client" :disabled="mismatchView" :placeholder="ledgerOnly?'客户简称':'客户或子客户名称'" clearable style="width:190px" @input="queueClientSearch" @keyup.enter="applyPaymentFilters" /></el-form-item>
        <el-form-item v-if="activeTab!=='invoice'" label="付款状态"><el-select v-model="paymentFilters.status" multiple collapse-tags collapse-tags-tooltip clearable placeholder="全部状态（可多选）" style="width:205px" @change="applyPaymentFilters"><el-option v-for="option in statusOptions" :key="option.value" :label="option.label" :value="option.value" /></el-select></el-form-item>
        <el-form-item v-if="activeTab==='invoice'" label="是否需发票">
          <el-select v-model="paymentFilters.invoiceRequired" aria-label="是否需发票" clearable placeholder="全部开票需求" style="width:145px" @change="applyPaymentFilters">
            <el-option label="需" value="yes" />
            <el-option label="无需" value="no" />
            <el-option label="待判断" value="unknown" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="activeTab==='invoice'" label="发票状态"><el-select v-model="paymentFilters.invoiceStatus" clearable placeholder="全部状态" style="width:155px" @change="applyPaymentFilters"><el-option v-for="option in invoiceStatusOptions" :key="option.value" :label="option.label" :value="option.value" /></el-select></el-form-item>
        <el-form-item v-if="activeTab==='invoice'" label="项目状态"><el-select v-model="paymentFilters.projectStatuses" multiple collapse-tags collapse-tags-tooltip clearable aria-label="发票项目状态" placeholder="全部项目状态" style="width:205px" @change="applyPaymentFilters"><el-option v-for="option in invoiceProjectStatusOptions" :key="option.value" :label="option.label" :value="option.value"/></el-select></el-form-item>
        <el-form-item v-if="activeTab==='invoice'">
          <el-popover v-if="!scopeOrder && !invoiceClientId" v-model:visible="invoiceCustomerPickerVisible" trigger="click" placement="bottom-start" title="客户筛选" :width="325" @show="searchInvoiceCustomers('')">
            <template #reference>
              <el-button :type="invoiceClientIds.length ? 'primary' : 'default'">
                客户筛选{{ invoiceClientIds.length ? '（' + invoiceClientIds.length + '）' : '' }}
              </el-button>
            </template>
            <el-select data-auto-draft="off" v-model="invoiceClientIds" multiple filterable remote clearable
              aria-label="选择开票客户" placeholder="搜索客户或子客户名称、简称或编号" style="width:100%"
              :remote-method="searchInvoiceCustomers" :loading="invoiceCustomerLoading" @change="applyInvoiceCustomerFilters">
              <el-option v-for="customer in invoiceCustomerOptions" :key="customer.id" :value="customer.id"
                :label="[customer.parentName,customer.shortName || customer.name,customer.code].filter(Boolean).join(' · ')" />
            </el-select>
            <p v-if="invoiceCustomerError" role="alert">{{ invoiceCustomerError }}</p>
          </el-popover>
          <el-button :type="statementCustomerMode === 'include' ? 'primary' : 'default'"
            :aria-pressed="statementCustomerMode === 'include'" :title="scopeOrder?'仅显示当前范围内需要对账单的订单':'至少有一个笔译项目需要对账单的客户'"
            @click="toggleStatementCustomers('include')">{{scopeOrder?'需对账单':'对账单客户'}}</el-button>
          <el-button :type="statementCustomerMode === 'exclude' ? 'primary' : 'default'"
            :aria-pressed="statementCustomerMode === 'exclude'"
            @click="toggleStatementCustomers('exclude')">{{scopeOrder?'无需对账单':'排除对账单客户'}}</el-button>
        </el-form-item>
        <el-form-item v-if="ledgerOnly&&activeTab==='overview'"><AdvancedFilterPopover popper-class="ledger-audit-filter-popover" v-model:visible="auditFiltersVisible" :count="auditFilterCount" @clear="clearAuditFilters" @reset="resetPaymentFilters">
          <CompactFilterGrid :fields="auditFields" :model="auditFilters" @update="(key,value)=>auditFilters[key]=value" @change="applyPaymentFilters" />
        </AdvancedFilterPopover></el-form-item>
        <el-form-item><el-button :loading="searching" @click="applyPaymentFilters">查询</el-button><el-button @click="resetPaymentFilters">重置</el-button></el-form-item>
      </AppForm>
      <p v-if="showFilters&&!ledgerOnly" class="payment-filter-summary">匹配 {{displayedProjectTotal}} {{ledgerOnly&&activeTab==='overview'?'个客户':ledgerOnly?'个结算单元':'个项目'}}<span v-if="displayedProjectTotal>100">，可输入订单号或项目名称继续搜索</span></p>

      <section class="payment-overview">
        <div v-if="activeTab!=='collection'" class="payment-overview-search" :class="{'ledger-search-toolbar':ledgerOnly}"><el-input v-model="projectKeyword"  :placeholder="ledgerOnly?'搜索对账单编号、多单合并序号、项目名称':'搜索订单号、项目名称'" clearable style="width:280px" @input="queueProjectSearch" @keyup.enter="searchProjects(projectKeyword)" /><div v-if="ledgerOnly&&activeTab==='overview'" class="ledger-toolbar-settings"><TableColumnSettings v-if="ledgerOnly&&activeTab==='overview'" v-model="auditSelectedKeys" :columns="auditColumnChoices" :settings-key="auditSettingsKey" @reset="resetAuditColumns"/></div><span v-if="mismatchView" class="payment-help">{{scopeOrder?'在当前客户及账单月份内核对。':'此选项覆盖账单月份和客户筛选。'}}币种不同或金额缺失的项目也列入。</span><span v-if="collectionDefaultView" class="payment-help">未选择付款状态时，仅列未付款、已付定金及已付进度款的项目。</span></div>
        <div v-if="activeTab==='invoice' && canWrite" class="invoice-request-toolbar">
          <el-button type="primary" :loading="openingRequest"
            :disabled="searching || (!scopeOrder && !selectedProjects.length)" @click="openInvoiceRequest">开票需求</el-button>
          <span v-if="scopeOrder">自动带入当前结算范围内的需开票项目</span>
          <span v-else-if="selectedProjects.length">已选 {{ selectedProjects.length }} 个项目</span>
        </div>
        <FinanceAuditTable v-if="ledgerOnly&&activeTab==='overview'" v-loading="searching" :rows="auditTableRows" :columns="auditVisibleColumns" :settings-key="auditSettingsKey" module="translation" :can-write="canWrite" :offset="(projectPage-1)*projectPageSize" :column-filters="auditFieldFilters" @filter="changeAuditField" @sort="changeAuditSort" @price="openPaymentRow" @statement="openInvoiceStatement"/>
        <CollectionLedgerTable v-else-if="ledgerOnly&&activeTab==='collection'" module="translation" :query="specialInvoiceManagerQuery" :rows="collectionTableRows" :can-write="canWrite" @price="openPaymentRow" @statement="openInvoiceStatement"/>
        <el-table v-else ref="projectTable" v-loading="searching" :data="displayedOptions" border row-key="id" max-height="460" empty-text="暂无匹配项目" @selection-change="selectedProjects = $event" @sort-change="sortProjects">
          <el-table-column v-if="ledgerOnly" type="index" label="序号" width="65" align="center" fixed="left" :index="index=>(projectPage-1)*projectPageSize+index+1"/>
          <el-table-column v-if="activeTab==='invoice' && canWrite && !scopeOrder" type="selection" width="46" reserve-selection :selectable="canSelectInvoice" />
          <el-table-column label="账单月份／账期" min-width="220"><template #default="{row}"><ProjectBillingPeriods :value="row" :editable="canWrite" @saved="searchProjects(projectKeyword)"/></template></el-table-column>
          <el-table-column v-if="!ledgerOnly" prop="orderNo" label="订单号" min-width="160">
            <template #default="{row}"><TranslationOrderDetailPopover :order="row" /><FinancePageSplitHint :row="row" /></template>
          </el-table-column>
          <el-table-column v-if="ledgerOnly" label="订单号" min-width="190"><template #default="{row}"><LedgerOrderNumbers :row="row"/><FinancePageSplitHint :row="row" /></template></el-table-column>
          <el-table-column v-if="ledgerOnly&&activeTab==='overview'" label="填写情况" min-width="175"><template #default="{row}">工作量：{{row.ledgerWordCountFilled?'已填':'未填'}} · 单价：{{row.ledgerUnitPriceFilled?'已填':'未填'}}</template></el-table-column>
          <el-table-column v-if="ledgerOnly&&activeTab==='overview'" label="计价／结算" min-width="170"><template #default="{row}">{{({fixed:'固定收费',metric:'按工作量',aggregate:'子订单汇总'})[row.pricingMode]||row.pricingMode}} · {{translationSettlementModeLabels[row.paymentMethod]||row.paymentMethod}}</template></el-table-column>
          <el-table-column v-if="ledgerOnly" label="对账单／多单合并／项目名称" min-width="260"><template #default="{row}"><LedgerOrdersPopover :amount-client-id="row.clientId" :label="row.ledgerLabel||row.projectName" :title="`${row.ledgerLabel||row.projectName} · 订单明细`" :orders="row.ledgerOrders||[]" /></template></el-table-column>
          <el-table-column v-if="!ledgerOnly" prop="projectName" label="项目名称" min-width="200" show-overflow-tooltip />
          <el-table-column prop="clientShortName" label="客户简称" show-sub-client min-width="185" sortable="custom">
            <template #default="{row}">
              <LedgerOrdersPopover v-if="ledgerOnly&&row.clientId" :label="financeClientShortName(row)" :title="`${financeClientShortName(row)} · 所选月份订单`" :client-id="row.clientId" :months="paymentFilters.months" :manager-query="ledgerManagerQuery" /><span v-else>{{row.clientShortName}}</span>
            </template>
          </el-table-column>
          <el-table-column prop="clientManager" label="客户经理" min-width="120" sortable="custom" show-overflow-tooltip>
            <template #default="{row}">{{ row.clientManager || '未分配' }}</template>
          </el-table-column>
          <el-table-column v-if="activeTab==='invoice'" label="是否需发票" width="120">
            <template #default="{row}">
              <el-button v-if="canReviewInvoice" link type="primary" title="在价格与付款中查看发票及价格" @click="emit('review-invoice', row)">{{invoiceRequirementLabel(row)}}</el-button>
              <span v-else>{{invoiceRequirementLabel(row)}}</span>
            </template>
          </el-table-column>
          <el-table-column v-if="activeTab==='invoice'" label="发票状态" width="110">
            <template #default="{row}">
              <el-popover v-if="['issued','reissued_void','reissued_red'].includes(invoiceStatusBase(row.invoiceStatus))" trigger="click" placement="left" :width="270">
                <template #reference><el-button link type="primary">{{ invoiceStatusText(row) }}</el-button></template>
                <div>开票人：{{ row.issuedBy?.name || '—' }}</div>
                <div>开票完成通知时间：{{ row.issuedNotification?.at ? formatBusinessDateTime(row.issuedNotification.at) : '—' }}</div>
              </el-popover>
              <span v-else>{{ invoiceStatusText(row) }}</span>
            </template>
          </el-table-column>
          <el-table-column v-if="activeTab==='invoice'" label="是否发客户" width="115">
            <template #default="{row}">
              <el-popover v-if="row.customerSent" trigger="click" placement="left" :width="250">
                <template #reference><el-button link type="primary">是</el-button></template>
                <div>操作人：{{ row.customerSent.name }}</div>
                <div>操作日期：{{ row.customerSent.at ? formatBusinessDateTime(row.customerSent.at) : '—' }}</div>
                <el-button v-if="canWrite" link type="primary" :disabled="customerSentSaving" @click="changeCustomerSent(row, false)">改为否</el-button>
              </el-popover>
              <el-button v-else-if="canWrite && ['issued','reissued_void','reissued_red'].includes(invoiceStatusBase(row.invoiceStatus))" link type="primary"
                :disabled="customerSentSaving" @click="changeCustomerSent(row, true)">否</el-button>
              <span v-else>否</span>
            </template>
          </el-table-column>
          <el-table-column v-if="activeTab!=='invoice'" label="付款状态" min-width="175"><template #default="{row}"><IncomingStatus :row="row">{{ledgerOnly&&row.ledgerPaymentLabel?row.ledgerPaymentLabel:paymentStatusLabel(row)}}</IncomingStatus></template></el-table-column>
          <el-table-column v-if="activeTab!=='invoice'" label="实收金额" min-width="180"><template #default="{row}">{{ledgerOnly?formatTotals(row.ledgerReceivedTotals,row,'total'):row.paymentActualTotal==null?'未登记金额':`${row.paymentCurrency||'CNY'} ${formatFinanceAmount(row.paymentActualTotal,'translation',2,'-','total',row)}`}}</template></el-table-column>
          <el-table-column v-if="ledgerOnly" label="总价/应收金额" min-width="260"><template #default="{row}"><FinanceAmountCell :client-id="row.clientId" project-label="应收金额" :excl="row.totalsExclTax" :incl="row.totalsInclTax" :project="row.ledgerAmounts"/><small v-if="row.ledgerPending"> · 部分金额待补</small></template></el-table-column>
          <el-table-column v-if="ledgerOnly" label="付款差额（实收－应收）" min-width="235"><template #default="{row}">{{formatFinanceGapMoney(row.ledgerPaymentDifference,'translation','—',row)}}<small v-if="row.ledgerPending"> · 应收金额待补，差额待核实</small></template></el-table-column>
          <el-table-column v-if="ledgerOnly" label="返点" width="130"><template #default="{row}"><LedgerRebate :row="row" :can-write="canWrite" @saved="value=>row.ledgerRebate=value" /></template></el-table-column>
          <el-table-column v-if="ledgerOnly" label="说明" min-width="280"><template #default="{row}"><FinanceNotesList :rows="row.ledgerNotes||[row]" module="translation" /></template></el-table-column><el-table-column v-if="ledgerOnly" label="毛利率" width="115"><template #default><span title="后续开发，暂不计算">待开发</span></template></el-table-column>
          <el-table-column v-if="ledgerOnly&&activeTab==='collection'" label="客户付款账期" min-width="265"><template #default="{row}"><template v-if="row.clientId"><el-select :model-value="paymentTermOptions.includes(termValue(row))?termValue(row):''" placeholder="选择付款账期" :disabled="!canWrite||termsSaving.has(row.clientId)" @change="value=>setTerm(row,value,true)"><el-option v-for="value in paymentTermOptions" :key="value" :value="value" :label="value" /></el-select><el-input :model-value="termValue(row)" :disabled="!canWrite||termsSaving.has(row.clientId)" placeholder="可自由填写付款账期" maxlength="300" @update:model-value="value=>setTerm(row,value,false)" @blur="saveTerm(row)" @keyup.enter="saveTerm(row)" /></template><span v-else>未关联客户</span></template></el-table-column>
          <el-table-column v-if="!ledgerOnly" label="总价／项目计费金额" min-width="230"><template #default="{row}"><FinanceAmountCell :client-id="row.clientId" :excl="row.totalsExclTax" :incl="row.totalsInclTax" :project="row.billingTotals"><template #default="{basis}"><ReadonlyField :model-value="formatPaymentTotals(row,row[basis==='incl'?'totalsInclTax':'totalsExclTax'],row[basis==='incl'?'adjustedTotalsInclTax':'adjustedTotalsExclTax'],row.billingCurrencies[basis==='incl'?'incl_tax':'excl_tax'])" source="auto"/><OrderPriceDetails :order="row" :side="basis"/></template></FinanceAmountCell></template></el-table-column>
          <el-table-column label="操作" :width="embedded?210:activeTab==='invoice'&&scopeOrder?160:120" fixed="right">
            <template #default="{row}">
              <div v-if="activeTab==='invoice'" class="invoice-row-actions">
                <template v-if="!mergedOrderNumbers.length">
                  <span v-if="hasFixedInvoice && inlineInvoice?.orderId===row.id" aria-current="true">当前发票</span>
                  <el-button v-else link type="primary" :aria-expanded="inlineInvoice?.orderId===row.id" :disabled="invoiceActionDisabled(row.invoiceRequired===false?'not_required':row.invoiceStatus,inlineInvoice?.orderId===row.id)"
                    @click="toggleInvoice(row)">{{invoiceActionLabel(row.invoiceRequired===false?'not_required':row.invoiceStatus,inlineInvoice?.orderId===row.id)}}</el-button>
                </template>
                <el-button v-if="embedded" link type="primary" @click="originalInvoice=invoiceContextFor(row)">查看原发票</el-button>
                <template v-if="scopeOrder || embedded">
                  <el-button v-if="row.statementRequired || row.hasStatementRequiredOrders" link type="primary" @click="openInvoiceStatement(row)">查看对账单</el-button>
                  <span v-else class="payment-help">{{row.statementRequired===false?'无需对账单':'对账单待确认'}}</span>
                </template>
              </div>
              <el-button v-else-if="canWrite" link type="primary" @click="openPaymentRow(row)">价格与付款</el-button>
            </template>
          </el-table-column>
        </el-table>
        <div :class="{'ledger-results-footer':ledgerOnly}">
        <FinanceAuditStatistics module="translation" :client-id="summaryClientId" v-if="ledgerOnly&&activeTab==='overview'&&auditSummary" :amount-rows="settlementSummary?[{label:'应收金额',amounts:settlementSummary.billingTotals},{label:'实收金额',amounts:settlementSummary.receivedTotals},{label:'付款差额',gap:true,amounts:settlementSummary.paymentDifferenceTotals}]:[]" :counts="auditSummary.collectionCounts" :invoice-totals="auditSummary.invoiceTotals" :unissued-totals="auditSummary.unissuedTotals" :clients="auditSummary.clients"><p v-if="settlementSummary" class="ledger-total"><strong>应收金额小计（全部筛选结果）：{{formatTotals(settlementSummary.billingTotals)}}</strong><span v-if="settlementSummary.pendingCount"> · {{settlementSummary.pendingCount}} 个结算单元金额待补，小计尚不完整</span><br><strong>实收金额小计：{{formatTotals(settlementSummary.receivedTotals)}}　付款差额小计：{{formatFinanceGapMoney(settlementSummary.paymentDifferenceTotals,'translation','—',summaryClientId,'subtotal')}}</strong><small>（负数为尚欠，正数为超付；按币种分别统计）</small></p></FinanceAuditStatistics>
        <p v-else-if="ledgerOnly&&activeTab!=='collection'&&settlementSummary" class="ledger-total"><strong>应收金额小计（全部筛选结果）：{{formatTotals(settlementSummary.billingTotals)}}</strong><span v-if="settlementSummary.pendingCount"> · {{settlementSummary.pendingCount}} 个结算单元金额待补，小计尚不完整</span><br><strong>实收金额小计：{{formatTotals(settlementSummary.receivedTotals)}}　付款差额小计：{{formatFinanceGapMoney(settlementSummary.paymentDifferenceTotals,'translation','—',summaryClientId,'subtotal')}}</strong><small>（负数为尚欠，正数为超付；按币种分别统计）</small></p>
        <el-pagination v-if="activeTab!=='collection'" v-model:current-page="projectPage" v-model:page-size="projectPageSize" :page-sizes="[10, 20, 50]" @size-change="projectPage=1;searchProjects(projectKeyword)" :total="displayedProjectTotal" layout="sizes, total,prev,pager,next" @current-change="searchProjects(projectKeyword)" />
        </div>
      </section>
      <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="reloadPayment">重新加载付款情况</el-button></el-alert>
      </template>
      <div v-if="inlineInvoice" v-show="activeTab==='invoice'&&inlineInvoiceListed" ref="inlineInvoiceAnchor">
        <ProjectInvoiceDialog ref="inlineInvoiceForm" :key="inlineInvoice.orderId" inline
          :model-value="true" :context="inlineInvoice" :persistent-inline="hasFixedInvoice" :special="embedded"
          @update:model-value="closeInlineInvoice"
          @invoice-scope-loaded="setMergedOrders"
          @saved="emit('invoice-saved',$event)" />
      </div>
    </div>
    <DraggableFormDialog ref="managerPicker" v-model="managerPickerVisible" title="客户经理筛选" :close-on-click-modal="false" width="min(560px, calc(100vw - 32px))" top="10vh" append-to-body>
      <FinanceManagerFilterFields v-model:scope="managerDraftScope" v-model:basis="managerDraftBasis"
        v-model:ids="managerDraftIds" :self-name="selfName" :scope-key="ledgerOnly?(activeTab==='collection'?'translation.collection':'translation.audit'):'translation.invoice'" @options="cacheManagers" />
      <template #footer><el-button @click="cancelManagerPicker">取消</el-button><el-button type="primary" :disabled="!managerDraftValid" @click="applyManager">确定</el-button></template>
    </DraggableFormDialog>
    <template v-if="!embedded" #footer><el-button @click="beforeClose(()=>emit('update:modelValue',false))">关闭</el-button></template>
  </component>
  <ProjectInvoiceDialog v-if="originalInvoice" :model-value="true" :context="originalInvoice"
    readonly @update:model-value="originalInvoice=null" />
  <SpecialInvoiceStatement v-if="invoiceStatement" :model-value="true" :settlement-scope="invoiceStatement.scope" :title="invoiceStatement.scope==='special'?'特殊结算':'对账单'"
    :client-context="invoiceStatement" @update:model-value="invoiceStatement=null" />
  <InvoiceRequestDialog v-if="requestVisible" :project-ids="requestProjectIds" :merged-settlement="requestMergedSettlement"
    :special-settlement="embedded" @close="requestVisible = false" @sent="projectTable?.clearSelection()" />
</template>
<script setup>
import {formatFinanceGapMoney} from '@/utils/financeGap'
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
import IncomingStatus from './IncomingStatus.vue'
import FinanceCustomerExclusion from '@/components/common/FinanceCustomerExclusion.vue'

import FinanceManagerFilterFields from './FinanceManagerFilterFields.vue'
import FinanceManagerControl from './FinanceManagerControl.vue'
import {financeManagerBasisLabel} from '@/utils/financeManagerSelection'
import FinanceWindowManagers from './FinanceWindowManagers.vue'
import FinanceAmountCell from '@/components/common/FinanceAmountCell.vue'
import {invoiceActionLabel,invoiceActionDisabled,invoiceTargetInRows} from '@/utils/invoiceActions'
import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'

import '@/styles/financeLedger.css'
import {financeClientShortName} from '@/utils/financeClientShortName'
import LedgerOrderNumbers from './LedgerOrderNumbers.vue'
import FinanceProcessQuery from './FinanceProcessQuery.vue'
import CollectionLedgerTable from './CollectionLedgerTable.vue'
import {getProjectStatusOptions} from '@/utils/projectStatus'
import {ledgerPaymentStatuses} from '@/utils/ledgerPaymentStatus'
import FinanceAuditTable from './FinanceAuditTable.vue'
import TableColumnSettings from './TableColumnSettings.vue'
import {useFinanceAuditColumns} from '@/composables/useFinanceAuditColumns'
import {buildFinanceAuditRows,arrangeFinanceAuditRows} from '@/utils/financeAuditRows'
import FinanceAuditStatistics from './FinanceAuditStatistics.vue'
import DelegatedInvoiceWorkspace from './DelegatedInvoiceWorkspace.vue'
import {useDelegatedInvoiceAccess} from '@/composables/useDelegatedInvoiceAccess'

import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import { useFilterSession } from '@/composables/useFilterSession'

const projectPageSize=ref(20)
import {computed,defineAsyncComponent,nextTick,onBeforeUnmount,reactive,ref,watch} from 'vue'
import { useManagerFilterDraft } from '@/composables/useManagerFilterDraft'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import {customerFinanceSort,getCustomerFinancePage,getProjectInvoiceScope,getStatementCustomers} from '@/api/translationCustomerFinance'
import {invoiceStatusOptions as recordedInvoiceStatusOptions,invoiceStatusLabels,invoiceStatusBase} from '@/utils/documentRequirements'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {formatClientWithSubClient} from '@/utils/clientManagementWindow'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import FinanceNotesList from './FinanceNotesList.vue'
import LedgerOrdersPopover from './LedgerOrdersPopover.vue'
import FinancePageSplitHint from './FinancePageSplitHint.vue'
import {isSplitSource,pricingAmounts} from '@/utils/financePageSplit'
import LedgerRebate from './LedgerRebate.vue'
import CompactFilterGrid from './CompactFilterGrid.vue'
import AdvancedFilterPopover from './AdvancedFilterPopover.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import AppForm from './AppForm.vue'
import TranslationOrderDetailPopover from './TranslationOrderDetailPopover.vue'
import ProjectInvoiceDialog from './ProjectInvoiceDialog.vue'
import ReadonlyField from './ReadonlyField.vue'
import StatementPeriodSelect from './StatementPeriodSelect.vue'
import {financeOrderLevel} from '@/utils/financeOrderLevel'
import {translationSettlementModeLabels} from '@/utils/settlementModes'
import {orderStatementMonth} from '@/utils/statementRequirementMonth'
import {paymentStatusLabel,paymentStatusFilterOptions,fullPaymentMismatchOption,paymentChangeEvent,connectPaymentSync} from '@/utils/paymentConfirmation'
import {connectInvoiceParties,invoicePartiesEvent,notifyInvoiceParties} from '@/api/invoiceParties'
const props=defineProps({modelValue:Boolean,scopeOrder:Object,initialProjectId:{type:String,default:''},lockProject:Boolean,canReviewInvoice:Boolean,
  embedded:Boolean,ledgerOnly:Boolean,invoiceClientId:[String,Number],invoiceClientName:String,initialMonth:String,periodNumber:Number,managerQuery:Object})
const emit=defineEmits(['update:modelValue','edit','invoice-saved','review-invoice','statement'])
const canWrite=hasPermission('projects:write')||hasPermission('finance:write')
const delegatedAllowed=useDelegatedInvoiceAccess(()=>props.modelValue&&!props.embedded&&!props.ledgerOnly&&!props.scopeOrder&&!props.lockProject&&!props.initialProjectId&&!props.invoiceClientId)
const body=ref(),options=ref([]),loading=ref(false),searching=ref(false),error=ref('')
const dialogProps=computed(()=>props.embedded?{}:{modelValue:props.modelValue,class:props.ledgerOnly?'project-payment-dialog ledger-compact-dialog':'project-payment-dialog',
  width:'min(1100px, calc(100vw - 32px))',top:'5vh',appendToBody:true,destroyOnClose:true,
  closeOnClickModal:false,beforeClose})
const originalInvoice=ref(null),invoiceStatement=ref(null)
const SpecialInvoiceStatement=defineAsyncComponent(()=>import('./CustomerStatementDialog.vue'))
function openInvoiceStatement(row){
  if(!props.embedded&&!props.ledgerOnly){emit('statement',row);return}
  const month=row.billingMonth||orderStatementMonth(row.orderNo)
  const clientId=row.statementBoardClientId||row.clientId
  if(!clientId||!month){ElMessage.warning('请先确认客户及账单月份');return}
  invoiceStatement.value={id:clientId,name:row.clientShortName,manager:row.clientManager,
    month,period:row.settlementPeriodNumber??row.billingPeriod?.number,boardId:row.statementBoardId,
    scope:props.embedded||row.auditStatementMode==='special'?'special':'standard',
    ...(row.settlementParty==='sub_client'?{subClientId:row.subClientId,subClientName:row.subClientShortName}:{})}
}
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const activeTab=ref(props.ledgerOnly?'overview':'invoice'),projectPage=ref(1),showFilters=computed(()=>!props.lockProject)
useFilterSession("components/common/ProjectPaymentDialog.vue", { activeTab, showFilters })
if(activeTab.value==='special_invoice')activeTab.value='invoice'

const scopeMonth=computed(()=>props.scopeOrder && (props.scopeOrder.billingMonth || orderStatementMonth(props.scopeOrder.orderNo)))
const scopeBillingPeriod=computed(()=>{
  if(!scopeMonth.value)return '未登记'
  const period=props.scopeOrder?.settlementPeriodNumber??props.scopeOrder?.billingPeriod?.number
  return `${scopeMonth.value} · ${period ? `第 ${period} 期` : '未分账期'}`
})
useFilterSession("components/common/ProjectPaymentDialog.vue", { scopeBillingPeriod })

const dialogTitle=computed(()=>{
  const title=props.ledgerOnly?'查账追账':'发票开具'
  if(!props.scopeOrder || mergedOrderNumbers.value.length)return title
  const level=financeOrderLevel(props.scopeOrder)
  return `${title} · ${props.scopeOrder.orderNo}${level ? `（${level}）` : ''}`
})
const projectSort=ref()
const InvoiceRequestDialog = defineAsyncComponent(() => import('./InvoiceRequestDialog.vue'))
const specialInvoiceManagerQuery=computed(()=>({
  excluded_customers:excludedCustomers.value,manager_basis:managerBasis.value,only_mine:!props.scopeOrder && managerScope.value==='self',
  manager_ids:props.scopeOrder?.clientManagerId?[props.scopeOrder.clientManagerId]:
    !props.scopeOrder && managerScope.value==='name'?managerIds.value:undefined,
  fixed_manager_name:props.scopeOrder&&!props.scopeOrder.clientManagerId?props.scopeOrder.clientManager||'':undefined,
}))
const projectTable = ref()
const inlineInvoiceListed=computed(()=>invoiceTargetInRows(displayedOptions.value,inlineInvoice.value?.orderId))
const inlineInvoice=ref(null),inlineInvoiceForm=ref(null),inlineInvoiceAnchor=ref(null)
const mergedOrderNumbers=ref([]),mergedOrdersVisible=ref(false)
const mergedScopeInfo=ref(null)
const settlementGroupLabel=computed(()=>translationSettlementModeLabels[mergedScopeInfo.value?.settlementMode || props.scopeOrder?.paymentMethod]||translationSettlementModeLabels.monthly)
const headerClientName=computed(()=>{
  const row=props.scopeOrder || mergedScopeInfo.value
  return row ? formatClientWithSubClient({...row,subClientName:row.subClientShortName || row.subClientName},row.clientShortName||row.clientName) : ''
})
function setMergedOrders(scope,projectId){
  const anchor=props.scopeOrder?.rootId||props.scopeOrder?.id
    || (props.lockProject?props.initialProjectId:undefined)
  if(anchor!==projectId)return
  mergedScopeInfo.value=scope
  mergedOrderNumbers.value=scope.merged?scope.items.map(item=>item.orderNo):[]
  if(!mergedOrderNumbers.value.length)mergedOrdersVisible.value=false
}
const hasFixedInvoice=computed(()=>Boolean(props.scopeOrder || (props.lockProject && props.initialProjectId)))
function invoiceContextFor(row){
  return {projectId:row.rootId||row.id,orderId:row.id,order:row,level:financeOrderLevel(row)}
}
function openInitialInvoice(){
  if(props.scopeOrder)inlineInvoice.value=invoiceContextFor(props.scopeOrder)
  else if(props.lockProject&&props.initialProjectId){
    inlineInvoice.value={projectId:props.initialProjectId,orderId:props.initialProjectId}
  }
}
function closeInlineInvoice(){inlineInvoice.value=null}
function toggleInvoice(row){
  if(invoiceActionDisabled(row.invoiceRequired===false?'not_required':row.invoiceStatus,inlineInvoice.value?.orderId===row.id))return
  beforeClose(async ()=>{
    if(inlineInvoice.value?.orderId===row.id){closeInlineInvoice();return}
    inlineInvoice.value=invoiceContextFor(row)
    await nextTick()
    inlineInvoiceAnchor.value?.scrollIntoView({block:'nearest'})
  })
}
const selectedProjects = ref([])
const requestProjectIds = ref([])
const requestMergedSettlement = ref(false)
const openingRequest = ref(false)
let requestController
async function openInvoiceRequest(){
  if(openingRequest.value)return
  if(!props.scopeOrder){
    requestProjectIds.value=selectedProjects.value.map(row=>row.id)
    requestMergedSettlement.value=false
    requestVisible.value=true
    return
  }
  const order=props.scopeOrder
  const request=new AbortController()
  requestController=request
  openingRequest.value=true
  try{
    const scope=await getProjectInvoiceScope(order.rootId||order.id,{signal:request.signal})
    if(request.signal.aborted || !props.modelValue || activeTab.value!=='invoice' || props.scopeOrder!==order)return
    if(!scope.merged && order.rootId && order.rootId!==order.id){
      ElMessage.info('请从母订单发起开票需求')
      return
    }
    const projects=scope.items.filter(item=>item.invoiceRequired===true)
    if(!projects.length){ElMessage.info('当前结算范围内暂无需开票项目');return}
    const missing=projects.filter(item=>!item.hasInvoiceAmount)
    if(missing.length){ElMessage.warning(`请补录含税金额后再发起开票需求：${missing.map(item=>item.orderNo).join('、')}`);return}
    if(projects.length>100){ElMessage.warning('当前结算范围超过开票需求单次上限（100 个项目）');return}
    requestProjectIds.value=projects.map(item=>item.id)
    requestMergedSettlement.value=scope.merged===true
    requestVisible.value=true
  }catch(error){
    if(!request.signal.aborted)ElMessage.error(getLocalizedErrorMessage(error,'开票项目加载失败'))
  }finally{
    if(requestController===request)openingRequest.value=false
  }
}
const requestVisible = ref(false)
const canSelectInvoice = row => row.invoiceRequired === true && (props.embedded
  ? Object.keys(row.specialInvoiceTotals||{}).length>0
  : (!row.rootId || row.rootId === row.id) && row.billingCurrencies.incl_tax.size > 0)
let previousSelectionScope = ''
const invoiceStatusOptions = [...recordedInvoiceStatusOptions, {value:'not_required', label:'无需'}]
const invoiceStatusText = row => row.invoiceRequired === false ? '无需' : invoiceStatusLabels[row.invoiceStatus] || '未开票'
const customerSentSaving = ref(false)
async function changeCustomerSent(row, sent) {
  if (customerSentSaving.value) return
  customerSentSaving.value = true
  try {
    await ElMessageBox.confirm(sent ? '确认这张发票已发给客户？' : '确认将该发票改为未发客户？',
      '是否发客户', {confirmButtonText:'确认',cancelButtonText:'取消'})
  } catch {
    customerSentSaving.value = false
    return
  }
  const projectId = row.rootId || row.id
  try {
    await api.put(`/translation-customer-finance/project/${projectId}/invoice/customer-sent`, {sent},
      {params:props.embedded?{special:true,order_id:row.id}:undefined})
    if(props.embedded)notifyInvoiceParties({kind:'special-settlement',clientId:row.clientId,projectId})
    window.dispatchEvent(new CustomEvent('translation-invoice-changed', {detail:{projectId}}))
  } catch (e) {
    ElMessage.error(getLocalizedErrorMessage(e, '更新发客户状态失败'))
  } finally {
    customerSentSaving.value = false
  }
}
const settlementSummary=ref(null),paymentTermsDraft=reactive({}),termsSaving=reactive(new Set())
const paymentTermOptions=['月结','（验收后）月结',...Array.from({length:12},(_,index)=>`${index+1}月结`),...Array.from({length:12},(_,index)=>`（验收后）${index+1}月结`)]
const ledgerManagerQuery=computed(()=>{const query=paymentQuery('');return{manager_ids:query.manager_ids,only_mine:query.only_mine,manager_basis:query.manager_basis,excluded_customers:query.excluded_customers}})
function termValue(row){return paymentTermsDraft[row.clientId]??row.paymentTerms??''}
function setTerm(row,value,save){paymentTermsDraft[row.clientId]=value;if(save)void saveTerm(row)}
async function saveTerm(row){const value=termValue(row).trim();if(!row.clientId||termsSaving.has(row.clientId)||value===(row.paymentTerms||''))return;termsSaving.add(row.clientId);try{const saved=await api.put(`/translation-statement-workspaces/${row.clientId}/collection-terms`,{revision:row.paymentTermsRevision||0,value});for(const item of options.value)if(item.clientId===row.clientId){item.paymentTerms=saved.value;item.paymentTermsRevision=saved.revision}paymentTermsDraft[row.clientId]=saved.value;ElMessage.success('客户付款账期已保存')}catch(e){error.value=getLocalizedErrorMessage(e,'付款账期保存失败')}finally{termsSaving.delete(row.clientId)}}
const summaryClientId=computed(()=>props.invoiceClientId||props.scopeOrder?.clientId||(auditSummary.value?.clients?.length===1?auditSummary.value.clients[0].clientId||auditSummary.value.clients[0].client_id:undefined))
const formatTotals=(value,client=summaryClientId.value,kind='subtotal')=>Object.entries(value||{}).map(([currency,total])=>`${currency} ${formatFinanceAmount(total,'translation',2,'-',kind,client)}`).join(' / ')||'—'
const auditFiltersVisible=ref(false),auditSummary=ref(null),auditFilters=reactive({wordCountState:'',unitPriceState:'',documentType:'',documentRequirement:'',documentPresence:'',pricingMode:'',settlementMode:'',invoiceStatus:''})
useFilterSession("components/common/ProjectPaymentDialog.vue", { auditFilters })

const auditFields=[
  ['wordCountState','工作量填写',[['filled','已填写'],['missing','未填写']]],
  ['unitPriceState','单价填写',[['filled','已填写'],['missing','未填写']]],
  ['documentType','单据类型',[['statement','对账单'],['quotation','报价单'],['invoice','发票']]],
  ['documentRequirement','单据需求',[['yes','需'],['no','无需'],['unknown','未明确']]],
  ['documentPresence','单据填写／开具',[['present','已填写／已开具'],['absent','未填写／未开具']]],
  ['pricingMode','计价方式',[['fixed','固定收费'],['metric','按工作量付款'],['aggregate','子订单汇总']]],
  ['settlementMode','结算方式',Object.entries(translationSettlementModeLabels)],
  ['invoiceStatus','发票状态',invoiceStatusOptions.map(item=>[item.value,item.label])],
].map(([key,label,options])=>({key,label,type:'select',multiple:false,teleported:false,options:options.map(([value,label])=>({value,label}))}))
const auditFilterCount=computed(()=>Object.values(auditFilters).filter(Boolean).length)
function clearAuditFilters(){Object.keys(auditFilters).forEach(key=>auditFilters[key]='');paymentFilters.invoiceStatus='';void applyPaymentFilters()}
const invoiceProjectStatusOptions=getProjectStatusOptions('translation')
const paymentFilters=reactive({projectStatuses:[],months:[],period:undefined,client:'',status:[],invoiceStatus:'',invoiceRequired:''}),projectKeyword=ref(''),projectTotal=ref(0)
useFilterSession("components/common/ProjectPaymentDialog.vue", { paymentFilters, projectKeyword })
paymentFilters.status=ledgerPaymentStatuses(paymentFilters.status)

const statementCustomerMode = ref('')
const completeInvoiceScope = ref(false)
const locallyFiltered = computed(()=>activeTab.value==='invoice' && !!props.scopeOrder && completeInvoiceScope.value)
const displayedOptions = computed(()=>locallyFiltered.value && statementCustomerMode.value
  ? options.value.filter(row=>!!(row.statementRequired || row.hasStatementRequiredOrders)===(statementCustomerMode.value==='include'))
  : options.value)
const displayedProjectTotal = computed(()=>locallyFiltered.value?displayedOptions.value.length:projectTotal.value)
const {auditColumnChoices,auditSelectedKeys,auditSettingsKey,auditVisibleColumns,resetAuditColumns}=useFinanceAuditColumns('translation')
const auditFieldFilters=reactive({}),auditSort=ref({})
function changeAuditField({key,value}){auditFieldFilters[key]=value;clearTimeout(filterTimer);projectPage.value=1;if(!value||value?.op==='is_empty')void searchProjects(projectKeyword.value);else filterTimer=setTimeout(()=>searchProjects(projectKeyword.value),400)}
function changeAuditSort(value){auditSort.value={prop:value.prop,order:value.order};projectPage.value=1;void searchProjects(projectKeyword.value)}
const collectionTableRows=computed(()=>buildFinanceAuditRows(options.value))
const auditTableRows=computed(()=>arrangeFinanceAuditRows(buildFinanceAuditRows(options.value,{months:paymentFilters.months||[]}),{},auditSort.value))
const invoiceClientIds = ref([])
useFilterSession("components/common/ProjectPaymentDialog.vue", { invoiceClientIds })

const invoiceCustomerPickerVisible = ref(false)
const invoiceCustomerOptions = ref([])
const invoiceCustomerLoading = ref(false)
const invoiceCustomerError = ref('')
let invoiceCustomerSearch

async function searchInvoiceCustomers(keyword = '') {
  invoiceCustomerSearch?.abort()
  const controller = new AbortController()
  invoiceCustomerSearch = controller
  invoiceCustomerLoading.value = true
  invoiceCustomerError.value = ''
  try {
    const result = await getStatementCustomers({keyword:keyword.trim() || undefined, required_only:false, include_sub_clients:true, limit:50}, {signal:controller.signal})
    if (controller.signal.aborted) return
    const selected = invoiceCustomerOptions.value.filter(customer => invoiceClientIds.value.includes(customer.id))
    invoiceCustomerOptions.value = [...new Map([...selected, ...result.items].map(customer => [customer.id, customer])).values()]
  } catch (e) {
    if (!controller.signal.aborted) invoiceCustomerError.value = getLocalizedErrorMessage(e, '加载客户失败')
  } finally {
    if (!controller.signal.aborted) invoiceCustomerLoading.value = false
  }
}
function applyInvoiceCustomerFilters() {
  clearTimeout(filterTimer)
  projectPage.value = 1
  return searchProjects(projectKeyword.value)
}
function toggleStatementCustomers(mode) {
  statementCustomerMode.value = statementCustomerMode.value === mode ? '' : mode
  if(locallyFiltered.value && !searching.value)return
  void applyInvoiceCustomerFilters()
}
function clearInvoiceCustomerFilters() {
  invoiceClientIds.value = []
  statementCustomerMode.value = ''
}
const mismatchView=computed(()=>activeTab.value!=='invoice'&&ledgerPaymentStatuses(paymentFilters.status).length===1&&ledgerPaymentStatuses(paymentFilters.status)[0]===fullPaymentMismatchOption.value)
const collectionDefaultView=computed(()=>activeTab.value==='collection'&&!ledgerPaymentStatuses(paymentFilters.status).length)
const statusOptions=paymentStatusFilterOptions
const selfName=localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前用户'
const managerPicker=ref()
const excludedCustomers=ref('')
const managerBasis=ref('customer'),managerOverride=ref(false)
const managerScope=ref('self'),managerIds=ref([]),managerNames=ref({})
const { managerDraftBasis, managerDraftValid, managerPickerVisible, managerDraftScope, managerDraftIds, resetManagerDraft, cancelManagerPicker, getManagerSelection } = useManagerFilterDraft(() => ({
  only_mine: managerScope.value === 'self', manager_ids: managerIds.value, manager_basis: managerBasis.value,
}))
useFilterSession('components/common/ProjectPaymentDialog.vue', { managerScope, managerIds, managerNames, managerBasis })
const managerBaseLabel=computed(()=>managerScope.value==='self'?`本人（${selfName}）`:managerScope.value==='name'?`指定（${managerIds.value.length}人）：${managerIds.value.map(id=>managerNames.value[id]||'已选人员').join('、')}`:'不指定人（全部订单）')
const managerLabel=computed(()=>managerBaseLabel.value+(managerScope.value!=='all'?('｜'+financeManagerBasisLabel(managerBasis.value)):''))
let filterTimer,projectTimer,searchSequence=0,controller
const invoiceRequirementLabel = row => row.invoiceRequired == null ? '待判断' : row.invoiceRequired ? '需' : '无需'
function formatPaymentTotals(row, totals, adjustments, billingCurrencies) {
  return Object.entries(totals || {}).map(([currency, amount]) => {
    const suffix = Object.hasOwn(adjustments || {}, currency) ? '（调整后）' : ''
    const check = billingCurrencies.has(currency) ? ' ✓' : ''
    return `${currency} ${formatFinanceAmount(amount,'translation',2,'-','total',row)}${suffix}${check}`
  }).join('；') || '未填写'
}

function collectBillingCurrencies(order, result = { excl_tax: new Set(), incl_tax: new Set() }) {
  if (order.priceAggregate) {
    for (const child of order.children || []) collectBillingCurrencies(child, result)
  } else {
    const selected = result[order.effectiveBillingTaxMode]
    for (const currency of Object.keys(pricingAmounts(order).billingTotals || {})) selected?.add(currency)
    if (isSplitSource(order)) for (const child of order.children || []) collectBillingCurrencies(child, result)
  }
  return result
}
function cacheManagers(people){managerNames.value={...managerNames.value,...Object.fromEntries(people.map(person=>[person.id,person.name]))}}
function openManagerPicker(){managerPickerVisible.value=true}
async function applyManager(){
  const selection = getManagerSelection()
  if(!selection)return
  const { scope, ids } = selection
  managerOverride.value=true
  managerBasis.value=managerDraftBasis.value
  managerScope.value=scope
  managerIds.value=ids
  resetManagerDraft()
  managerPickerVisible.value=false
  await applyPaymentFilters()
}
const defaultManagerScope = () => props.scopeOrder || props.invoiceClientId || props.embedded ? 'all' : 'self'
watch(invoiceCustomerPickerVisible, visible => {
  if (visible) return
  invoiceCustomerSearch?.abort()

})
function initManagerScope(){
  const query=props.managerQuery
  managerOverride.value=false
  managerIds.value=[...(query?.manager_ids||[])]
  managerScope.value=query?(query.only_mine?'self':managerIds.value.length?'name':'all'):defaultManagerScope()
  excludedCustomers.value=query?.excluded_customers||''
  managerBasis.value=query?.manager_basis||'customer'
  resetManagerDraft()
}
function initPaymentFilters(){
  for(const key of Object.keys(auditFieldFilters))delete auditFieldFilters[key];auditSort.value={};
  Object.keys(auditFilters).forEach(key=>auditFilters[key]='');auditSummary.value=null;
  invoiceCustomerPickerVisible.value=false
  clearInvoiceCustomerFilters()
  Object.assign(paymentFilters,{projectStatuses:[],months:props.initialMonth?[props.initialMonth]:[],period:props.periodNumber,client:'',status:[],invoiceStatus:'',invoiceRequired:''})
  projectKeyword.value=''
  initManagerScope()
}
function paymentQuery(keyword){
  const order=props.scopeOrder
  const invoice=activeTab.value==='invoice'
  const scoped=Boolean(order?.clientId && scopeMonth.value && !invoice)
  const assignedManagerId=scoped?order.clientManagerId:undefined
  const requestedManagerIds=!order&&managerScope.value==='name'?managerIds.value:undefined
  const audit=props.ledgerOnly&&activeTab.value==='overview'
  const collection=props.ledgerOnly&&activeTab.value==='collection'
  return {
    ledger_view:props.ledgerOnly||undefined,ledger_audit:audit||undefined,audit_customer_groups:audit||undefined,audit_filters:audit?JSON.stringify(auditFieldFilters):undefined,audit_sort:audit&&auditSort.value?.prop&&auditSort.value?.order?auditSort.value.prop+':'+auditSort.value.order:undefined,word_count_state:audit?auditFilters.wordCountState||undefined:undefined,unit_price_state:audit?auditFilters.unitPriceState||undefined:undefined,document_type:audit?auditFilters.documentType||undefined:undefined,document_requirement:audit?auditFilters.documentRequirement||undefined:undefined,document_presence:audit?auditFilters.documentPresence||undefined:undefined,pricing_mode:audit?auditFilters.pricingMode||undefined:undefined,settlement_mode:audit?auditFilters.settlementMode||undefined:undefined,
    sort:projectSort.value,
    keyword:collection?undefined:keyword?.trim()||undefined,
    billing_month:scoped?scopeMonth.value:undefined,
    billing_months:!collection&&!order&&!mismatchView.value&&paymentFilters.months?.length?paymentFilters.months:undefined,
    client:!collection&&!order&&!mismatchView.value?paymentFilters.client.trim()||undefined:undefined,
    payment_statuses:collection||invoice||(!order&&mismatchView.value)?undefined:ledgerPaymentStatuses(paymentFilters.status).length?ledgerPaymentStatuses(paymentFilters.status):undefined,
    manager_ids:assignedManagerId?[assignedManagerId]:requestedManagerIds,
    fixed_manager_name:scoped&&!assignedManagerId?order.clientManager||'':undefined,
    only_mine:!order&&managerScope.value==='self',manager_basis:managerBasis.value,
    include_payment_status:!props.embedded,
    include_invoice_status:invoice||audit,
    settlement_scope:invoice?(props.embedded?'special':'standard'):undefined,
    special_invoice_tracking:props.embedded||undefined,
    period_number:invoice&&!order&&paymentFilters.months?.length===1?paymentFilters.period:undefined,
    project_statuses:invoice&&paymentFilters.projectStatuses?.length?paymentFilters.projectStatuses:undefined,
    invoice_status:invoice||audit?paymentFilters.invoiceStatus||undefined:undefined,
    invoice_required:invoice?paymentFilters.invoiceRequired||undefined:undefined,
    client_ids:props.invoiceClientId?[props.invoiceClientId]:scoped?[order.clientId]:invoice&&!order&&invoiceClientIds.value.length?invoiceClientIds.value:undefined,
    sub_client_id:scoped?order.subClientId:undefined,
    statement_customers:invoice&&!order?statementCustomerMode.value||undefined:undefined,
    statement_required:invoice&&order&&!completeInvoiceScope.value&&statementCustomerMode.value?statementCustomerMode.value==='include':undefined,
    payment_amount_mismatch:!collection&&!order&&mismatchView.value,
    exclude_full:activeTab.value==='collection'?false:collectionDefaultView.value,
    settlement_project_id:invoice&&order?(order.rootId||order.id):undefined,
    payment_project_id:order&&!invoice&&!scoped?(order.rootId||order.id):props.lockProject?props.initialProjectId||undefined:undefined,
    skip:activeTab.value==='collection'?0:(projectPage.value-1)*projectPageSize.value,
    limit:activeTab.value==='collection'?100:projectPageSize.value,
    ...(props.embedded||!managerOverride.value?props.managerQuery:{}),
    excluded_customers:excludedCustomers.value,
  }
}
function queueClientSearch(value){clearTimeout(filterTimer);controller?.abort();searchSequence++;if(!value.trim())void applyPaymentFilters();else filterTimer=setTimeout(applyPaymentFilters,400)}
function queueProjectSearch(keyword=''){projectPage.value=1;projectKeyword.value=keyword;clearTimeout(projectTimer);controller?.abort();searchSequence++;if(!keyword.trim())void searchProjects('');else projectTimer=setTimeout(()=>searchProjects(keyword),400)}
async function applyPaymentFilters(){clearTimeout(filterTimer);clearTimeout(projectTimer);projectPage.value=1;projectKeyword.value='';await searchProjects('')}
function changeMonths(){paymentFilters.period=undefined;void applyPaymentFilters()}
async function resetPaymentFilters(){initPaymentFilters();await applyPaymentFilters()}
async function searchProjects(keyword=''){clearTimeout(projectTimer);const seq=++searchSequence;controller?.abort();if(['process','delegated_invoice'].includes(activeTab.value)){searching.value=false;return}controller=new AbortController();searching.value=true;error.value='';
  const query = paymentQuery(keyword)
  auditSummary.value=null
  settlementSummary.value=null
  const scope = JSON.stringify({...query, skip:undefined, sort:undefined})
  if (scope !== previousSelectionScope) {
    projectTable.value?.clearSelection()
    selectedProjects.value = []
    previousSelectionScope = scope
  }
  try{const request=controller;const data=await getCustomerFinancePage(query,{signal:request.signal});
    if(props.ledgerOnly&&activeTab.value==='collection'){
      const items=[...(data.items||[])];let skip=items.length
      while(skip<(data.total||0)&&seq===searchSequence&&!request.signal.aborted){const next=await getCustomerFinancePage({...query,skip,limit:100},{signal:request.signal});if(!(next.items||[]).length)break;items.push(...next.items);skip=items.length}
      data.items=items
    }
    if(seq===searchSequence){if(activeTab.value==='invoice'&&data.invoiceFilterApplied!==true){options.value=[];projectTotal.value=0;error.value='后端发票功能尚未更新，请更新后端服务后重试';return}if(mismatchView.value&&(data.paymentAmountMismatchFilterApplied!==true||(data.items||[]).some(item=>item.paymentStatus!=='full'||item.paymentAmountMismatch!==true))){options.value=[];projectTotal.value=0;error.value='后端未正确执行已付全款金额核对，请更新后端服务后重试';return}
    auditSummary.value=data.ledgerSummary||null;settlementSummary.value=data.settlementSummary||null;for(const key of Object.keys(paymentTermsDraft))if(!termsSaving.has(key))delete paymentTermsDraft[key]
    const projects=data.items||[]
    const order=props.scopeOrder
    const selectedChild=activeTab.value==='invoice'&&order?.rootId&&order.id!==order.rootId&&!data.mergedInvoiceScope
    function findOrder(nodes,id){
      for(const node of nodes){
        if(node.id===id)return node
        const match=findOrder(node.children||[],id)
        if(match)return match
      }
    }
    const visibleProjects=selectedChild?[findOrder(projects,order.id)].filter(Boolean):projects
    options.value = visibleProjects.map(project => ({
      ...project,
      hasChildren: Boolean(project.hasChildren || project.children?.length),
      billingCurrencies: props.embedded ? {
        excl_tax:new Set(Object.keys(project.specialExclTotals||{})),
        incl_tax:new Set(Object.keys(project.specialInvoiceTotals||{})),
      } : collectBillingCurrencies(project),
      children: undefined,
    }))
    if(activeTab.value==='invoice'&&props.lockProject&&inlineInvoice.value&&!inlineInvoice.value.order){
      const current=options.value.find(row=>row.id===inlineInvoice.value.orderId)
      if(current)inlineInvoice.value=invoiceContextFor(current)
    }
    projectTotal.value=selectedChild?visibleProjects.length:data.total||0
    if(activeTab.value==='invoice'&&order){
      completeInvoiceScope.value=query.statement_required===undefined&&projectTotal.value===visibleProjects.length
      if(!completeInvoiceScope.value&&query.statement_required===undefined&&statementCustomerMode.value){
        await searchProjects(keyword)
      }
    }
  }}catch(e){if(seq===searchSequence&&e.code!=='ERR_CANCELED'){options.value=[];projectTotal.value=0;error.value=getLocalizedErrorMessage(e,'项目搜索失败')}}finally{if(seq===searchSequence)searching.value=false}}
async function onPaymentTabChanged(){if(activeTab.value==='process'){searchSequence++;controller?.abort();searching.value=false;return}projectPage.value=1;await searchProjects(projectKeyword.value)}
function sortProjects(change){
  projectSort.value=customerFinanceSort(change)
  projectPage.value=1
  void searchProjects(projectKeyword.value)
}
function openPaymentRow(row){const target=row.ledgerAnchorId?{...row,id:row.ledgerAnchorId}:row;if(props.ledgerOnly){emit('edit',target);return}beforeClose(()=>{emit('edit',target);emit('update:modelValue',false)})}
function reloadPayment(){void searchProjects(projectKeyword.value)}
function confirmClose(){
  return inlineInvoiceForm.value?.confirmClose() ?? true
}
function beforeTabLeave(){return confirmClose()}
async function beforeClose(done){if(await confirmClose())done()}
defineExpose({confirmClose})
function onExternalPayment(event){if(props.modelValue&&event.detail?.projectId)void searchProjects(projectKeyword.value)}
function onSpecialInvoiceChange(event){
  if(props.modelValue && (event.detail?.kind==='sub-client-finance'||props.embedded&&event.detail?.kind==='special-settlement')){
    void searchProjects(projectKeyword.value)
  }
}
connectPaymentSync();window.addEventListener(paymentChangeEvent,onExternalPayment);window.addEventListener('translation-invoice-changed',onExternalPayment)
connectInvoiceParties()
window.addEventListener(invoicePartiesEvent,onSpecialInvoiceChange)
if(props.embedded){
  watch(()=>[props.invoiceClientId,props.initialMonth,props.periodNumber],()=>{initPaymentFilters();void applyPaymentFilters()})
  watch(()=>props.managerQuery,()=>{initManagerScope();void applyPaymentFilters()},{deep:true})
}
watch(()=>props.modelValue,visible=>{
  searchSequence++;controller?.abort();clearTimeout(filterTimer);clearTimeout(projectTimer);clearFieldSearch();error.value=''
  mergedOrderNumbers.value=[];mergedOrdersVisible.value=false;mergedScopeInfo.value=null
  if(!visible){requestController?.abort();managerPickerVisible.value=false;initPaymentFilters();closeInlineInvoice();return}
  activeTab.value=props.ledgerOnly?'overview':'invoice';projectPage.value=1;projectSort.value=undefined;completeInvoiceScope.value=false
  initPaymentFilters();options.value=[]
  if(!props.ledgerOnly)openInitialInvoice()
  void searchProjects()
},{immediate:true})
onBeforeUnmount(()=>{requestController?.abort();invoiceCustomerSearch?.abort();clearTimeout(filterTimer);clearTimeout(projectTimer);window.removeEventListener(paymentChangeEvent,onExternalPayment);window.removeEventListener('translation-invoice-changed',onExternalPayment);window.removeEventListener(invoicePartiesEvent,onSpecialInvoiceChange);searchSequence++;controller?.abort()})
usePrimaryManagerRefresh(()=>searchProjects(),()=>props.modelValue)
</script>
<style scoped>
.payment-merged-order-numbers{margin:0;padding-inline-start:20px;max-height:240px;overflow:auto;line-height:1.75;user-select:text}
.invoice-request-toolbar { display:flex; align-items:center; gap:10px; margin-bottom:10px; }
.invoice-row-actions{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px}.invoice-row-actions .el-button{margin-left:0;padding-inline:0}
:global(.project-payment-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.project-payment-dialog>.el-dialog__header),:global(.project-payment-dialog>.el-dialog__footer){flex:none}:global(.project-payment-dialog>.el-dialog__body){flex:1;min-height:0;overflow:auto}.project-payment-row{padding:14px;border:1px solid var(--el-border-color);border-radius:6px;margin:12px 0}.payment-row-heading{display:flex;justify-content:space-between;margin-bottom:10px}.project-payment-row .el-input-number{width:100%}.payment-summary{margin-bottom:14px}.payment-help{font-size:12px;color:var(--el-text-color-secondary)}
.payment-overview-search.ledger-search-toolbar{justify-content:flex-start}.payment-overview-search.ledger-search-toolbar :deep(.el-input){width:min(420px,100%)!important}.ledger-toolbar-settings{margin-left:auto}.payment-overview-search{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px}.payment-overview .el-pagination{margin-top:10px}.payment-filter-bar{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.payment-filter-bar :deep(.el-form-item){margin-right:0;margin-bottom:8px}.payment-filter-summary{font-size:12px;color:var(--el-text-color-secondary);margin:0 0 8px}.payment-manager-label{font-size:14px;font-weight:400;color:var(--el-text-color-secondary)}.payment-manager-label .el-button{max-width:300px;white-space:normal;height:auto;min-height:30px}
</style>
