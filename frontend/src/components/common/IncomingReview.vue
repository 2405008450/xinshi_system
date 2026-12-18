<template>
  <DraggableFormDialog v-model="expanded" title="进账核对" append-to-body default-maximized destroy-on-close
    width="min(1320px, calc(100vw - 32px))" class="incoming-review-window">
    <div ref="fullHost"/>
  </DraggableFormDialog>
  <Teleport :to="fullHost || 'body'" :disabled="!expanded || !fullHost">
  <div class="bank">
    <template v-if="summary">
      <div class="summary-heading">
        <h3>全部截图匹配查询</h3>
        <span v-if="recentExtraction" class="extraction-time">最近提取时间 {{formatBusinessDateTime(recentExtraction)}}</span>
        <el-button @click="expanded=!expanded">{{expanded?'返回原位置':'最大化查看'}}</el-button>
      </div>
      <div class="toolbar">
        <el-select v-model="accountGroup" clearable placeholder="全部账户类型">
          <el-option v-for="title in Object.keys(groups)" :key="title" :label="title" :value="title"/>
        </el-select>
        <el-select v-model="bank" clearable filterable placeholder="全部收款账户" style="width:260px">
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
        <el-select v-model="imageKey" clearable filterable placeholder="全部截图（可搜索编号）" style="width:320px">
          <el-option v-for="item in screenshots" :key="item.key" :value="item.key" :label="item.label"/>
        </el-select>
      </div>
    </template>
    <div v-else class="toolbar">
      <strong v-if="keys.length===1">{{accounts[keys[0]]?.name}}</strong>
      <span v-if="keys.length===1&&keys[0]===icbc">每张收支详情核对一笔。两处金额一致后，按赵震锋工行的实付金额和付款日期核对。整百金额或多条符合时请人工选择。</span>
      <span v-else-if="keys.length===1&&keys[0]===abc">按对方户名核对人民币应收，未命中时再查赵震锋农行的人民币实付和付款日期。多条符合时请人工选择。</span>
      <span v-else-if="keys.length===1&&bocAccounts[keys[0]]">先核对客户全称、收入币种和应收金额。未命中时再查{{bocAccounts[keys[0]]}}同币种的实付和付款日期。多条符合请人工选择。</span>
      <span v-else-if="keys.length===1&&cmbAccounts[keys[0]]">先核对客户全称和人民币应收，再查{{cmbAccounts[keys[0]]}}的人民币实付。美元、欧元折算后仅供人工核实。</span>
      <span v-else-if="keys.length===1&&keys[0]===alipay">按“来自”后的客户全称核对人民币应收。星号户名有候选时优先人工确认。未命中时再查公司（赵震锋）支付宝的人民币实付和付款日期。多条符合请人工选择。</span>
      <span v-else-if="keys.length===1&&keys[0]===wechat">先核对客户全称和人民币应收。星号户名有候选时优先人工确认。未命中时再查 LULU微信 的实付。1、2 月读取的 11、12 月流水按上一年处理。</span>
      <span v-else-if="keys.length===1&&keys[0]===shop">每张收款详情核对一笔。按店铺公司微信的实付金额和付款日期核对。整百金额、两处金额不同或多条符合时请人工核实。</span>
      <span v-else-if="keys.length===1&&keys[0]===pinganWeb">按交易时间、收入和对方户名核对。用途可搜索，冲正或户名不完整时请人工核实。</span>
      <span v-else-if="keys.length===1">{{automatic.includes(keys[0])?'按对方户名、交易时间及人民币收入自动核对，同额多单请人工复核。':'本账户仅人工匹配。'}}</span>
      <span v-if="recentExtraction" class="extraction-time">最近提取时间 {{formatBusinessDateTime(recentExtraction)}}</span>
      <el-button v-if="!expanded" @click="expanded=true">最大化查看</el-button>
      <el-button v-else @click="expanded=false">返回原位置</el-button>
    </div>
    <div class="toolbar">
      <el-input v-model="search" clearable class="incoming-search" placeholder="搜索户名、流水详情、订单、金额、账期、核对人" @keyup.enter="query"/>
      <el-date-picker v-model="extractionDay" type="date" value-format="YYYY-MM-DD" placeholder="提取时间（日期）" @change="v=>{if(v)dates=null}"/>
      <el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" start-placeholder="交易开始日期" end-placeholder="交易结束日期" @change="v=>{if(v)extractionDay=''}"/>
      <el-select v-model="state" multiple collapse-tags collapse-tags-tooltip clearable placeholder="全部核对状态" style="width: 278px">
        <el-option v-for="s in states" :key="s" :value="s" :label="s"/>
      </el-select>
      <el-button @click="query">查询</el-button><el-button @click="reset">重置</el-button>
      <el-popover title="进账条件" trigger="click" placement="bottom-end" :width="360" v-model:visible="advanced">
        <template #reference><el-button>高级筛选（{{(summary?[stage]:[bank,kind,stage]).filter(Boolean).length}}）</el-button></template>
        <el-select v-if="!summary&&keys.length>1" v-model="bank" clearable placeholder="收款账户"><el-option v-for="k in keys" :key="k" :label="accounts[k]?.name" :value="k"/></el-select>
        <el-select v-if="!summary" v-model="kind" clearable placeholder="已匹配项目类型"><el-option v-for="(v,k) in modules" :key="k" :label="v" :value="k"/></el-select>
        <el-select v-model="stage" clearable placeholder="付款阶段">
          <el-option v-for="(v,k) in stages" :key="k" :label="v" :value="k"/>
          <el-option label="已付全款（可能需退定金）" value="full_deposit_refund"/>
        </el-select>
        <el-button @click="clearAdvanced">清空高级条件</el-button><el-button @click="advanced=false">关闭</el-button>
      </el-popover>
      <el-button link @click="emit('refresh');load()">刷新</el-button>
    </div>
    <p><span v-if="summary">{{summaryCounts.images}} 张截图 · {{rows.length}} 条记录 · 系统匹配 {{summaryCounts.system}} · 人工匹配 {{summaryCounts.manual}} · </span>{{extractionDay?'按提取日期 · '+extractionDay:dates?.length?'交易日期 · 全部提取批次':'全部提取批次'}} · 进账 {{currentRows.filter(r=>r.amount).length}} 笔 · {{incomeTotals}}
      <el-button v-for="s in states" :key="s" link :type="state.includes(s)?'primary':''" @click="state=state.includes(s)?state.filter(x=>x!==s):[...state,s]">{{s}} {{scope.filter(r=>category(r)===s).length}}</el-button>
    </p>
    <p v-if="loadingDay" role="status">正在查询原提取批次及覆盖记录…</p>
    <el-alert v-else-if="dayError" :title="dayError" type="error" :closable="false"/>
    <p v-else-if="summary||extractionDay&&scope.some(r=>r.archived_override)" class="archive-tip">
      仅统计当前有效流水的笔数和金额。已覆盖、已剔除的记录仅供备查，未匹配的截图可选“未关联项目”查看。
    </p>
    <el-alert v-if="error&&!active" :title="error" type="error" :closable="false"/>
    <IncomingNoticeGroup v-for="[title,items] in notices" :key="title" :title="title" :items="items"/>
    <el-table :data="pageRows" :empty-text="loadingDay?'正在查询…':dayError?'查询失败，请刷新':'暂无进账记录'" :max-height="expanded?'max(340px, calc(100vh - 260px))':420">
      <el-table-column label="账户 / 交易时间" min-width="184"><template #default="{row}">
        {{accounts[row.account]?.name}}<br/>{{row.date_only?row.at.slice(0,10):row.at?formatBusinessDateTime(row.at):'日期待核对'}}
        <div v-if="summary">截图 {{row.screenshot_id||row.image?.slice(0,8)}} · {{modules[matchModule(row)]||'未关联项目'}}</div>
        <template v-if="row.archived_override">
          <el-button v-if="row.source_event!=null" link type="primary" @click="emit('preview',row)">原提取表{{row.line>0?' · 第 '+row.line+' 行':''}}</el-button>
          <span v-else>{{row.line>0?'原表第 '+row.line+' 行':'原表未提取到流水'}}</span>
          <details v-if="row.original_cells?.length"><summary>查看原行内容</summary>{{row.original_cells.map(c=>c||'—').join(' ｜ ')}}</details>
        </template>
        <el-button v-else link type="primary" @click="emit('preview',row)">原表{{row.source_line?' · 历史第 '+row.source_line+' 行':row.line>0?' · '+row.line+' 行':''}}</el-button>
      </template></el-table-column>
      <el-table-column label="对方户名 / 收入" min-width="200">
        <template #header>对方户名 / 收入 <el-button v-if="admin" link type="primary" @click="editMode=!editMode;editing=null">{{editMode?'结束编辑':'编辑'}}</el-button></template>
        <template #default="{row}">
        <IncomingPartyDetails :row="row"/>
        <el-button v-if="admin&&editMode&&!row.archived_override&&!row.excluded&&row.line>0" link type="primary"
          :disabled="busy" @click="closePanel();editing=row">编辑此笔</el-button>
        <details v-if="row.edit_history?.length"><summary>修改记录（{{row.edit_history.length}}）</summary>
          <div v-for="(event,i) in row.edit_history" :key="i">{{event.actor}} {{formatBusinessDateTime(event.at)}}
            <IncomingPartyDetails v-if="event.before" :row="event.before"/> {{event.before?.amount}}
            <template v-if="event.after"> → <IncomingPartyDetails :row="event.after"/> {{event.after.amount}}</template>
            <span v-if="event.cancelled">已撤销原匹配</span>
          </div>
        </details>
        <div v-if="row.amount" data-field-copy="true" data-field-copy-label="金额">{{currency(row)}} {{row.amount}}</div>
        <div v-if="row.boc_evidence&&!row.amount" data-field-copy="true" data-field-copy-label="金额">{{row.boc_evidence.title}} {{row.boc_evidence.amount}}</div>
        <div v-if="row.shop_evidence&&!row.fingerprint" class="warning">
          支付金额 {{row.shop_payment_amount||'未识别'}}<br/>用户实付金额 {{row.shop_actual_amount||'未识别'}}
        </div>
        <div v-if="row.icbc_evidence" :class="{warning:!row.icbc_detail_amount||row.icbc_detail_amount!==row.icbc_transaction_amount}">
          收支详情 {{row.icbc_detail_amount||'未识别'}}<br/>交易金额 {{row.icbc_transaction_amount||'未识别'}}
        </div>
      </template></el-table-column>
      <el-table-column label="结算单元 / 核对结果" min-width="244"><template #default="{row}">
        <template v-if="row.archived_override">
          <el-tag type="warning">已覆盖 · 仅备查</el-tag>
          <div>覆盖前 · {{originalCategory(row)}}</div>
          <div>覆盖时间 {{formatBusinessDateTime(row.overwritten_at)}} · {{row.overwritten_by||'历史记录'}}</div>
          <div v-if="row.replacement_line">新记录 · 文件 {{row.replacement_image?.slice(0,8)}} 第 {{row.replacement_line}} 行</div>
          <div v-else>重新提取后未识别到该行</div>
        </template>
        <b v-else :class="{warning:row.reason===reviewPending}">{{category(row)}}</b>
        <div v-if="row.target?.possible_deposit_refund" class="warning">
          <el-tag type="danger" size="small">可能需退定金</el-tag>
          已收定金 {{currency(row)}} {{row.target.deposit_amount}}，本次已收全款
        </div>
        <div v-if="summary&&row.removed_target&&!row.target">原匹配 · {{row.removed_target.clientName}} {{row.removed_target.label}}</div>
        <div v-if="row.target">{{row.target.clientName}} · {{row.target.label}} · {{row.target.period}} · {{row.registered_link?.stage_label||stages[row.stage||'full']}}</div>
        <div v-if="row.registered_link">已关联原付款 {{row.registered_link.currency}} {{row.registered_link.amount}} · {{paymentDate(row.registered_link)}}</div>
        <div v-if="row.registered_link?.conversion">{{conversionText(row.registered_link,row)}}</div>
        <div v-if="row.reviewer">{{actionLabel(row)}} · {{row.reviewer}} · {{formatBusinessDateTime(row.reviewed_at)}}</div>
        <div v-else-if="row.target">系统自动核对</div>
        <div v-if="row.match_note" class="match-note">匹配说明：{{row.match_note}}</div>
        <div v-if="row.target&&row.duplicate_detected_at" class="warning">重复流水，已保留原付款 · {{formatBusinessDateTime(row.duplicate_detected_at)}}</div>
        <div v-if="row.reason!==reviewPending" class="warning">{{row.reason||row.difference_reason}}</div>
        <div v-if="amountCount(row)" class="warning">
          {{amountWarning}} · {{amountCount(row)}} 个候选，需人工确认
        </div>
        <div v-if="!row.target && !row.excluded && row.similar?.length">候选客户 {{row.similar[0].name}}（{{row.similar[0].percent}}%）{{row.similar.length>1?'等 '+row.similar.length+' 家':''}}</div>
        <details v-if="row.history?.length"><summary>核对历史</summary>
          <p v-for="(r,i) in row.history" :key="i">
            {{(r.target||r.removed_target)?.label}} {{(r.target||r.removed_target)?.period}} {{r.amount?currency(r)+' '+r.amount:''}} {{actionLabel(r)}} {{r.reviewer}} {{r.difference_reason}} {{r.reviewed_at||r.processed_at?formatBusinessDateTime(r.reviewed_at||r.processed_at):''}}
            <span v-if="r.match_note" class="match-note">匹配说明：{{r.match_note}}</span>
            <span v-if="r.target?.possible_deposit_refund" class="warning">{{refundMessage(r.target)}}</span>
            <IncomingPartyDetails :row="r"/>
            <span v-if="r.registered_link?.conversion">{{r.registered_link.currency}} {{r.registered_link.amount}} · {{conversionText(r.registered_link,r)}}</span>
          </p>
        </details>
      </template></el-table-column>
      <el-table-column v-if="admin" label="行政部核对" min-width="205"><template #default="{row}">
        <span v-if="row.archived_override">历史记录，只读</span>
        <template v-else>
        <el-button v-if="!row.target" link :disabled="busy" @click="save(row,row.excluded?'restore':'exclude')">{{row.excluded?'恢复行':'剔除此行'}}</el-button>
        <template v-if="!row.excluded">
        <el-button link :type="amountCount(row)?'danger':'primary'" :disabled="busy" @click="start(row)">{{row.target?'查看及调整':amountCount(row)?'仅金额匹配':'人工匹配'}}</el-button>
        <el-button v-if="row.target&&row.reason" link :disabled="busy" type="primary" @click="save(row,'review')">确认核对</el-button>
        <el-button v-if="!row.target&&!row.recheck_conflict&&automatic.includes(row.account)&&row.fingerprint&&!row.manual_input" link
          :loading="retrying===url(row)" :disabled="busy" @click="save(row,'retry')">{{retrying===url(row)?'正在核对…':'再次核对'}}</el-button>
        <el-button v-if="row.target" link type="danger" :disabled="busy" @click="save(row,'cancel')">删除匹配</el-button>
        <el-button v-if="!singleReceiptAccounts.includes(row.account)&&(row.line||row.target)" link :disabled="busy" @click="start({receipt:row.receipt,image:row.image,account:row.account,line:nextLine(row)})">同图新增流水</el-button></template>
        </template>
      </template></el-table-column>
      <el-table-column label="提取时间" min-width="175" align="right"><template #default="{row,$index}">
        <div>{{formatBusinessDateTime(row.extracted_at)}}</div>
        <el-button v-if="admin&&row.line>0&&!row.archived_override&&!row.excluded&&row.extracted_at&&firstInPage(row,$index)" link type="danger"
          :disabled="busy" @click="removeBatch(row)">删除同批 {{batchRows(row).length}} 行</el-button>
      </template></el-table-column>
    </el-table>
    <el-pagination v-if="rows.length" v-model:current-page="page" :page-sizes="[10,20,50]" v-model:page-size="pageSize" @size-change="page=1" :total="rows.length" layout="sizes,total,prev,pager,next"/>
    <IncomingEntryEditor v-if="editing" :key="url(editing)" :row="editing" :url="url(editing)" @close="editing=null" @saved="entrySaved"/>
    <section v-if="active" ref="panel">
      <div class="toolbar">
        <strong>{{active.target&&!active.reviewer?'系统匹配':'人工匹配'}} · {{accounts[active.account]?.name}}</strong>
        <el-button link @click="emit('preview',active)">查看原图</el-button>
        <template v-if="!active.fingerprint">
          <el-input v-model="draft.payer" :placeholder="isPersonal(active)?'对方户名（如有）':'客户全称'"/>
          <el-date-picker v-model="draft.at" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" placeholder="交易时间"/>
          <el-select v-if="bocAccounts[active.account]&&!active.currency" v-model="draft.currency" placeholder="核实原图收入币种">
            <el-option label="人民币 CNY" value="CNY"/><el-option label="美元 USD" value="USD"/><el-option label="欧元 EUR" value="EUR"/>
          </el-select>
          <el-input v-model="draft.amount" :placeholder="'收入金额（'+activeCurrency+'）'"/>
        </template>
        <IncomingPartyDetails :row="active"/>
        <b v-if="active.fingerprint">{{activeCurrency}} {{active.amount}}</b>
        <el-input v-model="unitKeyword" class="incoming-search" placeholder="客户中英文全称或简称、项目名称、订单号、结算单号、金额" maxlength="250" clearable @keyup.enter.prevent="queryUnits()"/>
        <IncomingNoticeGroup v-if="active.suggestions?.length" title="户名前缀相同，请核实" :items="active.suggestions" v-slot="{item}">
          <el-button link type="primary" @click="selectName(item)">{{item}}</el-button>
        </IncomingNoticeGroup>
        <el-button :loading="looking" :disabled="busy" @click="queryUnits()">查询</el-button><el-button @click="closePanel">关闭匹配</el-button>
      </div>
      <IncomingUnitResults v-if="unitResults" :units="unitResults" :modules="modules" :allow-match="!active.registered_link"
        @price="emit('price',$event)" @match="matchUnit" @statement="emit('statement',$event)"/>
      <div v-if="active.target">当前匹配 · {{active.target.clientName}} · {{active.target.period}} ·
        <el-button link type="primary" @click="emit('statement',active.target)">{{active.target.label}}</el-button> · {{stages[active.stage||'full']}}
        <div v-if="active.match_note" class="match-note">原匹配说明：{{active.match_note}}</div>
        <div v-if="active.target.possible_deposit_refund" class="warning">{{refundMessage(active.target)}}</div>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false"/>
      <p v-else-if="looking" role="status">正在查询结算单元…</p>
      <IncomingNoticeGroup v-else-if="options&&maskedNames.length" title="星号户名候选 · 请优先人工确认" :items="maskedNames" v-slot="{item:name}">
        <el-button v-if="!active.registered_link" link type="primary" @click="selectName(name)">{{name}} · 查询待收</el-button>
        <span v-else>{{name}}</span>
      </IncomingNoticeGroup>
      <p v-else-if="registrationMode&&options" role="status">
        {{activeCurrency}} 付款登记 {{options.length}} 条，符合自动匹配条件 {{options.filter(o=>!o.issues.length&&!o.occupied).length}} 条。关联已有付款不会重复计入实收。
      </p>
      <p v-else-if="amountOnly" class="warning" role="alert">
        <strong v-if="options?.length">{{amountWarning}}。仅金额匹配找到 {{options.length}} 个候选，请核实付款方与客户的关系后再确认入账。</strong>
        <span v-else>{{lookupReason}}。四类项目中没有交易前未登记付款的同额人民币结算单元。</span>
      </p>
      <p v-else-if="options" role="status">查询完成 · 可选结算单元 {{options.length}} 个 · 已付全款 {{lookupPaid.length}} 个</p>
      <div v-if="similar.length" class="warning">
        客户名称近似，请对照原表核实户名，点击正确的客户查询结算单元。
        <IncomingNoticeGroup title="近似客户" :items="similar" v-slot="{item:hit}">
          <el-button link type="primary" :disabled="busy" @click="selectName(hit.name)">{{hit.name}}</el-button>
          匹配 {{hit.matched}} / {{hit.length}} 字（{{hit.percent}}%）
        </IncomingNoticeGroup>
      </div>
      <IncomingNoticeGroup title="该客户已付全款，不重复登记" :items="lookupPaid" v-slot="{item}">{{paidText(item)}}</IncomingNoticeGroup>
      <div v-if="options&&(!amountOnly||options.length)">
        <section v-if="registrationMode&&direct.length">
          <strong>{{maskedNames.length?'星号户名候选 · 应收金额一致，需人工确认':'客户全称、币种和应收金额一致'}} · {{direct.length}} 个结算单元</strong>
          <el-table :data="direct" max-height="270">
            <el-table-column label="客户" prop="clientName"/>
            <el-table-column label="账期" prop="period"/>
            <el-table-column label="结算单元" min-width="180"><template #default="{row}">
              <el-button link type="primary" @click="emit('statement',row)">{{row.label}}</el-button>
            </template></el-table-column>
            <el-table-column label="应收"><template #default="{row}">{{row.currency}} {{row.amount}}
              <div v-if="row.possible_deposit_refund" class="warning">{{refundMessage(row)}}</div>
            </template></el-table-column>
            <el-table-column label="操作" width="120"><template #default="{row}">
              <el-button link type="primary" @click="choose(row)">{{row===selected?'已选择':'选择登记全款'}}</el-button>
            </template></el-table-column>
          </el-table>
        </section>
        <div class="toolbar">
          <span v-if="amountOnly">按来单日期从近到远排列</span>
          <el-radio-group v-else v-model="sort"><el-radio-button value="gap">金额最接近</el-radio-button><el-radio-button value="date">日期最接近</el-radio-button><el-radio-button v-if="!registrationMode" value="ref">参考金额最接近</el-radio-button></el-radio-group>
          <el-input v-model="filter" clearable placeholder="客户、项目、订单号、账期"/>
        </div>
        <p v-if="registrationMode">{{maskedNames.length?'每个星号代表一个字符，长度和可见字符位置一致的客户排在前面。':'优先列出符合条件的登记。'}}单日允许前后 5 个自然日，区间须含交易当天。请对照原图核实付款人及期次。</p>
        <p v-else-if="!amountOnly">未登记付款优先。参考金额仅供比对，按本笔实际进账登记。</p>
        <details v-if="registrationMode&&unpaid.length">
          <summary>查看未结清单元 · 同额及金额、来单日期接近的客户</summary>
          <p v-for="(u,i) in sortedUnpaid" :key="i">
            {{u.clientName}} · {{u.label}} · {{u.period}} · 待收 {{activeCurrency}} {{u.remaining}} · 相差 {{activeCurrency}} {{u.gap}} · 来单 {{u.date}} · 相差 {{u.date_gap}} 天
            <el-button link type="primary" @click="selectName(u.clientName)">按客户查询待收</el-button>
          </p>
        </details>
        <el-table :data="registrationMode?sorted.slice((optionPage-1)*optionPageSize,optionPage*optionPageSize):sorted" max-height="380"
          :empty-text="registrationMode?'未找到同币种付款登记，可填写客户全称查询待收单元':'未找到交易前可匹配的同币种结算单元'">
          <el-table-column v-if="amountOnly||registrationMode" prop="clientName" label="客户全称" min-width="184">
            <template #default="{row}">{{row.clientName}}<div v-if="row.mask_priority" class="warning">星号户名待确认</div></template>
          </el-table-column>
          <el-table-column v-if="amountOnly||registrationMode" label="项目类型" width="100"><template #default="{row}">{{modules[row.module]}}</template></el-table-column>
          <el-table-column label="账期 / 来单日期 / 对账单" min-width="198"><template #default="{row}">
            <el-tag v-if="active.target?.key===row.key&&active.registered_link?.payment_id===row.registration?.payment_id" size="small">当前匹配</el-tag>
            {{row.period}} · {{row.date}}<br/><el-button link type="primary" @click="emit('statement',row)">{{row.label}}</el-button>
          </template></el-table-column>
          <el-table-column v-if="registrationMode" label="付款登记 / 金额差距" min-width="195"><template #default="{row}">
            {{row.registration.method}} · {{row.registration.stage_label}}<br/>
            {{activeCurrency}} {{row.registration.amount}} · 差 {{row.gap}}
          </template></el-table-column>
          <el-table-column v-if="registrationMode" label="付款日期 / 核对结果" min-width="214"><template #default="{row}">
            {{paymentDate(row.registration)}} · 差 {{row.date_gap}} 天
            <div :class="{warning:row.occupied||row.issues.length}">{{row.occupied?'已关联其他流水':row.issues.join('、')||'条件符合'}}</div>
          </template></el-table-column>
          <el-table-column v-if="!registrationMode" :label="'应收 / 实收 / 待收（'+activeCurrency+'）'" min-width="195"><template #default="{row}">
            {{row.amount}} / {{row.received}} / {{row.remaining}}<br/>{{row.paid?'已有付款':'未登记'}} · 与待收相差 {{row.gap}}
            <div v-if="row.possible_deposit_refund" class="warning">{{refundMessage(row)}}</div>
          </template></el-table-column>
          <el-table-column v-if="!amountOnly&&!registrationMode" label="参考金额（按差距排序）" min-width="228"><template #default="{row}">
            <details v-if="row.references?.length"><summary>{{row.references[0].label}} {{row.references[0].amount}} · 差 {{row.references[0].gap}}</summary>
              <div v-for="(v,i) in row.references.slice(1)" :key="i">{{v.label}} {{v.amount}} · 差 {{v.gap}}</div>
            </details>
          </template></el-table-column>
          <el-table-column label="操作" width="90" fixed="right"><template #default="{row}"><el-button link type="primary" :disabled="row.occupied" @click="choose(row)">{{row===selected?'已选择':'选择'}}</el-button></template></el-table-column>
        </el-table>
        <el-pagination v-if="registrationMode&&sorted.length>10" v-model:current-page="optionPage" :total="sorted.length" :page-sizes="[10,20,50]" v-model:page-size="optionPageSize" @size-change="optionPage=1" layout="sizes,total,prev,pager,next"/>
        <section v-if="registrationMode&&cmbAccounts[active.account]" class="fx-candidates">
          <strong>外币近似匹配 · 仅供人工核实（{{sortedForeign.length}}）</strong>
          <p>按公司管理的汇率折算，仅关联已有实付。即使折算金额一致也不会自动匹配。</p>
          <p v-if="missingRates.length" class="warning">缺少 {{missingRates.join('、')}} 有效汇率，暂不能折算相应付款。</p>
          <el-table :data="sortedForeign.slice((fxPage-1)*fxPageSize,fxPage*fxPageSize)" max-height="340" empty-text="没有符合筛选条件的招行美元或欧元实付">
            <el-table-column label="客户 / 结算单元" min-width="190"><template #default="{row}">
              {{row.clientName}} · {{row.period}}<br/><el-button link type="primary" @click="emit('statement',row)">{{row.label}}</el-button>
            </template></el-table-column>
            <el-table-column label="原币实付 / 付款日期" min-width="180"><template #default="{row}">
              {{row.registration.currency}} {{row.registration.amount}} · {{row.registration.stage_label}}<br/>
              {{paymentDate(row.registration)}} · 差 {{row.date_gap}} 天
            </template></el-table-column>
            <el-table-column label="参考汇率 / 折合金额 / 差额" min-width="254"><template #default="{row}">
              {{conversionText(row.registration,active)}}
            </template></el-table-column>
            <el-table-column label="人工核对" width="152" fixed="right"><template #default="{row}">
              <el-button link type="primary" :disabled="row.occupied" @click="choose(row)">{{row.occupied?'已关联其他流水':row===selected?'已选择':'选择关联'}}</el-button>
            </template></el-table-column>
          </el-table>
          <el-pagination v-if="sortedForeign.length>10" v-model:current-page="fxPage" :total="sortedForeign.length" :page-sizes="[10,20,50]" v-model:page-size="fxPageSize" @size-change="fxPage=1" layout="sizes,total,prev,pager,next"/>
        </section>
        <AppForm v-if="selected" :key="selected.signature" ref="matchForm" :model="draft" :rules="matchRules"
          label-position="top" class="match-form" data-auto-draft="off" :saved-sync-enabled="false">
          <div class="toolbar">
            <strong>{{selected.label}} · {{selected.period}}</strong>
            <strong v-if="selected.registration">{{selected.clientName}} · {{selected.registration.stage_label}} · {{selected.registration.currency}} {{selected.registration.amount}} · {{paymentDate(selected.registration)}}</strong>
            <strong v-else-if="registrationMode">{{selected.clientName}} · 登记全款 {{activeCurrency}} {{selected.amount}}</strong>
            <strong v-else-if="amountOnly" class="warning">{{selected.clientName}} · 全款 CNY {{selected.amount}}</strong>
            <el-select v-else v-model="draft.stage" aria-label="付款阶段"><el-option v-for="(v,k) in stages" :key="k" :label="v" :value="k" :disabled="selected.paid&&(k==='deposit'||k==='full'&&!selected.possible_deposit_refund)"/></el-select>
          </div>
          <p v-if="selected.possible_deposit_refund" class="warning">{{refundMessage(selected)}}。请核实原定金，系统不会自动退款。</p>
          <p v-if="selected.registration?.conversion" class="warning">{{conversionText(selected.registration,active)}}。确认后保留原币实付，不新增收款。</p>
          <el-form-item label="匹配说明" prop="match_note">
            <el-input v-model="draft.match_note" type="textarea" :rows="2" maxlength="1000" show-word-limit
              placeholder="请说明这笔进账与所选结算单元的对应依据" />
          </el-form-item>
          <el-form-item v-if="needsReason" label="付款差额原因" prop="difference_reason">
            <el-input v-model="draft.difference_reason" maxlength="1000" placeholder="请说明实收与待收金额不同的原因"/>
          </el-form-item>
          <el-button :type="amountOnly?'danger':'primary'" :disabled="busy" @click="save(active,'manual')">{{selected.registration?'确认关联已有付款':amountOnly?'人工确认入账':'确认登记'}}</el-button>
        </AppForm>
      </div>
    </section>
    <IncomingOutstanding v-if="summary" :revision="revision" ref="outstanding" @statement="emit('statement',$event)"/>
  </div>
  </Teleport>
</template>
<script setup>
import {computed,ref,watch,onBeforeUnmount,nextTick} from 'vue'
import {ElMessage,ElMessageBox,ElNotification} from 'element-plus'
import api from '@/api'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import {matchesSearchFields} from '@/utils/searchMatching'
import {icbc,abc,alipay,wechat,shop,pinganWeb,bocAccounts,cmbAccounts,personalAccounts,singleReceiptAccounts,automaticAccounts as automatic,receiptDetails,reviewVersion} from '@/utils/incomingAccounts'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import IncomingOutstanding from './IncomingOutstanding.vue'
import IncomingNoticeGroup from './IncomingNoticeGroup.vue'
import IncomingEntryEditor from './IncomingEntryEditor.vue'
import IncomingUnitResults from './IncomingUnitResults.vue'
import IncomingPartyDetails from './IncomingPartyDetails.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
const props=defineProps({admin:Boolean,revision:Number,entries:Array,accounts:Object,keys:Array,groups:{type:Object,default:()=>({})},summary:Boolean,paidNotices:{type:Object,default:()=>({})},amountMatches:{type:Object,default:()=>({})}})
const amountWarning='金额一致，客户名称不一致'
const amountCount=r=>!r.archived_override&&!r.target&&!r.excluded&&props.amountMatches[[r.receipt,r.image,r.line].join('/')]||0
const amountOnly=ref(false),lookupReason=ref('')
const retrying=ref('')
const matchForm=ref(null)
const matchRules={
 match_note:[{required:true,whitespace:true,trigger:'blur',message:'请填写人工匹配说明'}],
 difference_reason:[{required:true,whitespace:true,trigger:'blur',message:'请填写付款差额原因'}]
}
const emit=defineEmits(['saved','preview','statement','refresh','price'])
const editMode=ref(false),editing=ref(null)
function entrySaved(revision,{account,receipt}){
 editing.value=null
 closePanel()
 emit('saved',{account,receipt,revision})
}
const expanded=ref(false),fullHost=ref(null),panel=ref(null),extractionDay=ref('')
const dayEntries=ref([]),loadingDay=ref(false),dayError=ref('')
const displayedEntries=computed(()=>props.summary||extractionDay.value?dayEntries.value:props.entries)
const actionLabel=r=>r.batch_removed?'整批删除':r.resolution==='已取消核对'?'已删除匹配':r.resolution||r.reason||(r.reviewer?'人工核对':'系统核对')
const batchKey=r=>[r.account,r.receipt,r.image,r.extracted_at].join('/')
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
const reviewPending='已系统自动匹配但存疑'
const isPersonal=r=>personalAccounts.includes(r?.account)
const registrationMode=ref(false),unpaid=ref([]),direct=ref([]),optionPage=ref(1),optionPageSize=ref(20),maskedNames=ref([])
const foreign=ref([]),missingRates=ref([]),fxPage=ref(1),fxPageSize=ref(10)
function conversionText(payment,row){
 const fx=payment.conversion
 const day=row.at?.slice(0,10)||draft.value.at?.slice(0,10)
 const note=day&&fx.day>day?'无同期记录，采用当前参考汇率 · ':''
 return note+fx.day+' · 1 '+payment.currency+' = '+fx.rate+' CNY · 折合 CNY '+fx.converted+' · 差 CNY '+fx.gap
}
const currency=r=>r?.currency||(bocAccounts[r?.account]?'币种待核实':'CNY')
const activeCurrency=computed(()=>draft.value.currency||currency(active.value))
const paymentDate=p=>p.is_range?p.start_date+' 至 '+p.end_date:[p.start_date,p.time].filter(Boolean).join(' ')
const modules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘'}
const stages={deposit:'定金',mid:'进度款',final:'尾款',full:'全款'}
const refundMessage=target=>'可能需退定金 · 已收定金 '+(target.deposit_currency||'CNY')+' '+target.deposit_amount
const liveStates=['系统已成功核对','人工已核对','需人工核对','未匹配客户','未匹配结算单元','待录入','已取消','已剔除','客户无项目']
const states=computed(()=>{
 const list=[...liveStates]
 if(props.keys.some(k=>personalAccounts.includes(k)))list.splice(1,0,reviewPending)
 if(props.summary||extractionDay.value)list.push('已覆盖')
 return list
})
function originalCategory(r){
 if(r.excluded)return '已剔除'
 if(r.target&&r.registered_link&&r.reason===reviewPending)return reviewPending
 if(r.target)return r.reason?'需人工核对':matchOrigin(r)==='manual'?'人工已核对':'系统已成功核对'
 if(r.resolution==='已取消核对')return '已取消'
 if(isPersonal(r)&&(r.fingerprint||r.icbc_evidence||r.boc_evidence||r.abc_evidence||r.cmb_evidence||r.alipay_evidence||r.wechat_evidence||r.shop_evidence))return '需人工核对'
 if(!r.fingerprint)return '待录入'
 if(r.progress_review||r.similar?.length||r.recheck_conflict||amountCount(r))return '需人工核对'
 if(r.no_projects||r.reason?.includes('系统中没有该客户的项目'))return '客户无项目'
 return r.matched_client||r.reason?.includes('结算')?'未匹配结算单元':'未匹配客户'
}
const category=r=>r.archived_override?'已覆盖':originalCategory(r)
const incomeTotals=computed(()=>{
 const amounts=new Map()
 for(const r of currentRows.value){
   if(!r.amount)continue
   const code=currency(r)
   amounts.set(code,(amounts.get(code)||0)+Math.round(Number(r.amount)*100))
 }
 return [...amounts].sort().map(([code,cents])=>code+' '+(cents/100).toFixed(2)).join(' · ')||'—'
})
const search=ref(''),keyword=ref(''),state=ref([]),bank=ref(''),kind=ref(''),stage=ref(''),advanced=ref(false),dates=ref(null),page=ref(1),pageSize=ref(20)
const busy=ref(false),error=ref(''),active=ref(null),options=ref(null),selected=ref(null),draft=ref({}),sort=ref('gap'),filter=ref(''),outstanding=ref()
const accountGroup=ref(''),origin=ref(''),imageKey=ref('')
const summaryKeys=computed(()=>accountGroup.value?Object.keys(props.groups[accountGroup.value]||{}):props.keys)
const matchModule=r=>r.match_module||r.target?.module||r.removed_target?.module||'unlinked'
const matchOrigin=r=>r.match_origin||(!r.target?'unmatched':r.reviewer?'manual':'system')
const imageId=r=>r.account+'/'+r.image
const screenshots=computed(()=>{
 const items=new Map()
 for(const r of displayedEntries.value){
   if(!summaryKeys.value.includes(r.account)||bank.value&&r.account!==bank.value)continue
   const key=imageId(r)
   if(items.has(key))continue
   const label=[props.accounts[r.account]?.name,r.screenshot_id||r.image.slice(0,8),r.extracted_at?.slice(0,10)].filter(Boolean).join(' · ')
   items.set(key,{key,label})
 }
 return [...items.values()]
})
watch(accountGroup,()=>{bank.value='';imageKey.value=''})
watch(bank,()=>{imageKey.value=''})
function matchesEntry(r){
 if(!keyword.value)return true
 const target=r.target||r.removed_target
 const fields=[r.payer,...(r.similar||[]).map(hit=>hit.name),r.amount,target?.period,target?.label,target?.clientName,r.reviewer,r.reason,r.serial,
   r.match_name,r.match_note,props.accounts[r.account]?.name,r.image,modules[matchModule(r)],target?.projectName,target?.orderNo,
   r.target?.possible_deposit_refund?refundMessage(r.target):'',
   ...receiptDetails(r).flatMap(item=>[item.label,item.value]),r.overwritten_by,...(r.original_cells||[])]
 return matchesSearchFields(fields.map(v=>String(v??'').normalize('NFKC').replace(/\s/g,'')),keyword.value.normalize('NFKC'))
}
const scope=computed(()=>displayedEntries.value.filter(r=>summaryKeys.value.includes(r.account)&&(!bank.value||r.account===bank.value)
 &&(!origin.value||origin.value===matchOrigin(r))&&(!imageKey.value||imageKey.value===imageId(r))
 &&(!extractionDay.value||r.extracted_at&&businessDateTimeInputValue(r.extracted_at).slice(0,10)===extractionDay.value)
 &&(!dates.value?.length||r.at&&r.at.slice(0,10)>=dates.value[0]&&r.at.slice(0,10)<=dates.value[1])
 &&(!kind.value||kind.value===matchModule(r))
 &&(!stage.value||(stage.value==='full_deposit_refund'?r.target?.possible_deposit_refund:(r.target||r.removed_target)&&stage.value===(r.stage||'full')))
 &&matchesEntry(r)))
const priority=(a,b)=>Number(!!b.mask_priority&&!b.archived_override)-Number(!!a.mask_priority&&!a.archived_override)
const rows=computed(()=>scope.value.filter(r=>state.value.length?state.value.includes(category(r)):props.summary||r.archived_override||!r.excluded)
 .sort(priority))
const currentRows=computed(()=>rows.value.filter(r=>!r.archived_override&&!r.excluded))
const summaryCounts=computed(()=>({
 images:new Set(rows.value.map(imageId)).size,
 system:currentRows.value.filter(r=>r.target&&matchOrigin(r)==='system').length,
 manual:currentRows.value.filter(r=>r.target&&matchOrigin(r)==='manual').length
}))
const pageRows=computed(()=>rows.value.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
const paidText=unit=>[unit.period,unit.label,...(unit.balances||[]).map(b=>b.currency+' '+(b.amount??'金额待补'))].join(' · ')
const notices=computed(()=>{
 const groups=new Map(),seen=new Set()
 function add(title,line){
   if(!groups.has(title))groups.set(title,[])
   groups.get(title).push(line)
 }
 for(const r of currentRows.value){
   if(r.excluded)continue
   const name=r.match_name||r.payer
   const label=[r.payer||r.target?.clientName||'原表第 '+r.line+' 行',r.at?.slice(0,10),r.amount?currency(r)+' '+r.amount:''].filter(Boolean).join(' · ')
   if(r.reason)add(r.reason,label)
   if(r.target?.possible_deposit_refund)add('可能需退定金',label+' · '+r.target.period+' · 已收定金 '+currency(r)+' '+r.target.deposit_amount)
   if(amountCount(r))add(amountWarning,label+' · '+amountCount(r)+' 个候选，需人工确认')
   if(r.difference_reason)add('付款差额',label+' · '+r.difference_reason)
   if(!r.fingerprint||!Object.hasOwn(props.paidNotices,name))continue
   for(const unit of props.paidNotices[name]){
     if(seen.has(unit.key))continue
     seen.add(unit.key)
     add('客户已付全款',name+' · '+paidText(unit))
   }
 }
 return groups
})
watch([extractionDay,()=>props.entries],async([day],_,onCleanup)=>{
 dayEntries.value=[]
 dayError.value=''
 loadingDay.value=!!day||props.summary
 if(!day&&!props.summary){
   state.value=state.value.filter(s=>s!=='已覆盖')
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
},{immediate:props.summary})
watch([keyword,state,kind,bank,stage,dates,extractionDay,accountGroup,origin,imageKey,()=>props.keys.join(',')],()=>{page.value=1;closePanel()})
watch(()=>props.entries,()=>{page.value=Math.min(page.value,Math.ceil(rows.value.length/pageSize.value)||1);closePanel()})
watch(()=>rows.value.length,n=>{page.value=Math.min(page.value,Math.ceil(n/pageSize.value)||1)})
watch(page,closePanel)
let timer
function query(){clearTimeout(timer);keyword.value=search.value;page.value=1}
watch(search,v=>{clearTimeout(timer);if(!v)query();else timer=setTimeout(query,400)})
onBeforeUnmount(()=>{clearTimeout(timer);cancelLookup()})
function clearAdvanced(){stage.value='';if(!props.summary)bank.value=kind.value=''}
function reset(){accountGroup.value=origin.value=imageKey.value=bank.value=kind.value=stage.value=search.value=extractionDay.value='';state.value=[];dates.value=null;query()}
function load(){outstanding.value?.load()}
function nextLine(r){return Math.min(0,...props.entries.filter(x=>x.image===r.image).map(x=>x.line||0))-1}
function compareGaps(a,b){
 return sort.value==='date'?a.date_gap-b.date_gap||a.gap-b.gap:a.gap-b.gap||a.date_gap-b.date_gap
}
const sortedUnpaid=computed(()=>unpaid.value.filter(r=>matchesSearchFields([r.clientName,r.label,r.period,r.date],filter.value)).sort((a,b)=>priority(a,b)||compareGaps(a,b)))
const sortedForeign=computed(()=>foreign.value.filter(r=>matchesSearchFields([r.clientName,modules[r.module],r.label,r.period,r.projectName,r.registration.currency,r.registration.stage_label],filter.value)).sort(compareGaps))
const sorted=computed(()=> (options.value||[]).filter(r=>matchesSearchFields([r.clientName,modules[r.module],r.label,r.period,r.projectName,r.date,r.registration?.method,r.registration?.stage_label],filter.value))
 .sort((a,b)=>registrationMode.value?priority(a,b)||Number(!!a.issues.length)-Number(!!b.issues.length)||compareGaps(a,b)
   :Number(a.paid)-Number(b.paid)||(amountOnly.value||sort.value==='date'?b.date.localeCompare(a.date):sort.value==='ref'?Number(a.references?.[0]?.gap??Infinity)-Number(b.references?.[0]?.gap??Infinity):a.gap-b.gap)))
watch([filter,sort],()=>{optionPage.value=fxPage.value=1;selected.value=null})
watch([optionPage,fxPage,optionPageSize,fxPageSize],()=>{selected.value=null})
const needsReason=computed(()=>!selected.value?.registration?.conversion&&['full','final'].includes(draft.value.stage)&&Number(selected.value?.gap)>0)
const url=r=>['/finance-payment-screenshots',r.account,r.receipt,'incoming',r.image,r.line].join('/')
const similar=ref([]),lookupPaid=ref([]),looking=ref(false)
const unitKeyword=ref(''),unitResults=ref(null)
let pendingLookup
function cancelLookup(){
 pendingLookup?.abort()
 pendingLookup=null
 looking.value=false
}
function closePanel(){
 cancelLookup()
 editing.value=null
 active.value=null
 unitResults.value=null
 error.value=''
}
async function queryUnits(){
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
     keyword:term,at:r.at||null,currency:activeCurrency.value==='币种待核实'?'CNY':activeCurrency.value,
     amount:/^\d{1,12}(?:\.\d{1,2})?$/.test(r.amount||'')?r.amount:null,
   },{timeout:120000,signal:controller.signal})
   if(pendingLookup===controller)unitResults.value=data
 }catch(e){
   if(pendingLookup===controller){
     error.value=getLocalizedErrorMessage(e,'查询失败，请重试')
     unitResults.value=null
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
 await lookup(false)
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
async function start(r){
 cancelLookup()
 editing.value=null
 unitKeyword.value=''
 unitResults.value=null
 amountOnly.value=false
 registrationMode.value=false
 maskedNames.value=[]
 sort.value='gap'
 lookupPaid.value=[]
 similar.value=r.fingerprint&&!r.target?r.similar||[]:[]
 active.value=r;options.value=selected.value=null;filter.value=error.value=''
 draft.value={version:reviewVersion(r),match_note:'',difference_reason:''}
 if(!r.fingerprint){
   draft.value.payer=r.payer||''
   draft.value.amount=(r.alipay_evidence||r.wechat_evidence||[pinganWeb,abc].includes(r.account))&&r.line>0?r.amount||'':''
   draft.value.at=r.at?businessDateTimeInputValue(r.at).replace('T',' '):''
 }
 if(r.fingerprint)draft.value.match_name=r.amount_only||isPersonal(r)?'':r.match_name||''
 const initial=active.value
 await nextTick()
 if(active.value!==initial)return
 panel.value?.scrollIntoView({block:'nearest'})
 if(r.fingerprint&&(r.target||amountCount(r)))void lookup(false)
}
watch(()=>draft.value.payer,()=>{if(!active.value?.fingerprint){similar.value=[];draft.value.match_name=''}})
watch(()=>[draft.value.payer,draft.value.amount,draft.value.currency,draft.value.at,draft.value.match_name],()=>{
 cancelLookup()
 amountOnly.value=false
 options.value=selected.value=null
 lookupPaid.value=[]
 error.value=''
})
async function lookup(manual=true){
 const r=active.value
 if(!r||busy.value)return
 cancelLookup()
 const controller=new AbortController()
 pendingLookup=controller
 looking.value=true
 amountOnly.value=false
 error.value=filter.value=''
 options.value=selected.value=null
 lookupPaid.value=[]
 try{
   const data=await api.post(url(r),{...draft.value,action:'options',include_paid:true},{timeout:120000,signal:controller.signal})
   if(pendingLookup!==controller)return
   similar.value=data.similar||[]
   registrationMode.value=!!data.registration_mode
   maskedNames.value=data.masked_names||[]
   unpaid.value=data.unpaid||[]
   direct.value=data.direct||[]
   foreign.value=data.foreign||[]
   missingRates.value=data.missing_rates||[]
   optionPage.value=fxPage.value=1
   if(registrationMode.value&&sort.value==='ref')sort.value='gap'
   amountOnly.value=!!data.amount_only
   lookupReason.value=data.reason||''
   if(Array.isArray(data))options.value=data
   else if(!amountOnly.value&&similar.value.length)error.value=data.reason
   else {lookupPaid.value=data.paid||[];options.value=data.options||[]}
   if(manual&&options.value)ElMessage.info('查询完成，可选结算单元 '+options.value.length+' 个')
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
function choose(r){
 if(selected.value===r)return
 selected.value=r
 draft.value.match_note=''
 draft.value.stage=r.possible_deposit_refund?'full':registrationMode.value?(r.registration?.stage||'full'):(Number(r.gap)===0?(r.paid?'final':'full'):(r.paid?'mid':'deposit'))
 draft.value.difference_reason=''
 nextTick(()=>matchForm.value?.$el?.scrollIntoView({block:'nearest'}))
}
function notifyRetry(result){
 const unit=result.target
 const detail=result.registered_link?[unit.period,unit.label,'已关联原付款',result.reason]:unit
   ? [unit.period,unit.label,result.reason?'已入账，需人工核对':'已入账',result.reason,unit.possible_deposit_refund&&refundMessage(unit)]
   : ['本次未入账',result.reason,isPersonal(result)?'请在人工匹配中核实付款登记':!result.matched_client?'同额候选须人工确认才能入账':'']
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
 const data=manual?{...draft.value,match_note:draft.value.match_note.trim(),signature:unit.signature,choice:unit.key}:{version:reviewVersion(row),choice:action==='review'?row.target.key:null}
 const text=manual?[unit.clientName,unit.label,unit.registration?.stage_label||stages[data.stage],
      unit.possible_deposit_refund&&refundMessage(unit),
    unit.registration&&[unit.registration.method,paymentDate(unit.registration),unit.registration.currency+' '+unit.registration.amount,
      unit.registration.conversion&&conversionText(unit.registration,row),'只关联，不重复入账'].filter(Boolean).join(' · ')].filter(Boolean).join(' · ')
   :{exclude:'剔除本行，原图仍保留',restore:'恢复本行到待核对列表',cancel:row.registered_link?'删除与 '+row.target.label+' 的关联，保留价格窗口的原付款和核对历史。':'删除与 '+row.target?.label+' 的匹配并撤销本次付款。保留原流水及删除记录，可再次核对。',retry:'按该收款账户的规则重新核对',review:row.target?.label}[action]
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
       ['对方户名 '+(row.payer||data.payer),'入账客户 '+unit.clientName,unit.label,unit.period,'全款 CNY '+unit.amount,'请核实该笔进账确实属于该客户。'].join(' · '),
       amountWarning,{type:'warning',confirmButtonText:'核实无误，确认入账',cancelButtonText:'取消',confirmButtonClass:'el-button--danger'})
     if(selected.value!==unit||active.value!==row||!amountOnly.value)return
     Object.assign(data,{confirm_amount_only:true,amount_client_id:unit.client,stage:'full'})
   }else{
     await ElMessageBox.confirm([row.payer||data.payer||'原表第 '+row.line+' 行',row.amount||data.amount?(data.currency||currency(row))+' '+(row.amount||data.amount):'',verifyName?'请人工核实匹配客户：'+data.match_name:'',text].filter(Boolean).join(' · '),verifyName?'户名不同，请核实后登记':'确认核对结果')
   }
 }catch{return}
 if(manual&&(active.value!==row||selected.value!==unit))return
 cancelLookup()
 busy.value=true;error.value=''
 if(action==='retry')retrying.value=url(row)
 try{
   const result=await api.post(url(row),{...data,action},{timeout:120000})
   closePanel()
   emit('saved')
   if(action==='retry')notifyRetry(result)
   else if(result.target?.possible_deposit_refund)ElMessage.warning(refundMessage(result.target))
 }catch(e){
   error.value=getLocalizedErrorMessage(e,'核对失败，请刷新后重试')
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
.bank{margin:12px 0;min-width:0}
.archive-tip{color:var(--el-text-color-secondary);font-size:13px}
.match-form{max-width:760px;margin:12px 0}
.match-note{display:block;white-space:pre-wrap;overflow-wrap:anywhere}
/* 窗口挂在 body 上，最大化时不要沿用入场动画期间测到的纵向偏移。 */
:global(.el-dialog.draggable-form-dialog.incoming-review-window.is-maximized.has-window-geometry){
  left:0!important;
  top:0!important;
}
.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:12px 0}
.summary-heading{display:flex;flex-wrap:wrap;align-items:center;gap:12px}
.summary-heading h3{margin:0 auto 0 0}
.toolbar>.el-select{max-width:100%}
.toolbar>.el-input{width:256px}.toolbar>.el-select{width:184px}
.toolbar>.incoming-search{width:min(420px,100%)}
.toolbar>:deep(.el-date-editor){max-width:350px}
.warning{color:var(--el-color-danger)}
.extraction-time{margin-left:auto;color:var(--el-text-color-secondary);font-size:13px}
section{padding:12px;border:1px solid var(--el-border-color);margin-top:10px}
summary{cursor:pointer}
</style>
