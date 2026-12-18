<template>
  <div class="acc">
    <div v-if="store.error.value" class="acc-error">
      <span>{{ store.error.value }}</span><button type="button" @click="store.loadAccounts()">重试</button>
    </div>

    <div v-if="hasAccountFocus" class="focus-bar" role="region" aria-label="当前聚焦筛选">
      <span class="focus-tag">已聚焦</span>
      <button v-if="focusedAccount" type="button" class="focus-pill" @click="toggleAccountFocus(focusedAccount.id)">
        <em>订阅账号</em><b>{{ focusedAccount.plan_name }}（{{ focusedAccount.provider }}）</b><i aria-hidden="true">×</i>
      </button>
      <button v-if="focusedPayer" type="button" class="focus-pill" @click="togglePayerFocus(focusedPayer)">
        <em>付款人</em><b>{{ focusedPayer }}</b><i aria-hidden="true">×</i>
      </button>
      <button type="button" class="focus-clear" @click="clearAccountFocus">恢复全部视角 <em>Esc</em></button>
    </div>

    <section v-if="hasAccountFocus" class="focus-summary">
      <div class="fs-item">
        <span>窗口累计已记账</span>
        <strong :title="moneyList(focusAccountStats.billed)">{{ focusAccountStats.billed.length ? showMoney(focusAccountStats.billed) : '—' }}</strong>
        <small>{{ focusAccountStats.billCount }} 笔账单{{ focusAccountStats.range ? ` · ${focusAccountStats.range}` : '' }}</small>
      </div>
      <div class="fs-item">
        <span>当前预估月费</span>
        <strong>{{ focusAccountStats.monthly.length ? showMoney(focusAccountStats.monthly) : '—' }}</strong>
        <small>{{ scopedAccounts.filter(a => a.status === '使用中').length }} 个使用中账号</small>
      </div>
      <div class="fs-item">
        <span>{{ focusedAccount ? '订阅期间' : '涉及账号' }}</span>
        <strong>{{ focusedAccount ? (focusedAccount.start_date || '未填') : `${scopedAccounts.length} 个` }}</strong>
        <small v-if="focusedAccount">{{ focusedAccount.end_date ? `至 ${focusedAccount.end_date}` : '至今' }} {{ periodLength(focusedAccount) }}</small>
        <small v-else>{{ [...new Set(scopedAccounts.map(a => a.provider))].join('、') }}</small>
      </div>
    </section>

    <div class="grid">
      <!-- 月费趋势 -->
      <section class="card span-2">
        <header class="card-head">
          <div>
            <h3>月费趋势（{{ feeTrendRangeLabel }}）<span v-if="hasAccountFocus" class="title-focus">· {{ focusAccountTitle }}</span></h3>
            <p>点击柱形切换查看月份，点击下方账号卡片或右侧付款人可单独聚焦该项；实色为已录入账单，斜纹为预估月费</p>
          </div>
          <div class="head-tools">
            <div class="legend"><span><i class="lg-act"></i>已记账</span><button type="button" class="lg-toggle" :class="{ off: !showEstimate }" :title="showEstimate ? '点击隐藏预估，只看已录入的账单' : '点击显示预估月费'" @click="toggleEstimate"><i class="lg-est"></i>预估</button></div>
            <div v-if="!displayCurrency && currencies.length > 1" class="seg">
              <button v-for="c in currencies" :key="c" type="button" :class="{ on: currency === c }" @click="currency = c">{{ c }}</button>
            </div>
            <div class="win-nav" aria-label="趋势窗口翻页">
              <button type="button" title="更早 6 个月" @click="$emit('shift-window', -6)">‹</button>
              <button type="button" title="更近 6 个月" :disabled="trendEnd >= maxMonth" @click="$emit('shift-window', 6)">›</button>
            </div>
          </div>
        </header>
        <div class="bars">
          <button v-for="p in feeTrend" :key="p.month" type="button" class="bar-col" :class="{ active: p.month === month, future: p.future }" :disabled="p.future" :title="barTitle(p)" @click="!p.future && $emit('update:month', p.month)">
            <span class="bar-value">{{ p.actual || p.expected ? money(p.actual + p.expected, currency) : p.future ? '' : '—' }}</span>
            <span class="bar-track">
              <span class="bar-stack" :style="{ height: feeHeight(p.actual + p.expected) }">
                <i v-if="p.expected" class="bar-est" :style="{ flexGrow: p.expected }"></i>
                <i v-if="p.actual" class="bar-act" :style="{ flexGrow: p.actual }"></i>
              </span>
            </span>
            <span class="bar-label">{{ shortMonth(p.month) }}</span>
          </button>
        </div>
        <p v-if="trendHint" class="trend-hint">{{ trendHint }}</p>

        <!-- 选中月份的月费构成 -->
        <div class="md">
          <header class="md-head">
            <div class="md-title">
              <b>{{ fullMonthLabel }} 月费构成</b>
              <span v-if="monthDetail.rows.length">合计 <em>{{ showMoney(monthDetail.total) }}</em>（已记账 {{ showMoney(monthDetail.actual) }}<template v-if="monthDetail.expected.length"> · 预估 {{ showMoney(monthDetail.expected) }}</template>）</span>
            </div>
            <button v-if="monthBillRows.length" type="button" class="link" @click="showBillList">查看 {{ monthBillRows.length }} 笔账单明细 →</button>
          </header>
          <ul v-if="monthDetail.rows.length" class="md-list">
            <li v-for="r in visibleDetailRows" :key="r.account.id" :style="{ '--c': providerColor(r.account.provider) }" :title="r.bills.length ? '点击查看套餐与账单' : '点击记账'" @click="r.bills.length ? openHistory(r.account) : openBill(r.account)">
              <span class="md-logo">{{ initials(r.account.provider) }}</span>
              <div class="md-name">
                <strong>{{ r.plans.join(' → ') || r.account.plan_name }}</strong>
                <small>{{ r.account.provider }} · {{ r.account.account }}</small>
              </div>
              <div class="md-tags">
                <span v-if="r.bills.length" class="md-tag done">{{ r.bills.length }} 笔账单</span>
                <span v-for="k in r.kinds" :key="k" class="md-tag kind">{{ k }}</span>
                <span v-if="r.estimate != null" class="md-tag est" title="当月处于订阅期间但没有订阅账单，按月费预估">预估</span>
                <span v-if="r.bills.length && outOfPeriod(r.account, month)" class="md-tag warn" :title="periodText(r.account)">超出订阅期</span>
                <span v-if="r.unpaid" class="md-tag unpaid">未结</span>
              </div>
              <div class="md-bar"><i :style="{ width: detailShare(r) }" :class="{ est: !r.bills.length }"></i></div>
              <b class="md-amt">{{ showMoney(r.total) }}</b>
            </li>
          </ul>
          <div v-else class="md-empty">{{ fullMonthLabel }}没有账单，也没有处于订阅期间、填了费用的账号</div>
          <button v-if="monthDetail.rows.length > 6" type="button" class="md-more" @click="detailExpanded = !detailExpanded">{{ detailExpanded ? '收起' : `展开全部 ${monthDetail.rows.length} 项` }}</button>
        </div>
      </section>

      <!-- 付款人 -->
      <section class="card">
        <header class="card-head"><div><h3>付款人与支付方式</h3><p>点击付款人可单独聚焦 · 按当前使用中账号折算</p></div></header>
        <ul v-if="payers.length" class="payers">
          <li
            v-for="p in payers"
            :key="p.name"
            class="clickable-row"
            :class="{ focused: focusedPayer === p.name, dimmed: focusedPayer && focusedPayer !== p.name }"
            @click="togglePayerFocus(p.name)"
          >
            <span class="avatar" :style="{ background: avatarColor(p.name) }">{{ p.name === '未登记' ? '?' : p.name.slice(-2) }}</span>
            <div class="payer-body">
              <div class="payer-line"><strong>{{ p.name }}</strong><b>{{ showMoney(p.totals) }}</b></div>
              <small>{{ p.count }} 个账号 · {{ p.methods.join('、') }}</small>
            </div>
          </li>
        </ul>
        <div v-else class="mini-empty">暂无使用中的付费账号</div>
      </section>

      <!-- 账号列表 / 本月账单明细 -->
      <section ref="listSection" class="card span-3">
        <header class="card-head">
          <div class="section-head-left">
            <div class="seg" role="tablist" aria-label="列表视图">
              <button type="button" role="tab" :aria-selected="listMode === 'accounts'" :class="{ on: listMode === 'accounts' }" @click="listMode = 'accounts'">订阅账号<span>{{ filtered.length }}</span></button>
              <button type="button" role="tab" :aria-selected="listMode === 'bills'" :class="{ on: listMode === 'bills' }" @click="listMode = 'bills'">{{ monthLabel }}账单明细<span>{{ monthBillRows.length }}</span></button>
            </div>
            <p v-if="listMode === 'accounts'">当前查看 {{ fullMonthLabel }} 记账状态 · 点击账号卡片可单独聚焦月费趋势，再点恢复</p>
            <p v-else>{{ fullMonthLabel }}已录入 {{ monthBillRows.length }} 笔账单 · 合计 {{ showMoney(monthBillsTotal) }}（点击任意行可编辑）</p>
          </div>
          <div class="tools">
            <el-input v-if="listMode === 'accounts'" v-model="keyword" clearable placeholder="搜索账号、套餐、使用人、项目" class="search" />
            <div v-if="listMode === 'accounts'" class="seg">
              <button v-for="s in statusTabs" :key="s.value" type="button" :class="{ on: status === s.value }" @click="status = s.value">{{ s.label }}<span>{{ s.count }}</span></button>
            </div>
            <button type="button" class="btn-line sm" :disabled="!pendingVisible.length || batching" @click="recordAll">
              按预估记账{{ pendingVisible.length ? `（${pendingVisible.length}）` : '' }}
            </button>
          </div>
        </header>

        <template v-if="listMode === 'bills'">
          <div v-if="store.loading.value && !store.loaded.value" class="mini-empty">正在读取账单…</div>
          <div v-else-if="!monthBillRows.length" class="mini-empty">{{ fullMonthLabel }}暂无已录入账单，可切回「订阅账号」按预估一键记账或单笔登记</div>
          <div v-else class="month-bills-wrap">
            <table class="month-bills">
              <thead>
                <tr>
                  <th>服务商 / 套餐</th>
                  <th>登录账号</th>
                  <th>类型</th>
                  <th>扣费日期</th>
                  <th>单号 / 备注</th>
                  <th>状态</th>
                  <th class="num">金额</th>
                  <th class="act">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in monthBillRows" :key="row.bill.id" @click="openBill(row.account, row.bill)">
                  <td>
                    <div class="mb-plan">
                      <i class="mb-dot" :style="{ background: providerColor(row.account?.provider || '') }"></i>
                      <strong>{{ row.bill.plan_name || row.account?.plan_name || '—' }}</strong>
                      <small>{{ row.account?.provider || '未知服务商' }}</small>
                      <span v-if="row.account && outOfPeriod(row.account, row.bill.month)" class="tag tag-warn" :title="periodText(row.account)">超出订阅期</span>
                    </div>
                  </td>
                  <td class="mono-cell">{{ row.account?.account || '—' }}</td>
                  <td><span class="tag kind-tag">{{ row.bill.kind }}</span></td>
                  <td>{{ row.bill.bill_date || row.bill.month }}</td>
                  <td class="note-cell" :title="[row.bill.invoice_no, row.bill.note].filter(Boolean).join(' · ')">{{ [row.bill.invoice_no, row.bill.note].filter(Boolean).join(' · ') || '—' }}</td>
                  <td><span class="tag" :class="row.bill.status === '已付' ? 'tag-on' : 'tag-warn'">{{ row.bill.status }}</span></td>
                  <td class="num" :class="{ refund: row.bill.kind === '退款' }" :title="displayCurrency && displayCurrency !== row.bill.currency ? `原币 ${money(row.bill.amount, row.bill.currency)}` : ''"><b>{{ row.bill.kind === '退款' ? '-' : '' }}{{ showSingle(row.bill.amount, row.bill.currency) }}</b></td>
                  <td class="act" @click.stop>
                    <button type="button" class="mini" @click="openBill(row.account, row.bill)">编辑</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>

        <template v-else>
        <div v-if="store.loading.value && !store.loaded.value" class="mini-empty">正在读取订阅账号…</div>
        <div v-else-if="!store.accounts.value.length" class="acc-empty">
          <h4>还没有登记订阅账号</h4>
          <p>登记 ChatGPT、Claude、Gemini 等订阅的登录账号、密码、验证方式、月费和付款人，之后每月一键记账统计费用。</p>
          <button type="button" class="btn-dark" @click="openEditor()">新增第一个账号</button>
        </div>
        <div v-else-if="!filtered.length" class="mini-empty">没有符合条件的账号</div>
        <div v-else class="tiles">
          <article
            v-for="a in filtered"
            :key="a.id"
            class="tile clickable-card"
            :class="{ off: a.status !== '使用中', focused: focusedAccountId === a.id, dimmed: (focusedAccountId && focusedAccountId !== a.id) || (focusedPayer && (a.payer_name || '未登记') !== focusedPayer) }"
            :style="{ '--c': providerColor(a.provider) }"
            @click="toggleAccountFocus(a.id)"
          >
            <header>
              <span class="logo">{{ initials(a.provider) }}</span>
              <div class="tile-name"><strong :title="a.plan_name">{{ a.plan_name }}</strong><small>{{ a.provider }}{{ a.seats > 1 ? ` · ${a.seats} 席` : '' }}</small></div>
              <span v-if="focusedAccountId === a.id" class="tag tag-focus">已聚焦</span>
              <span class="tag" :class="a.status === '使用中' ? 'tag-on' : 'tag-off'">{{ a.status }}</span>
              <button type="button" class="icon-btn" title="编辑" @click.stop="openEditor(a)">✎</button>
            </header>

            <dl class="cred" @click.stop>
              <div><dt>账号</dt><dd><span class="mono" :title="a.account">{{ a.account }}</span><button type="button" class="mini" @click.stop="copy(a.account, '账号')">复制</button></dd></div>
              <div><dt>密码</dt><dd>
                <span class="mono">{{ shown[a.id] ? store.passwords[a.id] || '（未填写）' : (a.has_password ? '••••••••••' : '（未填写）') }}</span>
                <template v-if="a.has_password">
                  <button type="button" class="mini" @click.stop="toggle(a)">{{ shown[a.id] ? '隐藏' : '显示' }}</button>
                  <button type="button" class="mini" @click.stop="copyPassword(a)">复制</button>
                </template>
              </dd></div>
              <div><dt>登录</dt><dd><span class="pill">{{ a.login_method }}</span><span v-if="a.verification" class="pill pill-2fa" :title="a.verification">🔐 {{ a.verification }}</span></dd></div>
            </dl>

            <div class="fee">
              <div>
                <b :title="displayCurrency && displayCurrency !== a.currency && a.fee != null ? `原币 ${money(a.fee, a.currency)}` : ''">{{ a.fee == null ? '未填写' : showSingle(a.fee, a.currency) }}</b><span>/ {{ a.billing_cycle === '年付' ? '年' : '月' }}</span>
                <small v-if="a.billing_cycle === '年付' && a.monthly_fee != null">折合 {{ showSingle(a.monthly_fee, a.currency) }}/月</small>
              </div>
              <div class="pay">
                <span class="pill">{{ a.payment_method }}</span>
                <span v-if="a.payer_name" class="payer">👤 {{ a.payer_name }}</span>
                <span v-if="a.renewal_day" class="muted">每月 {{ a.renewal_day }} 日扣费</span>
              </div>
            </div>

            <div class="period" :class="{ ended: a.end_date }">
              <span>📅</span>
              <template v-if="a.start_date || a.end_date">{{ a.start_date || '开始日期未填' }} ~ {{ a.end_date ? (a.status === '使用中' ? `${a.end_date}（有效期至）` : a.end_date) : '至今' }}<em>{{ periodLength(a) }}</em></template>
              <template v-else>订阅期间未填写</template>
            </div>

            <div v-if="a.users || a.projects" class="tile-foot">
              <span v-for="p in split(a.projects)" :key="'p' + p" class="proj">{{ p }}</span>
              <span v-if="a.users" class="muted">使用人：{{ a.users }}</span>
            </div>

            <footer class="charge" :class="chargeState(a)">
              <template v-if="store.billsOf(a.id).length">
                <span>
                  ✓ {{ monthLabel }} {{ store.billsOf(a.id).length }} 笔
                  <b :title="moneyList(sumByCurrency(store.billsOf(a.id), signedAmount))">{{ showMoney(sumByCurrency(store.billsOf(a.id), signedAmount)) }}</b>
                  <em v-if="store.billsOf(a.id).some(b => b.status === '未结')" class="unpaid">含未结</em>
                  <em v-if="store.isPending(a.id)" class="unpaid">月费未记</em>
                </span>
              </template>
              <span v-else-if="store.isPending(a.id)">{{ monthLabel }}待记账，预估 {{ showSingle(a.monthly_fee, a.currency) }}</span>
              <span v-else-if="store.isInPeriod(a.id)">{{ monthLabel }}未填预估月费</span>
              <span v-else>{{ a.status === '已停用' ? '已停用' : `${monthLabel}不在订阅期内` }}</span>
              <span class="charge-actions" @click.stop>
                <button type="button" class="mini" @click.stop="openHistory(a)">套餐与账单</button>
                <button v-if="store.billsOf(a.id).length === 1" type="button" class="mini" @click.stop="openBill(a, store.billsOf(a.id)[0])">改账</button>
                <button v-if="store.isInPeriod(a.id) || store.billsOf(a.id).length" type="button" class="mini" :class="{ strong: chargeState(a) === 'todo' }" @click.stop="openBill(a)">{{ store.billsOf(a.id).length && !store.isPending(a.id) ? '＋记账' : '记账' }}</button>
              </span>
            </footer>
          </article>
        </div>
        </template>
      </section>
    </div>

    <!-- 账号编辑 -->
    <DraggableFormDialog v-model="editorVisible" :title="editing ? '编辑订阅账号' : '新增订阅账号'" width="min(880px, calc(100vw - 32px))" top="5vh" class="ai-account-dialog" append-to-body :close-on-click-modal="false" help-scope="none">
      <AppForm ref="formRef" :model="form" :rules="rules" label-position="top" class="acc-form">
        <h5>基本信息</h5>
        <div class="row">
          <el-form-item label="服务商" prop="provider"><el-select v-model="form.provider" filterable allow-create default-first-option placeholder="选择或输入"><el-option v-for="p in store.options.providers" :key="p" :value="p" :label="p" /></el-select></el-form-item>
          <el-form-item label="套餐名称" prop="plan_name"><el-input v-model="form.plan_name" placeholder="如 ChatGPT Plus、Claude Max 5x" maxlength="100" /></el-form-item>
          <el-form-item label="状态" prop="status"><el-radio-group v-model="form.status"><el-radio-button value="使用中">使用中</el-radio-button><el-radio-button value="已停用">已停用</el-radio-button></el-radio-group></el-form-item>
          <el-form-item label="席位数" prop="seats"><el-input-number v-model="form.seats" :min="1" :max="10000" controls-position="right" /></el-form-item>
        </div>
        <h5>登录信息</h5>
        <div class="row">
          <el-form-item label="登录账号" prop="account"><el-input v-model="form.account" placeholder="邮箱或用户名" maxlength="255" /></el-form-item>
          <el-form-item label="密码" prop="password"><el-input v-model="form.password" type="password" show-password autocomplete="new-password" :placeholder="editing && !passwordLoaded ? '正在读取…' : '第三方登录可不填'" maxlength="500" /></el-form-item>
          <el-form-item label="登录方式" prop="login_method"><el-select v-model="form.login_method" filterable allow-create default-first-option><el-option v-for="m in store.options.login_methods" :key="m" :value="m" :label="m" /></el-select></el-form-item>
          <el-form-item label="二次验证" prop="verification"><el-input v-model="form.verification" placeholder="如 Authenticator（张三手机）、短信 138****、无" maxlength="255" /></el-form-item>
        </div>
        <h5>费用与支付</h5>
        <div class="row">
          <el-form-item label="费用" prop="fee"><el-input-number v-model="form.fee" :min="0" :precision="2" :step="10" controls-position="right" placeholder="金额" /></el-form-item>
          <el-form-item label="币种" prop="currency"><el-select v-model="form.currency"><el-option v-for="c in store.options.currencies" :key="c" :value="c" :label="c" /></el-select></el-form-item>
          <el-form-item label="计费周期" prop="billing_cycle"><el-radio-group v-model="form.billing_cycle"><el-radio-button value="月付">月付</el-radio-button><el-radio-button value="年付">年付</el-radio-button></el-radio-group></el-form-item>
          <el-form-item label="扣费日（每月）" prop="renewal_day"><el-input-number v-model="form.renewal_day" :min="1" :max="31" controls-position="right" placeholder="1-31" /></el-form-item>
          <el-form-item label="支付方式" prop="payment_method"><el-select v-model="form.payment_method" filterable allow-create default-first-option><el-option v-for="m in store.options.payment_methods" :key="m" :value="m" :label="m" /></el-select></el-form-item>
          <el-form-item label="付款人 / 卡片归属" prop="payer_name"><el-select v-model="form.payer_name" filterable allow-create clearable default-first-option placeholder="谁的卡在付"><el-option v-for="p in payerOptions" :key="p" :value="p" :label="p" /></el-select></el-form-item>
          <el-form-item label="开始订阅日期" prop="start_date"><el-date-picker v-model="form.start_date" type="date" value-format="YYYY-MM-DD" placeholder="首次扣费日" /></el-form-item>
          <el-form-item label="到期 / 结束日期" prop="end_date"><el-date-picker v-model="form.end_date" type="date" value-format="YYYY-MM-DD" placeholder="已付费有效期至；停订则为结束日" :disabled-date="d => form.start_date && d < new Date(form.start_date + 'T00:00:00')" /></el-form-item>
        </div>
        <h5>使用情况</h5>
        <div class="row">
          <el-form-item label="使用人" prop="users"><el-input v-model="form.users" placeholder="多人用顿号分隔" maxlength="2000" /></el-form-item>
          <el-form-item label="用于项目" prop="projects"><el-input v-model="form.projects" placeholder="多个项目用顿号分隔" maxlength="2000" /></el-form-item>
        </div>
        <el-form-item label="备注" prop="notes"><el-input v-model="form.notes" type="textarea" :rows="3" maxlength="5000" placeholder="恢复码保存位置、账号注意事项等" /></el-form-item>
        <div v-if="planChanged" class="plan-change">
          <div class="pc-title">
            <template v-if="statusShift === 'pause'">⏸ 将停订：<b>{{ editing.plan_name }}</b> 停止使用</template>
            <template v-else-if="statusShift === 'resume'">⏵ 恢复订阅：<b>{{ planSummary(form) }}</b></template>
            <template v-else>⇄ 检测到套餐调整：<s>{{ planSummary(editing) }}</s> → <b>{{ planSummary(form) }}</b></template>
          </div>
          <p>保存后会记入「套餐变更」历史（停订期间的月份会显示为「停订」）。已录入的账单保留当时的套餐名称，不受影响。</p>
          <div class="row">
            <el-form-item label="生效日期"><el-date-picker v-model="form.change_effective_date" type="date" value-format="YYYY-MM-DD" :placeholder="statusShift === 'pause' && form.end_date ? `默认结束日期 ${form.end_date}` : '默认今天'" /></el-form-item>
            <el-form-item label="调整原因"><el-input v-model="form.change_note" maxlength="500" placeholder="如 额度不够升级、项目结束降级" /></el-form-item>
          </div>
        </div>
      </AppForm>
      <template #footer>
        <div class="dlg-foot">
          <el-button v-if="editing" type="danger" plain :loading="deleting" @click="removeAccount">删除账号</el-button>
          <span class="grow"></span>
          <el-button @click="editorVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
        </div>
      </template>
    </DraggableFormDialog>

    <!-- 记账与历史 -->
    <AiBillDialog v-model="billVisible" :store="store" :account="billAccount" :bill="billEditing" :month="month" @removed="afterBillRemoved" />
    <AiAccountHistory v-model="historyVisible" :store="store" :account="historyAccount" :month="month" />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import AiBillDialog from './AiBillDialog.vue'
import AiAccountHistory from './AiAccountHistory.vue'
import { DEFAULT_FX_RATES, activeInMonth, convertAmount, convertedMoneyList, currentMonth, money, moneyList, providerColor, shiftMonth, signedAmount, sumByCurrency } from './aiUsage'

const props = defineProps({
  store: { type: Object, required: true },
  month: { type: String, required: true },
  trendEnd: { type: String, default: '' },
  maxMonth: { type: String, default: '' },
  provider: { type: String, default: '' },
  displayCurrency: { type: String, default: '' },
  fxRates: { type: Object, default: () => DEFAULT_FX_RATES }
})
defineEmits(['update:month', 'shift-window'])
const store = props.store

const monthLabel = computed(() => `${Number(props.month.slice(5))} 月`)
const fullMonthLabel = computed(() => `${props.month.slice(0, 4)} 年 ${Number(props.month.slice(5))} 月`)
const effectiveTrendEnd = computed(() => props.trendEnd || props.month)
const feeTrendRangeLabel = computed(() => `${shiftMonth(effectiveTrendEnd.value, -5)} ~ ${effectiveTrendEnd.value}`)
const shortMonth = m => { const [y, mm] = m.split('-'); return mm === '01' ? `${y.slice(2)}年1月` : `${Number(mm)}月` }
const initials = name => (name || '?').split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase()
const split = text => (text || '').split(/[、,，;；\n]+/).map(s => s.trim()).filter(Boolean)
const avatarColor = name => providerColor(name + '#')

// 筛选与列表视图
const listMode = ref('accounts')
const keyword = ref('')
const status = ref('使用中')
const byProvider = computed(() => store.accounts.value.filter(a => !props.provider || a.provider === props.provider))
const accountMap = computed(() => new Map(store.accounts.value.map(a => [a.id, a])))

// 联动聚焦：点击账号卡片或付款人可单独查看其月费趋势与明细，再点或按 Esc 恢复。
const focusedAccountId = ref('')
const focusedPayer = ref('')
const focusedAccount = computed(() => focusedAccountId.value ? accountMap.value.get(focusedAccountId.value) || null : null)
const hasAccountFocus = computed(() => Boolean(focusedAccount.value || focusedPayer.value))
const focusAccountTitle = computed(() => [
  focusedAccount.value ? focusedAccount.value.plan_name : '',
  focusedPayer.value ? `付款人 ${focusedPayer.value}` : ''
].filter(Boolean).join(' · '))
function toggleAccountFocus(id) { focusedAccountId.value = focusedAccountId.value === id ? '' : id }
function togglePayerFocus(name) { focusedPayer.value = focusedPayer.value === name ? '' : name }
function clearAccountFocus() { focusedAccountId.value = ''; focusedPayer.value = '' }
function onAccountKeydown(e) { if (e.key === 'Escape' && hasAccountFocus.value) clearAccountFocus() }
onMounted(() => window.addEventListener('keydown', onAccountKeydown))
onUnmounted(() => window.removeEventListener('keydown', onAccountKeydown))
watch(() => props.provider, () => {
  if (focusedAccount.value && props.provider && focusedAccount.value.provider !== props.provider) focusedAccountId.value = ''
})

const scopedAccounts = computed(() => byProvider.value.filter(a => {
  if (focusedAccountId.value && a.id !== focusedAccountId.value) return false
  if (focusedPayer.value && (a.payer_name || '未登记') !== focusedPayer.value) return false
  return true
}))
const scopedAccountIds = computed(() => new Set(scopedAccounts.value.map(a => a.id)))
const focusAccountStats = computed(() => {
  const charges = store.charges.value.filter(c => scopedAccountIds.value.has(c.account_id))
  const months = [...new Set(charges.map(c => c.month))].sort()
  return {
    billed: sumByCurrency(charges, signedAmount),
    billCount: charges.length,
    range: months.length ? `${months[0]} ~ ${months.at(-1)}` : '',
    monthly: sumByCurrency(scopedAccounts.value.filter(a => a.status === '使用中' && a.monthly_fee != null), a => a.monthly_fee)
  }
})
const statusTabs = computed(() => [
  { value: '使用中', label: '使用中', count: byProvider.value.filter(a => a.status === '使用中').length },
  { value: '已停用', label: '已停用', count: byProvider.value.filter(a => a.status === '已停用').length },
  { value: 'all', label: '全部', count: byProvider.value.length }
])
const filtered = computed(() => {
  const words = keyword.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
  return byProvider.value.filter(a => status.value === 'all' || a.status === status.value).filter(a => {
    const hay = [a.provider, a.plan_name, a.account, a.users, a.projects, a.payer_name, a.payment_method, a.login_method, a.notes].join(' ').toLowerCase()
    return words.every(w => hay.includes(w))
  })
})
const pendingVisible = computed(() => store.pending.value.filter(a => !props.provider || a.provider === props.provider))
const chargeState = a => {
  if (store.isPending(a.id)) return 'todo'
  if (store.billsOf(a.id).length) return 'done'
  return 'idle'
}
const monthBillRows = computed(() => {
  return store.monthCharges.value
    .filter(c => scopedAccountIds.value.has(c.account_id))
    .map(bill => ({ bill, account: accountMap.value.get(bill.account_id) }))
    .sort((a, b) => (b.bill.bill_date || b.bill.month).localeCompare(a.bill.bill_date || a.bill.month) || b.bill.id - a.bill.id)
})
const monthBillsTotal = computed(() => sumByCurrency(monthBillRows.value.map(r => r.bill), signedAmount))

// 月费趋势
const currencies = computed(() => {
  const set = new Set([...store.charges.value.map(c => c.currency), ...store.accounts.value.filter(a => a.monthly_fee != null).map(a => a.currency)])
  return set.size ? [...set] : ['USD']
})
const showMoney = list => convertedMoneyList(list, props.displayCurrency, props.fxRates)
const showSingle = (amount, cur) => {
  if (amount == null) return '—'
  if (!props.displayCurrency || props.displayCurrency === cur) return money(amount, cur)
  return money(Math.round(convertAmount(amount, cur, props.displayCurrency, props.fxRates) * 100) / 100, props.displayCurrency)
}
const currencyPick = ref('')
const currency = computed({
  get: () => props.displayCurrency || (currencies.value.includes(currencyPick.value) ? currencyPick.value : currencies.value[0]),
  set: v => { currencyPick.value = v }
})
const feeTrend = computed(() => {
  const now = currentMonth()
  const convertAll = !!props.displayCurrency
  return Array.from({ length: 6 }, (_, i) => {
    const m = shiftMonth(effectiveTrendEnd.value, i - 5)
    const list = store.charges.value.filter(c => c.month === m && scopedAccountIds.value.has(c.account_id) && (convertAll || c.currency === currency.value))
    const actual = list.reduce((n, c) => n + convertAmount(signedAmount(c), c.currency, currency.value, props.fxRates), 0)
    // 订阅期间内、当月还没有「订阅」账单的账号，按月费预估。
    const estimated = showEstimate.value ? scopedAccounts.value.filter(a => (convertAll || a.currency === currency.value) && a.monthly_fee != null && activeInMonth(a, m, now) && !store.hasSubscriptionBillIn(a.id, m)) : []
    const expected = estimated.reduce((n, a) => n + convertAmount(a.monthly_fee, a.currency, currency.value, props.fxRates), 0)
    return { month: m, future: m > now, actual: Math.round(actual * 100) / 100, expected: Math.round(expected * 100) / 100, bills: list.length, estimated: estimated.length }
  })
})
const barTitle = p => p.future ? '未来月份' : `${p.month}：已记账 ${money(p.actual, currency.value)}（${p.bills} 笔），预估 ${money(p.expected, currency.value)}（${p.estimated} 个账号）`

// 选中月份的月费构成：每个账号一行，已记账金额 + （没有订阅账单时）按月费预估。
const ESTIMATE_KEY = 'xinshi.aiUsage.showEstimate'
const showEstimate = ref(localStorage.getItem(ESTIMATE_KEY) !== '0')
function toggleEstimate() {
  showEstimate.value = !showEstimate.value
  localStorage.setItem(ESTIMATE_KEY, showEstimate.value ? '1' : '0')
}
// 账单月份不在账号的开始 ~ 到期月份之内，多半是记错了账号或重复记账。
const outOfPeriod = (a, m) => (a.start_date && m < a.start_date.slice(0, 7)) || (a.end_date && a.status === '已停用' && m > a.end_date.slice(0, 7))
const periodText = a => `该账号订阅期间 ${a.start_date || '?'} ~ ${a.end_date || '至今'}（${a.status}），这笔账单可能记错了账号或重复记账`
function afterBillRemoved(bill) {
  const a = store.accounts.value.find(x => x.id === bill.account_id)
  if (!a || bill.kind !== '订阅' || !showEstimate.value) return
  if (a.monthly_fee != null && activeInMonth(a, bill.month, currentMonth()) && !store.hasSubscriptionBillIn(a.id, bill.month)) {
    ElMessage({ type: 'info', duration: 8000, showClose: true, message: `「${a.plan_name}」${bill.month} 仍在订阅期间内，柱形图会按月费 ${money(a.monthly_fee, a.currency)} 显示为预估（斜纹）。如果当月确实没有扣费，请把该账号的到期/结束日期改到上个月，或关闭图例里的「预估」。` })
  }
}
const detailExpanded = ref(false)
const monthDetail = computed(() => {
  const now = currentMonth()
  const rows = scopedAccounts.value.map(account => {
    const bills = store.charges.value.filter(c => c.account_id === account.id && c.month === props.month)
    const hasSub = bills.some(c => c.kind === '订阅')
    const estimate = showEstimate.value && !hasSub && account.monthly_fee != null && activeInMonth(account, props.month, now) ? account.monthly_fee : null
    if (!bills.length && estimate == null) return null
    const actual = sumByCurrency(bills, signedAmount)
    const expected = estimate == null ? [] : [{ currency: account.currency, amount: estimate }]
    return {
      account, bills, estimate, actual, expected,
      total: sumByCurrency([...actual, ...expected]),
      plans: [...new Set(bills.filter(b => ['订阅', '试用', '升级补差'].includes(b.kind) && b.plan_name).sort((a, b) => (a.bill_date || '').localeCompare(b.bill_date || '')).map(b => b.plan_name))],
      kinds: [...new Set(bills.map(b => b.kind).filter(k => k !== '订阅'))],
      unpaid: bills.some(b => b.status === '未结')
    }
  }).filter(Boolean)
  const main = r => {
    if (props.displayCurrency) return r.total.reduce((n, t) => n + convertAmount(t.amount, t.currency, props.displayCurrency, props.fxRates), 0)
    return r.total.find(t => t.currency === currency.value)?.amount ?? r.total[0]?.amount ?? 0
  }
  rows.sort((a, b) => main(b) - main(a))
  return {
    rows, peak: Math.max(0, ...rows.map(main)),
    actual: sumByCurrency(rows.flatMap(r => r.actual)),
    expected: sumByCurrency(rows.flatMap(r => r.expected)),
    total: sumByCurrency(rows.flatMap(r => r.total))
  }
})
const visibleDetailRows = computed(() => detailExpanded.value ? monthDetail.value.rows : monthDetail.value.rows.slice(0, 6))
const detailShare = r => {
  const v = props.displayCurrency
    ? r.total.reduce((n, t) => n + convertAmount(t.amount, t.currency, props.displayCurrency, props.fxRates), 0)
    : (r.total.find(t => t.currency === currency.value)?.amount ?? r.total[0]?.amount ?? 0)
  return monthDetail.value.peak ? Math.max(3, 100 * v / monthDetail.value.peak) + '%' : '0%'
}
const listSection = ref()
function showBillList() {
  listMode.value = 'bills'
  nextTick(() => listSection.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}
const trendHint = computed(() => {
  if (!store.loaded.value || !byProvider.value.length) return ''
  const empty = feeTrend.value.filter(p => !p.future && !p.actual && !p.expected).length
  if (!empty) return ''
  const noFee = byProvider.value.filter(a => a.monthly_fee == null).length
  const noStart = byProvider.value.filter(a => !a.start_date).length
  const tips = []
  if (noFee) tips.push(`${noFee} 个账号没填费用`)
  if (noStart) tips.push(`${noStart} 个账号没填开始订阅日期`)
  return `${empty} 个月没有数据。${tips.length ? tips.join('、') + '，无法预估；' : ''}也可以在账号的「套餐与账单」里粘贴导入历史账单。`
})
const periodLength = a => {
  if (!a.start_date) return ''
  const today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10)
  const end = a.end_date && a.end_date < today ? a.end_date : today
  const [y1, m1, d1] = a.start_date.split('-').map(Number), [y2, m2, d2] = end.split('-').map(Number)
  const months = (y2 - y1) * 12 + (m2 - m1) + (d2 >= d1 ? 0 : -1)
  return months >= 1 ? `共 ${months} 个月` : '不足 1 个月'
}
const feePeak = computed(() => Math.max(0, ...feeTrend.value.map(p => p.actual + p.expected)))
const feeHeight = v => !v || !feePeak.value ? '0%' : Math.max(3, 100 * v / feePeak.value) + '%'

// 付款人
const payers = computed(() => {
  const map = new Map()
  for (const a of byProvider.value.filter(x => x.status === '使用中')) {
    const name = a.payer_name || '未登记'
    if (!map.has(name)) map.set(name, [])
    map.get(name).push(a)
  }
  return [...map].map(([name, list]) => ({ name, count: list.length, totals: sumByCurrency(list, a => a.monthly_fee), methods: [...new Set(list.map(a => a.payment_method))] }))
    .sort((a, b) => (b.totals[0]?.amount || 0) - (a.totals[0]?.amount || 0))
})
const payerOptions = computed(() => [...new Set(store.accounts.value.map(a => a.payer_name).filter(Boolean))])

// 密码
const shown = reactive({})
async function toggle(a) {
  if (shown[a.id]) { shown[a.id] = false; return }
  try { await store.reveal(a.id); shown[a.id] = true } catch (e) { ElMessage.error(e?.response?.data?.detail || '读取密码失败') }
}
async function copy(text, label) {
  try { await navigator.clipboard.writeText(text); ElMessage.success(`${label}已复制`) } catch { ElMessage.warning('复制失败，请手动选择') }
}
async function copyPassword(a) {
  try { await copy(await store.reveal(a.id), '密码') } catch (e) { ElMessage.error(e?.response?.data?.detail || '读取密码失败') }
}

// 编辑
const blank = () => ({ provider: props.provider || 'OpenAI', plan_name: '', account: '', password: '', login_method: '邮箱密码', verification: '', fee: null, currency: 'USD', billing_cycle: '月付', renewal_day: null, payment_method: '信用卡', payer_name: '', seats: 1, users: '', projects: '', start_date: null, end_date: null, status: '使用中', notes: '' })
const form = reactive({ ...blank(), change_effective_date: null, change_note: '' })
// 填了已到期的结束日期即视为停订；清空结束日期则恢复为使用中。
let syncingForm = false
watch(() => form.end_date, (end, old) => {
  if (syncingForm || !editorVisible.value || end === old) return
  const today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10)
  if (end && end < today) form.status = '已停用'
  else if (!end && old) form.status = '使用中'
})
const editing = ref(null)
const editorVisible = ref(false)
const passwordLoaded = ref(true)
const saving = ref(false)
const deleting = ref(false)
const formRef = ref()
const rules = {
  provider: [{ required: true, message: '请选择服务商', trigger: 'change' }],
  plan_name: [{ required: true, message: '请填写套餐名称', trigger: 'blur' }],
  account: [{ required: true, message: '请填写登录账号', trigger: 'blur' }],
  login_method: [{ required: true, message: '请选择登录方式', trigger: 'change' }],
  payment_method: [{ required: true, message: '请选择支付方式', trigger: 'change' }]
}

async function openEditor(account) {
  syncingForm = true
  editing.value = account || null
  Object.assign(form, blank(), account ? Object.fromEntries(Object.keys(blank()).map(k => [k, account[k] ?? blank()[k]])) : {})
  form.password = ''
  form.change_effective_date = null
  form.change_note = ''
  editorVisible.value = true
  nextTick(() => { syncingForm = false })
  formRef.value?.clearValidate?.()
  if (account?.has_password) {
    passwordLoaded.value = false
    try { form.password = await store.reveal(account.id) } catch { ElMessage.error('读取原密码失败，保存前请重新填写') } finally { passwordLoaded.value = true }
  }
}
async function submit() {
  try { await formRef.value.validate() } catch { return }
  if (editing.value && !passwordLoaded.value) return
  saving.value = true
  try {
    const payload = { ...form, ...(editing.value ? { revision: editing.value.revision } : {}) }
    if (!editing.value || !planChanged.value) { delete payload.change_effective_date; delete payload.change_note }
    await store.save(payload, editing.value?.id)
    editorVisible.value = false
    ElMessage.success('已保存')
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '保存失败') } finally { saving.value = false }
}
async function removeAccount() {
  const a = editing.value
  try { await ElMessageBox.confirm(`将删除「${a.plan_name}（${a.account}）」及其全部月费记录，不可恢复。`, '删除订阅账号', { type: 'warning', confirmButtonText: '删除' }) } catch { return }
  deleting.value = true
  try { await store.remove(a); editorVisible.value = false; ElMessage.success('已删除') } catch (e) { ElMessage.error(e?.response?.data?.detail || '删除失败') } finally { deleting.value = false }
}

// 记账与历史
const billVisible = ref(false)
const billAccount = ref(null)
const billEditing = ref(null)
function openBill(a, bill = null) {
  if (!a) return
  billAccount.value = a
  billEditing.value = bill
  billVisible.value = true
}
const historyVisible = ref(false)
const historyAccount = ref(null)
function openHistory(a) { historyAccount.value = a; historyVisible.value = true }
const planSummary = a => a ? `${a.plan_name} ${a.fee == null ? '' : money(a.fee, a.currency)}${a.billing_cycle === '年付' ? '/年' : '/月'}` : ''
const statusShift = computed(() => {
  const a = editing.value
  if (!a || a.status === form.status) return ''
  return form.status === '已停用' ? 'pause' : 'resume'
})
const planChanged = computed(() => {
  const a = editing.value
  return !!a && (!!statusShift.value || a.plan_name !== form.plan_name.trim() || (a.fee ?? null) !== (form.fee ?? null) || a.billing_cycle !== form.billing_cycle || a.currency !== form.currency)
})
const batching = ref(false)
async function recordAll() {
  const list = pendingVisible.value
  try { await ElMessageBox.confirm(`将为 ${list.length} 个使用中的账号按预估月费记入${monthLabel.value}（${moneyList(sumByCurrency(list, a => a.monthly_fee))}），已记账的不会覆盖。`, '按预估记账', { type: 'info' }) } catch { return }
  batching.value = true
  try { ElMessage.success(`已记账 ${await store.recordExpected(list.map(a => a.id))} 个账号`) } catch (e) { ElMessage.error(e?.response?.data?.detail || '记账失败') } finally { batching.value = false }
}

defineExpose({ openEditor })
</script>

<style scoped>
.acc { --ink: #0b1020; --ink-2: #334155; --mute: #64748b; --line: #e7eaf0; --bg: #f6f7fb; display: flex; flex-direction: column; gap: 16px; color: var(--ink); font-variant-numeric: tabular-nums; }
button { font: inherit; cursor: pointer; }
h3, h4, h5, p { margin: 0; }
.acc-error { display: flex; align-items: center; gap: 12px; padding: 10px 16px; border-radius: 12px; background: #fef2f2; color: #b91c1c; font-size: 13px; }
.acc-error button { margin-left: auto; border: 0; background: #b91c1c; color: #fff; border-radius: 8px; padding: 4px 12px; }
.grid { display: grid; gap: 16px; grid-template-columns: repeat(3, minmax(0, 1fr)); align-items: start; }
.span-2 { grid-column: span 2; } .span-3 { grid-column: 1 / -1; }
.card { min-width: 0; padding: 20px; border-radius: 18px; background: #fff; border: 1px solid var(--line); box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }
.card-head h3 { font-size: 16px; font-weight: 650; }
.card-head p { margin-top: 4px; font-size: 12px; color: var(--mute); }
.mini-empty { padding: 40px 0; text-align: center; color: #94a3b8; font-size: 13px; background: repeating-linear-gradient(135deg, #fafbfd 0 10px, #f5f6fa 10px 20px); border-radius: 12px; }
.seg { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--bg); }
.seg button { border: 0; background: transparent; padding: 5px 12px; border-radius: 8px; font-size: 13px; color: var(--mute); }
.seg button span { margin-left: 6px; font-size: 11px; color: #94a3b8; }
.seg button.on { background: #fff; color: var(--ink); font-weight: 600; box-shadow: 0 1px 3px rgba(15,23,42,.1); }
.tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.search { width: 240px; }
.search :deep(.el-input__wrapper) { border-radius: 10px; }
.btn-dark, .btn-line { display: inline-flex; align-items: center; height: 36px; padding: 0 16px; border-radius: 10px; font-weight: 600; font-size: 13px; }
.btn-dark { border: 0; color: #fff; background: linear-gradient(135deg, #4f46e5, #0ea5e9); box-shadow: 0 6px 18px rgba(79,70,229,.3); }
.btn-line { border: 1px solid var(--line); color: var(--ink-2); background: #fff; }
.btn-line:hover:not(:disabled) { border-color: #a5b4fc; color: #4338ca; }
.btn-line:disabled { opacity: .5; cursor: not-allowed; }

.bars { display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; height: 220px; }
.bar-col { display: flex; flex-direction: column; align-items: center; gap: 8px; min-width: 0; padding: 10px 0 8px; border: 0; border-radius: 14px; background: transparent; }
.bar-col:hover { background: var(--bg); }
.bar-col.active { background: linear-gradient(180deg, #eef2ff, #f8fafc); }
.bar-value { font-size: 12px; font-weight: 600; color: var(--ink-2); white-space: nowrap; }
.bar-col.active .bar-value { color: #4f46e5; }
.bar-track { flex: 1; width: 100%; max-width: 56px; display: flex; align-items: flex-end; border-radius: 10px; background: repeating-linear-gradient(0deg, transparent 0 23px, #f1f3f8 23px 24px); }
.bar-stack { width: 100%; display: flex; flex-direction: column; border-radius: 10px 10px 4px 4px; overflow: hidden; transition: height .45s cubic-bezier(.2,.8,.2,1); }
.bar-act { background: linear-gradient(180deg, #10b981, #059669); flex-basis: 0; }
.bar-est { background: repeating-linear-gradient(135deg, #a7f3d0 0 6px, #d1fae5 6px 12px); flex-basis: 0; }
.bar-label { font-size: 12px; color: var(--mute); }
.bar-col.active .bar-label { color: var(--ink); font-weight: 600; }

.payers { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 12px; }
.payers li { display: flex; gap: 12px; align-items: center; }
.avatar { flex: none; width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; color: #fff; font-size: 12px; font-weight: 700; }
.payer-body { flex: 1; min-width: 0; }
.payer-line { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; }
.payer-line b { font-weight: 650; white-space: nowrap; }
.payer-body small { font-size: 12px; color: var(--mute); }

.acc-empty { text-align: center; padding: 40px 20px; }
.acc-empty h4 { font-size: 16px; }
.acc-empty p { margin: 8px auto 20px; max-width: 520px; color: var(--mute); font-size: 13px; }

.tiles { display: grid; gap: 14px; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); }
.tile { --c: #000; position: relative; display: flex; flex-direction: column; gap: 14px; min-width: 0; padding: 16px 16px 0; border-radius: 16px; border: 1px solid var(--line); background: #fff; overflow: hidden; transition: box-shadow .15s, border-color .15s; }
.tile::before { content: ''; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--c); }
.tile:hover { border-color: color-mix(in srgb, var(--c) 40%, var(--line)); box-shadow: 0 10px 24px rgba(15,23,42,.07); }
.tile.off { opacity: .7; }
.tile.off::before { background: #cbd5e1; }
.tile header { display: flex; align-items: center; gap: 10px; }
.logo { flex: none; width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: #fff; background: var(--c); }
.tile-name { min-width: 0; flex: 1; display: flex; flex-direction: column; }
.tile-name strong { font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tile-name small { font-size: 12px; color: var(--mute); }
.tag { flex: none; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; }
.tag-on { color: #047857; background: #ecfdf5; } .tag-off { color: #64748b; background: #f1f5f9; }
.icon-btn { flex: none; width: 30px; height: 30px; border-radius: 8px; border: 1px solid var(--line); background: #fff; color: var(--mute); }
.icon-btn:hover { color: #4f46e5; border-color: #a5b4fc; }

.cred { margin: 0; padding: 12px; border-radius: 12px; background: var(--bg); display: flex; flex-direction: column; gap: 8px; }
.cred > div { display: grid; grid-template-columns: 36px 1fr; align-items: center; gap: 8px; }
.cred dt { font-size: 12px; color: var(--mute); }
.cred dd { margin: 0; display: flex; align-items: center; gap: 6px; min-width: 0; flex-wrap: wrap; }
.mono { font: 13px/1.4 ui-monospace, SFMono-Regular, Consolas, monospace; color: var(--ink); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%; user-select: text; }
.mini { border: 0; padding: 2px 8px; border-radius: 6px; background: #fff; color: #4f46e5; font-size: 12px; box-shadow: 0 0 0 1px var(--line); }
.mini:hover { background: #eef2ff; }
.mini.strong { background: #4f46e5; color: #fff; box-shadow: none; }
.pill { padding: 2px 8px; border-radius: 999px; font-size: 12px; background: #fff; color: var(--ink-2); box-shadow: 0 0 0 1px var(--line); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.pill-2fa { color: #7c3aed; background: #f5f3ff; box-shadow: none; }

.fee { display: flex; justify-content: space-between; align-items: flex-end; gap: 10px; flex-wrap: wrap; }
.fee b { font-size: 22px; font-weight: 700; letter-spacing: -.01em; }
.fee span { margin-left: 4px; font-size: 12px; color: var(--mute); }
.fee small { display: block; font-size: 12px; color: var(--mute); }
.pay { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; justify-content: flex-end; font-size: 12px; }
.payer { padding: 2px 8px; border-radius: 999px; background: #fff7ed; color: #c2410c; font-size: 12px; }
.muted { font-size: 12px; color: var(--mute); }
.tile-foot { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.period { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--ink-2); }
.period em { font-style: normal; margin-left: 4px; padding: 1px 6px; border-radius: 4px; background: #eef2ff; color: #4338ca; }
.period.ended em { background: #f1f5f9; color: var(--mute); }
.head-tools { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.win-nav { display: inline-flex; gap: 4px; }
.win-nav button { width: 28px; height: 28px; border-radius: 8px; border: 1px solid var(--line); background: #fff; color: var(--ink-2); font-size: 16px; line-height: 1; display: grid; place-items: center; transition: border-color .15s, color .15s; }
.win-nav button:hover:not(:disabled) { border-color: #a5b4fc; color: #4f46e5; }
.win-nav button:disabled { opacity: .35; cursor: not-allowed; }
.section-head-left { display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
.month-bills-wrap { overflow-x: auto; }
.month-bills { width: 100%; border-collapse: collapse; font-size: 13px; }
.month-bills th { text-align: left; padding: 10px 12px; font-size: 12px; font-weight: 600; color: var(--mute); background: var(--bg); border-bottom: 1px solid var(--line); white-space: nowrap; }
.month-bills td { padding: 11px 12px; border-bottom: 1px solid #f1f5f9; color: var(--ink-2); vertical-align: middle; }
.month-bills tbody tr { cursor: pointer; transition: background .12s; }
.month-bills tbody tr:hover { background: #f8fafc; }
.month-bills .num { text-align: right; white-space: nowrap; }
.month-bills .act { text-align: right; white-space: nowrap; width: 72px; }
.month-bills .refund b { color: #dc2626; }
.mb-plan { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.mb-dot { width: 8px; height: 8px; border-radius: 50%; flex: none; }
.mb-plan strong { color: var(--ink); font-weight: 600; }
.mb-plan small { font-size: 12px; color: var(--mute); }
.mono-cell { font: 12px/1.4 ui-monospace, SFMono-Regular, Consolas, monospace; color: var(--ink-2); }
.note-cell { max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--mute); }
.kind-tag { color: #4338ca; background: #eef2ff; }
.tag-warn { color: #b45309; background: #fef3c7; }
.legend { display: flex; gap: 12px; font-size: 12px; color: var(--mute); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend i { width: 10px; height: 10px; border-radius: 3px; }
.lg-act { background: #10b981; }
.lg-est { background: repeating-linear-gradient(135deg, #6ee7b7 0 3px, #d1fae5 3px 6px); }
.trend-hint { margin: 10px 0 0; padding: 8px 12px; border-radius: 10px; background: #f8fafc; font-size: 12px; color: var(--mute); }
.md { margin-top: 14px; padding-top: 14px; border-top: 1px dashed var(--line); animation: md-in .25s ease; }
@keyframes md-in { from { opacity: 0; transform: translateY(4px) } }
.md-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
.md-title { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; font-size: 13px; }
.md-title span { font-size: 12px; color: var(--mute); }
.md-title em { font-style: normal; font-weight: 700; color: #047857; }
.link { border: 0; background: transparent; color: #4f46e5; font-size: 12px; padding: 0; }
.link:hover { text-decoration: underline; }
.md-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
.md-list li { --c: #000; display: grid; grid-template-columns: 30px minmax(140px, 1.4fr) auto minmax(80px, 1fr) minmax(90px, auto); align-items: center; gap: 12px; padding: 8px 10px; border-radius: 10px; cursor: pointer; transition: background .15s; }
.md-list li:hover { background: var(--bg); }
.md-logo { width: 30px; height: 30px; border-radius: 8px; display: grid; place-items: center; font-size: 11px; font-weight: 700; color: #fff; background: var(--c); }
.md-name { min-width: 0; display: flex; flex-direction: column; }
.md-name strong { font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.md-name small { font-size: 11px; color: var(--mute); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.md-tags { display: flex; gap: 4px; flex-wrap: wrap; justify-content: flex-end; }
.md-tag { padding: 1px 6px; border-radius: 4px; font-size: 11px; white-space: nowrap; }
.md-tag.done { color: #047857; background: #ecfdf5; }
.md-tag.kind { color: #0369a1; background: #e0f2fe; }
.md-tag.est { color: #065f46; background: repeating-linear-gradient(135deg, #d1fae5 0 4px, #ecfdf5 4px 8px); }
.md-tag.unpaid { color: #b45309; background: #fffbeb; }
.md-tag.warn { color: #b91c1c; background: #fef2f2; }
.lg-toggle { display: inline-flex; align-items: center; gap: 6px; border: 0; background: transparent; padding: 0; font-size: 12px; color: var(--mute); }
.lg-toggle:hover { color: var(--ink); }
.lg-toggle.off { text-decoration: line-through; opacity: .55; }
.md-bar { height: 6px; border-radius: 6px; background: #f1f3f8; overflow: hidden; }
.md-bar i { display: block; height: 100%; border-radius: 6px; background: linear-gradient(90deg, #34d399, #059669); }
.md-bar i.est { background: repeating-linear-gradient(135deg, #6ee7b7 0 4px, #d1fae5 4px 8px); }
.md-amt { text-align: right; font-size: 13px; white-space: nowrap; }
.md-empty { padding: 18px; text-align: center; font-size: 12px; color: #94a3b8; background: #fafbfd; border-radius: 10px; }
.md-more { margin-top: 6px; width: 100%; border: 0; padding: 6px; border-radius: 8px; background: var(--bg); color: var(--mute); font-size: 12px; }
@media (max-width: 720px) { .md-list li { grid-template-columns: 30px 1fr auto; } .md-tags, .md-bar { display: none; } }
.bar-col.future { opacity: .45; cursor: default; }
.proj { padding: 2px 8px; border-radius: 999px; font-size: 11px; color: var(--ink-2); background: var(--bg); }

.charge { margin: 0 -16px; padding: 10px 16px; display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; border-top: 1px solid var(--line); flex-wrap: wrap; }
.charge-actions { display: inline-flex; gap: 6px; margin-left: auto; }
.unpaid { margin-left: 6px; font-style: normal; padding: 1px 6px; border-radius: 4px; background: #fef3c7; color: #b45309; }
.plan-change { margin-top: 4px; padding: 14px 16px 2px; border-radius: 12px; background: #f5f3ff; border: 1px dashed #c4b5fd; }
.pc-title { font-size: 13px; color: #5b21b6; }
.pc-title s { color: #94a3b8; }
.plan-change p { margin: 6px 0 10px; font-size: 12px; color: #6b7280; }
.charge.done { background: #f0fdf4; color: #047857; }
.charge.todo { background: #fffbeb; color: #b45309; }
.charge.idle { background: #f8fafc; color: var(--mute); }

.acc-form h5 { margin: 6px 0 10px; padding-left: 8px; border-left: 3px solid #6366f1; font-size: 13px; color: var(--ink-2); }
.row { display: grid; gap: 0 16px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.row.two { grid-template-columns: 1fr 120px; }
.row :deep(.el-select), .row :deep(.el-input-number), .row :deep(.el-date-editor) { width: 100%; }
.dlg-foot { display: flex; align-items: center; gap: 8px; }
.grow { flex: 1; }
.charge-head { display: flex; flex-direction: column; gap: 2px; margin-bottom: 12px; padding: 10px 12px; border-radius: 10px; background: #f6f7fb; }
.charge-head span { font-size: 12px; color: #64748b; }

.title-focus { color: #4f46e5; font-weight: 600; }
.focus-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 14px; border-radius: 14px; background: #eef2ff; border: 1px solid #c7d2fe; font-size: 13px; }
.focus-tag { font-size: 12px; font-weight: 700; color: #4338ca; padding: 2px 8px; border-radius: 6px; background: #e0e7ff; }
.focus-pill { display: inline-flex; align-items: center; gap: 6px; border: 1px solid #a5b4fc; background: #fff; color: #1e1b4b; padding: 4px 10px; border-radius: 999px; font-size: 12px; transition: all .15s; }
.focus-pill:hover { border-color: #6366f1; background: #f5f3ff; }
.focus-pill em { font-style: normal; color: #64748b; }
.focus-pill b { font-weight: 600; }
.focus-pill i { font-style: normal; color: #94a3b8; font-size: 14px; line-height: 1; }
.focus-pill:hover i { color: #ef4444; }
.focus-clear { margin-left: auto; border: 1px solid #c7d2fe; background: #fff; color: #4338ca; padding: 4px 12px; border-radius: 8px; font-size: 12px; font-weight: 600; transition: all .15s; }
.focus-clear:hover { background: #4f46e5; border-color: #4f46e5; color: #fff; }
.focus-clear em { font-style: normal; opacity: .65; margin-left: 4px; font-size: 11px; }
.focus-summary { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; padding: 14px 18px; border-radius: 16px; background: linear-gradient(135deg, #f8fafc, #eef2ff); border: 1px solid #dbe4ff; }
.fs-item { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.fs-item span { font-size: 12px; color: var(--mute); }
.fs-item strong { font-size: 19px; font-weight: 700; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fs-item small { font-size: 11px; color: #64748b; }
.clickable-card { cursor: pointer; }
.clickable-card.focused { border-color: var(--c); box-shadow: 0 0 0 2px color-mix(in srgb, var(--c) 25%, transparent), 0 10px 24px rgba(15,23,42,.08); }
.clickable-card.dimmed { opacity: .48; }
.clickable-card.dimmed:hover { opacity: .88; }
.tag-focus { color: #fff; background: #4f46e5; }
.payers li.clickable-row { cursor: pointer; padding: 6px 8px; margin: -6px -8px; border-radius: 10px; transition: background .15s, opacity .15s, box-shadow .15s; }
.payers li.clickable-row:hover { background: var(--bg); }
.payers li.clickable-row.focused { background: #eef2ff; box-shadow: inset 0 0 0 1px #c7d2fe; }
.payers li.clickable-row.dimmed { opacity: .45; }
.payers li.clickable-row.dimmed:hover { opacity: .85; }

@media (max-width: 1100px) { .grid { grid-template-columns: minmax(0, 1fr); } .span-2 { grid-column: auto; } }
@media (max-width: 640px) { .row { grid-template-columns: minmax(0, 1fr); } .search { width: 100%; } .tiles { grid-template-columns: minmax(0, 1fr); } .focus-summary { grid-template-columns: minmax(0, 1fr); } }
</style>

<style>
.ai-account-dialog.el-dialog { display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; }
.ai-account-dialog > .el-dialog__header, .ai-account-dialog > .el-dialog__footer { flex-shrink: 0; }
.ai-account-dialog > .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; }
.ai-account-dialog > .el-dialog__footer { border-top: 1px solid var(--el-border-color-lighter); background: #fafbfd; }
</style>
