<template>
  <div class="ai-hub">
    <!-- 顶部总览 -->
    <section class="hero">
      <div class="hero-glow" aria-hidden="true"></div>
      <div class="hero-top">
        <div class="hero-title">
          <div class="views" role="tablist" aria-label="视图">
            <button type="button" role="tab" :aria-selected="view === 'usage'" :class="{ on: view === 'usage' }" @click="view = 'usage'"><i class="pulse"></i>用量分析</button>
            <button type="button" role="tab" :aria-selected="view === 'accounts'" :class="{ on: view === 'accounts' }" @click="view = 'accounts'">订阅账号与月费</button>
            <button type="button" role="tab" :aria-selected="view === 'apis'" :class="{ on: view === 'apis' }" @click="view = 'apis'">API 接口与用量</button>
            <button type="button" role="tab" :aria-selected="view === 'report'" :class="{ on: view === 'report' }" @click="view = 'report'">费用汇总</button>
          </div>
          <h1>{{ view === 'usage' ? 'AI 订阅与 Token 用量' : view === 'apis' ? 'LLM API 接口与月度用量' : view === 'report' ? 'AI 费用汇总报告' : 'AI 订阅账号与月费' }}</h1>
          <p v-if="view === 'report'">合并订阅账单（已扣除折算退款）与 API 用量费用，统计截至目前的累计支出、月均成本与各维度占比。</p>
          <p v-else-if="view === 'usage'">汇总各项目调用 LLM API 的 Token 与费用（数据来自「API 接口与用量」），按月追踪服务商、接口与项目分摊。</p>
          <p v-else-if="view === 'apis'">登记 OpenRouter、Vertex AI、官方 API 与中转站等接口，每月导入一次账单，按项目与模型统计费用、Token 和请求数。</p>
          <p v-else>登记每个订阅的登录账号、密码、验证方式、月费与付款人，按月记账统计订阅支出。</p>
        </div>
        <div class="hero-actions">
          <div v-if="view !== 'report'" class="month-nav" role="group" aria-label="统计月份切换">
            <button type="button" class="month-step" aria-label="上个月" title="上个月" @click="stepMonth(-1)">‹</button>
            <el-popover v-model:visible="monthPopOpen" trigger="click" placement="bottom-end" :width="268" popper-class="ai-month-popper" @show="pickerYear = Number(month.slice(0, 4))">
              <template #reference>
                <button type="button" class="month-trigger" :class="{ open: monthPopOpen }" aria-label="选择统计月份">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="18" rx="3" /><path d="M16 2v4M8 2v4M3 10h18" /></svg>
                  <span>{{ monthLabel }}</span>
                  <i class="caret" aria-hidden="true">▾</i>
                </button>
              </template>
              <div class="mp">
                <header class="mp-head">
                  <button type="button" class="mp-nav" aria-label="上一年" @click="pickerYear -= 1">‹</button>
                  <strong>{{ pickerYear }} 年</strong>
                  <button type="button" class="mp-nav" aria-label="下一年" :disabled="pickerYear >= maxYear" @click="pickerYear += 1">›</button>
                </header>
                <div class="mp-grid">
                  <button
                    v-for="m in 12"
                    :key="m"
                    type="button"
                    class="mp-cell"
                    :class="{
                      active: monthKey(pickerYear, m) === month,
                      today: monthKey(pickerYear, m) === nowMonth
                    }"
                    :disabled="monthKey(pickerYear, m) > maxMonth"
                    @click="selectMonth(monthKey(pickerYear, m))"
                  >
                    {{ m }}月
                  </button>
                </div>
                <footer v-if="month !== nowMonth" class="mp-foot">
                  <button type="button" class="mp-today" @click="selectMonth(nowMonth)">回到本月（{{ shortYearMonth(nowMonth) }}）</button>
                </footer>
              </div>
            </el-popover>
            <button type="button" class="month-step" aria-label="下个月" title="下个月" :disabled="month >= maxMonth" @click="stepMonth(1)">›</button>
          </div>
          <button v-if="month !== nowMonth && view !== 'report'" type="button" class="btn-today" @click="selectMonth(nowMonth)">本月</button>
          <div class="fx-bar" role="group" aria-label="显示币种与汇率">
            <div class="fx-seg">
              <button v-for="c in fxOptions" :key="c.value" type="button" :class="{ on: fx.displayCurrency.value === c.value }" @click="fx.setDisplayCurrency(c.value)">{{ c.label }}</button>
            </div>
            <el-popover v-model:visible="fxPopOpen" trigger="click" placement="bottom-end" :width="280" popper-class="ai-fx-popper" @show="openFxDraft">
              <template #reference>
                <button type="button" class="fx-tune" :title="`点击微调汇率（当前 1 USD = ${fx.rates.USD} CNY）`">
                  1 USD ≈ {{ fx.rates.USD }} CNY ⚙
                </button>
              </template>
              <div class="fx-pop">
                <header><strong>手动微调汇率（兑 CNY）</strong><span>实时生效并保存在本地</span></header>
                <div class="fx-rows">
                  <label v-for="c in FX_CURRENCIES" :key="c">
                    <span>1 {{ c }} =</span>
                    <el-input-number v-model="fxDraft[c]" size="small" :min="0.0001" :precision="4" :step="0.01" controls-position="right" />
                    <em>CNY</em>
                  </label>
                </div>
                <footer>
                  <button type="button" class="fx-reset" @click="resetFxDraft">恢复默认</button>
                  <button type="button" class="fx-apply" @click="applyFxDraft">应用</button>
                </footer>
              </div>
            </el-popover>
          </div>
          <button v-if="view === 'accounts'" type="button" class="btn-light" @click="accountsRef?.openEditor()">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
            新增账号
          </button>
          <button v-if="view === 'accounts'" type="button" class="btn-icon" aria-label="刷新" title="刷新" @click="accounts.loadAccounts()">↻</button>
          <button v-if="view === 'report'" type="button" class="btn-icon" aria-label="刷新" title="刷新" @click="reportStore.load()">↻</button>
          <button v-if="view === 'apis'" type="button" class="btn-light" @click="apisRef?.openEditor()">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
            登记接口
          </button>
          <button v-if="view === 'apis'" type="button" class="btn-icon" aria-label="刷新" title="刷新" @click="apis.load()">↻</button>
          <button v-if="view === 'usage'" type="button" class="btn-light" @click="view = 'apis'">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m0 0-4-4m4 4 4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" /></svg>
            导入 API 用量
          </button>
        </div>
      </div>

      <div v-if="view === 'report'" class="kpis">
        <div class="kpi kpi-main">
          <span class="kpi-label">截至 {{ shortYearMonth(nowMonth) }} · 累计费用（{{ rep.currency }}）</span>
          <strong class="money">{{ money(rep.lifetime, rep.currency) }}</strong>
          <span class="kpi-sub">{{ rep.first ? `自 ${rep.first} 起 ${rep.span} 个月` : '暂无费用记录' }}{{ rep.otherCurrencies.length ? ` · 另有 ${rep.otherCurrencies.map(o => money(o.amount, o.currency)).join(' + ')}` : '' }}</span>
        </div>
        <div class="kpi"><span class="kpi-label">月均成本</span><strong class="money-sm">{{ rep.avgMonthly == null ? '—' : money(rep.avgMonthly, rep.currency) }}</strong><span class="kpi-sub">累计 ÷ 月数（自首笔起）</span></div>
        <div class="kpi"><span class="kpi-label">近 3 个月月均</span><strong class="money-sm">{{ rep.last3Avg == null ? '—' : money(rep.last3Avg, rep.currency) }}</strong><span class="kpi-sub">不含本月</span></div>
        <div class="kpi"><span class="kpi-label">今年累计</span><strong class="money-sm">{{ money(rep.ytd, rep.currency) }}</strong><span class="kpi-sub">{{ nowMonth.slice(0, 4) }} 年 1 月起</span></div>
        <div class="kpi"><span class="kpi-label">年化预估</span><strong class="money-sm">{{ rep.annualized == null ? '—' : money(rep.annualized, rep.currency) }}</strong><span class="kpi-sub">近 3 个月月均 × 12</span></div>
      </div>
      <div v-else-if="view === 'apis'" class="kpis">
        <div class="kpi kpi-main">
          <span class="kpi-label">{{ monthLabel }} · API 费用</span>
          <strong class="money" :title="moneyList(apis.stats.value.cost)">{{ showMoney(apis.stats.value.cost) }}</strong>
          <span class="kpi-sub">{{ apis.stats.value.recorded }} / {{ apis.stats.value.endpoints }} 个使用中接口已录入本月</span>
        </div>
        <div class="kpi"><span class="kpi-label">Token</span><strong>{{ compact(apis.stats.value.tokens) }}</strong><span class="kpi-sub">输入 + 输出</span></div>
        <div class="kpi"><span class="kpi-label">请求数</span><strong>{{ compact(apis.stats.value.requests) }}</strong><span class="kpi-sub">未提供的不计</span></div>
        <div class="kpi"><span class="kpi-label">调用项目</span><strong>{{ apis.loaded.value ? apis.stats.value.projects : '—' }}</strong><span class="kpi-sub">按用量记录中的项目</span></div>
        <div class="kpi"><span class="kpi-label">预充值余额</span><strong class="money-sm" :title="prepaidBalanceRaw">{{ prepaidBalance }}</strong><span class="kpi-sub">{{ apis.stats.value.prepaid.length }} 个预充值接口</span></div>
      </div>
      <div v-else-if="view === 'accounts'" class="kpis">
        <div class="kpi kpi-main">
          <span class="kpi-label">{{ monthLabel }} · 已记账月费</span>
          <strong class="money" :title="moneyList(accounts.stats.value.actual)">{{ showMoney(accounts.stats.value.actual) }}</strong>
          <span class="kpi-sub">预估每月 {{ showMoney(accounts.stats.value.expected) }}</span>
        </div>
        <div class="kpi"><span class="kpi-label">使用中账号</span><strong>{{ accounts.loaded.value ? accounts.stats.value.active : '—' }}</strong><span class="kpi-sub">已停用 {{ accounts.stats.value.stopped }}</span></div>
        <div class="kpi"><span class="kpi-label">本月待记账</span><strong :class="{ warn: accounts.stats.value.pending }">{{ accounts.loaded.value ? accounts.stats.value.pending : '—' }}</strong><span class="kpi-sub">{{ accounts.stats.value.unpaid ? `另有 ${accounts.stats.value.unpaid} 笔账单未结` : '有月费但未登记订阅账单' }}</span></div>
        <div class="kpi"><span class="kpi-label">年付订阅</span><strong>{{ accounts.loaded.value ? accounts.stats.value.yearly : '—' }}</strong><span class="kpi-sub">月费按 12 个月折算</span></div>
        <div class="kpi"><span class="kpi-label">付款人</span><strong>{{ accounts.loaded.value ? accounts.stats.value.payers : '—' }}</strong><span class="kpi-sub">信用卡 / 账户归属人</span></div>
      </div>
      <div v-else class="kpis">
        <div class="kpi kpi-main">
          <span class="kpi-label">{{ monthLabel }} · {{ usageMetric === 'cost' ? 'API 费用' : '总 Token' }}<template v-if="usageFocused"> · {{ focusTitle }}</template></span>
          <strong v-if="usageMetric === 'cost'" class="money" :title="moneyList(monthCost)">{{ hasMonth ? showMoney(monthCost) : '—' }}</strong>
          <strong v-else :title="exact(summary.total)">{{ compact(summary.total) }}</strong>
          <span v-if="delta != null" class="delta" :class="delta >= 0 ? 'up' : 'down'">
            {{ delta >= 0 ? '▲' : '▼' }} {{ Math.abs(delta).toFixed(1) }}% <em>较上月</em>
          </span>
          <span v-else class="kpi-sub">{{ usageFocused && focusStats.monthCount ? `全期累计 ${usageMetric === 'cost' ? showMoney(focusStats.costs) : compact(focusStats.tokens)}` : '暂无上月对比' }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">输入 / 输出</span>
          <strong class="pair"><span :title="exact(summary.input)">{{ compact(summary.input) }}</span><em>/</em><span :title="exact(summary.output)">{{ compact(summary.output) }}</span></strong>
          <div class="split" :class="{ off: inputShare == null }"><i :style="{ width: (inputShare ?? 0) + '%' }"></i></div>
          <span class="kpi-sub">{{ inputShare == null ? '仅有总量或暂无数据' : `输入 ${inputShare.toFixed(0)}% · 输出 ${(100 - inputShare).toFixed(0)}%` }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">API 费用</span>
          <strong class="money-sm" :title="moneyList(monthCost)">{{ hasMonth ? showMoney(monthCost) : '—' }}</strong>
          <span class="kpi-sub">{{ hasMonth ? `${current.length} 条月度记录` : '本月暂无记录' }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">API 接口</span>
          <strong>{{ hasMonth ? stats.api : '—' }}</strong>
          <span class="kpi-sub">{{ hasMonth ? `官方 ${stats.official} · 中转 ${stats.relay}` : '本月暂无记录' }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">覆盖项目</span>
          <strong>{{ hasMonth ? stats.projects : '—' }}</strong>
          <span class="kpi-sub">{{ hasMonth && topProject ? `最高：${topProject}` : '按项目分摊用量' }}</span>
        </div>
      </div>
    </section>

    <OpenRouterStatement v-if="view === 'apis' && (!apisProvider || apisProvider === 'OpenRouter')" :store="apis" :display-currency="fx.displayCurrency.value" :fx-rates="fx.rates" @synced="onStatementSynced" />

    <!-- 服务商筛选 -->
    <nav v-if="view !== 'report'" class="chips" aria-label="服务商筛选">
      <button type="button" class="chip" :class="{ on: !provider }" @click="provider = ''">
        全部服务商<b>{{ view === 'usage' ? compact(monthTotalAll) : view === 'apis' ? apiChips.all || '' : accountChips.all || '' }}</b>
      </button>
      <button v-for="item in (view === 'accounts' ? providerChips : apiProviderChips)" :key="item.name" type="button" class="chip" :class="{ on: provider === item.name }" :style="{ '--c': providerColor(item.name) }" @click="provider = provider === item.name ? '' : item.name">
        <i class="dot"></i>{{ item.name }}
        <b v-if="view === 'usage' && item.total != null">{{ compact(item.total) }}</b>
        <b v-else-if="view === 'accounts' && accountChips[item.name]">{{ accountChips[item.name] }} 个</b>
        <b v-else-if="view === 'apis' && apiChips[item.name]">{{ apiChips[item.name] }} 个</b>
      </button>
    </nav>

    <AiReport v-if="view === 'report'" :store="reportStore" :now="nowMonth" :sync-tick="apis.version.value" @goto-apis="view = 'apis'" />
    <AiApis v-if="view === 'apis'" ref="apisRef" :store="apis" :month="apisMonth" :max-month="nowMonth" :provider="apisProvider" :display-currency="fx.displayCurrency.value" :fx-rates="fx.rates" @update:month="selectMonth" />

    <AiAccounts
      v-if="view === 'accounts'"
      ref="accountsRef"
      :store="accounts"
      :month="accountsMonth"
      :trend-end="accountsTrendEnd"
      :max-month="nowMonth"
      :provider="accountsProvider"
      :display-currency="fx.displayCurrency.value"
      :fx-rates="fx.rates"
      @update:month="selectAccountsMonth"
      @shift-window="shiftAccountsWindow"
    />

    <template v-if="view === 'usage'">
    <div v-if="usageFocused" class="focus-bar" role="region" aria-label="当前聚焦筛选">
      <span class="focus-tag">已聚焦</span>
      <button v-for="pill in focusPills" :key="pill.key" type="button" class="focus-pill" @click="focusOn(pill.key, pill.value)">
        <em>{{ pill.label }}</em><b>{{ pill.display }}</b><i aria-hidden="true">×</i>
      </button>
      <span v-if="autoMetricNotice" class="focus-hint">{{ autoMetricNotice }}</span>
      <button type="button" class="focus-clear" @click="clearUsageFocus">恢复全部视角 <em>Esc</em></button>
    </div>

    <section v-if="usageFocused && rows.length" class="focus-summary">
      <div class="fs-item">
        <span>全期累计费用</span>
        <strong :title="moneyList(focusStats.costs)">{{ focusStats.costs.length ? moneyList(focusStats.costs) : '—' }}</strong>
      </div>
      <div class="fs-item">
        <span>全期累计 Token</span>
        <strong :title="exact(focusStats.tokens)">{{ compact(focusStats.tokens) }}</strong>
      </div>
      <div class="fs-item">
        <span>活跃月份</span>
        <strong>{{ focusStats.monthCount ? `${focusStats.monthCount} 个月` : '0 个月' }}</strong>
        <small v-if="focusStats.first">{{ focusStats.first }} ~ {{ focusStats.last }}</small>
      </div>
      <div class="fs-item">
        <span>{{ usageMetric === 'cost' ? '月均费用' : '月均 Token' }}</span>
        <strong>{{ usageMetric === 'cost' ? (focusStats.avgCosts.length ? moneyList(focusStats.avgCosts) : '—') : compact(focusStats.avgTokens) }}</strong>
      </div>
      <div class="fs-item">
        <span>累计请求</span>
        <strong>{{ compact(focusStats.requests) }}</strong>
        <small>{{ focusedAll.length }} 条月度记录</small>
      </div>
    </section>

    <div v-if="hasMonth && usageMetric === 'token' && (summary.missing || partialSplit)" class="banner warn">
      <span v-if="summary.missing">有 {{ summary.missing }} 条记录未提供 Token（只有费用），Token 统计仅包含已知部分；可切换至「按费用」查看完整支出。</span>
      <span v-if="partialSplit">部分记录只有总量，输入 / 输出无法完整拆分。</span>
    </div>

    <!-- 完全没有数据：引导 -->
    <section v-if="!rows.length" class="onboard">
      <div class="onboard-art" aria-hidden="true">
        <span v-for="(p, i) in providers" :key="p" class="orb" :style="{ '--c': providerColor(p), '--i': i }">{{ initials(p) }}</span>
      </div>
      <h2>{{ apis.loading.value ? '正在读取…' : '还没有 API 用量数据' }}</h2>
      <p>先在「API 接口与用量」登记 OpenRouter、Vertex 等接口，再每月导入一次账单，这里会自动生成趋势、服务商占比、接口清单和项目排行。</p>
      <ol class="steps">
        <li><b>1</b><span>登记接口：一个 Key / GCP 项目 / 中转账号一条</span></li>
        <li><b>2</b><span>每月导入 CSV 或从 Excel 粘贴用量</span></li>
        <li><b>3</b><span>切换月份、服务商查看分析结果</span></li>
      </ol>
      <div class="onboard-actions">
        <button type="button" class="btn-dark" @click="view = 'apis'">前往登记接口</button>
      </div>
    </section>

    <template v-else>
      <div class="grid">
        <!-- 趋势 -->
        <section class="card span-2">
          <header class="card-head">
            <div>
              <h3>{{ usageMetric === 'cost' ? '费用趋势' : 'Token 趋势' }}（{{ trendRangeLabel }}）<span v-if="usageFocused" class="title-focus">· {{ focusTitle }}</span></h3>
              <p>点击柱形切换查看月份，点击下方卡片/排行可单独聚焦该项{{ usageMetric === 'token' && trend.some(p => p.missing) ? '，* 表示该月 Token 未报全' : '' }}</p>
            </div>
            <div class="trend-tools">
              <div class="seg seg-sm" role="tablist" aria-label="统计指标">
                <button type="button" role="tab" :aria-selected="usageMetric === 'token'" :class="{ on: usageMetric === 'token' }" @click="setUsageMetric('token')">Token</button>
                <button type="button" role="tab" :aria-selected="usageMetric === 'cost'" :class="{ on: usageMetric === 'cost' }" @click="setUsageMetric('cost')">费用</button>
              </div>
              <div v-if="usageMetric === 'token'" class="legend"><span><i class="lg-in"></i>输入</span><span><i class="lg-out"></i>输出</span><span><i class="lg-total"></i>仅总量</span></div>
              <div v-else class="legend"><span><i class="lg-cost"></i>月度费用（{{ chartCurrency }}）</span></div>
              <div class="win-nav" aria-label="趋势窗口翻页">
                <button type="button" title="更早 6 个月" @click="shiftUsageWindow(-6)">‹</button>
                <button type="button" title="更近 6 个月" :disabled="usageTrendEnd >= maxUsageMonth" @click="shiftUsageWindow(6)">›</button>
              </div>
            </div>
          </header>
          <div class="bars">
            <button v-for="p in trend" :key="p.month" type="button" class="bar-col" :class="{ active: p.month === usageMonth }" @click="usageMonth = p.month">
              <span class="bar-value">{{ fmtTrendValue(p) }}</span>
              <span class="bar-track">
                <span v-if="usageMetric === 'cost'" class="bar cost-bar" :style="{ height: barHeight(p.costVal) }"></span>
                <span v-else class="bar" :class="{ solo: p.input == null }" :style="{ height: barHeight(p.total) }">
                  <i v-if="p.input != null && p.total" class="bar-out" :style="{ height: (100 * p.output / p.total) + '%' }"></i>
                </span>
              </span>
              <span class="bar-label">{{ shortMonth(p.month) }}</span>
            </button>
          </div>
        </section>

        <!-- 服务商占比 -->
        <section class="card">
          <header class="card-head"><div><h3>服务商占比</h3><p>{{ monthLabel }} · 点击服务商聚焦 / 取消</p></div></header>
          <div v-if="providerGroups.length && donutTotal" class="donut-wrap">
            <div class="donut" :style="{ background: donutBg }">
              <div class="donut-hole"><b>{{ fmtMetric(donutTotal) }}</b><span>{{ usageMetric === 'cost' ? chartCurrency : 'Token' }}</span></div>
            </div>
            <ul class="donut-legend">
              <li
                v-for="g in providerGroups"
                :key="g.key"
                class="clickable-row"
                :class="{ focused: usageFocus.provider === g.key, dimmed: usageFocus.provider && usageFocus.provider !== g.key }"
                :style="{ '--c': providerColor(g.key) }"
                @click="focusOn('provider', g.key)"
              >
                <i></i><span>{{ g.key }}</span><b>{{ fmtMetric(g.metricVal) }}</b><em>{{ pct(g.metricVal, donutTotal) }}</em>
              </li>
            </ul>
          </div>
          <div v-else class="mini-empty">本月暂无可统计的{{ usageMetric === 'cost' ? '费用' : '用量' }}</div>
        </section>

        <!-- 资源清单 -->
        <section class="card span-2">
          <header class="card-head">
            <div><h3>套餐与接口</h3><p>共 {{ resources.length }} 项 · 点击卡片单独查看该接口各月趋势与累计</p></div>
            <div class="seg" role="tablist" aria-label="资源类型">
              <button v-for="t in typeTabs" :key="t.value" type="button" role="tab" :aria-selected="type === t.value" :class="{ on: type === t.value }" @click="type = t.value">{{ t.label }}<span>{{ t.count }}</span></button>
            </div>
          </header>
          <div v-if="resources.length" class="tiles">
            <article
              v-for="g in resources"
              :key="g.key"
              class="tile clickable-card"
              :class="{ focused: usageFocus.resource === g.key, dimmed: usageFocus.resource && usageFocus.resource !== g.key }"
              :style="{ '--c': providerColor(g.source.provider) }"
              tabindex="0"
              role="button"
              :aria-pressed="usageFocus.resource === g.key"
              @click="focusOn('resource', g.key)"
              @keydown.enter.prevent="focusOn('resource', g.key)"
              @keydown.space.prevent="focusOn('resource', g.key)"
            >
              <header>
                <span class="logo">{{ initials(g.source.provider) }}</span>
                <div class="tile-name"><strong :title="g.source.name">{{ g.source.name }}</strong><small>{{ g.source.provider }}</small></div>
                <span v-if="usageFocus.resource === g.key" class="tag tag-focus">已聚焦</span>
                <span v-else class="tag" :class="g.source.type === 'API' ? 'tag-api' : 'tag-sub'">{{ g.source.type === 'API' ? 'API' : '订阅' }}</span>
              </header>
              <div class="tile-num">
                <template v-if="usageMetric === 'cost'">
                  <b :title="moneyList(g.cost)">{{ g.cost.length ? showMoney(g.cost) : '—' }}</b>
                  <em v-if="g.metricVal != null && resourceTotal">{{ pct(g.metricVal, resourceTotal) }}</em>
                </template>
                <template v-else>
                  <b :title="exact(g.total)">{{ compact(g.total) }}</b><span>Token</span>
                  <em v-if="g.total != null && resourceTotal">{{ pct(g.total, resourceTotal) }}</em>
                </template>
              </div>
              <div class="meter"><i :style="{ width: share(g.metricVal, resourcePeak) }"></i></div>
              <div v-if="usageMetric === 'cost' ? (g.total != null || g.requests != null) : g.cost.length" class="tile-cost">
                <template v-if="usageMetric === 'cost'">
                  <span v-if="g.total != null">Token <b>{{ compact(g.total) }}</b></span>
                  <span v-if="g.requests != null">{{ g.total != null ? ' · ' : '' }}请求 <b>{{ compact(g.requests) }}</b></span>
                </template>
                <template v-else>
                  费用 <b :title="moneyList(g.cost)">{{ showMoney(g.cost) }}</b><span v-if="g.requests != null"> · 请求 {{ compact(g.requests) }}</span>
                </template>
              </div>
              <div class="tile-foot">
                <span class="channel" :class="isOfficial(g.source.channel) ? 'official' : 'relay'">{{ isOfficial(g.source.channel) ? '官方' : '中转' }}<template v-if="!isOfficial(g.source.channel)"> · {{ g.source.channel }}</template></span>
                <span v-for="p in g.projectList" :key="p" class="proj">{{ p }}</span>
              </div>
              <small v-if="g.missing && usageMetric === 'token'" class="tile-warn">{{ g.missing }} 条记录用量待补全</small>
            </article>
          </div>
          <div v-else class="mini-empty">{{ hasMonth ? '该类型下暂无记录' : '本月暂无记录，可切换月份查看' }}</div>
        </section>

        <!-- 项目排行 + 渠道 -->
        <section class="card">
          <header class="card-head"><div><h3>项目用量排行</h3><p>点击项目可单独聚焦 · 按{{ usageMetric === 'cost' ? '费用' : 'Token' }}统计</p></div></header>
          <ol v-if="projectGroups.length" class="rank">
            <li
              v-for="(g, i) in projectGroups"
              :key="g.key"
              class="clickable-row"
              :class="{ focused: usageFocus.project === g.key, dimmed: usageFocus.project && usageFocus.project !== g.key }"
              @click="focusOn('project', g.key)"
            >
              <span class="rank-no" :class="'r' + (i + 1)">{{ i + 1 }}</span>
              <div class="rank-body">
                <div class="rank-line"><strong>{{ g.key || '未分配' }}</strong><b>{{ fmtMetric(g.metricVal) }}</b></div>
                <div class="rank-bar"><i :style="{ width: share(g.metricVal, projectPeak) }"></i></div>
                <small>{{ g.resourceCount }} 个接口<template v-if="g.metricVal != null && projectTotal"> · 占 {{ pct(g.metricVal, projectTotal) }}</template><template v-if="usageMetric === 'token' && g.cost.length"> · {{ showMoney(g.cost) }}</template><template v-else-if="usageMetric === 'cost' && g.total != null"> · {{ compact(g.total) }} Token</template></small>
              </div>
            </li>
          </ol>
          <div v-else class="mini-empty">本月暂无项目数据</div>

          <div v-if="channelGroups.length" class="channels">
            <h4>渠道分布 <small>点击可筛选</small></h4>
            <div class="channel-bar">
              <i v-for="g in channelGroups" :key="g.key" :class="[isOfficial(g.key) ? 'official' : 'relay', { dimmed: usageFocus.channel && usageFocus.channel !== g.key }]" :style="{ flexGrow: g.metricVal || 0 }" :title="`${g.key}：${fmtMetric(g.metricVal)}`" @click="focusOn('channel', g.key)"></i>
            </div>
            <ul>
              <li
                v-for="g in channelGroups"
                :key="g.key"
                class="clickable-row"
                :class="{ focused: usageFocus.channel === g.key, dimmed: usageFocus.channel && usageFocus.channel !== g.key }"
                @click="focusOn('channel', g.key)"
              >
                <i :class="isOfficial(g.key) ? 'official' : 'relay'"></i>{{ g.key }}<b>{{ fmtMetric(g.metricVal) }}</b>
              </li>
            </ul>
          </div>
        </section>
      </div>
    </template>

    </template>

    <p v-if="view === 'report'" class="foot">按香港时间（UTC+8）自然月统计 · 不含未来月份 · {{ fx.displayCurrency.value ? `已按设定汇率折算为 ${fx.displayCurrency.value}` : '不同币种分别统计，可在右上角切换 CNY 折算' }}</p>
    <p v-else-if="view === 'usage'" class="foot">按香港时间（UTC+8）自然月统计 · 数据来自企业数据库中的 API 月度用量 · 不同币种分别汇总</p>
    <p v-else-if="view === 'apis'" class="foot">用量按「月份 × 项目 × 模型」保存在企业数据库 · 不保存完整 API Key · 时间戳按香港时间归入月份</p>
    <p v-else class="foot">账号与月费保存在企业数据库 · 仅开发／IT 部与系统管理员可见 · 密码按需读取，不随列表下发 · 不同币种分别汇总</p>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { businessDateTimeInputValue } from '@/utils/dateTime'
import { DEFAULT_FX_RATES, FX_CURRENCIES, applyFocus, breakdown, compact, convertAmount, convertedMoneyList, focusSummary, hasFocus, isOfficial, money, moneyList, providerColor, providers, shiftMonth, sumByCurrency, sumMetric, summarize, syncTrendWindow, toggleFocus } from './aiUsage'
import { useAiAccounts } from './aiAccounts'
import { useAiApis } from './aiApis'
import { useAiReport } from './aiReportStore'
import { useAiFx } from './aiFx'
import AiAccounts from './AiAccounts.vue'
import AiApis from './AiApis.vue'
import OpenRouterStatement from './OpenRouterStatement.vue'
import AiReport from './AiReport.vue'

const thisMonth = () => businessDateTimeInputValue().slice(0, 7)
const nowMonth = thisMonth()
// 两个视图各自维护月份、趋势窗口终点和服务商筛选，避免切换 Tab 时互相串扰。
const usageMonth = ref(nowMonth)
const usageTrendEnd = ref(nowMonth)
const usageFocus = reactive({ provider: '', resource: '', project: '', channel: '' })
const usageMetric = ref('token')
const autoMetric = ref(false)
const autoMetricNotice = ref('')
const usageProvider = computed({
  get: () => usageFocus.provider,
  set: v => { usageFocus.provider = v || '' }
})
const accountsMonth = ref(nowMonth)
const accountsTrendEnd = ref(nowMonth)
const accountsProvider = ref('')
const apisMonth = ref(nowMonth)
const apisProvider = ref('')
const monthPopOpen = ref(false)
const pickerYear = ref(Number(nowMonth.slice(0, 4)))

const type = ref('all')
const VIEW_KEY = 'xinshi.aiUsage.view'
const view = ref(['accounts', 'apis', 'report'].includes(localStorage.getItem(VIEW_KEY)) ? localStorage.getItem(VIEW_KEY) : 'usage')
const accountsRef = ref()
const apisRef = ref()
const fx = useAiFx()
const fxOptions = [{ value: '', label: '原币' }, { value: 'CNY', label: 'CNY' }, { value: 'USD', label: 'USD' }]
const fxPopOpen = ref(false)
const fxDraft = reactive({ ...DEFAULT_FX_RATES })
function openFxDraft() { Object.assign(fxDraft, fx.rates) }
function resetFxDraft() { Object.assign(fxDraft, DEFAULT_FX_RATES); fx.resetRates() }
function applyFxDraft() { fx.updateRates(fxDraft); fxPopOpen.value = false }
const showMoney = list => convertedMoneyList(list, fx.displayCurrency.value, fx.rates)

const accounts = useAiAccounts(accountsMonth, accountsTrendEnd)
const apis = useAiApis(apisMonth)
const reportStore = useAiReport(accounts, apis, nowMonth, fx)
const rep = computed(() => reportStore.report.value)
// 「用量分析」读取数据库中的 API 月度用量。
const rows = computed(() => apis.analysisRows.value)

const maxUsageMonth = computed(() => rows.value.reduce((latest, row) => row.month > latest ? row.month : latest, nowMonth))
const maxMonth = computed(() => view.value === 'usage' ? maxUsageMonth.value : nowMonth)
const maxYear = computed(() => Number(maxMonth.value.slice(0, 4)))

const month = computed({
  get: () => view.value === 'usage' ? usageMonth.value : view.value === 'apis' ? apisMonth.value : accountsMonth.value,
  set: value => selectMonth(value)
})
const provider = computed({
  get: () => view.value === 'usage' ? usageProvider.value : view.value === 'apis' ? apisProvider.value : accountsProvider.value,
  set: value => {
    if (view.value === 'usage') usageProvider.value = value
    else if (view.value === 'apis') apisProvider.value = value
    else accountsProvider.value = value
  }
})

const monthKey = (year, m) => `${year}-${String(m).padStart(2, '0')}`
const shortYearMonth = m => `${m.slice(0, 4)}年${Number(m.slice(5))}月`

function selectUsageMonth(target) {
  const capped = target > maxUsageMonth.value ? maxUsageMonth.value : target
  usageMonth.value = capped
  usageTrendEnd.value = syncTrendWindow(capped, usageTrendEnd.value, maxUsageMonth.value)
}
function selectAccountsMonth(target) {
  const capped = target > nowMonth ? nowMonth : target
  accountsMonth.value = capped
  accountsTrendEnd.value = syncTrendWindow(capped, accountsTrendEnd.value, nowMonth)
}
function selectMonth(target) {
  if (!target) return
  if (view.value === 'usage') selectUsageMonth(target)
  else if (view.value === 'apis') apisMonth.value = target > nowMonth ? nowMonth : target
  else selectAccountsMonth(target)
  monthPopOpen.value = false
}
function stepMonth(offset) {
  const next = shiftMonth(month.value, offset)
  if (offset > 0 && next > maxMonth.value) return
  selectMonth(next)
}
function shiftUsageWindow(offset) {
  const next = shiftMonth(usageTrendEnd.value, offset)
  usageTrendEnd.value = next > maxUsageMonth.value ? maxUsageMonth.value : next
}
function shiftAccountsWindow(offset) {
  const next = shiftMonth(accountsTrendEnd.value, offset)
  accountsTrendEnd.value = next > nowMonth ? nowMonth : next
}

watch(view, value => {
  localStorage.setItem(VIEW_KEY, value)
  monthPopOpen.value = false
  if (value === 'accounts' && !accounts.loaded.value && !accounts.loading.value) accounts.loadAccounts()
  if (value === 'report' && !reportStore.loading.value) reportStore.load()
  if (value !== 'accounts' && !apis.loaded.value && !apis.loading.value) apis.load()
}, { immediate: true })
const apiChips = computed(() => {
  const counts = { all: apis.cards.value.filter(e => e.status === '使用中').length }
  for (const e of apis.cards.value) if (e.status === '使用中') counts[e.provider] = (counts[e.provider] || 0) + 1
  return counts
})
const apiProviderChips = computed(() => {
  const names = [...new Set([...apis.cards.value.map(e => e.provider), ...rows.value.map(r => r.provider)])]
  return names.map(name => ({ name, total: summarize(monthAll.value.filter(r => r.provider === name)).total }))
})
const prepaidBalanceRaw = computed(() => moneyList(sumByCurrency(apis.stats.value.prepaid.flatMap(e => e.balance || []))))
const prepaidBalance = computed(() => showMoney(sumByCurrency(apis.stats.value.prepaid.flatMap(e => e.balance || []))))
const monthCost = computed(() => sumByCurrency(current.value.filter(r => r.cost != null), r => r.cost))
function onStatementSynced(latestMonth) {
  const target = latestMonth && latestMonth <= nowMonth ? latestMonth : nowMonth
  if (!apis.monthUsage.value.length) apisMonth.value = target
  if (!rows.value.some(r => r.month === usageMonth.value)) {
    usageMonth.value = target
    usageTrendEnd.value = target
  }
}
// 有数据后把用量分析定位到最近有记录的月份。
watch(() => apis.loaded.value, ok => {
  if (!ok || !rows.value.length || rows.value.some(r => r.month === usageMonth.value)) return
  const latest = rows.value.reduce((acc, r) => r.month > acc ? r.month : acc, '')
  if (latest && latest <= nowMonth) { usageMonth.value = latest; usageTrendEnd.value = latest }
})
const accountChips = computed(() => {
  const counts = { all: accounts.accounts.value.filter(a => a.status === '使用中').length }
  for (const a of accounts.accounts.value) if (a.status === '使用中') counts[a.provider] = (counts[a.provider] || 0) + 1
  return counts
})

const exact = v => v == null ? '未提供' : v.toLocaleString('zh-CN') + ' Token'
const pct = (v, base) => base ? (100 * (v || 0) / base).toFixed(1) + '%' : '—'
const share = (v, base) => base ? Math.max(2, 100 * (v || 0) / base) + '%' : '0%'
const initials = name => name.split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase()
const shortMonth = m => { const [y, mm] = m.split('-'); return mm === '01' ? `${y.slice(2)}年1月` : `${Number(mm)}月` }
const monthLabel = computed(() => { const [y, m] = month.value.split('-'); return `${y} 年 ${Number(m)} 月` })

const FOCUS_LABELS = { provider: '服务商', resource: '套餐/接口', project: '项目', channel: '渠道' }
const usageFocused = computed(() => hasFocus(usageFocus))
const resourceNameMap = computed(() => {
  const map = new Map()
  for (const r of rows.value) if (r.resource && r.name && !map.has(r.resource)) map.set(r.resource, r.name)
  return map
})
const focusPills = computed(() => Object.entries(FOCUS_LABELS)
  .filter(([k]) => usageFocus[k])
  .map(([key, label]) => {
    const value = usageFocus[key]
    const display = key === 'resource' ? (resourceNameMap.value.get(value) || value) : value
    return { key, label, value, display }
  }))
const focusTitle = computed(() => focusPills.value.map(p => p.display).join(' · '))
const chartCurrency = computed(() => fx.displayCurrency.value || 'USD')

function focusOn(key, value) {
  const next = toggleFocus(usageFocus, key, value)
  Object.assign(usageFocus, next)
}
function clearUsageFocus() {
  Object.assign(usageFocus, { provider: '', resource: '', project: '', channel: '' })
  if (autoMetric.value) {
    usageMetric.value = 'token'
    autoMetric.value = false
    autoMetricNotice.value = ''
  }
}
function setUsageMetric(m) {
  usageMetric.value = m
  autoMetric.value = false
  autoMetricNotice.value = ''
}
function onUsageKeydown(e) {
  if (e.key === 'Escape' && view.value === 'usage' && usageFocused.value) clearUsageFocus()
}
onMounted(() => window.addEventListener('keydown', onUsageKeydown))
onUnmounted(() => window.removeEventListener('keydown', onUsageKeydown))

const focusedAll = computed(() => applyFocus(rows.value, usageFocus))
const monthAll = computed(() => rows.value.filter(r => r.month === usageMonth.value))
const current = computed(() => focusedAll.value.filter(r => r.month === usageMonth.value))
const hasMonth = computed(() => current.value.length > 0)
const summary = computed(() => summarize(current.value))
const focusStats = computed(() => focusSummary(focusedAll.value, { currency: fx.displayCurrency.value, rates: fx.rates }))
const monthTotalAll = computed(() => summarize(monthAll.value).total)
const partialSplit = computed(() => summary.value.total != null && summary.value.input == null)

// 聚焦对象没有 Token（如 BYOK）但有费用时，自动切换到按费用统计；清除聚焦时恢复。
watch([focusedAll, usageFocused], ([list, focused]) => {
  if (focused && list.length && list.every(r => r.total == null) && list.some(r => r.cost != null)) {
    if (usageMetric.value === 'token') {
      usageMetric.value = 'cost'
      autoMetric.value = true
      autoMetricNotice.value = '所选对象未记录 Token（如 BYOK），已自动切换为按费用统计'
    }
  } else if (!focused && autoMetric.value) {
    usageMetric.value = 'token'
    autoMetric.value = false
    autoMetricNotice.value = ''
  } else if (focused && list.some(r => r.total != null) && autoMetric.value) {
    usageMetric.value = 'token'
    autoMetric.value = false
    autoMetricNotice.value = ''
  }
})

const delta = computed(() => {
  const prevRows = focusedAll.value.filter(r => r.month === shiftMonth(usageMonth.value, -1))
  if (usageMetric.value === 'cost') {
    const prev = sumMetric(prevRows, 'cost', chartCurrency.value, fx.rates)
    const cur = sumMetric(current.value, 'cost', chartCurrency.value, fx.rates)
    return prev && cur != null ? 100 * (cur - prev) / prev : null
  }
  const prev = summarize(prevRows).total
  return prev && summary.value.total != null ? 100 * (summary.value.total - prev) / prev : null
})
const inputShare = computed(() => {
  const { input, total } = summary.value
  return input != null && total ? 100 * input / total : null
})

const stats = computed(() => {
  const list = current.value
  const uniq = (items, fn) => new Set(items.map(fn)).size
  const sub = list.filter(r => r.type === '订阅'), api = list.filter(r => r.type === 'API')
  return {
    sub: uniq(sub, r => r.resource), subProviders: uniq(sub, r => r.provider),
    api: uniq(api, r => r.resource),
    official: uniq(api.filter(r => isOfficial(r.channel)), r => r.resource),
    relay: uniq(api.filter(r => !isOfficial(r.channel)), r => r.resource),
    projects: uniq(list, r => r.project || '未分配')
  }
})

const providerChips = computed(() => {
  const names = [...new Set([...providers, ...rows.value.map(r => r.provider), ...accounts.accounts.value.map(a => a.provider)])]
  return names.map(name => ({ name, total: summarize(monthAll.value.filter(r => r.provider === name)).total }))
})

const trend = computed(() => Array.from({ length: 6 }, (_, i) => {
  const key = shiftMonth(usageTrendEnd.value, i - 5)
  const list = focusedAll.value.filter(r => r.month === key)
  return {
    month: key,
    ...summarize(list),
    costVal: sumMetric(list, 'cost', chartCurrency.value, fx.rates)
  }
}))
const trendRangeLabel = computed(() => `${shiftMonth(usageTrendEnd.value, -5)} ~ ${usageTrendEnd.value}`)
const peak = computed(() => Math.max(0, ...trend.value.map(p => (usageMetric.value === 'cost' ? p.costVal : p.total) ?? 0)))
const barHeight = v => (v == null || !peak.value) ? '0%' : Math.max(3, 100 * v / peak.value) + '%'
const fmtMetric = v => usageMetric.value === 'cost' ? (v == null ? '—' : money(v, chartCurrency.value)) : compact(v)
const fmtTrendValue = p => usageMetric.value === 'cost'
  ? (p.costVal == null ? '—' : money(p.costVal, chartCurrency.value))
  : `${p.total == null ? '—' : compact(p.total)}${p.missing ? '*' : ''}`

function enrichGroups(list) {
  const isCost = usageMetric.value === 'cost'
  const cur = chartCurrency.value
  return list.map(g => {
    const costVal = g.cost.length
      ? Math.round(g.cost.reduce((n, c) => n + convertAmount(c.amount, c.currency, cur, fx.rates), 0) * 100) / 100
      : null
    return { ...g, costVal, metricVal: isCost ? costVal : g.total }
  }).sort((a, b) => (b.metricVal ?? -1) - (a.metricVal ?? -1))
}

const providerGroups = computed(() => enrichGroups(breakdown(applyFocus(monthAll.value, usageFocus, ['provider']), 'provider')).filter(g => g.metricVal))
const donutTotal = computed(() => providerGroups.value.reduce((n, g) => n + (g.metricVal || 0), 0))
const donutBg = computed(() => {
  let acc = 0
  const total = donutTotal.value || 1
  const stops = providerGroups.value.map(g => {
    const start = acc; acc += 100 * g.metricVal / total
    return `${providerColor(g.key)} ${start}% ${acc}%`
  })
  return `conic-gradient(${stops.join(', ')})`
})

const allResources = computed(() => enrichGroups(breakdown(applyFocus(monthAll.value, usageFocus, ['resource']), 'resource')))
const typeTabs = computed(() => [
  { value: 'all', label: '全部', count: allResources.value.length },
  { value: '订阅', label: '订阅', count: allResources.value.filter(g => g.source.type === '订阅').length },
  { value: 'API', label: 'API', count: allResources.value.filter(g => g.source.type === 'API').length }
])
const resources = computed(() => allResources.value.filter(g => type.value === 'all' || g.source.type === type.value))
const resourcePeak = computed(() => Math.max(0, ...resources.value.map(g => g.metricVal ?? 0)))
const resourceTotal = computed(() => resources.value.reduce((n, g) => n + (g.metricVal || 0), 0))
const projectGroups = computed(() => enrichGroups(breakdown(applyFocus(monthAll.value, usageFocus, ['project']), 'project')))
const projectPeak = computed(() => Math.max(0, ...projectGroups.value.map(g => g.metricVal ?? 0)))
const projectTotal = computed(() => projectGroups.value.reduce((n, g) => n + (g.metricVal || 0), 0))
const topProject = computed(() => projectGroups.value[0]?.metricVal ? (projectGroups.value[0].key || '未分配') : '')
const channelGroups = computed(() => enrichGroups(breakdown(applyFocus(monthAll.value, usageFocus, ['channel']), 'channel')).filter(g => g.metricVal))
</script>

<style scoped>
.ai-hub {
  --ink: #0b1020; --ink-2: #334155; --mute: #64748b; --line: #e7eaf0; --bg: #f6f7fb;
  --in: #6366f1; --out: #22d3ee;
  display: flex; flex-direction: column; gap: 16px; min-width: 0;
  color: var(--ink); font-variant-numeric: tabular-nums;
}
button { font: inherit; cursor: pointer; }
h1, h2, h3, h4, p { margin: 0; }

/* hero */
.hero { position: relative; overflow: hidden; border-radius: 20px; padding: 28px 28px 22px; color: #e2e8f0;
  background: radial-gradient(120% 140% at 0% 0%, #1e1b4b 0%, #0b1020 55%, #05070f 100%); }
.hero-glow { position: absolute; inset: -40% -10% auto auto; width: 620px; height: 420px; pointer-events: none;
  background: radial-gradient(closest-side, rgba(99,102,241,.45), transparent 70%), radial-gradient(closest-side at 70% 60%, rgba(34,211,238,.28), transparent 70%); filter: blur(10px); }
.hero-top { position: relative; display: flex; justify-content: space-between; gap: 24px; flex-wrap: wrap; }
.views { display: inline-flex; gap: 4px; padding: 4px; border-radius: 999px; background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.1); }
.views button { display: inline-flex; align-items: center; gap: 8px; border: 0; padding: 6px 14px; border-radius: 999px; background: transparent; color: #94a3b8; font-size: 13px; }
.views button:hover { color: #e2e8f0; }
.views button.on { color: #fff; background: rgba(99,102,241,.35); box-shadow: inset 0 0 0 1px rgba(165,180,252,.4); }
.views button:not(.on) .pulse { display: none; }
.kpi strong.money { font-size: 30px; }
.kpi strong.money-sm { font-size: 22px; }
.tile-cost { font-size: 12px; color: var(--mute); }
.tile-cost b { color: var(--ink); }
.kpi strong.warn { color: #fcd34d; }
.eyebrow { display: inline-flex; align-items: center; gap: 8px; padding: 4px 10px; border-radius: 999px; font-size: 12px; letter-spacing: .08em;
  color: #c7d2fe; background: rgba(99,102,241,.16); border: 1px solid rgba(129,140,248,.3); }
.pulse { width: 6px; height: 6px; border-radius: 50%; background: #22d3ee; box-shadow: 0 0 0 0 rgba(34,211,238,.6); animation: pulse 2s infinite; }
@keyframes pulse { 70% { box-shadow: 0 0 0 8px rgba(34,211,238,0) } 100% { box-shadow: 0 0 0 0 rgba(34,211,238,0) } }
.hero-title h1 { margin-top: 12px; font-size: 28px; font-weight: 700; letter-spacing: -.01em; color: #fff; }
.hero-title p { margin-top: 6px; font-size: 14px; color: #94a3b8; }
.hero-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.month-nav { display: inline-flex; align-items: center; height: 40px; padding: 3px; border-radius: 12px; background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.15); backdrop-filter: blur(8px); }
.month-step { width: 32px; height: 32px; border: 0; border-radius: 9px; background: transparent; color: #cbd5e1; font-size: 18px; line-height: 1; display: grid; place-items: center; transition: background .15s, color .15s; }
.month-step:hover:not(:disabled) { color: #fff; background: rgba(255,255,255,.12); }
.month-step:disabled { opacity: .3; cursor: not-allowed; }
.month-trigger { display: inline-flex; align-items: center; gap: 8px; height: 32px; padding: 0 12px; border: 0; border-radius: 9px; background: transparent; color: #fff; font-size: 14px; font-weight: 600; letter-spacing: .01em; transition: background .15s; }
.month-trigger:hover, .month-trigger.open { background: rgba(255,255,255,.12); }
.month-trigger svg { width: 15px; height: 15px; fill: none; stroke: #a5b4fc; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.month-trigger .caret { font-style: normal; font-size: 11px; color: #94a3b8; margin-left: -2px; transition: transform .15s; }
.month-trigger.open .caret { transform: rotate(180deg); color: #fff; }
.btn-today { height: 40px; padding: 0 14px; border-radius: 12px; border: 1px solid rgba(165,180,252,.4); background: rgba(99,102,241,.22); color: #e0e7ff; font-size: 13px; font-weight: 600; transition: background .15s, color .15s; }
.btn-today:hover { background: rgba(99,102,241,.38); color: #fff; }
.fx-bar { display: inline-flex; align-items: center; gap: 6px; height: 40px; padding: 0 6px; border-radius: 12px; background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.12); }
.fx-seg { display: inline-flex; gap: 2px; }
.fx-seg button { border: 0; padding: 4px 10px; border-radius: 8px; background: transparent; color: #94a3b8; font-size: 12px; font-weight: 600; }
.fx-seg button:hover { color: #fff; }
.fx-seg button.on { background: rgba(99,102,241,.45); color: #fff; }
.fx-tune { border: 0; border-left: 1px solid rgba(255,255,255,.14); padding: 4px 6px 4px 10px; background: transparent; color: #cbd5e1; font-size: 12px; white-space: nowrap; }
.fx-tune:hover { color: #fff; }
.fx-pop { display: flex; flex-direction: column; gap: 12px; }
.fx-pop header { display: flex; flex-direction: column; gap: 2px; }
.fx-pop header strong { font-size: 14px; color: #0b1020; }
.fx-pop header span { font-size: 11px; color: #64748b; }
.fx-rows { display: flex; flex-direction: column; gap: 8px; }
.fx-rows label { display: grid; grid-template-columns: 58px 1fr 34px; align-items: center; gap: 8px; font-size: 13px; color: #334155; }
.fx-rows em { font-style: normal; font-size: 12px; color: #64748b; }
.fx-pop footer { display: flex; justify-content: space-between; gap: 8px; padding-top: 4px; }
.fx-reset { border: 1px solid #e2e8f0; background: #fff; color: #475569; padding: 5px 12px; border-radius: 8px; font-size: 12px; }
.fx-apply { border: 0; background: #4f46e5; color: #fff; padding: 5px 14px; border-radius: 8px; font-size: 12px; font-weight: 600; }
.trend-tools { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.win-nav { display: inline-flex; gap: 4px; }
.win-nav button { width: 28px; height: 28px; border-radius: 8px; border: 1px solid var(--line); background: #fff; color: var(--ink-2); font-size: 16px; line-height: 1; display: grid; place-items: center; transition: border-color .15s, color .15s; }
.win-nav button:hover:not(:disabled) { border-color: #a5b4fc; color: #4f46e5; }
.win-nav button:disabled { opacity: .35; cursor: not-allowed; }
.btn-light, .btn-dark, .btn-line { display: inline-flex; align-items: center; gap: 8px; height: 40px; padding: 0 18px; border-radius: 12px; font-weight: 600; font-size: 14px; transition: transform .15s, box-shadow .15s, background .15s; }
.btn-light { border: 0; color: var(--ink); background: #fff; box-shadow: 0 6px 20px rgba(99,102,241,.35); }
.btn-light:hover { transform: translateY(-1px); }
.btn-light svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.btn-icon { width: 40px; height: 40px; border-radius: 12px; border: 1px solid rgba(255,255,255,.14); background: rgba(255,255,255,.06); color: #e2e8f0; font-size: 18px; }
.btn-icon:hover { background: rgba(255,255,255,.12); }
.btn-icon.dark { border-color: var(--line); background: #fff; color: var(--mute); font-size: 14px; }
.btn-dark { border: 0; color: #fff; background: linear-gradient(135deg, #4f46e5, #0ea5e9); box-shadow: 0 6px 18px rgba(79,70,229,.3); }
.btn-dark:hover:not(:disabled) { transform: translateY(-1px); }
.btn-dark:disabled { opacity: .45; cursor: not-allowed; box-shadow: none; }
.btn-line { border: 1px solid var(--line); color: var(--ink-2); background: #fff; }
.btn-line:hover { border-color: #c7cbe0; }

.kpis { position: relative; margin-top: 26px; display: grid; gap: 12px; grid-template-columns: 1.4fr repeat(4, 1fr); }
.kpi { display: flex; flex-direction: column; gap: 6px; min-width: 0; padding: 16px 18px; border-radius: 16px;
  background: rgba(255,255,255,.045); border: 1px solid rgba(255,255,255,.09); backdrop-filter: blur(6px); }
.kpi-label { font-size: 12px; color: #94a3b8; letter-spacing: .02em; }
.kpi strong { font-size: 26px; font-weight: 700; color: #fff; line-height: 1.15; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.kpi-main { background: linear-gradient(135deg, rgba(99,102,241,.28), rgba(34,211,238,.12)); border-color: rgba(129,140,248,.35); }
.kpi-main strong { font-size: 40px; letter-spacing: -.02em; background: linear-gradient(90deg, #fff, #c7d2fe); -webkit-background-clip: text; background-clip: text; color: transparent; }
.kpi-sub { font-size: 12px; color: #8391a7; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pair em { margin: 0 6px; font-style: normal; color: #475569; font-weight: 400; }
.delta { align-self: flex-start; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }
.delta em { font-style: normal; font-weight: 400; opacity: .75; margin-left: 2px; }
.delta.up { color: #86efac; background: rgba(34,197,94,.14); }
.delta.down { color: #fca5a5; background: rgba(239,68,68,.14); }
.split { height: 6px; border-radius: 6px; background: var(--out); overflow: hidden; margin-top: 2px; }
.split i { display: block; height: 100%; background: var(--in); }
.split.off { background: rgba(255,255,255,.1); }

/* chips */
.chips { display: flex; gap: 8px; flex-wrap: wrap; }
.chip { --c: #0b1020; display: inline-flex; align-items: center; gap: 8px; height: 36px; padding: 0 14px; border-radius: 999px;
  border: 1px solid var(--line); background: #fff; color: var(--ink-2); font-size: 13px; transition: all .15s; }
.chip:hover { border-color: var(--c); }
.chip b { font-weight: 600; color: var(--mute); font-size: 12px; }
.chip .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--c); }
.chip.on { background: var(--c); border-color: var(--c); color: #fff; box-shadow: 0 4px 14px color-mix(in srgb, var(--c) 35%, transparent); }
.chip.on b { color: rgba(255,255,255,.8); }
.chip.on .dot { background: #fff; }

.banner { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 10px 16px; border-radius: 12px; font-size: 13px; }
.banner span + span::before { content: '·'; margin-right: 12px; }
.banner.demo { color: #3730a3; background: #eef2ff; border: 1px dashed #a5b4fc; }
.banner.demo b { margin: 0 2px; }
.banner.demo button { margin-left: auto; border: 0; background: #4f46e5; color: #fff; padding: 4px 12px; border-radius: 8px; font-size: 12px; }
.banner.warn { color: #92400e; background: #fffbeb; border: 1px solid #fde68a; }

/* onboarding */
.onboard { display: flex; flex-direction: column; align-items: center; text-align: center; padding: 48px 24px 52px; border-radius: 20px; background: #fff; border: 1px solid var(--line); }
.onboard-art { display: flex; margin-bottom: 22px; }
.orb { --c: #000; width: 52px; height: 52px; margin-left: -10px; border-radius: 50%; display: grid; place-items: center; color: #fff; font-weight: 700; font-size: 15px;
  background: var(--c); border: 3px solid #fff; box-shadow: 0 8px 20px color-mix(in srgb, var(--c) 35%, transparent);
  animation: float 3.6s ease-in-out infinite; animation-delay: calc(var(--i) * .25s); }
.orb:first-child { margin-left: 0; }
@keyframes float { 50% { transform: translateY(-6px) } }
.onboard h2 { font-size: 20px; }
.onboard > p { margin-top: 8px; color: var(--mute); font-size: 14px; max-width: 520px; }
.steps { list-style: none; padding: 0; margin: 26px 0 0; display: grid; grid-template-columns: repeat(3, minmax(0, 220px)); gap: 12px; }
.steps li { display: flex; gap: 10px; align-items: flex-start; text-align: left; padding: 14px; border-radius: 14px; background: var(--bg); font-size: 13px; color: var(--ink-2); }
.steps b { flex: none; width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; font-size: 12px; color: #fff; background: linear-gradient(135deg, #4f46e5, #0ea5e9); }
.onboard-actions { display: flex; gap: 10px; margin-top: 26px; }

/* cards */
.grid { display: grid; gap: 16px; grid-template-columns: repeat(3, minmax(0, 1fr)); align-items: start; }
.span-2 { grid-column: span 2; }
.card { min-width: 0; padding: 20px; border-radius: 18px; background: #fff; border: 1px solid var(--line); box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }
.card-head h3 { font-size: 16px; font-weight: 650; }
.card-head p { margin-top: 4px; font-size: 12px; color: var(--mute); }
.mini-empty { padding: 40px 0; text-align: center; color: #94a3b8; font-size: 13px; background: repeating-linear-gradient(135deg, #fafbfd 0 10px, #f5f6fa 10px 20px); border-radius: 12px; }

.legend { display: flex; gap: 14px; font-size: 12px; color: var(--mute); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend i { width: 10px; height: 10px; border-radius: 3px; }
.lg-in { background: var(--in); } .lg-out { background: var(--out); } .lg-total { background: #a5b4fc; } .lg-cost { background: #10b981; }
.bar.cost-bar { background: linear-gradient(180deg, #10b981, #059669); }
.seg.seg-sm { padding: 2px; }
.seg.seg-sm button { padding: 3px 10px; font-size: 12px; }
.title-focus { color: #4f46e5; font-weight: 600; }

/* focus bar & summary */
.focus-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 14px; border-radius: 14px; background: #eef2ff; border: 1px solid #c7d2fe; font-size: 13px; }
.focus-tag { font-size: 12px; font-weight: 700; color: #4338ca; padding: 2px 8px; border-radius: 6px; background: #e0e7ff; }
.focus-pill { display: inline-flex; align-items: center; gap: 6px; border: 1px solid #a5b4fc; background: #fff; color: #1e1b4b; padding: 4px 10px; border-radius: 999px; font-size: 12px; transition: all .15s; }
.focus-pill:hover { border-color: #6366f1; background: #f5f3ff; }
.focus-pill em { font-style: normal; color: #64748b; }
.focus-pill b { font-weight: 600; }
.focus-pill i { font-style: normal; color: #94a3b8; font-size: 14px; line-height: 1; }
.focus-pill:hover i { color: #ef4444; }
.focus-hint { font-size: 12px; color: #4338ca; }
.focus-clear { margin-left: auto; border: 1px solid #c7d2fe; background: #fff; color: #4338ca; padding: 4px 12px; border-radius: 8px; font-size: 12px; font-weight: 600; transition: all .15s; }
.focus-clear:hover { background: #4f46e5; border-color: #4f46e5; color: #fff; }
.focus-clear em { font-style: normal; opacity: .65; margin-left: 4px; font-size: 11px; }

.focus-summary { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; padding: 14px 18px; border-radius: 16px; background: linear-gradient(135deg, #f8fafc, #eef2ff); border: 1px solid #dbe4ff; }
.fs-item { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.fs-item span { font-size: 12px; color: var(--mute); }
.fs-item strong { font-size: 19px; font-weight: 700; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fs-item small { font-size: 11px; color: #64748b; }

.clickable-card { cursor: pointer; }
.clickable-card.focused { border-color: var(--c); box-shadow: 0 0 0 2px color-mix(in srgb, var(--c) 25%, transparent), 0 10px 24px rgba(15,23,42,.08); }
.clickable-card.dimmed { opacity: .48; }
.clickable-card.dimmed:hover { opacity: .88; }
.tag-focus { color: #fff; background: #4f46e5; }
.clickable-row { cursor: pointer; border-radius: 10px; transition: background .15s, opacity .15s, box-shadow .15s; }
.rank li.clickable-row { padding: 6px 8px; margin: -6px -8px; }
.rank li.clickable-row:hover { background: var(--bg); }
.clickable-row.focused { background: #eef2ff; box-shadow: inset 0 0 0 1px #c7d2fe; }
.clickable-row.dimmed { opacity: .45; }
.clickable-row.dimmed:hover { opacity: .85; }
.channels h4 small { font-weight: 400; color: var(--mute); margin-left: 6px; font-size: 11px; }
.channel-bar i { cursor: pointer; transition: opacity .15s; }
.channel-bar i.dimmed { opacity: .35; }
.channels li.clickable-row { padding: 5px 8px; margin: 0 -8px; }
.channels li.clickable-row:hover { background: var(--bg); }
@media (max-width: 960px) { .focus-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); } }

.bars { display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; height: 248px; }
.bar-col { display: flex; flex-direction: column; align-items: center; gap: 8px; min-width: 0; padding: 10px 0 8px; border: 0; border-radius: 14px; background: transparent; transition: background .15s; }
.bar-col:hover { background: var(--bg); }
.bar-col.active { background: linear-gradient(180deg, #eef2ff, #f8fafc); }
.bar-value { font-size: 12px; font-weight: 600; color: var(--ink-2); }
.bar-col.active .bar-value { color: #4f46e5; }
.bar-track { flex: 1; width: 100%; max-width: 56px; display: flex; align-items: flex-end; border-radius: 10px; background: repeating-linear-gradient(0deg, transparent 0 23px, #f1f3f8 23px 24px); }
.bar { position: relative; width: 100%; display: flex; flex-direction: column; justify-content: flex-start; overflow: hidden; border-radius: 10px 10px 4px 4px; background: var(--in); transition: height .45s cubic-bezier(.2,.8,.2,1); opacity: .55; }
.bar.solo { background: #a5b4fc; }
.bar-out { display: block; width: 100%; background: var(--out); }
.bar-col:hover .bar, .bar-col.active .bar { opacity: 1; }
.bar-col.active .bar { box-shadow: 0 8px 20px rgba(79,70,229,.28); }
.bar-label { font-size: 12px; color: var(--mute); }
.bar-col.active .bar-label { color: var(--ink); font-weight: 600; }

.donut-wrap { display: flex; flex-direction: column; align-items: center; gap: 18px; }
.donut { width: 168px; height: 168px; border-radius: 50%; display: grid; place-items: center; }
.donut-hole { width: 112px; height: 112px; border-radius: 50%; background: #fff; display: flex; flex-direction: column; align-items: center; justify-content: center; box-shadow: inset 0 0 0 1px var(--line); }
.donut-hole b { font-size: 22px; }
.donut-hole span { font-size: 12px; color: var(--mute); }
.donut-legend { list-style: none; margin: 0; padding: 0; width: 100%; display: flex; flex-direction: column; gap: 4px; }
.donut-legend li { display: grid; grid-template-columns: 10px 1fr auto 52px; align-items: center; gap: 10px; padding: 7px 8px; border-radius: 8px; font-size: 13px; }
.donut-legend li:hover { background: var(--bg); }
.donut-legend i { width: 10px; height: 10px; border-radius: 3px; background: var(--c); }
.donut-legend b { font-weight: 600; }
.donut-legend em { font-style: normal; color: var(--mute); text-align: right; font-size: 12px; }

.seg { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--bg); }
.seg button { border: 0; background: transparent; padding: 5px 12px; border-radius: 8px; font-size: 13px; color: var(--mute); }
.seg button span { margin-left: 6px; font-size: 11px; color: #94a3b8; }
.seg button.on { background: #fff; color: var(--ink); font-weight: 600; box-shadow: 0 1px 3px rgba(15,23,42,.1); }

.tiles { display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); }
.tile { --c: #000; position: relative; display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 16px; border-radius: 14px; border: 1px solid var(--line); background: #fff; overflow: hidden; transition: transform .15s, box-shadow .15s, border-color .15s; }
.tile::before { content: ''; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--c); }
.tile:hover { transform: translateY(-2px); border-color: color-mix(in srgb, var(--c) 40%, var(--line)); box-shadow: 0 10px 24px rgba(15,23,42,.07); }
.tile header { display: flex; align-items: center; gap: 10px; }
.logo { flex: none; width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: #fff; background: var(--c); }
.tile-name { min-width: 0; flex: 1; display: flex; flex-direction: column; }
.tile-name strong { font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tile-name small { font-size: 12px; color: var(--mute); }
.tag { flex: none; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; }
.tag-sub { color: #7c3aed; background: #f5f3ff; }
.tag-api { color: #0369a1; background: #e0f2fe; }
.tile-num { display: flex; align-items: baseline; gap: 6px; }
.tile-num b { font-size: 24px; font-weight: 700; letter-spacing: -.01em; }
.tile-num span { font-size: 12px; color: var(--mute); }
.tile-num em { margin-left: auto; font-style: normal; font-size: 12px; font-weight: 600; color: var(--c); }
.meter { height: 6px; border-radius: 6px; background: #f1f3f8; overflow: hidden; }
.meter i { display: block; height: 100%; border-radius: 6px; background: linear-gradient(90deg, color-mix(in srgb, var(--c) 55%, #fff), var(--c)); }
.tile-foot { display: flex; flex-wrap: wrap; gap: 6px; }
.channel, .proj { padding: 2px 8px; border-radius: 999px; font-size: 11px; }
.channel.official { color: #047857; background: #ecfdf5; }
.channel.relay { color: #b45309; background: #fffbeb; }
.proj { color: var(--ink-2); background: var(--bg); }
.tile-warn { font-size: 11px; color: #b45309; }

.rank { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 14px; }
.rank li { display: flex; gap: 12px; align-items: flex-start; }
.rank-no { flex: none; width: 26px; height: 26px; border-radius: 8px; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: var(--mute); background: var(--bg); }
.rank-no.r1 { color: #fff; background: linear-gradient(135deg, #f59e0b, #f97316); }
.rank-no.r2 { color: #fff; background: linear-gradient(135deg, #94a3b8, #64748b); }
.rank-no.r3 { color: #fff; background: linear-gradient(135deg, #d97706, #92400e); }
.rank-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.rank-line { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; }
.rank-line strong { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rank-bar { height: 6px; border-radius: 6px; background: #f1f3f8; overflow: hidden; }
.rank-bar i { display: block; height: 100%; border-radius: 6px; background: linear-gradient(90deg, var(--in), var(--out)); }
.rank-body small { font-size: 11px; color: var(--mute); }

.channels { margin-top: 22px; padding-top: 18px; border-top: 1px dashed var(--line); }
.channels h4 { font-size: 13px; font-weight: 600; margin-bottom: 10px; }
.channel-bar { display: flex; gap: 3px; height: 10px; border-radius: 6px; overflow: hidden; }
.channel-bar i { flex-basis: 0; min-width: 4px; }
.channels i.official { background: #10b981; }
.channels i.relay { background: #f59e0b; }
.channels ul { list-style: none; margin: 10px 0 0; padding: 0; display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: var(--ink-2); }
.channels li { display: flex; align-items: center; gap: 8px; }
.channels li i { width: 8px; height: 8px; border-radius: 50%; }
.channels li b { margin-left: auto; font-weight: 600; }

.foot { font-size: 12px; color: #94a3b8; text-align: center; }

/* import drawer */
.imp { height: 100%; display: flex; flex-direction: column; color: var(--ink, #0b1020); }
.imp-head { display: flex; justify-content: space-between; gap: 16px; padding: 24px 24px 18px; border-bottom: 1px solid #e7eaf0; }
.imp-head h3 { font-size: 18px; }
.imp-head p { margin-top: 6px; font-size: 13px; color: #64748b; }
.imp-body { flex: 1; min-height: 0; overflow-y: auto; padding: 20px 24px; display: flex; flex-direction: column; gap: 16px; }
.imp-cols { padding: 14px; border-radius: 14px; background: #f6f7fb; }
.imp-cols-head { display: flex; justify-content: space-between; align-items: center; font-size: 12px; color: #64748b; margin-bottom: 10px; }
.imp-cols-head button { border: 0; background: #fff; color: #4f46e5; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 8px; box-shadow: 0 1px 2px rgba(15,23,42,.08); }
.imp-col-list { display: flex; flex-wrap: wrap; gap: 6px; }
.imp-col-list span { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px 4px 4px; border-radius: 8px; background: #fff; border: 1px solid #e7eaf0; font-size: 12px; }
.imp-col-list em { font-style: normal; width: 18px; height: 18px; border-radius: 5px; display: grid; place-items: center; font-size: 11px; color: #fff; background: #6366f1; }
.imp-tips { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: #475569; line-height: 1.6; }
.imp-tips code { padding: 1px 6px; border-radius: 4px; background: #eef2ff; color: #4338ca; font-size: 12px; }
.imp-area { flex: 1; min-height: 220px; width: 100%; box-sizing: border-box; resize: vertical; padding: 14px; border-radius: 14px; border: 1.5px dashed #c7cbe0; background: #fcfcfe;
  font: 12px/1.7 ui-monospace, SFMono-Regular, Consolas, monospace; color: #0b1020; outline: none; transition: border-color .15s, background .15s; }
.imp-area:focus { border-style: solid; border-color: #6366f1; background: #fff; box-shadow: 0 0 0 4px rgba(99,102,241,.1); }
.imp-check { padding: 10px 14px; border-radius: 10px; font-size: 13px; font-weight: 500; }
.imp-check.good { color: #047857; background: #ecfdf5; }
.imp-check.bad { color: #b91c1c; background: #fef2f2; }
.imp-foot { display: flex; justify-content: flex-end; gap: 10px; padding: 16px 24px; border-top: 1px solid #e7eaf0; background: #fafbfd; }

@media (max-width: 1280px) { .kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); } .kpi-main { grid-column: span 3; } }
@media (max-width: 1100px) { .grid { grid-template-columns: minmax(0, 1fr); } .span-2 { grid-column: auto; } }
@media (max-width: 720px) {
  .hero { padding: 22px 18px; } .hero-title h1 { font-size: 22px; }
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } .kpi-main { grid-column: span 2; }
  .steps { grid-template-columns: minmax(0, 1fr); } .bars { gap: 4px; }
}
</style>

<style>
.ai-import-drawer .el-drawer__body { padding: 0; }
.ai-month-popper.el-popover.el-popper { padding: 12px; border-radius: 14px; border: 1px solid #e2e8f0; box-shadow: 0 16px 36px rgba(15, 23, 42, .16); }
.ai-month-popper .mp-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.ai-month-popper .mp-head strong { font-size: 14px; font-weight: 700; color: #0b1020; }
.ai-month-popper .mp-nav { width: 28px; height: 28px; border: 1px solid #e7eaf0; border-radius: 8px; background: #fff; color: #334155; font-size: 16px; line-height: 1; display: grid; place-items: center; cursor: pointer; }
.ai-month-popper .mp-nav:hover:not(:disabled) { border-color: #a5b4fc; color: #4f46e5; }
.ai-month-popper .mp-nav:disabled { opacity: .35; cursor: not-allowed; }
.ai-month-popper .mp-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.ai-month-popper .mp-cell { position: relative; height: 34px; border: 1px solid transparent; border-radius: 9px; background: #f8fafc; color: #334155; font-size: 13px; font-weight: 500; cursor: pointer; transition: background .12s, color .12s, border-color .12s; }
.ai-month-popper .mp-cell:hover:not(:disabled) { background: #eef2ff; color: #4f46e5; }
.ai-month-popper .mp-cell.today { border-color: #a5b4fc; color: #4338ca; font-weight: 600; }
.ai-month-popper .mp-cell.today::after { content: ''; position: absolute; top: 5px; right: 6px; width: 5px; height: 5px; border-radius: 50%; background: #4f46e5; }
.ai-month-popper .mp-cell.active { background: linear-gradient(135deg, #4f46e5, #6366f1); color: #fff; border-color: transparent; font-weight: 600; }
.ai-month-popper .mp-cell.active.today::after { background: #fff; }
.ai-month-popper .mp-cell:disabled { opacity: .35; cursor: not-allowed; background: #f8fafc; }
.ai-month-popper .mp-foot { margin-top: 10px; padding-top: 10px; border-top: 1px solid #f1f5f9; display: flex; }
.ai-month-popper .mp-today { width: 100%; height: 32px; border: 1px solid #c7d2fe; border-radius: 8px; background: #eef2ff; color: #4338ca; font-size: 12px; font-weight: 600; cursor: pointer; }
.ai-month-popper .mp-today:hover { background: #e0e7ff; }
</style>
