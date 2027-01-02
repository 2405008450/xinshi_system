<template>
  <DraggableFormDialog v-if="!assigned" v-model="expanded" title="进账核对" append-to-body default-maximized destroy-on-close help-scope="none"
    width="min(1320px, calc(100vw - 32px))" class="incoming-review-window">
    <div class="review-heading">
      <div class="review-hints">
        <DialogUsageInstructions title="进账核对"/>
        <IncomingAssignmentHint/>
      </div>
      <div class="review-actions">
        <span v-if="recentExtraction" class="extraction-time">最近提取时间 {{formatBusinessDateTime(recentExtraction)}}</span>
        <el-button @click="expanded=false">返回原位置</el-button>
      </div>
    </div>
    <div ref="fullHost"/>
  </DraggableFormDialog>
  <Teleport :to="fullHost || 'body'" :disabled="!expanded || !fullHost">
  <div class="bank" :class="{'summary-bank':summary}">
    <template v-if="!assigned">
    <div class="review-heading">
      <template v-if="!summary&&!$slots.heading&&keys.length===1">
        <strong>{{accounts[keys[0]]?.name}}</strong>
        <el-popover title="账户核对规则" trigger="click" placement="bottom-start" :width="380" :popper-style="{maxWidth:'calc(100vw - 32px)'}">
          <template #reference><el-button link type="primary">核对说明</el-button></template>
          <span v-if="keys[0]===icbc">每张收支详情核对一笔。两处金额一致后，按赵震锋工行的实付金额和付款日期核对。整百金额或多条符合时请人工选择。</span>
          <span v-else-if="keys[0]===abc">按对方户名核对人民币应收，未命中时再查赵震锋农行的人民币实付和付款日期。多条符合时请人工选择。</span>
          <span v-else-if="bocAccounts[keys[0]]">先核对客户全称、收入币种和应收金额。未命中时再查{{bocAccounts[keys[0]]}}同币种的实付和付款日期。多条符合请人工选择。</span>
          <span v-else-if="cmbAccounts[keys[0]]">先核对客户全称和人民币应收，再查{{cmbAccounts[keys[0]]}}的人民币实付。美元、欧元折算后仅供人工核实。</span>
          <span v-else-if="keys[0]===alipay">按“来自”后的客户全称核对人民币应收。星号户名有候选时优先人工确认。未命中时再查公司（赵震锋）支付宝的人民币实付和付款日期。多条符合请人工选择。</span>
          <span v-else-if="keys[0]===wechat">LULU微信实付金额相同，且付款日期、完整户名或备注中的订单号至少一项完全一致，唯一命中才自动关联。中转付款的户名须连续完整包含登记时的操作账号，近似匹配请人工核对。1、2 月读取的 11、12 月流水按上一年处理。</span>
          <span v-else-if="keys[0]===shop">每张收款详情核对一笔。按店铺公司微信的实付金额和付款日期核对。整百金额、两处金额不同或多条符合时请人工核实。</span>
          <span v-else-if="keys[0]===pinganWeb">按交易时间、收入和对方户名核对。用途可搜索，冲正或户名不完整时请人工核实。</span>
          <span v-else>{{automatic.includes(keys[0])?'按对方户名、交易时间及人民币收入自动核对，同额多单请人工复核。':'本账户仅人工匹配。'}}</span>
        </el-popover>
      </template>
      <h3 v-if="summary">
        <button type="button" class="toggle-summary" :aria-expanded="summaryOpen" @click="summaryOpen=!summaryOpen">
          <span aria-hidden="true">{{summaryOpen?'▼':'▶'}}</span>
          全部截图匹配查询
          <span>{{summaryOpen?'收起':'展开'}}</span>
        </button>
      </h3>
      <slot v-else name="heading"/>
      <IncomingAssignmentHint v-if="!expanded&&(!summary||summaryOpen)"/>
      <div v-if="!expanded&&(!summary||summaryOpen)" class="review-actions">
        <span v-if="recentExtraction" class="extraction-time">最近提取时间 {{formatBusinessDateTime(recentExtraction)}}</span>
        <el-button @click="expanded=true">最大化查看</el-button>
      </div>
    </div>
    <div v-show="!summary||summaryOpen">
    <div class="summary-filters">
      <div class="toolbar scope-row">
        <el-select v-if="summary" v-model="accountGroup" clearable placeholder="全部账户类型">
          <el-option v-for="title in Object.keys(groups)" :key="title" :label="title" :value="title"/>
        </el-select>
        <el-select v-if="summary||keys.length>1" v-model="bank" clearable filterable placeholder="全部收款账户" aria-label="搜索银行或收款账户" class="bank-select">
          <el-option v-for="k in summaryKeys" :key="k" :label="accounts[k]?.name" :value="k"/>
        </el-select>
        <el-select v-model="kind" clearable placeholder="全部项目类型">
          <el-option v-for="(v,k) in modules" :key="k" :label="v" :value="k"/>
          <el-option label="未关联项目" value="unlinked"/>
        </el-select>
        <el-select v-model="origin" clearable placeholder="全部匹配方式">
          <el-option label="系统匹配" value="system"/><el-option label="人工匹配" value="manual"/>
          <el-option label="尚未匹配" value="unmatched"/>
        </el-select>
        <el-select v-model="imageKey" clearable filterable placeholder="截图编号" aria-label="搜索截图编号" class="image-select" :fit-input-width="false">
          <template #label="{label}">{{label.split(' · ')[0]}}</template>
          <el-option v-for="item in screenshots" :key="item.key" :value="item.key" :label="item.label"/>
        </el-select>
      </div>
    <div class="toolbar query-row">
      <el-input v-model="search" clearable class="incoming-search" placeholder="搜索户名、订单、金额等" title="搜索户名、流水详情、订单、金额、账期、核对人、核对结果" @keyup.enter="query"/>
      <el-popover title="提取日期 / 批次" v-model:visible="batchOpened" trigger="click" placement="bottom-start" :width="400"
        :popper-style="{maxWidth:'calc(100vw - 32px)'}" :persistent="false" :hide-selection-summary="true">
        <template #reference>
          <button type="button" class="extraction-trigger" :class="{chosen:extractionDay||selectedBatch}" :aria-expanded="batchOpened"
            :title="selectedBatch?batchLabel(selectedBatch):'按提取日期或截图提取批次筛选'">
            <span>{{extractionDay|| (selectedBatch?formatBusinessDateTime(selectedBatch.extracted_at):'提取日期 / 批次')}}</span>⌄
          </button>
        </template>
        <div class="extraction-choices">
          <div class="extraction-heading">
            <b>按提取日期</b>
            <el-button link type="primary" @click="clearExtraction">清空提取条件</el-button>
          </div>
          <el-date-picker v-model="extractionDay" type="date" value-format="YYYY-MM-DD" placeholder="选择提取日期"
            :teleported="false" @change="v=>{if(v){dates=null;batch='';batchOpened=false}}"/>
          <b>按截图提取批次</b>
          <div class="batch-list">
            <button v-for="item in batchPage.items" :key="item.key" type="button" :aria-pressed="batch===item.key"
              @click="batch=item.key;dates=null;extractionDay='';batchOpened=false">{{batchLabel(item.row)}}</button>
            <span v-if="!batchPage.items.length">没有可选的提取批次</span>
          </div>
          <el-button v-if="batchPage.more" type="primary" link @click="batchLimit+=3">加载更早的 3 次</el-button>
        </div>
      </el-popover>
      <el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" start-placeholder="交易开始日期" end-placeholder="交易结束日期" @change="v=>{if(v){extractionDay='';batch=''}}"/>
      <div class="status-row">
      <el-select v-model="state" multiple collapse-tags collapse-tags-tooltip clearable fit-input-width
        popper-class="incoming-state-dropdown" placeholder="全部核对状态" style="width: 324px;max-width:100%">
        <template v-for="s in states" :key="s">
          <el-option :value="s" :label="s">
            <span class="incoming-state-option">
              <button v-if="stateChildren[s]" type="button" class="expand-state" :aria-expanded="expandedStates.has(s)"
                :aria-label="s+'细分选项'" @mousedown.stop.prevent @click.stop="toggleState(s)" @keydown.enter.stop>
                {{expandedStates.has(s)?'▼':'▶'}} 细分
              </button>
              <span>{{s}}</span>
              <span class="state-count">{{paymentStates.includes(s)&&!paymentData ? '按需查询' : stateCounts.get(s)??0}}</span>
            </span>
          </el-option>
          <template v-if="expandedStates.has(s)">
            <el-option v-for="child in orderedReasons(s)" :key="childKey(s,child)" :value="childKey(s,child)" :label="childKey(s,child)">
              <span class="incoming-state-option child-state"><span>└ {{child}}</span><span class="state-count">{{stateCounts.get(childKey(s,child))??0}}</span></span>
            </el-option>
          </template>
        </template>
      </el-select>
      <el-select v-model="notification" clearable placeholder="通知状态" style="width:136px">
        <el-option v-for="s in ['已通知','未通知']" :key="s" :label="s" :value="s"/>
      </el-select>
      <el-button @click="query">查询</el-button><el-button @click="reset">重置</el-button>
      <el-popover title="进账条件" trigger="click" placement="bottom-end" :width="360" :popper-style="{maxWidth:'calc(100vw - 32px)'}" v-model:visible="advanced">
        <template #reference><el-button>高级筛选（{{[stage,filledState,filledBy,linkState].filter(Boolean).length}}）</el-button></template>
        <el-select :teleported="false" v-model="linkState" clearable placeholder="系统自动匹配存疑 · 确认结果">
          <el-option v-for="s in ['全部存疑记录','待确认','已确认原关联','已调整匹配','已撤销','待重新核对']" :key="s" :label="s" :value="s"/>
        </el-select>
        <el-select :teleported="false" v-model="filledState" clearable placeholder="负责人填写状态">
          <el-option v-for="s in ['已填写','待填写','多人待确认','多人已填写']" :key="s" :value="s"/>
        </el-select>
        <el-select :teleported="false" v-model="filledBy" filterable clearable placeholder="最终确认填写人">
          <el-option v-for="[id,name] in fillers" :key="id" :value="id" :label="name"/>
        </el-select>
        <el-select :teleported="false" v-model="stage" clearable placeholder="付款阶段">
          <el-option v-for="(v,k) in stages" :key="k" :label="v" :value="k"/>
          <el-option label="已付全款（可能需退定金）" value="full_deposit_refund"/>
        </el-select>
        <el-button @click="clearAdvanced">清空高级条件</el-button><el-button @click="advanced=false">关闭</el-button>
      </el-popover>
      <el-button link @click="emit('refresh')">{{assigned?'刷新':'刷新已保存记录'}}</el-button>
      </div>
    </div>
    </div>
    <div v-for="parent in selectedParents" :key="parent" class="reason-breakdown">
      <strong>{{parent}}共 {{stateCounts.get(parent)??0}} 笔</strong>
      <span v-for="child in countedReasons(parent)" :key="child">{{child}} {{stateCounts.get(childKey(parent,child))}} 笔</span>
    </div>
    <section v-if="showPaymentStates" v-loading="paymentLoading" aria-label="项目付款登记情况">
      <strong>项目付款登记情况</strong>
      <el-button link type="primary" :disabled="paymentLoading" @click="loadPaymentStates">刷新付款记录</el-button>
      <p>未登记付款按结算单元统计，已人工登记按尚未关联流水的实收明细统计。仅按关键词、项目类型和付款登记状态筛选，不计入银行进账。</p>
      <el-alert v-if="paymentError" :title="paymentError" type="error" :closable="false"/>
      <template v-else-if="paymentData">
        <p v-for="s in paymentStates.filter(item=>state.includes(item))" :key="s">{{s}} {{stateCounts.get(s)??0}} {{s==='未登记付款'?'个结算单元':'笔'}}</p>
        <el-table :data="paymentRows.slice((paymentPage-1)*paymentSize,paymentPage*paymentSize)" max-height="460">
          <el-table-column label="核对状态" prop="status" min-width="200"/>
          <el-table-column label="客户" prop="clientName" min-width="160"/>
          <el-table-column label="项目 / 结算单元" min-width="220"><template #default="{row}">{{row.label}}<br/>{{row.projectName}}</template></el-table-column>
          <el-table-column label="账期" prop="period" min-width="115"/>
          <el-table-column label="应收金额" min-width="130"><template #default="{row}">{{paymentDue(row)}}</template></el-table-column>
          <el-table-column label="人工登记实收" min-width="160"><template #default="{row}">{{row.amount ? [row.stage_label,row.currency,displayMoney(row,row.amount)].join(' ') : '—'}}</template></el-table-column>
          <el-table-column label="收款账户 / 付款日期" min-width="180"><template #default="{row}">
            <template v-if="row.amount">{{row.method||'账户待补充'}}<br/>{{row.start_date||'日期待补充'}}{{row.end_date&&row.end_date!==row.start_date?' 至 '+row.end_date:''}}</template>
            <template v-else>—</template>
          </template></el-table-column>
        </el-table>
        <el-pagination v-model:current-page="paymentPage" v-model:page-size="paymentSize" :page-sizes="[10,20,50]"
          :total="paymentRows.length" layout="total, sizes, prev, pager, next" @size-change="paymentPage=1"/>
      </template>
    </section>
    <p v-if="loadingDay" role="status">正在查询原提取批次及覆盖记录…</p>
    <el-alert v-else-if="dayError" :title="dayError" type="error" :closable="false"/>
    <el-alert v-if="error&&!active" :title="error" type="error" :closable="false"/>
    <details v-if="duplicateHistory.length" class="entry-history duplicate-history" :open="state.includes('重复流水')">
      <summary>重复流水历史记录（{{duplicateHistory.length}}）</summary>
      <div v-for="old in duplicateHistory" :key="[old.receipt,old.image,old.line,old.extracted_at].join('/')">
        提取 {{formatBusinessDateTime(old.extracted_at||old.processed_at)}} · {{accounts[old.account]?.name}} · {{old.payer}} · {{currency(old)}} {{sourceAmount(old)}}
        <div>原匹配 · {{old.duplicate_payment?.label}} · {{old.duplicate_payment?.period}} · {{old.reason}}
          <el-button v-if="sourceTableRequest(old)" link type="primary" @click="emit('preview',old)">查看原表</el-button>
        </div>
        <IncomingBreakdown :row="old"/>
      </div>
    </details>
    <div class="summary-actions">
    <div v-if="canReviewLine&&!assigned" class="batch-match retry-tools">
      <el-button type="primary" plain size="small" :disabled="busy||batchRunning||!retryJobs.length"
        @click="retryFiltered">再次核对筛选结果（{{retryJobs.length}} 笔）</el-button>
        <span>共 {{rows.length}} 笔 · 跳过 {{rows.length-retryJobs.length}} 笔</span>
        <el-popover trigger="click" placement="top" :width="280">
          <template #reference><el-button link type="primary" size="small">跨页说明</el-button></template>
          筛选共 {{rows.length}} 笔，跨页处理，不受勾选影响。再次核对 {{retryJobs.length}} 笔，跳过 {{rows.length-retryJobs.length}} 笔。
        </el-popover>
      <el-button v-if="retryReport?.running" size="small" :disabled="retryReport.stop" @click="retryReport.stop=true">
        {{retryReport.stop?'正在停止':'完成本笔后停止'}}
      </el-button>
    </div>
    <div v-if="retryReport" class="retry-report" role="status">
      {{retryReport.running?'核对中':retryReport.done<retryReport.total?'已停止':'已结束'}}
      {{retryReport.done}} / {{retryReport.total}} 笔，核对成功 {{retryReport.matched}} 笔，
      仅比对 {{retryReport.compared}} 笔，仍待处理 {{retryReport.pending}} 笔，失败或结果待确认 {{retryReport.failed}} 笔
      <el-button v-if="!retryReport.running" link @click="retryReport=null">关闭</el-button>
      <details v-if="retryReport.errors.length"><summary>查看比对结果及未完成原因</summary>
        <div v-for="(item,i) in retryReport.errors" :key="i">{{item}}</div>
      </details>
    </div>
    <div v-if="admin&&eligible.length" class="batch-match">
      <el-checkbox :model-value="checked.size===eligible.length" :indeterminate="checked.size>0&&checked.size<eligible.length"
        @change="toggleChecked(eligible,$event)">全选筛选结果（{{eligible.length}} 笔可匹配）</el-checkbox>
      <el-button type="primary" plain size="small" :disabled="busy||!checked.size" @click="batchMatch">批量人工匹配（{{checked.size}}）</el-button>
      <el-popover trigger="click" placement="top" :width="240">
        <template #reference><el-button link type="primary" size="small">入账说明</el-button></template>
        批量人工匹配仅查询候选，入账需逐笔确认。
      </el-popover>
    </div>
    </div>
    <el-table :data="pageRows" :empty-text="loadingDay?'正在查询…':dayError?'查询失败，请刷新':'暂无进账记录'" :max-height="expanded?'max(340px, calc(100vh - 260px))':420">
      <el-table-column v-if="admin" width="44" align="center">
        <template #header>
          <el-checkbox aria-label="全选本页" :disabled="!pageEligible.length" :model-value="!!pageChecked&&pageChecked===pageEligible.length"
            :indeterminate="!!pageChecked&&pageChecked<pageEligible.length" @change="toggleChecked(pageEligible,$event)"/>
        </template>
        <template #default="{row}">
          <el-checkbox :aria-label="'选择流水 '+(row.payer||row.line)" :disabled="!canQueryMatch(row)"
            :model-value="checked.has(entryKey(row))" @change="toggleChecked([row],$event)"/>
        </template>
      </el-table-column>
      <el-table-column type="index" label="序号" width="64" :index="i=>(page-1)*pageSize+i+1"/>
      <el-table-column label="账户 / 交易时间" min-width="184"><template #default="{row}">
        {{accounts[row.account]?.name}}<br/>
        <span v-if="row.display_update?.at" :title="updateTip" style="color:#00695c">{{row.display_update.date_only?row.display_update.at.slice(0,10):formatBusinessDateTime(row.display_update.at)}}</span>
        <span v-else-if="row.at">{{row.date_only?row.at.slice(0,10):formatBusinessDateTime(row.at)}}</span>
        <template v-else>
          <span v-if="timeParts(row).read">已读出 {{timeParts(row).read}}<br/></span>
          <span class="warning">待核实 · {{timeParts(row).uncertain}}</span>
        </template>
        <div>截图 {{row.screenshot_id||row.image?.slice(0,8)}} · {{modules[matchModule(row)]||'未关联项目'}}</div>
        <template v-if="row.archived_override">
          <el-button v-if="row.source_event!=null" link type="primary" @click="emit('preview',row)">原提取表{{row.transaction_no?' · 第'+row.transaction_no+'笔':''}}</el-button>
          <span v-else>{{row.transaction_no?'原表第'+row.transaction_no+'笔':row.line>0?'原表笔次待核实':'原表未提取到流水'}}</span>
          <details v-if="row.original_cells?.length"><summary>查看原行内容</summary>{{row.original_cells.map(c=>c||'—').join(' ｜ ')}}</details>
        </template>
        <el-button v-else link type="primary" @click="emit('preview',row)">原表{{row.transaction_no?' · 第'+row.transaction_no+'笔':''}}</el-button>
      </template></el-table-column>
      <el-table-column label="对方户名 / 收入" min-width="226">
        <template #header><IncomingSortHeader v-model="entrySort" :fields="['payer','amount']"/> <el-button v-if="admin" link type="primary" @click="editMode=!editMode;editing=null">{{editMode?'结束编辑':'编辑'}}</el-button></template>
        <template #default="{row}">
        <IncomingEntryEditor v-if="canEditEntry(row)&&editing===entryKey(row)" :key="editing"
          :row="row" :url="url(row)" @close="editing=null" @saved="entrySaved"/>
        <IncomingPartyDetails v-else :key="[row.receipt,row.image,row.source_event,row.line,row.extracted_at].join('/')" :row="displayRow(row)" original>
          <template #default="{view}">
          <template v-if="view.display_update?.amount || view.display_update?.ocr_income || view.display_update?.payer">
            <span :title="updateTip" style="color:#00695c;font-weight:600">{{view.currency||'CNY'}} {{view.amount||view.ocr_income}} · 新规则参考值</span>
            <span v-if="view.shop_difference">支付金额 {{view.shop_payment_amount}} · 用户实付 {{view.shop_actual_amount}} · 相差 {{view.shop_difference}}</span>
          </template>
          <template v-else>
          <span v-if="!row.payer&&!row.fingerprint" :class="row.shop_evidence||row.icbc_evidence?'party-income':'warning'">
            {{row.alipay_other_income?'其他收入待核实 · '+row.alipay_other_income:row.ocr_payer_text?'户名待核实 · '+row.ocr_payer_text:row.shop_evidence||row.icbc_evidence?'未提供付款户名':'户名未识别'}}
          </span>
          <IncomingPayerCandidate v-else :row="row"/>
          <span v-if="row.payer_candidates?.length" class="warning">复读户名（待核实） {{row.payer_candidates.join('、')}}</span>
          <span v-if="row.amount||row.duplicate_payment?.amount" class="party-income" data-field-copy="true" data-field-copy-label="金额">{{currency(row)}} {{row.amount||row.duplicate_payment.amount}}</span>
          <span v-if="row.shop_difference" class="warning">
            支付金额 {{row.shop_payment_amount}} · 用户实付金额 {{row.shop_actual_amount}}<br/>
            相差 {{row.shop_difference}} 元{{row.amount===row.shop_payment_amount?'，按支付金额核对':''}}
          </span>
          <span v-for="field in amountEvidence(row)" :key="field.label" :class="field.warn?'warning':'party-income'">
            {{field.label}} {{field.text}} · {{field.warn?'待核实':'已识别'}}
          </span>
          <span v-if="row.icbc_evidence&&row.fingerprint" class="party-income">
            收支详情 {{row.icbc_detail_amount||'未识别'}}<br/>交易金额 {{row.icbc_transaction_amount||'未识别'}}
          </span>
          </template>
          </template>
        </IncomingPartyDetails>
        <el-button v-if="canEditEntry(row)&&editing!==entryKey(row)" link type="primary"
          :disabled="busy" @click="closePanel();editing=entryKey(row)">编辑此笔</el-button>
        <details v-if="row.edit_history?.length"><summary>修改记录（{{row.edit_history.length}}）</summary>
          <div v-for="(event,i) in row.edit_history" :key="i">{{event.actor}} {{formatBusinessDateTime(event.at)}}
            <IncomingPartyDetails v-if="event.before" :row="event.before"/> {{event.before?.amount}}
            <template v-if="event.after"> → <IncomingPartyDetails :row="event.after"/> {{event.after.amount}}</template>
            <span v-if="event.cancelled">已撤销原匹配</span>
          </div>
        </details>
      </template></el-table-column>
      <el-table-column label="客户主负责人" min-width="164"><template #default="{row}">
        <div class="owner-heading">
          <div>
          <div>{{ownerHeading(row)}}</div>
          <IncomingNameList v-if="row.profile_manager_names" :key="entryKey(row)" label="主负责人：" :names="row.profile_manager_names">
            主负责人：未设置
          </IncomingNameList>
          <div v-else-if="!ownerHeading(row)">{{row.manager_reason||'未记录客户归属'}}</div></div>
          <div v-if="admin&&row.assignable" class="owner-actions">
            <IncomingThreadStart :key="entryKey(row)" :row="row" @open-thread="threadDialog.show($event)" @sent="emit('refresh')"/>
            <el-tooltip v-if="row.can_designate??(!row.assigned_client&&!row.delivery?.client)" content="手动指定客户并通知其主负责人" placement="top" :show-after="250">
              <el-button link type="primary" aria-label="手动指定客户并通知其主负责人" @click.stop="designate(row)">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
                  <circle cx="9" cy="7" r="4"/><path d="M2 21v-2a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v2M19 7v6m-3-3h6"/>
                </svg>
              </el-button>
            </el-tooltip>
          </div>
        </div>
        <div :key="entryKey(row)" class="owner-sections">
          <details>
            <summary>通知情况</summary>
            <div v-if="row.thread_sender">子会话发起人：{{row.thread_sender}}</div>
            <div v-if="!row.notified">未通知</div>
            <template v-if="row.delivery?.sent_at && Object.keys(noticeRecipients(row)).length">
              <div><IncomingNameList :label="row.thread_recipients?'子会话首批通知对象：':row.notified?'通知对象：':'此前通知对象：'" :names="Object.values(noticeRecipients(row))"/></div>
              <div><IncomingNameList label="已回执：" :names="receiptNames(row,true)">已回执：无</IncomingNameList></div>
              <div><IncomingNameList label="未回执：" :names="receiptNames(row,false)">未回执：无</IncomingNameList></div>
            </template>
            <div v-else-if="row.notified">已通知</div>
            <div v-if="Object.keys(row.delivery?.managers||{}).length">
              <IncomingNameList label="参与核对人员：" :names="Object.values(row.delivery.managers)"/>
            </div>
          </details>
          <details v-if="row.registration_review || row.delivery?.final || (row.notified && row.assignable)">
            <summary>核对结果</summary>
            <div v-if="row.registration_review" class="delivery">
              <b>存疑匹配 · {{row.registration_review}}</b>
              <div v-if="row.reviewer&&row.registration_review!=='待确认'">{{row.reviewer}} · {{formatBusinessDateTime(row.reviewed_at)}}</div>
            </div>
            <div v-if="row.delivery?.final" class="delivery">
              <b>{{row.delivery.final.actor}} 已填写</b>
              <div v-if="row.delivery.final.owner!==row.delivery.final.actor">代 {{row.delivery.final.owner}} 确认</div>
            </div>
            <div v-else-if="!row.registration_review">{{isShared(row)?'多人待确认':'待填写'}}</div>
          </details>
          <details v-if="row.delivery?.final">
            <summary>核对说明及附件（{{row.delivery.final.actor}}）</summary>
            <div>{{formatBusinessDateTime(row.delivery.final.at)}}</div>
            <div class="delivery">{{row.delivery.final.text}}</div>
          </details>
        </div>
      </template></el-table-column>
      <el-table-column label="结算单元 / 核对结果" min-width="244">
        <template #header><IncomingSortHeader v-model="entrySort" :fields="['unit','result']"/></template>
        <template #default="{row}">
        <IncomingResult :row="displayRow(row)" :status="category(row)" :kind="subKind(row)" :summary="summary"
          :on-candidate="canReviewLine&&!row.archived_override&&!row.legacy_project&&!row.excluded&&!row.duplicate_payment&&!busy?item=>start(row,null,item):undefined"
          :key="resultKey(row)" :open="openResults.has(resultKey(row))" @toggle.self="toggleResult(row,$event.target.open)">
          <template #query>
            <el-button v-if="admin&&canQueryMatch(row)&&!matchQueue.get(row)"
              link type="primary" :disabled="busy" @click="requestMatch(row)">查询应收候选</el-button>
          </template>
        <template #delivery>
        <IncomingConflictComparison v-if="row.recheck_conflict&&!row.target" :row="row"/>
        <div v-if="!row.archived_override&&(row.delivery?.sent_at||needsManager(row))" class="delivery">
          <template v-if="Object.keys(row.delivery?.managers||{}).length">
            已发送给 <IncomingNameList :key="entryKey(row)" :names="Object.values(row.delivery.managers)"/> 客户经理
            <details>
              <summary>查看回执及匹配进度 · {{row.delivery.events?.length||0}} 条</summary>
              <div>发送时间 {{formatBusinessDateTime(row.delivery.sent_at)}}</div>
              <div v-for="(name,id) in row.delivery.managers" :key="id">
                {{name}} · {{progress(row.delivery,id)}}
              </div>
              <div v-for="event in row.delivery.events" :key="event.at">
                {{formatBusinessDateTime(event.at)}} · {{event.actor}}{{event.actor!==event.manager?'（代 '+event.manager+'）':''}} · {{event.action}} {{event.result}}
              </div>
              <div v-if="row.target">当前匹配 · {{row.target.label}} · {{row.reviewer||'系统'}}</div>
            </details>
            <div v-for="reply in row.delivery.events?.filter(e=>e.action==='核对说明')" :key="reply.at">{{reply.actor}} · {{formatBusinessDateTime(reply.at)}} · {{reply.result}}</div>
            <div v-for="note in row.delivery.notes" :key="note.at">{{note.author}} · {{formatBusinessDateTime(note.at)}} · {{note.text}}</div>
          </template>
          <span v-else>{{row.delivery?'未发送，未找到可接收的客户经理':'尚未发送'}}</span>
        </div>
        <div v-if="row.legacy_project" class="delivery">{{row.reviewer}} · {{formatBusinessDateTime(row.reviewed_at)}}<br/>{{row.legacy_project}}</div>
        <template v-if="row.archived_override">
          <el-tag type="warning">仅备查</el-tag>
          <div>覆盖前 · {{originalCategory(row)}}</div>
          <div>覆盖时间 {{formatBusinessDateTime(row.overwritten_at)}} · {{row.overwritten_by||'历史记录'}}</div>
          <div v-if="row.replacement_line">新记录 · 文件 {{row.replacement_image?.slice(0,8)}}{{row.replacement_transaction_no?' · 第'+row.replacement_transaction_no+'笔':''}}</div>
          <div v-else>重新提取后未识别到该行</div>
        </template>
        </template>
        <template #extractions>
        <details v-if="row.previousExtractions?.length" :key="[row.receipt,row.image,row.line,row.extracted_at].join('/')" class="entry-history">
          <summary>历史记录（{{row.previousExtractions.length}}）</summary>
          <div v-for="old in row.previousExtractions" :key="[old.receipt,old.image,old.line,old.extracted_at,old.source_event].join('/')">
            <div>提取 {{formatBusinessDateTime(old.extracted_at||old.processed_at)}} · {{accounts[old.account]?.name}}</div>
            <div>{{old.date_only?old.at.slice(0,10):formatBusinessDateTime(old.at)}} · {{old.payer}} · {{currency(old)}} {{sourceAmount(old)}}</div>
            <div v-if="old.payer_candidates?.length" class="warning">复读户名（待核实） {{old.payer_candidates.join('、')}}</div>
            <div>{{category(old)}} {{old.target?.label}} {{old.target?stageLabel(old):''}} {{old.reviewer}} {{old.match_note}}</div>
            <IncomingBreakdown :row="old"/>
            <el-button v-if="sourceTableRequest(old)" link type="primary" @click="emit('preview',old)">查看原表</el-button>
            <details v-else-if="old.original_cells?.length"><summary>查看原行内容</summary>{{old.original_cells.map(c=>c||'—').join(' ｜ ')}}</details>
            <el-button v-if="admin&&old.target&&!old.archived_override" link type="primary" @click="start(old)">查看与调整</el-button>
            <div v-for="(event,index) in old.history||[]" :key="index">{{actionLabel(event)}} {{event.reviewer}} {{formatBusinessDateTime(event.reviewed_at||event.processed_at)}} {{event.match_note}}</div>
          </div>
        </details>
        </template>
        <template #candidates>
        <div v-if="amountCount(row)" class="warning">
          {{amountWarning}} · {{amountCount(row)}} 个候选，需人工确认
        </div>
        <div v-if="customerTip(row)">{{customerTip(row)}}</div>
        </template>
        <div v-if="admin&&canQueryMatch(row)&&matchQueue.get(row)" class="approx-action">
          <el-button link :type="matchQueue.get(row).error?'danger':'primary'" :loading="!!matchQueue.get(row).pending"
            :disabled="busy||!!matchQueue.get(row).pending" @click="start(row,matchQueue.get(row))">
            {{matchQueue.get(row).pending?'近似匹配中':matchQueue.get(row).error?'查询失败，查看详情':'查看近似匹配结果'}}
          </el-button>
        </div>
        </IncomingResult>
      </template></el-table-column>
      <el-table-column v-if="canReviewLine" label="行政与财务部核对" min-width="205"><template #default="{row}">
        <el-button v-if="canRetry(row)" link
          :loading="retrying===url(row)" :disabled="busy||batchRunning" @click="save(row,'retry')">{{retrying===url(row)?'正在核对…':'再次自动核对'}}</el-button>
        <span v-if="row.archived_override">历史记录，只读</span>
        <span v-else-if="row.legacy_project">已在原财务总表登记</span>
        <template v-else>
        <el-button v-if="!row.target" link :disabled="busy" @click="save(row,row.excluded?'restore':'exclude')">{{row.excluded?'恢复行':'剔除此行'}}</el-button>
        <template v-if="!row.excluded">
        <el-button v-if="!row.duplicate_payment" link :type="amountCount(row)?'danger':'primary'" :disabled="busy||!!matchQueue.get(row)?.pending"
          @click="start(row)">{{row.target?'查看与调整':amountCount(row)?'仅金额匹配':'人工匹配'}}</el-button>
        <el-button v-if="row.target&&row.reason" link :disabled="busy" type="primary" @click="save(row,'review')">确认核对</el-button>

        <el-button v-if="row.target" link type="danger" :disabled="busy" @click="save(row,'cancel')">删除匹配</el-button>
        <el-button v-if="!singleReceiptAccounts.includes(row.account)&&(row.line||row.target)" link :disabled="busy" @click="start({receipt:row.receipt,image:row.image,account:row.account,line:nextLine(row)})">同图新增流水</el-button></template>
        </template>
      </template></el-table-column>
      <el-table-column v-if="admin" label="行政部核对说明" min-width="238"><template #default="{row}">
        <div class="admin-review-note">
          <details v-if="row.delivery?.events?.length">
            <summary>处理记录（{{row.delivery.events.length}}）</summary>
            <div v-for="e in row.delivery.events" :key="e.at">{{formatBusinessDateTime(e.at)}} · {{e.actor}} · {{e.action}} {{e.result}}</div>
          </details>
          <el-button v-if="row.delivery?.thread_ref" link type="primary"
            @click.stop="threadDialog.open({receipt:row.receipt,thread_ref:row.delivery.thread_ref})">打开子会话</el-button>
          <div v-for="note in row.delivery?.notes" :key="note.at">{{note.text}}<br/><small>{{note.author}} · {{formatBusinessDateTime(note.at)}}</small></div>
          <template v-if="needsManager(row)&&row.notified&&!row.archived_override">
            <el-input v-model="noteDrafts[noteKey(row)]" type="textarea" :rows="2" maxlength="1000" show-word-limit
              placeholder="填写核实情况或待确认的问题" :disabled="noteSending.has(noteKey(row))" @click.stop/>
            <el-button link type="primary" :loading="noteSending.has(noteKey(row))" :disabled="busy||!noteDrafts[noteKey(row)]?.trim()"
              @click.stop="submitNote(row)">提交说明</el-button>
            <small>同步给已收到该流水的客户经理</small>
          </template>
          <span v-else-if="!row.delivery?.events?.length&&!row.delivery?.thread_ref&&!row.delivery?.notes?.length">—</span>
        </div>
      </template></el-table-column>
      <el-table-column label="提取时间" min-width="175" align="right">
        <template #header><IncomingSortHeader v-model="entrySort" :fields="['extracted_at']"/></template>
        <template #default="{row,$index}">
        <div>{{formatBusinessDateTime(row.extracted_at)}}</div>
        <el-button v-if="admin&&row.line>0&&!row.archived_override&&!row.excluded&&row.extracted_at&&firstInPage(row,$index)" link type="danger"
          :disabled="busy" @click="removeBatch(row)">删除同批 {{batchRows(row).length}} 行</el-button>
      </template></el-table-column>
    </el-table>
    <el-pagination v-if="rows.length" v-model:current-page="page" :page-sizes="[10,20,50]" v-model:page-size="pageSize" @size-change="page=1" :total="rows.length" layout="sizes,total,prev,pager,next"/>
    </div>
    </template>
    <DraggableFormDialog :model-value="!!active" @update:model-value="v=>{if(!v)closePanel()}"
      :title="candidateInfo?'确认关联':active?.target?'查看与调整':assigned?'人工匹配':active?.fingerprint?'近似匹配结果':'人工匹配'"
      :width="candidateInfo?'min(760px, calc(100vw - 32px))':'min(1320px, calc(100vw - 32px))'" top="5vh" append-to-body destroy-on-close help-scope="none" class="incoming-match-dialog">
    <div v-if="active" ref="panel">
      <section v-if="candidateInfo" class="link-summary">
        <strong>是否将以下流水与所选{{candidateInfo.grouped?'结算单元':'项目'}}关联？</strong>
        <div>流水 · {{accounts[active.account]?.name}} · {{active.screenshot_id||active.image?.slice(0,8)}}{{active.transaction_no?' · 第'+active.transaction_no+'笔':''}}</div>
        <div>{{active.payer||'户名待核实'}} · {{formatBusinessDateTime(active.at)}} · <b>{{activeCurrency}} {{active.amount}}</b></div>
        <div>{{candidateInfo.clientName}} · {{candidateInfo.heading}}
          <details v-if="candidateInfo.grouped">
            <summary>{{candidateInfo.groupTitle}}</summary>
            <div v-for="number in candidateInfo.numbers" :key="number">
              <IncomingOrderNumber :number="number" :order="candidateInfo.orderFor(number)"
                @expand="candidateInfo.resolveOrder(number)" @price="candidateInfo.openPrice(number)"/>
            </div>
          </details>
          <IncomingOrderNumber v-else-if="candidateInfo.orderNo" :number="candidateInfo.orderNo"
            :order="candidateInfo.orderFor(candidateInfo.orderNo)" @expand="candidateInfo.resolveOrder(candidateInfo.orderNo)"
            @price="candidateInfo.openPrice(candidateInfo.orderNo)"/>
        </div>
        <div v-if="linkChoices.length>1">
          <b>请选择本次关联的记录</b>
          <label v-for="choice in linkChoices" :key="choice.id">
            <input type="radio" name="link-choice" :disabled="busy" :checked="linkChoice===choice.id"
              @change="pickCandidate(active,choice.item)"/> {{choice.text}}
          </label>
        </div>
        <p v-if="looking" role="status">正在核实所选记录…</p>
        <el-alert v-if="error" :title="error" type="error" :closable="false"/>
        <template v-if="selected">
          <div v-if="selected.registration">关联已有付款，不重复入账。{{selected.registration.method}} · {{selected.registration.stage_label}} ·
            {{selected.registration.currency}} {{displayMoney(selected,selected.registration.amount)}} · {{paymentDate(selected.registration)}}</div>
          <div v-else>应收 {{activeCurrency}} {{displayMoney(selected,selected.amount)}} · 待收 {{activeCurrency}} {{displayMoney(selected,selected.remaining)}} · 确认后登记本笔进账</div>
          <div v-if="selected.issues?.length" class="warning">{{selected.issues.join('、')}}</div>
          <div v-if="selected.registration?.proof_clock">只比较金额数值，不换汇，保留原登记币种。</div>
          <div v-if="Number(selected.gap)>0" class="warning">{{selected.registration?.proof_clock?'数值相差':'金额相差 '+activeCurrency}} {{displayGap(selected,selected.gap)}}</div>
          <div v-if="active.payer&&active.payer!==selected.clientName" class="warning">付款户名与客户名不同，请核实归属。</div>
        </template>
      </section>
      <template v-else>
      <div class="toolbar">
        <strong>{{active.target&&!active.reviewer?'系统匹配':'人工匹配'}} · {{accounts[active.account]?.name}}</strong>
        <template v-if="assigned&&!threadAdmin">
          <span>客户经理 {{active.manager}} · {{formatBusinessDateTime(active.at)}}</span>
          <span v-for="note in assignmentNotes" :key="note.at" class="delivery">行政与财务部 · {{note.author}} · {{note.text}}</span>
        </template>
        <el-button v-if="!assigned" link @click="emit('preview',active)">查看原图</el-button>
        <template v-if="!active.fingerprint">
          <el-input v-model="draft.payer" :placeholder="isPersonal(active)?'对方户名（如有）':'客户全称'"/>
          <el-date-picker v-model="draft.at" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" placeholder="交易时间"/>
          <el-select v-if="bocAccounts[active.account]&&!active.currency" v-model="draft.currency" placeholder="核实原图收入币种">
            <el-option label="人民币 CNY" value="CNY"/><el-option label="美元 USD" value="USD"/><el-option label="欧元 EUR" value="EUR"/>
          </el-select>
          <el-input v-model="draft.amount" :placeholder="'收入金额（'+activeCurrency+'）'"/>
        </template>
        <span v-if="!active.payer&&active.ocr_payer_text&&!draft.payer" class="warning">户名待核实 · {{active.ocr_payer_text}}，仅用于查找人工候选</span>
        <IncomingPartyDetails :row="active" original/>
        <b v-if="active.fingerprint">{{activeCurrency}} {{active.amount}}</b>
        <el-input v-if="!assigned" v-model="unitKeyword" class="incoming-search" placeholder="客户中英文全称或简称、项目名称、订单号、结算单号、金额" maxlength="250" clearable @keyup.enter.prevent="queryUnits()"/>
        <IncomingNoticeGroup v-if="active.suggestions?.length" title="户名前缀相同，请核实" :items="active.suggestions" v-slot="{item}">
          <el-button link type="primary" @click="selectName(item)">{{item}}</el-button>
        </IncomingNoticeGroup>
        <el-button v-if="!active.target||active.registered_link" :disabled="busy||looking" @click="lookupRegistration">查已有付款登记</el-button>
        <el-button v-if="assigned&&active.status==='整百金额'&&!active.registered_link&&!draft.match_name" :disabled="busy||!active.assigned_client"
          @click="toggleRoundLookup">查该客户待收项目</el-button>
        <el-button type="primary" :loading="looking" :disabled="busy" @click="assigned||!unitKeyword.trim()?lookup():queryUnits()">{{!assigned&&unitKeyword.trim()?'查询':options?'重新加载候选':'加载候选'}}</el-button>
      </div>
      <p v-if="active.sub_client_review&&!active.target" class="warning">已匹配二级子客户。请核实结算单元并填写匹配说明后再确认。</p>
      <IncomingUnitResults v-if="!assigned&&unitResults" :units="unitResults" :total="unitTotal" :loading="looking" @more="queryUnits(true)" :modules="modules" :allow-match="!active.registered_link"
        @price="emit('price',$event)" @match="matchUnit" @statement="emit('statement',$event)"/>
      <div v-if="active.target">当前匹配 · {{active.target.clientName}} · {{active.target.period}} ·
        <span v-if="assigned">{{active.target.label}}</span><el-button v-else link type="primary" @click="emit('statement',active.target)">{{active.target.label}}</el-button> · {{stageLabel(active)}}
        <el-button v-if="currentChoice&&options" link type="primary" :disabled="busy||looking||currentChoice.occupied" @click="choose(currentChoice)">{{selected===currentChoice?'已选择当前匹配':'调整当前匹配'}}</el-button>
        <div v-if="active.match_note" class="match-note">原匹配说明：{{active.match_note}}</div>
        <div v-if="active.target.match_basis">{{basisText(active.target)}}</div>
        <div v-if="active.target.possible_deposit_refund" class="warning">{{refundMessage(active.target)}}</div>
      </div>
      <IncomingNoticeGroup v-if="options&&contactNames.length&&!looking&&!error" title="联系人匹配 · 请人工核实所属客户" :items="contactNames" v-slot="{item:name}">
        <el-button v-if="!active.registered_link" link type="primary" @click="selectName(name)">{{name}} · 查询待收</el-button>
        <span v-else>{{name}}</span>
      </IncomingNoticeGroup>
      <el-alert v-if="error" :title="error" type="error" :closable="false"/>
      <p v-else-if="looking" role="status">正在查询结算单元…</p>
      <IncomingNoticeGroup v-else-if="options&&maskedNames.length" title="星号户名候选 · 请优先人工确认" :items="maskedNames" v-slot="{item:name}">
        <el-button v-if="!active.registered_link" link type="primary" @click="selectName(name)">{{name}} · 查询待收</el-button>
        <span v-else>{{name}}</span>
      </IncomingNoticeGroup>
      <p v-else-if="registrationMode&&options" role="status">
        {{activeCurrency}} 付款登记候选已加载 {{options.length}} / {{pageInfo?.options??options.length}} 条，符合自动匹配条件 {{pageInfo?.qualified??options.filter(o=>!o.issues.length&&!o.occupied).length}} 条。关联已有付款不会重复计入实收。
      </p>
      <p v-else-if="amountOnly" class="warning" role="alert">
        <strong v-if="options?.length">{{amountWarning}}。仅金额匹配找到 {{pageInfo?.options??options.length}} 个候选，请核实付款方与客户的关系后再确认入账。</strong>
        <span v-else>{{lookupReason}}。当前范围内未找到未登记付款的同额人民币结算单元。</span>
      </p>
      <p v-else-if="options" role="status">查询完成 · 可选结算单元 {{pageInfo?.options??options.length}} 个 · 已付全款 {{lookupPaid.length}} 个</p>
      <template v-if="options">
        <div v-for="(unit,index) in unpriced" :key="index">
          {{unit.label}} · 全部金额待补，暂无可比金额
          <IncomingMissingProjects :projects="unit.missing_projects"/>
        </div>
      </template>
      <div v-if="similar.length" class="warning">
        客户名称近似，请对照原表核实户名，点击正确的客户查询结算单元。
        <IncomingNoticeGroup title="近似客户" :items="similar" v-slot="{item:hit}">
          <el-button link type="primary" :disabled="busy" @click="selectName(hit.name)">{{hit.name}}</el-button>
          匹配 {{hit.matched}} / {{hit.length}} 字（{{hit.percent}}%）
        </IncomingNoticeGroup>
      </div>
      <IncomingNoticeGroup title="该客户已付全款，不重复登记" :items="lookupPaid" v-slot="{item}">{{paidText(item)}}</IncomingNoticeGroup>
      <div v-if="options">
        <section v-if="registrationMode&&direct.length">
          <strong>{{contactNames.length?'同额候选 · 请人工确认':maskedNames.length?'星号户名候选 · 金额一致，需人工确认':'客户名称、币种和核对金额一致'}} · {{direct.length}} 个结算单元</strong>
          <el-table :data="direct" max-height="270">
            <el-table-column label="客户" prop="clientName"/>
            <el-table-column label="账期" prop="period"/>
            <el-table-column label="结算单元" min-width="180"><template #default="{row}">
              <el-button link type="primary" @click="emit('statement',row)">{{row.label}}</el-button>
            </template></el-table-column>
            <el-table-column label="应收"><template #default="{row}">{{row.currency}} {{displayMoney(row,row.amount)}}
              <div v-if="row.match_basis">{{basisText(row)}}</div>
              <IncomingMissingProjects :projects="row.missing_projects"/>
              <div v-if="row.possible_deposit_refund" class="warning">{{refundMessage(row)}}</div>
            </template></el-table-column>
            <el-table-column label="操作" width="120"><template #default="{row}">
              <el-button link type="primary" @click="choose(row)">{{row===selected?'已选择':'选择登记'+stages[row.matched_stage||'full']}}</el-button>
            </template></el-table-column>
          </el-table>
        </section>
        <div class="toolbar">
          <el-radio-group v-model="sort"><el-radio-button value="gap">金额最接近</el-radio-button><el-radio-button value="net">应收已收差额最接近</el-radio-button><el-radio-button value="date">日期最接近</el-radio-button><el-radio-button value="name">客户名最接近</el-radio-button><el-radio-button v-if="!registrationMode&&!amountOnly" value="ref">参考金额最接近</el-radio-button></el-radio-group>
          <el-input v-model="filter" clearable maxlength="300" placeholder="客户、项目、订单号、账期" @keydown.enter.prevent="reloadCandidates()"/>
          <el-button :loading="looking" @click="reloadCandidates()">查询</el-button>
        </div>
        <p v-if="sort==='gap'||sort==='net'">只列出与本笔进账相差不超过 10% 的候选。</p>
        <p v-if="sort==='net'">按本笔进账与（应收金额 − 实收金额）的差距从小到大排列，无法计算差额的记录不参与此项筛选。</p>
        <p v-if="sort==='date'">仅限交易前 60 个自然日至交易后首个工作日。优先交易当天及前两个工作日，其次为交易后至下一工作日（含周末），再列更早的记录。付款区间按最近一天排序。</p>
        <p v-if="sort==='name'">中英文全称相似度至少 50%，忽略空格、大小写、常见标点和末尾括号编号，或前 8 个汉字、前 12 个字母相同。含星号时要求等长且可见字符位置一致。排序仅供人工核对。</p>
        <p v-else-if="registrationMode">{{maskedNames.length?'每个星号代表一个字符，长度和可见字符位置一致的客户排在前面。':'按付款登记金额比对，切换差额排序可按待收金额比对。'}}单日允许前后 5 个自然日，区间须含交易当天。请对照原图核实付款人及期次。</p>
        <p v-else-if="!amountOnly&&sort!=='net'">{{sort==='gap'?'按本笔进账与应收总额的差距排序。':'未登记付款优先。'}}参考金额仅供比对，按本笔实际进账登记。</p>
        <section v-if="options&&receivableHints.length&&!assigned" class="receivable-hints">
          <strong :class="{warning:receivableHints.some(h=>h.exact)}">
            {{receivableHints.some(h=>h.exact)?'存在同额候选，客户名称未匹配':'客户名称未匹配，以下为候选单元'}} · 须人工确认
          </strong>
          <div>跨四类项目查询截至交易后首个工作日的同币种未结清单元。点击客户后核实订单和付款阶段。</div>
          <div class="receivable-list">
            <p v-for="u in receivableHints" :key="u.key">
              <el-button link type="primary" :disabled="busy||looking" @click="selectName(u.clientName)">{{u.clientName}} · 查询待收</el-button>
              {{u.label}} · {{u.period}} · 来单 {{u.date}} · 待收 {{activeCurrency}} {{displayMoney(u,u.remaining)}}
              <span v-if="sort==='net'"> · 与待收相差 {{u.net_gap}}</span>
              <br/>{{u.basis}} · {{activeCurrency}} {{u.reference}}
              <b :class="{warning:u.exact}">{{u.exact?'同额':'相差 '+u.gap}}</b>
            </p>
          </div>
        </section>
        <details v-if="registrationMode&&unpaid.length&&!receivableHints.length">
          <summary>查看未结清单元 · 同额及金额、来单日期接近的客户</summary>
          <p v-for="(u,i) in unpaid" :key="i">
            {{u.clientName}} · {{u.label}} · {{u.period}} · 待收 {{activeCurrency}} {{displayMoney(u,u.remaining)}} · 相差 {{activeCurrency}} {{displayGap(u,u.gap)}} · 来单 {{u.date}} · 相差 {{u.date_gap}} 天
            <el-button link type="primary" @click="selectName(u.clientName)">按客户查询待收</el-button>
          </p>
        </details>
        <el-table :data="options" max-height="380"
          :empty-text="assigned&&active.registered_link?'该客户暂无可选付款登记，请联系行政与财务部核实':registrationMode?'未找到同币种付款登记，可填写客户全称查询待收单元':'截至交易后首个工作日未找到可匹配的同币种结算单元'">
          <el-table-column v-if="amountOnly||registrationMode||sort==='name'" prop="clientName" label="客户全称" min-width="184">
            <template #default="{row}">{{row.clientName}}<div v-if="row.contact_match" class="warning">联系人匹配，待人工确认</div><div v-if="row.mask_priority" class="warning">星号户名待确认</div></template>
          </el-table-column>
          <el-table-column v-if="amountOnly||registrationMode" label="项目类型" width="100"><template #default="{row}">{{modules[row.module]}}</template></el-table-column>
          <el-table-column label="账期 / 来单日期 / 对账单" min-width="198"><template #default="{row}">
            <el-tag v-if="active.target?.key===row.key&&active.registered_link?.payment_id===row.registration?.payment_id" size="small">当前匹配</el-tag>
            {{row.period}} · {{row.date}}<br/><span v-if="assigned">{{row.label}}</span><el-button v-else link type="primary" @click="emit('statement',row)">{{row.label}}</el-button>
          </template></el-table-column>
          <el-table-column v-if="registrationMode" label="付款登记 / 金额差距" min-width="195"><template #default="{row}">
            {{row.registration.method}} · {{row.registration.stage_label}}<br/>
            {{row.registration.currency||activeCurrency}} {{displayMoney(row,row.registration.amount)}} · 差 {{displayGap(row,row.gap)}}
            <div v-if="sort==='net'">{{netText(row)}}</div>
          </template></el-table-column>
          <el-table-column v-if="registrationMode" label="付款日期 / 核对结果" min-width="214"><template #default="{row}">
            {{paymentDate(row.registration)}}<span v-if="row.date_gap!=null"> · 差 {{row.date_gap}} 天</span>
            <div :class="{warning:row.occupied||row.issues.length}">{{row.occupied?'已关联其他流水':row.issues.join('、')||'条件符合'}}</div>
          </template></el-table-column>
          <el-table-column v-if="!registrationMode" :label="'应收 / 实收 / 待收（'+activeCurrency+'）'" min-width="195"><template #default="{row}">
            <IncomingMissingProjects :projects="row.missing_projects"/>
            <div v-if="row.missing_projects?.length">按已填小计暂算</div>
            {{displayMoney(row,row.amount)}} / {{displayMoney(row,row.received)}} / {{displayMoney(row,row.remaining)}}<br/>{{row.paid?'已有付款':'未登记'}} · 与待收相差 <span :class="{warning:Number(row.gap)>0}">{{displayGap(row,row.gap)}}</span>
            <div v-if="sort==='gap'&&!amountOnly">与应收总额相差 {{displayGap(row,row.due_gap??row.gap)}}</div>
            <div v-if="row.possible_deposit_refund" class="warning">{{refundMessage(row)}}</div>
          </template></el-table-column>
          <el-table-column v-if="!amountOnly&&!registrationMode" label="参考金额（按差距排序）" min-width="228"><template #default="{row}">
            <details v-if="row.references?.length"><summary>{{row.references[0].label}} {{displayMoney(row,row.references[0].amount)}} · 差 {{displayGap(row,row.references[0].gap)}}</summary>
              <div v-for="(v,i) in row.references.slice(1)" :key="i">{{v.label}} {{displayMoney(row,v.amount)}} · 差 {{displayGap(row,v.gap)}}</div>
            </details>
          </template></el-table-column>
          <el-table-column label="操作" width="90" fixed="right"><template #default="{row}"><el-button link type="primary" :disabled="row.occupied" @click="choose(row)">{{row===selected?'已选择':'选择'}}</el-button></template></el-table-column>
        </el-table>
        <section v-if="registrationMode&&cmbAccounts[active.account]" class="fx-candidates">
          <strong>外币近似匹配 · 仅供人工核实（{{foreign.length}}）</strong>
          <p>按公司管理的汇率折算，仅关联已有实付。即使折算金额一致也不会自动匹配。</p>
          <p v-if="missingRates.length" class="warning">缺少 {{missingRates.join('、')}} 有效汇率，暂不能折算相应付款。</p>
          <el-table :data="foreign" max-height="340" empty-text="没有符合筛选条件的招行美元或欧元实付">
            <el-table-column label="客户 / 结算单元" min-width="190"><template #default="{row}">
              {{row.clientName}} · {{row.period}}<br/><el-button link type="primary" @click="emit('statement',row)">{{row.label}}</el-button>
            </template></el-table-column>
            <el-table-column label="原币实付 / 付款日期" min-width="180"><template #default="{row}">
              {{row.registration.currency}} {{displayMoney(row,row.registration.amount)}} · {{row.registration.stage_label}}<br/>
              {{paymentDate(row.registration)}}<span v-if="row.date_gap!=null"> · 差 {{row.date_gap}} 天</span>
            </template></el-table-column>
            <el-table-column label="参考汇率 / 折合金额 / 差额" min-width="254"><template #default="{row}">
              {{conversionText(row.registration,active,row)}}
              <div v-if="sort==='net'">{{netText(row)}}</div>
            </template></el-table-column>
            <el-table-column label="人工核对" width="152" fixed="right"><template #default="{row}">
              <el-button link type="primary" :disabled="row.occupied" @click="choose(row)">{{row.occupied?'已关联其他流水':row===selected?'已选择':'选择关联'}}</el-button>
            </template></el-table-column>
          </el-table>
        </section>
        <div v-if="pageInfo" class="toolbar" role="status">
          <span>已加载 {{loadedCount}} / {{pageInfo.total}} 条近似候选</span>
          <el-button v-if="loadedCount<pageInfo.total" :loading="looking" :disabled="busy" @click="reloadCandidates(true)">再加载 10 条</el-button>
        </div>
      </div>
      </template>
        <AppForm v-if="selected" :key="selected.signature" ref="matchForm" :model="draft" :rules="matchRules"
          label-position="top" class="match-form" data-auto-draft="off" :saved-sync-enabled="false">
          <div class="toolbar">
            <strong v-if="!candidateInfo">{{selected.label}} · {{selected.period}}</strong>
            <IncomingMissingProjects :projects="selected.missing_projects"/>
            <strong v-if="selected.registration" v-show="!candidateInfo">{{selected.clientName}} · {{selected.registration.stage_label}} · {{selected.registration.currency}} {{displayMoney(selected,selected.registration.amount)}} · {{paymentDate(selected.registration)}}</strong>
            <strong v-else-if="registrationMode">{{selected.clientName}} · 登记{{stageLabel(draft)}} {{activeCurrency}} {{active.amount}}</strong>
            <strong v-else-if="amountOnly" class="warning">{{selected.clientName}} · 全款 CNY {{displayMoney(selected,selected.amount)}}</strong>
            <el-select v-else v-model="draftStage" aria-label="付款阶段">
              <el-option label="定金" value="deposit" :disabled="selected.paid"/>
              <el-option v-for="item in selected.mid_options" :key="item.mid_no" :label="'进度款'+item.mid_no" :value="'mid:'+item.mid_no"/>
              <el-option label="尾款" value="final"/>
              <el-option label="全款" value="full" :disabled="selected.paid&&!selected.possible_deposit_refund"/>
            </el-select>
          </div>
          <p v-if="selected.plan_warning" class="warning">{{selected.plan_warning}}</p>
          <p v-if="selected.plan_items?.length" class="plan-options">
            <strong>付款计划</strong>
            <span v-for="item in selected.plan_items" :key="item.label">{{item.label}} {{activeCurrency}} {{item.amount}}{{item.paid?'（已收）':''}}</span>
          </p>
          <p v-if="selected.possible_deposit_refund" class="warning">{{refundMessage(selected)}}。请核实原定金，系统不会自动退款。</p>
          <p v-if="selected.registration?.conversion" class="warning">{{conversionText(selected.registration,active,selected)}}。确认后保留原币实付，不新增收款。</p>
          <div v-if="candidateInfo">
            <p v-if="linkOwner">核对负责人 {{linkOwner}} · {{selected.registration?'仅关联已有付款，不重复入账':'确认后登记新付款'}}</p>
            <template v-if="selected.binding_preview?.alias">
              <p v-if="selected.binding_preview.warning" role="alert" style="color:var(--el-color-danger)">{{selected.binding_preview.warning}}</p>
              <el-checkbox v-else v-model="draft.bind_payer">绑定支付账户名 {{selected.binding_preview.alias}} → {{selected.binding_preview.name}}</el-checkbox>
              <p v-if="draft.bind_payer">同一收款账户以后收到相同户名（含星号）时按该客户核对，符合条件可自动入账。双方都有对方账号时须一致。</p>
            </template>
          </div>
          <el-form-item label="匹配说明" prop="match_note">
            <el-input v-model="draft.match_note" type="textarea" :rows="2" maxlength="1000" show-word-limit
              placeholder="请说明这笔进账与所选结算单元的对应依据" />
          </el-form-item>
          <el-form-item v-if="needsReason" label="付款差额原因" prop="difference_reason">
            <el-input v-model="draft.difference_reason" maxlength="1000" placeholder="请说明实收与待收金额不同的原因"/>
          </el-form-item>
        </AppForm>
    </div>
    <template #footer>
      <el-button :disabled="busy" @click="closePanel">{{candidateInfo?'取消':'关闭匹配'}}</el-button>
      <el-button v-if="active&&selected" :type="amountOnly?'danger':'primary'" :disabled="busy" @click="save(active,'manual')">{{candidateInfo?'确认关联':selected.registration?'确认关联已有付款':amountOnly?'人工确认入账':'确认登记'}}</el-button>
    </template>
    </DraggableFormDialog>
    <IncomingThreadDialog v-if="admin" ref="threadDialog"/>
    <IncomingOutstanding v-if="summary" :revision="revision" @statement="emit('statement',$event)"/>
  </div>
  </Teleport>
</template>
<script setup>
import {confirmedCandidate,comparisonMatchTarget,ownerHeading,customerTip} from '@/utils/incomingComparisonGroups.js'
import IncomingResult from './IncomingResult.vue'
import IncomingPayerCandidate from './IncomingPayerCandidate.vue'
import {conversionText as describeConversion} from '@/utils/incomingResultText'
import {actionLabel,basisText,currency,displayGap,displayMoney,paymentDate,refundMessage,stageLabel,stages} from '@/utils/incomingResultText'
import {computed,ref,watch,onBeforeUnmount,nextTick,inject} from 'vue'
import {ElMessage,ElMessageBox,ElNotification} from 'element-plus'
import api from '@/api'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import {extractionKey as batchKey,recentExtractions,incomingHistoryView,sourceAmount} from '@/utils/incomingHistory'
import {sourceTableRequest} from '@/utils/incomingSourceRow'
import {matchesSearchFields} from '@/utils/searchMatching'
import {icbc,abc,alipay,wechat,shop,pinganWeb,bocAccounts,cmbAccounts,personalAccounts,singleReceiptAccounts,automaticAccounts as automatic,reviewVersion} from '@/utils/incomingAccounts'
import {matchesIncomingEntry} from '@/utils/incomingEntrySearch'
import {timeParts,amountEvidence,payerUncertain,displayRow,updateTip} from '@/utils/incomingOcr'
import IncomingBreakdown from './IncomingBreakdown.vue'
import {incomingReason} from '@/utils/incomingMatchDetails'
import {sortIncomingEntries} from '@/utils/incomingEntrySort'
import IncomingThreadDialog from './IncomingThreadDialog.vue'
import IncomingThreadStart from './IncomingThreadStart.vue'
import IncomingNameList from './IncomingNameList.vue'
import IncomingOrderNumber from './IncomingOrderNumber.vue'
import IncomingConflictComparison from './IncomingConflictComparison.vue'
import {manualStates,reviewDisplayStatus,reviewHints,reviewKind,registrationState,stateChildren,childKey,reviewStateKeys} from '@/utils/incomingReviewKinds'
import {canRetry,retryPayload,retrySnapshot,runRetries} from '@/utils/incomingRetry'
import {incomingUrl as url,entryKey,canQueryMatch,createIncomingMatchQueue} from '@/utils/incomingMatchQueue'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import IncomingOutstanding from './IncomingOutstanding.vue'
import IncomingAssignmentHint from './IncomingAssignmentHint.vue'
import IncomingMissingProjects from './IncomingMissingProjects.vue'
import IncomingNoticeGroup from './IncomingNoticeGroup.vue'
import IncomingEntryEditor from './IncomingEntryEditor.vue'
import IncomingUnitResults from './IncomingUnitResults.vue'
import IncomingPartyDetails from './IncomingPartyDetails.vue'
import IncomingSortHeader from './IncomingSortHeader.vue'
import DialogUsageInstructions from './DialogUsageInstructions.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
const props=defineProps({assigned:Boolean,assignedRows:Array,threadAdmin:Boolean,admin:Boolean,canReviewLine:Boolean,revision:Number,entries:Array,accounts:Object,keys:Array,groups:{type:Object,default:()=>({})},summary:Boolean,amountMatches:{type:Object,default:()=>({})}})
const amountWarning='金额一致，客户名称不一致'
const amountCount=r=>!r.archived_override&&!r.target&&!r.excluded&&props.amountMatches[[r.receipt,r.image,r.line].join('/')]||0
const amountOnly=ref(false),lookupReason=ref('')
const unpriced=ref([])
const retrying=ref('')
const matchForm=ref(null)
const matchRules={
 match_note:[{required:true,whitespace:true,trigger:'blur',message:'请填写人工匹配说明'}],
 difference_reason:[{required:true,whitespace:true,trigger:'blur',message:'请填写付款差额原因'}]
}
const emit=defineEmits(['saved','preview','statement','refresh','price'])
const editMode=ref(false),editing=ref(null)
const canEditEntry=row=>!row.legacy_project&&props.admin&&editMode.value&&!row.archived_override&&!row.excluded&&row.line>0
function entrySaved(revision,{account,receipt}){
 editing.value=null
 closePanel()
 emit('saved',{account,receipt,revision})
}
const expanded=ref(false),fullHost=ref(null),panel=ref(null),extractionDay=ref('')
const summaryOpen=ref(true)
const dayEntries=ref([]),loadingDay=ref(false),dayError=ref('')
const displayedEntries=computed(()=>extractionDay.value?dayEntries.value:props.entries)
const batch=ref(''),batchLimit=ref(3),batchOpened=ref(false)
function clearExtraction(){
 extractionDay.value=batch.value=''
 batchLimit.value=3
 batchOpened.value=false
}
const batches=computed(()=>{
 const groups=new Map()
 for(const row of displayedEntries.value){
   if(row.archived_override||!row.extracted_at||row.excluded||row.line<=0)continue
   const key=batchKey(row)
   if(!groups.has(key))groups.set(key,[])
   groups.get(key).push(row)
 }
 return groups
})
const batchRows=row=>batches.value.get(batchKey(row))||[]
const firstInPage=(row,i)=>pageRows.value.findIndex(r=>!r.archived_override&&!r.excluded&&batchKey(r)===batchKey(row))===i
const recentExtraction=computed(()=>{
 let latest=null
 for(const r of displayedEntries.value){
   if(r.extracted_at&&props.keys.includes(r.account)&&(!bank.value||bank.value===r.account)
     &&(!latest||Date.parse(r.extracted_at)>Date.parse(latest)))latest=r.extracted_at
 }
 return latest
})
const isPersonal=r=>personalAccounts.includes(r?.account)
const receivableHints=ref([])
const registrationMode=ref(false),unpaid=ref([]),direct=ref([]),maskedNames=ref([]),contactNames=ref([])
const foreign=ref([]),missingRates=ref([])
const conversionText=(payment,row,unit)=>describeConversion(payment,row,unit,draft.value.at)
const activeCurrency=computed(()=>draft.value.currency||currency(active.value))
const modules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘', development:'开发/AI'}
const draftStage=computed({
 get:()=>draft.value.stage==='mid'?'mid:'+draft.value.mid_no:draft.value.stage,
 set:value=>{
   const [stage,number]=value.split(':')
   draft.value.stage=stage
   if(stage==='mid'&&number)draft.value.mid_no=Number(number)
   else delete draft.value.mid_no
 }
})
const refundState='系统已成功核对（可能需退定金）'
const liveStates=['系统已成功核对',refundState,...manualStates,'人工已核对','未匹配客户','客户无项目','未匹配结算单元','识别异常，待核实','新系统以前的项目']
const expandedStates=ref(new Set())
function toggleState(s){
 if(expandedStates.value.has(s))expandedStates.value.delete(s)
 else expandedStates.value.add(s)
}
const paymentStates=['未登记付款','已人工登记付款（待流水进账核对）']
const states=computed(()=>{
 const list=[...liveStates,registrationState]
 if(props.summary)list.splice(list.indexOf(registrationState),0,...paymentStates)
 if(props.summary||extractionDay.value||batch.value)list.push('已覆盖')
 return [...list,'重复流水','已取消','已剔除']
})
const subKind=row=>reviewKind(row,amountCount(row))
const needsManager=row=>row.assignable??['客户无项目','未匹配结算单元'].includes(category(row))
const originalCategory=r=>reviewDisplayStatus(r,rawCategory(r))
function rawCategory(r){
 if(r.legacy_project)return '新系统以前的项目'
 if(r.excluded)return '已剔除'
 if(r.target)return r.reason?'需人工核对':matchOrigin(r)==='manual'?'人工已核对':r.target.possible_deposit_refund?refundState:'系统已成功核对'
 if(r.resolution==='已取消核对')return '已取消'
 if(r.duplicate_payment||r.duplicate_of)return '重复流水'
 if(!r.fingerprint)return '识别异常，待核实'
 if(isPersonal(r))return '需人工核对'
 if(r.name_review||r.short_name_review||r.payer_review||r.sub_client_review||r.possible_income||r.unverified_amount)return '需人工核对'
 if(r.amount_review||r.progress_review||r.similar?.length||r.recheck_conflict||amountCount(r))return '需人工核对'
 if(subKind(r)==='仅金额匹配'||reviewHints[subKind(r)])return '需人工核对'
 if(r.no_projects||r.reason?.includes('系统中没有该客户的项目'))return '客户无项目'
 return r.matched_client||r.reason?.includes('结算')?'未匹配结算单元':'未匹配客户'
}
const category=r=>r.archived_override?'已覆盖':originalCategory(r)
const linkState=ref(''),notification=ref(''),filledState=ref(''),filledBy=ref('')
const isShared=r=>Object.keys(r.delivery?.managers||{}).length>1
const fillers=computed(()=>[...new Map(displayedEntries.value.filter(r=>r.delivery?.final).map(r=>[r.delivery.final.actor_id,r.delivery.final.actor]))])
function matchesFilling(r){
 const f=r.delivery?.final
 if(filledBy.value&&filledBy.value!==f?.actor_id)return false
 switch(filledState.value){
   case '已填写':return !!f
   case '待填写':return r.notified&&!f&&r.assignable
   case '多人待确认':return isShared(r)&&!f&&r.assignable
   case '多人已填写':return isShared(r)&&!!f
   default:return true
 }
}
const search=ref(''),keyword=ref(''),state=ref([]),bank=ref(''),kind=ref(''),stage=ref(''),advanced=ref(false),dates=ref(null),page=ref(1),pageSize=ref(20)
const busy=ref(false),error=ref(''),active=ref(null),options=ref(null),selected=ref(null),draft=ref({}),sort=ref('gap'),filter=ref('')
const accountGroup=ref(''),origin=ref(''),imageKey=ref('')
const summaryKeys=computed(()=>accountGroup.value?Object.keys(props.groups[accountGroup.value]||{}):props.keys)
const matchModule=r=>r.match_module||r.target?.module||r.removed_target?.module||'unlinked'
const matchOrigin=r=>r.match_origin||(!r.target?'unmatched':r.reviewer?'manual':'system')
const imageId=r=>r.account+'/'+r.image
const screenshots=computed(()=>{
 const items=new Map()
 for(const r of displayedEntries.value){
   if(!r.image||!summaryKeys.value.includes(r.account)||bank.value&&r.account!==bank.value)continue
   const key=imageId(r)
   if(items.has(key))continue
   const label=[r.screenshot_id||r.image.slice(0,8),r.extracted_at?.slice(0,10),props.accounts[r.account]?.name].filter(Boolean).join(' · ')
   items.set(key,{key,label})
 }
 return [...items.values()]
})
const selectedBatch=computed(()=>batch.value&&props.entries.find(r=>batchKey(r)===batch.value))
function batchLabel(row){
 return [formatBusinessDateTime(row.extracted_at),props.keys.length>1?props.accounts[row.account]?.name:'',
   '截图 '+row.image.slice(0,8)].filter(Boolean).join(' · ')
}
const batchPage=computed(()=>{
 if(!batchOpened.value&&!batch.value)return {items:[],more:false}
 const page=recentExtractions(props.entries,bank.value?[bank.value]:summaryKeys.value,batchLimit.value,imageKey.value)
 if(selectedBatch.value&&!page.items.some(item=>item.key===batch.value)){
   page.items.push({key:batch.value,row:selectedBatch.value})
 }
 return page
})
watch([bank,accountGroup,imageKey,()=>props.keys.join(',')],()=>{batch.value='';batchLimit.value=3})
watch(selectedBatch,row=>{if(!row&&batch.value)batch.value=''})
watch(accountGroup,()=>{bank.value='';imageKey.value=''})
watch(bank,()=>{imageKey.value=''})
function matchesEntry(r){
 if(!keyword.value)return true
 return matchesIncomingEntry(r,keyword.value,{
   moduleLabel:modules[matchModule(r)],currency:currency(r),resultLabel:category(r),
   refundText:r.target?.possible_deposit_refund?refundMessage(r.target):''
 })
}

const showPaymentStates=computed(()=>props.summary&&state.value.some(s=>paymentStates.includes(s)))
const paymentData=ref(null),paymentLoading=ref(false),paymentError=ref(''),paymentPage=ref(1),paymentSize=ref(10)
let paymentRequest
function clearPaymentStates(){
 paymentRequest?.abort()
 paymentRequest=null
 paymentData.value=null
 paymentLoading.value=false
 paymentError.value=''
 paymentPage.value=1
}
async function loadPaymentStates(){
 clearPaymentStates()
 const request=paymentRequest=new AbortController()
 paymentLoading.value=true
 try{
   const result=await api.get('/finance-payment-screenshots/reconciliation/payment-status',{signal:request.signal,timeout:120000})
   if(request===paymentRequest)paymentData.value=result
 }catch(e){
   if(request===paymentRequest)paymentError.value=getLocalizedErrorMessage(e,'付款登记情况加载失败')
 }finally{if(request===paymentRequest)paymentLoading.value=false}
}
watch(showPaymentStates,visible=>{
 if(visible&&!paymentData.value)void loadPaymentStates()
 else if(!visible&&paymentLoading.value)clearPaymentStates()
})
watch(()=>props.revision,()=>{
 clearPaymentStates()
 if(showPaymentStates.value)void loadPaymentStates()
})
onBeforeUnmount(clearPaymentStates)
const paymentDue=row=>row.balances?.filter(b=>b.amount!=null).map(b=>b.currency+' '+displayMoney(row,b.amount)).join(' / ')||'待补充'
const paymentScope=computed(()=>(paymentData.value||[]).filter(r=>(!kind.value||kind.value===r.module)
 &&matchesSearchFields([r.clientName,r.orderNo,r.projectName,r.label,r.period,r.method,r.amount,r.start_date,r.end_date,
    ...(r.balances||[]).map(b=>b.amount)],keyword.value)))
const paymentRows=computed(()=>paymentScope.value.filter(r=>state.value.includes(r.status)))
watch([state,kind,keyword],()=>{paymentPage.value=1})
function matchesState(row){
 const status=category(row)
 const keys=reviewStateKeys(row,status,subKind(row))
 return state.value.some(s=>keys.has(s))

}
const matchingRows=computed(()=>displayedEntries.value.filter(r=>summaryKeys.value.includes(r.account)&&(!bank.value||r.account===bank.value)
 &&(!origin.value||origin.value===matchOrigin(r))&&(!imageKey.value||imageKey.value===imageId(r))
 &&(!batch.value||batchKey(r)===batch.value)
 &&(!extractionDay.value||r.extracted_at&&businessDateTimeInputValue(r.extracted_at).slice(0,10)===extractionDay.value)
 &&(!dates.value?.length||r.at&&r.at.slice(0,10)>=dates.value[0]&&r.at.slice(0,10)<=dates.value[1])
 &&(!kind.value||kind.value===matchModule(r))
 &&(!stage.value||(stage.value==='full_deposit_refund'?r.target?.possible_deposit_refund:(r.target||r.removed_target)&&stage.value===(r.stage||'full')))
 &&(!linkState.value||(linkState.value==='全部存疑记录'?!!r.registration_review:r.registration_review===linkState.value))
 &&matchesFilling(r)
 &&(!notification.value||!!r.notified===(notification.value==='已通知'))
 &&matchesEntry(r)))
// 先限定查询范围再归并。覆盖版本仅在按提取日期或核对汇总时独立出现。
const historyScope=computed(()=>incomingHistoryView(matchingRows.value))
const scope=computed(()=>historyScope.value.rows.filter(r=>props.summary||extractionDay.value||batch.value||!r.archived_override))
// 同一查询范围内的各状态笔数不受状态多选影响。重复流水已归入历史，单独计数。
const stateCounts=computed(()=>{
 const counts=new Map()
 for(const row of scope.value){
   const status=category(row)
   for(const key of reviewStateKeys(row,status,subKind(row)))counts.set(key,(counts.get(key)??0)+1)
 }
 counts.set('重复流水',historyScope.value.duplicateCount)
 for(const row of paymentScope.value)counts.set(row.status,(counts.get(row.status)??0)+1)
 return counts
})
const selectedParents=computed(()=>state.value.filter(s=>stateChildren[s]))
watch(selectedParents,(parents,previous)=>{
 for(const s of parents)if(!previous.includes(s))expandedStates.value.add(s)
})
const countedReasons=s=>stateChildren[s].filter(child=>stateCounts.value.get(childKey(s,child)))
const orderedReasons=s=>[...countedReasons(s),...stateChildren[s].filter(child=>!stateCounts.value.get(childKey(s,child)))]
const duplicateHistory=computed(()=>state.value.includes('重复流水')
 ?matchingRows.value.filter(r=>r.duplicate_payment||r.duplicate_of)
 :state.value.length?[]:historyScope.value.detached)
const preferred=r=>!r.archived_override&&(r.mask_priority?2:r.sub_client_priority?1:0)
const priority=(a,b)=>preferred(b)-preferred(a)
const rows=computed(()=>scope.value.filter(r=>state.value.length
 ?matchesState(r):props.summary||r.archived_override||!r.excluded).sort(priority))
const entrySort=ref(null)
const sortedRows=computed(()=>sortIncomingEntries(rows.value,entrySort.value,category,states.value))
watch(entrySort,()=>{page.value=1})
const pageRows=computed(()=>sortedRows.value.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
const matchQueue=inject('incomingMatchQueue',()=>{
 const queue=createIncomingMatchQueue((...args)=>api.post(...args))
 watch([()=>props.entries,()=>props.revision],([entries])=>queue.refresh(entries))
 onBeforeUnmount(queue.reset)
 return queue
},true)
const checked=ref(new Set())
// 展开状态跟随流水版本，不跟随当前排序位置或页内行号。
const resultKey=row=>[entryKey(row),row.source_event,category(row)].join('/')
const openResults=ref(new Set())
function toggleResult(row,open){
 const key=resultKey(row)
 if(open)openResults.value.add(key)
 else openResults.value.delete(key)
}
function requestMatch(row){
 if(!canQueryMatch(row))return start(row)
 toggleResult(row,true)
 matchQueue.enqueue(row,true)
}
const batchRunning=inject('incomingRetryRunning',ref(false))
const retryReport=ref(null)
const retryJobs=computed(()=>retrySnapshot(rows.value))
let disposed=false
onBeforeUnmount(()=>{disposed=true})
async function retryFiltered(){
 if(busy.value||batchRunning.value||!props.canReviewLine||props.assigned)return
 const jobs=retryJobs.value
 if(!jobs.length)return
 const skipped=rows.value.length-jobs.length
 const banks=new Set(jobs.map(j=>j.account)).size
 try{
   await ElMessageBox.confirm(
     '将按当前筛选结果跨页逐笔核对 '+banks+' 个账户的 '+jobs.length+' 笔流水，跳过 '+skipped+' 笔系统已成功核对或只读记录。缺失信息会先从已保存的原表复查。仍不完整、已有登记、重复或剔除的流水仅比对，不改原登记。与勾选无关。符合规则的会自动入账或关联原付款，并按原规则发送通知。不会重新提取截图。',
     '再次核对筛选结果',{type:'warning',confirmButtonText:'确认核对 '+jobs.length+' 笔',cancelButtonText:'取消'})
 }catch{return}
 if(disposed||busy.value||batchRunning.value)return
 if(JSON.stringify(jobs)!==JSON.stringify(retryJobs.value)){ElMessage.warning('筛选结果已变化，请重新确认范围');return}
 busy.value=batchRunning.value=true
 retryReport.value={running:true,total:jobs.length,done:0,matched:0,compared:0,pending:0,failed:0,errors:[],stop:false}
 const report=retryReport.value
 try{
   await runRetries(jobs,(...args)=>api.post(...args),(status,job,message)=>{
     report.done++
     report[status]++
     if(message)report.errors.push([props.accounts[job.account]?.name||job.account,job.label,message].join(' · '))
   },()=>disposed||report.stop,e=>getLocalizedErrorMessage(e,'请刷新核实本笔结果'))
 }finally{
   report.running=false
   busy.value=batchRunning.value=false
   if(!disposed)emit('saved')
   else emit('refresh')
 }
}
const eligible=computed(()=>props.admin?rows.value.filter(canQueryMatch):[])
const pageEligible=computed(()=>pageRows.value.filter(canQueryMatch))
const pageChecked=computed(()=>pageEligible.value.filter(row=>checked.value.has(entryKey(row))).length)
function toggleChecked(list,on){
 for(const row of list){
   if(on)checked.value.add(entryKey(row))
   else checked.value.delete(entryKey(row))
 }
}
function batchMatch(){
 const count=checked.value.size
 for(const row of eligible.value){
   if(checked.value.has(entryKey(row)))matchQueue.enqueue(row,true)
 }
 checked.value.clear()
 ElMessage.info('已开始查询 '+count+' 笔流水，点击加粗的核对状态查看进度和结果')
}
watch([eligible,()=>props.revision],([list])=>{
 const valid=new Set(list.map(entryKey))
 for(const key of checked.value)if(!valid.has(key))checked.value.delete(key)
},{immediate:true})
const paidText=unit=>[unit.period,unit.label,...(unit.balances||[]).map(b=>b.currency+' '+displayMoney(unit,b.amount,'金额待补'))].join(' · ')
watch([extractionDay,()=>props.entries],async([day],_,onCleanup)=>{
 dayEntries.value=[]
 dayError.value=''
 loadingDay.value=!!day
 if(!day){
   if(!props.summary&&!batch.value)state.value=state.value.filter(s=>s!=='已覆盖')
   return
 }
 const controller=new AbortController()
 onCleanup(()=>controller.abort())
 try{
   const entries=await api.get('/finance-payment-screenshots/gz_gf/incoming',{
     params:{extraction_day:day||undefined,include_overwritten:props.summary||undefined},signal:controller.signal,timeout:120000
   })
   if(!controller.signal.aborted)dayEntries.value=entries
 }catch(e){
   if(!controller.signal.aborted)dayError.value=getLocalizedErrorMessage(e,'提取批次查询失败，请刷新')
 }finally{
   if(!controller.signal.aborted)loadingDay.value=false
 }
})
watch(batch,value=>{
 if(!value&&!extractionDay.value&&!props.summary)state.value=state.value.filter(s=>s!=='已覆盖')
})
watch([keyword,state,notification,linkState,filledState,filledBy,kind,bank,stage,dates,extractionDay,batch,accountGroup,origin,imageKey,()=>props.keys.join(',')],()=>{checked.value.clear();page.value=1;closePanel()})
function checkActiveRow(list){
 const r=active.value
 if(!r||busy.value||!r.fingerprint)return
 const current=list.find(item=>!item.archived_override&&item.receipt===r.receipt&&item.image===r.image&&
   item.line===r.line&&(!props.assigned||item.manager_id===r.manager_id))
 if(current&&current.fingerprint===r.fingerprint&&reviewVersion(current)===reviewVersion(r)&&
   current.target?.key===r.target?.key&&!!current.excluded===!!r.excluded&&!!current.duplicate_payment===!!r.duplicate_payment)return
 closePanel()
 ElMessage.info('该流水已被处理或更新，已同步最新状态')
}
watch(()=>props.assignedRows,list=>{if(props.assigned)checkActiveRow(list)})
watch(()=>props.entries,list=>{
 page.value=Math.min(page.value,Math.ceil(rows.value.length/pageSize.value)||1)
 checkActiveRow(list)
})
watch(()=>rows.value.length,n=>{page.value=Math.min(page.value,Math.ceil(n/pageSize.value)||1)})
watch(page,closePanel)
watch(pageSize,()=>{editing.value=null})
let timer
function query(){clearTimeout(timer);keyword.value=search.value.trim();page.value=1}
watch(search,v=>{clearTimeout(timer);if(!v.trim())query();else timer=setTimeout(query,400)})
onBeforeUnmount(()=>{clearTimeout(timer);cancelLookup()})
function clearAdvanced(){linkState.value=filledBy.value=filledState.value=stage.value=''}
function reset(){expandedStates.value.clear();linkState.value=filledBy.value=filledState.value=notification.value='';batchLimit.value=3;batch.value=accountGroup.value=origin.value=imageKey.value=bank.value=kind.value=stage.value=search.value=extractionDay.value='';state.value=[];dates.value=null;entrySort.value=null;query()}
function nextLine(r){return Math.min(0,...props.entries.filter(x=>x.image===r.image).map(x=>x.line||0))-1}
function netText(row){
 return row.net_gap==null?'应收已收差额待核实':`应收减实收 ${activeCurrency.value} ${displayMoney(row,row.net_due)} · 相差 ${displayGap(row,row.net_gap)}`
}
const pageInfo=ref(null),currentChoice=ref(null)
const loadedCount=computed(()=>[direct,options,foreign,unpaid,receivableHints].reduce((n,list)=>n+(list.value?.length||0),0))
let registrationQuery=false,filterTimer
function scheduleCandidates(delay){
 if(!active.value||!options.value)return
 cancelLookup()
 selected.value=null
 pageInfo.value=currentChoice.value=null
 direct.value=[];options.value=[];foreign.value=[];unpaid.value=[];receivableHints.value=[]
 if(delay)filterTimer=setTimeout(()=>reloadCandidates(),delay)
 else void reloadCandidates()
}
watch(sort,()=>scheduleCandidates(0),{flush:'sync'})
watch(filter,v=>scheduleCandidates(v.trim()?400:0),{flush:'sync'})
async function reloadCandidates(append=false){
 const r=active.value
 if(!r||busy.value||!options.value)return
 cancelLookup()
 const controller=new AbortController()
 pendingLookup=controller
 looking.value=true
 error.value=''
 if(!append)selected.value=null
 try{
   const candidate_page={mode:sort.value,query:filter.value,offset:append?loadedCount.value:0,revision:append?pageInfo.value.revision:''}
   const data=await api.post(matchUrl(r),{...draft.value,action:'options',registration_only:registrationQuery,include_paid:true,candidate_page},
     {timeout:120000,signal:controller.signal,skipDraftSubmit:true})
   if(pendingLookup!==controller||active.value!==r)return
   if(append){
     if(data.candidate_page?.offset!==loadedCount.value)throw new Error('请重新查询候选')
     for(const [list,key] of [[direct,'direct'],[options,'options'],[foreign,'foreign'],[unpaid,'unpaid'],[receivableHints,'receivable_hints']]){
       list.value=[...list.value,...(data[key]||[])]
     }
     pageInfo.value=data.candidate_page
   }else applyOptions(data)
 }catch(e){
   if(pendingLookup===controller)error.value=getLocalizedErrorMessage(e,'候选查询失败，请重新查询')
 }finally{
   if(pendingLookup===controller){pendingLookup=null;looking.value=false}
 }
}
const needsReason=computed(()=>!selected.value?.registration?.conversion&&['full','final'].includes(draft.value.stage)&&(Number(selected.value?.gap)>0||!!selected.value?.missing_projects?.length))
const similar=ref([]),lookupPaid=ref([]),looking=ref(false)
const unitKeyword=ref(''),unitResults=ref(null),unitTotal=ref(0)
let pendingLookup
function cancelLookup(){
 clearTimeout(filterTimer)
 pendingLookup?.abort()
 pendingLookup=null
 looking.value=false
}
function closePanel(){
 cancelLookup()
 candidateInfo.value=null
 editing.value=null
 active.value=null
 unitResults.value=null
 error.value=''
}
async function queryUnits(append=false){
 const offset=append?(unitResults.value?.length||0):0
 if(!offset)unitResults.value=null
 const r=active.value
 if(!r||busy.value)return
 const term=unitKeyword.value.trim()
 if(!term){
   draft.value.match_name=''
   await nextTick()
   if(r===active.value)await lookup()
   return
 }
 cancelLookup()
 const controller=new AbortController()
 pendingLookup=controller
 looking.value=true
 options.value=selected.value=null
 lookupPaid.value=similar.value=[]
 error.value=''
 try{
   const data=await api.post('/finance-payment-screenshots/reconciliation/search',{
     offset,keyword:term,at:r.at||null,currency:activeCurrency.value==='币种待核实'?'CNY':activeCurrency.value,
     amount:/^\d{1,12}(?:\.\d{1,2})?$/.test(r.amount||'')?r.amount:null,
   },{timeout:120000,signal:controller.signal})
   if(pendingLookup!==controller)return
   unitTotal.value=data.total
   unitResults.value=offset?[...unitResults.value,...data.items]:data.items
 }catch(e){
   if(pendingLookup===controller){
     error.value=getLocalizedErrorMessage(e,'查询失败，请重试')
     if(!offset)unitResults.value=null
   }
 }finally{
   if(pendingLookup===controller){
     pendingLookup=null
     looking.value=false
   }
 }
}
async function matchUnit(unit){
 const r=active.value
 draft.value.match_name=unit.clientName
 await nextTick()
 if(active.value!==r)return
 await lookup(false,false,unit.key)
 if(active.value!==r||!options.value)return
 const hit=options.value.find(o=>o.key===unit.key)
 if(hit)choose(hit)
 else error.value='该单元暂不能登记，请核实币种、付款状态和交易日期。'
}
watch(unitKeyword,()=>{
 cancelLookup()
 unitResults.value=options.value=selected.value=null
 lookupPaid.value=[]
 amountOnly.value=false
 error.value=''
})
watch(()=>props.revision,()=>{
 if(active.value&&!busy.value&&unitResults.value)void queryUnits()
})
async function selectName(name){
 draft.value.match_name=name
 await nextTick()
 await lookup()
}
function currentDeliveryEvents(delivery){
 const since=delivery.notes?.at(-1)?.at||delivery.sent_at
 return (delivery.events||[]).filter(e=>e.at>=since)
}
function noticeRecipients(row){
 return row.thread_recipients||row.delivery?.managers||{}
}
function receiptNames(row,received){
 const delivery=row.delivery
 const ids=new Set(currentDeliveryEvents(delivery).filter(e=>e.action==='确认收到').map(e=>e.actor_id))
 return Object.entries(noticeRecipients(row)).filter(([id])=>ids.has(id)===received).map(([,name])=>name)
}
function progress(delivery,id){
 const actions=currentDeliveryEvents(delivery).filter(e=>e.actor_id===id).map(e=>e.action)
 return [actions.includes('查看通知')?'已查看通知':'未点击通知',actions.includes('确认收到')?'已回执':'未回执',
   actions.includes('进入人工匹配')?'已进入人工匹配':'未进入人工匹配'].join(' / ')
}
const assignmentNotes=computed(()=>props.assignedRows?.find(r=>r.manager_id===active.value?.manager_id&&
 r.receipt===active.value.receipt&&r.image===active.value.image&&r.line===active.value.line)?.notes||[])
const assignedPath=row=>['/incoming-assignments',row.receipt,row.image,row.line].join('/')
const matchUrl=row=>props.assigned&&!props.threadAdmin?assignedPath(row)+'?fingerprint='+encodeURIComponent(row.assignment_token||row.fingerprint)+'&manager_id='+encodeURIComponent(row.manager_id):url(row)
async function designate(row){
 try{
   const {value}=await ElMessageBox.prompt('请核实付款归属并输入客户全称。确认后将向该客户的主负责人发送本笔流水。','手动指定客户并通知其主负责人',{inputValidator:v=>!!v?.trim()||'请输入客户全称'})
   await api.post(assignedPath(row)+'/designate',{text:value.trim(),fingerprint:row.assignment_token},{retry:false})
   ElMessage.success('已通知客户主负责人')
   emit('refresh')
 }catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(getLocalizedErrorMessage(e,'无法通知，请核实客户及主负责人'))}
}
const threadDialog=ref(null),noteDrafts=ref({}),noteSending=ref(new Set())
const noteKey=row=>assignedPath(row)+'/'+(row.assignment_token||row.fingerprint)
async function submitNote(row){
 const key=noteKey(row),text=noteDrafts.value[key]?.trim()
 if(!text||noteSending.value.has(key))return
 noteSending.value.add(key)
 try{
   await api.post(assignedPath(row)+'/notes',{text,fingerprint:row.assignment_token||row.fingerprint},{retry:false})
   delete noteDrafts.value[key]
   ElMessage.success('说明已发送')
   emit('refresh')
 }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'发送失败'))}
 finally{noteSending.value.delete(key)}
}
defineExpose({start})
const candidateInfo=ref(null),linkChoice=ref(''),linkOwner=ref('')
const linkChoices=computed(()=>{
 const item=candidateInfo.value
 if(!item)return []
 const records=(item.registrations||[]).filter(p=>!confirmedCandidate(p)).map((p,index)=>({
   id:p.payment_id||'missing-'+index,
   item:{...item,registrations:[p],registration_only:true,payment_id:p.payment_id},
   text:['关联已有付款',p.method,p.stage_label,paymentDate(p),activeCurrency.value+' '+p.amount].filter(Boolean).join(' · ')
 }))
 if(!records.length&&!confirmedCandidate(item))
   records.push({id:'new',item,text:'登记新付款 · 待收 '+activeCurrency.value+' '+(item.remaining??'—')})
 return records
})
async function start(r,cached=null,candidate=null){
 if(busy.value)return
 if(cached?.pending)return
 cancelLookup()
 editing.value=null
 unitKeyword.value=''
 unitResults.value=null
 amountOnly.value=false
 registrationMode.value=false
 contactNames.value=[]
 maskedNames.value=[]
 options.value=null
 registrationQuery=false
 sort.value='gap'
 lookupPaid.value=[]
 similar.value=r.fingerprint&&!r.target&&!r.customer_hint?r.similar||[]:[]
 active.value=r;options.value=selected.value=null;filter.value=error.value=''
 candidateInfo.value=candidate
 linkChoice.value=''
 draft.value={version:reviewVersion(r),match_note:'',difference_reason:''}
 if(!r.fingerprint){
   draft.value.payer=r.payer||''
   draft.value.amount=(r.payer_review||r.alipay_evidence||r.wechat_evidence||[pinganWeb,abc].includes(r.account))&&r.line>0?r.amount||'':''
   draft.value.at=r.at?businessDateTimeInputValue(r.at).replace('T',' '):''
 }
 if(r.fingerprint)draft.value.match_name=cached||r.amount_only||isPersonal(r)||r.registered_link?'':r.match_name||''
 const initial=active.value
 await nextTick()
 if(active.value!==initial)return
 if(candidate){
   if(linkChoices.value.length===1)await pickCandidate(initial,linkChoices.value[0].item)
   return
 }
 if(cached?.error)error.value=getLocalizedErrorMessage(cached.error,'结算单元查询失败，请重试')
 else if(cached)applyOptions(cached.data)
}
async function pickCandidate(row,item){
 cancelLookup()
 options.value=selected.value=null
 error.value=''
 const {payment,paymentId}=comparisonMatchTarget(item)
 linkChoice.value=paymentId||'new'
 linkOwner.value=''
 draft.value.bind_payer=false
 draft.value.candidate_client=item.client
 if(row.registered_link&&!payment){
   error.value='本笔已关联付款，请返回明细选择有付款登记的项目。'
   return
 }
 if(!row.fingerprint&&(!draft.value.amount||!draft.value.at)){
   error.value='请先核实并补齐本笔流水的金额和日期。'
   return
 }
 draft.value.match_name=payment?'':item.clientName
 await nextTick()
 if(active.value!==row)return
 const query={unit:item.key||'',order_no:item.key?'':item.orderNo||'',payment_id:paymentId,proofClock:!!item.proof?.mode}
 if(!query.unit&&!query.order_no){
   error.value='旧明细缺少订单编号，无法确认关联。'
   return
 }
 const loaded=await lookup(false,payment,query.unit,query)
 if(!loaded||active.value!==row||!options.value)return
 const matches=options.value.filter(o=>(item.key?o.key===item.key:o.orderNo===item.orderNo&&o.module===item.module)
   &&(!item.client||String(o.client)===String(item.client))
   &&(payment?o.registration&&(!paymentId||o.registration.payment_id===paymentId):!o.registration))
 if(!matches.length)error.value='此项目当前不可匹配，请核实客户、付款状态、币种和交易日期。'
 else if(matches.length>1||pageInfo.value?.total>1||payment&&!paymentId)
   error.value='无法唯一确定这笔付款，请返回核对明细核实。'
 else if(matches[0].occupied)error.value='该付款已关联其他流水。'
 else {
   choose(matches[0])
   const info=matches[0].binding_preview
   draft.value.bind_payer=!!info?.alias&&!info.warning
 }
}
watch(()=>draft.value.payer,()=>{if(!active.value?.fingerprint){similar.value=[];draft.value.match_name=''}})
watch(()=>[draft.value.payer,draft.value.amount,draft.value.currency,draft.value.at,draft.value.match_name],()=>{
 cancelLookup()
 amountOnly.value=false
 options.value=selected.value=null
 lookupPaid.value=[]
 error.value=''
})
async function toggleRoundLookup(){
 draft.value.match_name=draft.value.match_name?'':active.value.assigned_client
 await nextTick()
 if(active.value)await lookup()
}
async function lookupRegistration(){
 const row=active.value
 unitKeyword.value=''
 unitResults.value=null
 draft.value.match_name=''
 await nextTick()
 if(active.value===row)return lookup(true,true)
}
async function lookup(manual=true,registrationOnly=false,unit='',target={}){
 const r=active.value
 if(!r||busy.value)return
 cancelLookup()
 const controller=new AbortController()
 pendingLookup=controller
 looking.value=true
 amountOnly.value=false
 options.value=selected.value=null
 registrationQuery=registrationOnly
 error.value=filter.value=''
 lookupPaid.value=[]
 try{
   const {proofClock,...criteria}=target
   const data=await api.post(matchUrl(r),{...draft.value,action:'options',registration_only:registrationOnly,proof_clock:!!proofClock,include_paid:true,candidate_page:{mode:sort.value,unit,...criteria}},{timeout:120000,signal:controller.signal})
   if(pendingLookup!==controller)return
   linkOwner.value=data.owner_name||''
   applyOptions(data)
   if(manual&&options.value)ElMessage.info('查询完成，可选结算单元 '+(pageInfo.value?.options??options.value.length)+' 个')
   return true
 }catch(e){
   if(pendingLookup===controller)error.value=getLocalizedErrorMessage(e,'结算单元查询失败，请重试')
 }finally{
   if(pendingLookup===controller){
     looking.value=false
     pendingLookup=null
     await nextTick()
     if(active.value===r)panel.value?.scrollIntoView({block:'nearest'})
   }
 }
}
function applyOptions(data){
 currentChoice.value=data.current_choice||null
 pageInfo.value=data.candidate_page||null
 receivableHints.value=data.receivable_hints||[]
 unpriced.value=data.unpriced||[]
 similar.value=data.similar||[]
 registrationMode.value=!!data.registration_mode
 contactNames.value=data.contact_names||[]
 maskedNames.value=data.masked_names||[]
 unpaid.value=data.unpaid||[]
 direct.value=data.direct||[]
 foreign.value=data.foreign||[]
 missingRates.value=data.missing_rates||[]
 if(registrationMode.value&&sort.value==='ref')sort.value='gap'
 amountOnly.value=!!data.amount_only
 lookupReason.value=data.reason||''
 if(Array.isArray(data))options.value=data
 else if(!amountOnly.value&&similar.value.length)error.value=data.reason
 else {lookupPaid.value=data.paid||[];options.value=data.options||[]}
}
function choose(r){
 if(selected.value===r)return
 selected.value=r
 draft.value.match_note=''
 const current=active.value.target
 const previous=current?.key===r.key&&r.mid_options?.find(item=>item.mid_no===current.mid_no)
 const stage=r.registration?.stage||r.matched_stage||(previous||r.missing_projects?.length?'mid':r.possible_deposit_refund||registrationMode.value?'full':Number(r.gap)===0?(r.paid?'final':'full'):(r.paid?'mid':'deposit'))
 const installment=previous||(r.mid_no?r:r.mid_options?.[0])
 draftStage.value=stage==='mid'&&installment?'mid:'+installment.mid_no:stage
 draft.value.difference_reason=''
 nextTick(()=>matchForm.value?.$el?.scrollIntoView({block:'nearest'}))
}
function notifyRetry(result){
 if(result.retry_only){
   ElNotification({title:'再次自动核对已结束',message:result.retry_summary,type:'info',duration:12000,showClose:true})
   return
 }
 const unit=result.target
 const detail=result.registered_link?[unit.period,unit.label,result.reason?reviewDisplayStatus(result,'需人工核对'):'已关联原付款']:unit
   ? [unit.period,unit.label,basisText(unit),result.reason?reviewDisplayStatus(result,'需人工核对'):'已入账',result.reason,unit.possible_deposit_refund&&refundMessage(unit)]
   : ['本次未入账',incomingReason(result),isPersonal(result)?'请在人工匹配中核实付款登记':!result.matched_client?'同额候选须人工确认才能入账':'']
 ElNotification({
   title:'再次核对已结束',
   message:[result.payer,currency(result)+' '+result.amount,...detail].filter(Boolean).join(' · '),
   type:unit&&!result.reason&&!unit.possible_deposit_refund?'success':'warning',duration:8000,showClose:true
 })
}
async function save(row,action){
 if(busy.value||row.archived_override)return
 const manual=action==='manual'
 const unit=selected.value
 if(manual){
   if(!matchForm.value||!unit)return
   try{await matchForm.value.validate()}catch{return}
   if(selected.value!==unit||active.value!==row)return
 }
 const data=manual?{...draft.value,registration_only:!!unit.registration,proof_clock:!!unit.registration?.proof_clock,match_note:draft.value.match_note.trim(),signature:unit.signature,choice:unit.key}:{version:reviewVersion(row),choice:action==='review'?row.target.key:null}
 const text=manual?[unit.clientName,unit.label,unit.registration?.stage_label||stageLabel(data),
    unit.missing_projects?.length&&unit.missing_projects.length+' 个项目缺少金额，当前金额仅为已填小计',
      unit.possible_deposit_refund&&refundMessage(unit),
    Number(unit.gap)>0&&!unit.registration?.conversion&&(unit.registration?.proof_clock?'数值相差 ':'相差 '+activeCurrency.value+' ')+displayGap(unit,unit.gap),
    unit.registration&&[unit.registration.method,paymentDate(unit.registration),unit.registration.currency+' '+displayMoney(unit,unit.registration.amount),
      unit.registration.conversion&&conversionText(unit.registration,row,unit),'只关联，不重复入账'].filter(Boolean).join(' · ')].filter(Boolean).join(' · ')
   :{exclude:'剔除本行，原图仍保留',restore:'恢复本行到待核对列表',cancel:row.registered_link?'删除与 '+row.target.label+' 的关联，保留价格窗口的原付款和核对历史。':'删除与 '+row.target?.label+' 的匹配并撤销本次付款。保留原流水及删除记录，可再次核对。',retry:'仅再次自动核对本笔。缺失信息会先从已保存的原表复查，不重新提取截图。仍不完整、已有登记、重复或剔除的流水仅比对。补全后符合规则的流水也会自动入账或关联原付款，并按原规则发送通知。',review:row.target?.label}[action]
 const verifyName=manual&&data.match_name&&data.match_name!==(row.payer||data.payer)
 try{
   if(action==='review'){
     const {value}=await ElMessageBox.prompt([row.payer,currency(row)+' '+row.amount,text].filter(Boolean).join(' · '),'确认核对并填写匹配说明',{
       inputType:'textarea',inputPlaceholder:'请说明这笔进账与所选结算单元的对应依据',
       inputValidator:v=>!v?.trim()?'请填写人工匹配说明':v.length<=1000||'匹配说明不能超过1000字',
       confirmButtonText:'确认核对',cancelButtonText:'取消'
     })
     data.match_note=value.trim()
   }else if(manual&&amountOnly.value){
     await ElMessageBox.confirm(
       ['对方户名 '+(row.payer||data.payer),'入账客户 '+unit.clientName,unit.label,unit.period,'全款 CNY '+displayMoney(unit,unit.amount),'请核实该笔进账确实属于该客户。'].join(' · '),
       amountWarning,{modalClass:'incoming-review-confirm',type:'warning',confirmButtonText:'核实无误，确认入账',cancelButtonText:'取消',confirmButtonClass:'el-button--danger'})
     if(selected.value!==unit||active.value!==row||!amountOnly.value)return
     Object.assign(data,{confirm_amount_only:true,amount_client_id:unit.client,stage:'full'})
   }else if(!manual||!candidateInfo.value){
     await ElMessageBox.confirm([row.payer||data.payer||(row.transaction_no?'第'+row.transaction_no+'笔':'流水'),row.amount||data.amount?(data.currency||currency(row))+' '+(row.amount||data.amount):'',verifyName?'请人工核实匹配客户：'+data.match_name:'',text].filter(Boolean).join(' · '),verifyName?'户名不同，请核实后登记':'确认核对结果',{modalClass:'incoming-review-confirm'})
   }
 }catch{return}
 if(manual&&(active.value!==row||selected.value!==unit))return
 cancelLookup()
 busy.value=true;error.value=''
 if(action==='retry')retrying.value=url(row)
 try{
   const result=await api.post(matchUrl(row),action==='retry'?retryPayload(row):{...data,action},{timeout:120000,retry:false})
   if(result.binding_warning)ElMessage.warning(result.binding_warning)
   if(action==='retry'&&result.retry_only){
     if(result.comparison_ref)emit('saved')
     notifyRetry(result)
     return
   }
   closePanel()
   emit('saved',undefined,manual&&!row.target?unit.key:undefined)
   if(action==='retry')notifyRetry(result)
   else if(result.target?.possible_deposit_refund)ElMessage.warning(refundMessage(result.target))
 }catch(e){
   error.value=getLocalizedErrorMessage(e,'核对失败，请刷新后重试')
   if(props.assigned&&[403,409].includes(e.response?.status??e.status))emit('refresh')
   if(action==='retry')ElNotification({title:'再次核对失败',message:error.value,type:'error',duration:8000,showClose:true})
 }finally{busy.value=false;retrying.value=''}
}
async function removeBatch(row){
 if(row.archived_override)return
 const batch=batchRows(row)
 if(busy.value||!batch.length)return
 const matched=batch.filter(r=>r.target).length
 const details=props.accounts[row.account]?.name+'，提取时间 '+formatBusinessDateTime(row.extracted_at)
 const impact='删除同一批次全部 '+batch.length+' 行（包括其他页和筛选隐藏的行），撤销其中 '+matched+' 笔进账匹配。原图及删除记录保留，可在“已剔除”中恢复。'
 try{
   if(batch.length>1||matched){
     await ElMessageBox.prompt(details+'。'+impact+' 输入“删除”确认。','删除同批流水',{
       inputValidator:value=>value==='删除'||'请输入“删除”',confirmButtonText:'确认删除',cancelButtonText:'取消',type:'warning'
     })
   }else await ElMessageBox.confirm(details+'。'+impact,'删除同批流水',{type:'warning'})
 }catch{return}
 closePanel()
 busy.value=true
 try{
   const lines=batch.map(r=>({line:r.line,version:reviewVersion(r)||r.processed_at||'',fingerprint:r.fingerprint||''}))
   const endpoint=['/finance-payment-screenshots',row.account,row.receipt,'incoming-batch',row.image,'exclude'].join('/')
   const result=await api.post(endpoint,{extracted_at:row.extracted_at,lines},{timeout:120000,retry:false})
   ElMessage.success('已删除 '+result.removed+' 行，撤销 '+result.unmatched+' 笔匹配')
   emit('saved',{account:row.account,receipt:row.receipt,revision:result.revision})
 }catch(e){
   error.value=getLocalizedErrorMessage(e,'同批删除失败，请刷新后重试')
   ElMessage.error(error.value)
 }finally{busy.value=false}
}
</script>
<style scoped>
.admin-review-note{display:flex;flex-direction:column;align-items:flex-start;gap:5px;white-space:pre-wrap;overflow-wrap:anywhere}
.admin-review-note summary{cursor:pointer}
.admin-review-note small{color:var(--el-text-color-secondary)}

.owner-sections{margin-top:4px;overflow-wrap:anywhere}
.owner-sections details+details{margin-top:3px}
.owner-sections summary{font-weight:600}
.owner-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:4px}
.owner-heading>div:first-child{min-width:0;overflow-wrap:anywhere}
.owner-actions{display:flex;flex:none;align-items:center;gap:2px}
.owner-actions :deep(.el-button){width:26px;height:26px;margin:0;padding:2px}
.owner-actions :deep(.el-button:hover){background:var(--el-color-primary-light-9)}
.receivable-hints{padding:12px;border:1px solid var(--el-border-color-light);border-radius:6px;margin:10px 0;overflow-wrap:anywhere}
.receivable-list{max-height:min(280px,32vh);overflow:auto}
.receivable-list p{padding:8px 0;border-bottom:1px solid var(--el-border-color-lighter);margin:0}
/* 会话通知的嵌套窗口从 10000 起排层，独立挂载的 MessageBox 默认沿用应用层级。 */
:global(.el-overlay.incoming-review-confirm){z-index:100020!important}
.delivery{color:#27634c;white-space:pre-wrap;overflow-wrap:anywhere;margin-bottom:5px}
.entry-history summary{cursor:pointer;color:var(--el-color-primary)}
.duplicate-history{margin-block:8px;max-height:min(320px,38vh);overflow:auto}
.entry-history>div{padding:6px 0;border-top:1px solid var(--el-border-color-lighter);overflow-wrap:anywhere}
.bank{margin:12px 0;min-width:0}
.plan-options{display:flex;gap:4px 16px;flex-wrap:wrap}
.match-form{max-width:760px;margin:12px 0}
.match-note{display:block;white-space:pre-wrap;overflow-wrap:anywhere}
/* 窗口挂在 body 上，最大化时不要沿用入场动画期间测到的纵向偏移。 */
:global(.el-dialog.draggable-form-dialog.incoming-review-window.is-maximized.has-window-geometry){
  left:0!important;
  top:0!important;
}
.link-summary{display:grid;gap:10px;overflow-wrap:anywhere;margin-bottom:16px}
.link-summary summary,.link-summary label{cursor:pointer;color:#244c77}
.link-summary label{display:block;padding:5px 0}
:global(.el-dialog.draggable-form-dialog.incoming-match-dialog:not(.is-maximized)){
  max-width:calc(100vw - 32px)!important;
  max-height:90dvh!important;
}
.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:12px 0}
.retry-report{font-size:13px;padding:8px 0}
.retry-report details{max-height:180px;overflow:auto;color:var(--el-color-danger)}
.batch-match{display:flex;align-items:center;flex-wrap:wrap;gap:4px 14px;margin:6px 0;color:var(--el-text-color-secondary);font-size:13px}
.approx-action{display:flex;justify-content:flex-end;margin-top:6px}
.review-heading,.review-actions{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px}
.review-heading h3{margin:0}
.toggle-summary{display:flex;align-items:center;gap:6px;cursor:pointer;border:0;background:none;color:inherit;font:inherit;padding:4px 0;text-align:left}
.toggle-summary span{font-size:13px;font-weight:400;color:var(--el-color-primary)}
.review-hints{display:flex;flex-wrap:wrap;align-items:flex-start;gap:4px 24px;flex:1 1 360px;min-width:0}
.review-hints>.collapsible-hint{width:auto;margin:0}
.review-hints>.collapsible-hint[open]{flex:1 1 320px}
.review-hints+.review-actions{align-self:flex-start}
.review-actions{margin-left:auto;justify-content:flex-end}
.toolbar>.el-select{max-width:100%}
.toolbar>.el-input{width:256px}.toolbar>.el-select{width:184px}
.toolbar>.incoming-search{width:min(420px,100%)}
.toolbar>:deep(.el-date-editor){max-width:350px}
.status-row{display:contents}
.bank{container-type:inline-size}
.review-heading>.collapsible-hint{margin:0;width:auto}
.review-heading>.collapsible-hint[open]{flex:1 1 340px}
.summary-filters,.summary-actions{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;margin:8px 0;min-width:0}
.summary-filters .scope-row,.summary-filters .query-row,.summary-filters .status-row{display:contents}
.summary-filters .scope-row>.el-select{width:clamp(126px,8cqw,140px);min-width:0}
.summary-filters .scope-row>.bank-select{width:182px}
.summary-filters .scope-row>.image-select{width:98px}
.summary-filters .scope-row :deep(.el-select__wrapper){padding-inline:6px;gap:3px}
.summary-filters .query-row>.incoming-search{width:min(222px,100%)}
.summary-filters .query-row>:deep(.el-range-editor){width:min(266px,100%)!important;flex:none;min-width:0}
.summary-filters .status-row>.el-select:first-child{width:clamp(190px,16cqw,260px)!important}
.summary-filters .status-row .el-button,.summary-actions .el-button{margin-left:0}
.summary-actions{column-gap:18px}
.summary-actions .batch-match{margin:0;gap:4px 8px;max-width:100%}
.summary-actions .retry-report{order:3;flex-basis:100%}
.extraction-trigger{display:flex;justify-content:space-between;align-items:center;width:min(196px,100%);background:white;border:1px solid var(--el-border-color);border-radius:4px;color:var(--el-text-color-placeholder);font:inherit;font-size:14px;height:var(--el-component-size,32px);padding:0 10px;cursor:pointer}
.extraction-trigger span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.extraction-trigger.chosen{color:var(--el-text-color-regular)}
.extraction-trigger:hover,.extraction-trigger[aria-expanded=true]{border-color:var(--el-color-primary)}
.extraction-choices{display:grid;gap:10px;grid-template-columns:minmax(0,1fr)}
.extraction-heading{display:flex;justify-content:space-between;align-items:center}
.batch-list{max-height:min(240px,35vh);overflow:auto}
.batch-list button{display:block;width:100%;text-align:left;padding:7px;cursor:pointer;font:inherit;border:0;background:white;color:inherit;overflow-wrap:anywhere}
.batch-list button:hover,.batch-list button[aria-pressed=true]{background:var(--el-fill-color-light);color:var(--el-color-primary)}
/* 下拉挂在 body 上，已选区预留两行，更多标签在区内滚动。 */
:global(.incoming-state-dropdown .el-select-dropdown__item){
  padding-inline:12px 34px;
}
.incoming-state-option{display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:13px}
.expand-state{padding:0 4px;color:var(--el-color-primary);background:transparent;border:0;cursor:pointer;font:inherit}
.child-state{padding-left:24px;font-size:12px;border-left:2px solid var(--el-color-primary-light-5);background:var(--el-fill-color-lighter)}
.reason-breakdown{display:flex;gap:6px 18px;flex-wrap:wrap;padding:8px 12px;margin:6px 0;background:var(--el-fill-color-light);font-size:13px}
.state-count{margin-left:auto;flex:none;font-variant-numeric:tabular-nums;font-weight:600}
:global(.incoming-state-dropdown .multi-select-summary [role="list"]){
  height:min(53px,22vh);
  align-content:flex-start;
}
.warning{color:var(--el-color-danger)}
.extraction-time{margin-left:auto;color:var(--el-text-color-secondary);font-size:13px}
section{padding:12px;border:1px solid var(--el-border-color);margin-top:10px}
summary{cursor:pointer}
</style>
