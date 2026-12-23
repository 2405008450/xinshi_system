"""在已启动的本地 Vite 上验证分组进账汇总与核对详情。所有接口均使用演示数据。"""
import argparse
import json
import re
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = "http://localhost:3000"
PAGE = "/incoming-account-breakdown-test"
API = "/api/finance-payment-screenshots"
HELP = Path(__file__).resolve().parents[1] / "frontend/public/help/20261217"
GROUPS = {
    "公司账户": {
        "gz_gf": "（广州总公司）广发网银", "sz_pa_web": "（深圳分公司）平安电脑网页版",
        "sz_pa_mobile": "（深圳分公司）平安手机版", "sh_gf": "（上海分公司）广发网银",
    },
    "个人银行": {
        "zzf_icbc": "演示甲工行（手机版）", "zzf_boc": "演示甲中行（手机版）",
        "zzf_cmb": "演示甲招行（手机版）", "zzf_abc": "演示甲农行（手机版）",
        "ljq_boc": "演示乙中行（手机版）", "ljq_cmb": "演示乙招行（手机版）",
    },
    "其他账户": {"alipay": "公司支付宝", "lulu": "演示个人微信", "shop": "店铺公司微信"},
}
SLUGS = {"公司账户": "company", "个人银行": "personal", "其他账户": "other"}
BOC_WARNING = "演示甲中行 CNY 没有同金额的付款登记"


def demo_rows(skip_first):
    """各渠道同日同户名同额。末个渠道增加同图第二行、第二张图和一条旧版快照。"""
    rows = []
    for accounts in GROUPS.values():
        for i, account in enumerate(accounts):
            if skip_first and i == 0:
                continue
            image = f"{account}-demo-a"
            entry = dict(
                account=account, receipt=f"receipt-{account}", image=image, line=2,
                at="2026-12-17T10:15:00+08:00", extracted_at="2026-12-17T15:30:00+08:00",
                currency="CNY", amount="358.00", payer="演示客户甲", fingerprint=f"{account}-a",
                target=dict(module="translation", clientName="演示客户甲", label=f"演示订单-{account}"),
                reviewer="", reason="", history=[], excluded=False,
            )
            rows.append(entry)
        rows.extend([
            dict(entry, line=3, amount="70.50", payer="演示客户乙", fingerprint=f"{account}-b",
                 reviewer="演示核对人", at="2026-12-17T10:18:00+08:00",
                 target=dict(module="annotation", clientName="演示客户乙", label="演示标注项目")),
            dict(entry, image=f"{account}-demo-b", receipt=f"receipt-{account}-b",
                 amount="86.25", payer="演示客户丙", fingerprint=f"{account}-c",
                 extracted_at="2026-12-17T16:50:00+08:00", at="2026-12-17T11:20:00+08:00",
                 target=dict(module="interpretation", clientName="演示客户丙", label="演示口译项目")),
            dict(entry, archived_override=True, extracted_at="2026-12-17T11:00:00+08:00"),
        ])
    for row in rows:
        row["primary_managers"] = {"demo": "演示经理"}
        if row["account"] in ("zzf_icbc", "shop"):
            row["payer"] = ""
            row["registered_link"] = dict(amount=row["amount"], currency="CNY", start_date="2026-12-17")
            row["match_details"] = ["客户名：未提供", "本渠道按付款登记核对", "付款登记与进账同币种、同金额"]
            if not row["reviewer"]:
                row["reason"] = "已系统自动匹配但存疑"
        else:
            row["match_details"] = [
                "客户名：已匹配", f"全称匹配母客户「{row['payer']}」",
                f"金额：CNY {row['amount']} 匹配结算单元应收合计",
            ]
    return rows


def boc_rows():
    """与 test_same_boc_warning_distinguishes_name_hit_from_miss 的情形一致。"""
    return [
        dict(
            account="zzf_boc", receipt=f"boc-demo-{i}", image=f"image-demo-{i}", line=1,
            at=f"2026-12-17T10:1{i}:00+08:00", extracted_at=f"2026-12-17T15:3{i}:00+08:00",
            amount="230.00", currency="CNY", payer=payer, fingerprint=f"boc-demo-{i}",
            primary_managers={"demo": "演示经理"} if i == 1 else {}, assignable=False,
            reason=BOC_WARNING, review_kind="个人账户未匹配", history=[],
            match_details=details+["付款登记：演示甲中行 CNY 共 1 条，其中同额 0 条"],
        )
        for i, (payer, details) in enumerate([
            ("演示甲有限公司", ["客户名：已匹配", "全称匹配母客户「演示甲有限公司」",
                            "交易时间：1 个未结清的 CNY 单元中，1 个符合时间条件",
                            "金额：CNY 230.00 未匹配到同额应收、项目金额或待收差额"]),
            ("演示乙有限公司", ["客户名：未匹配", "中英文全称及户名前缀均未命中",
                            "户名未能确定客户，未核对应收金额"]),
        ], 1)
    ]


def dependency(path, name):
    with urlopen(BASE + path, timeout=20) as response:
        source = response.read().decode()
    ref = re.search(r'from ["\x27]([^"\x27]*/' + name + r'\.js[^"\x27]*)', source)
    assert ref, f"Vite 未返回 {name} 依赖"
    return json.dumps(ref.group(1))


def html():
    return """<!doctype html><meta charset="UTF-8">
      <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
      <style>body {margin:0;padding:20px;font:14px/1.6 Arial,'Microsoft Yahei',sans-serif;color:#334155}</style>
      <div id="app"></div>
      <script type="module">
        import {createApp,h} from VUE;
        import {createRouter,createMemoryHistory} from ROUTER;
        import '/src/styles/theme.css';
        import '/src/styles/common.css';
        import '/src/styles/controlSizing.css';
        import Panel from '/src/components/common/PaymentScreenshotsButton.vue';
        const router=createRouter({history:createMemoryHistory(),routes:[
          {path:'/:pathMatch(.*)*',component:{render:()=>null}}
        ]});
        createApp({render:()=>h(Panel)}).use(router).mount('#app');
      </script>""".replace("from VUE", "from " + dependency("/src/main.js", "vue")).replace(
        "from ROUTER", "from " + dependency("/src/router/index.js", "vue-router")
    )


def verify_totals(panel, rows, *, summary=False):
    visible = [row for row in rows if not row.get("archived_override")]
    amount = sum(Decimal(row["amount"]) for row in visible)
    if not summary:
        expect(panel).to_contain_text(f"进账 {len(visible)} 笔 · CNY {amount:.2f}")
    table = panel.locator(".bank > .el-table").first
    # 无户名的旧快照不能按“同名、同额、同日”合并，核对汇总中单列备查，不计入有效进账。
    separate = sum(not r["payer"] and r.get("archived_override", False) for r in rows) if summary else 0
    expect(table.locator(".el-table__body tbody tr")).to_have_count(len(visible) + separate)
    expect(table.locator(".incoming-result:not([open]) > summary > .payer-result")).to_have_count(len(visible) + separate)
    # 相同交易不能跨渠道归入历史记录。
    expected = [row for row in visible if row["payer"] == "演示客户甲"]
    duplicates = table.locator(".el-table__body tbody tr").filter(has_text="演示客户甲")
    expect(duplicates).to_have_count(len(expected))
    for row in expected:
        name = next(group[row["account"]] for group in GROUPS.values() if row["account"] in group)
        expect(duplicates.filter(has_text=name)).to_have_count(1)


def verify_page(page, rows, capture):
    page.goto(BASE + PAGE)
    tabs = page.locator(".app-secondary-tabs")
    for group, accounts in GROUPS.items():
        tabs.get_by_role("tab", name=group, exact=True).click()
        panel = tabs.locator(".incoming-group-summary:visible")
        expect(panel).not_to_have_attribute("open", "")
        panel.locator(":scope > summary").click()
        cards = panel.locator(".account-breakdown > div")
        expect(cards).to_have_count(len(accounts))
        selected = [row for row in rows if row["account"] in accounts]
        for i, (key, label) in enumerate(accounts.items()):
            sources = [row for row in selected if row["account"] == key]
            images = len({r["image"] for r in sources})
            batches = len({(r["image"], r["extracted_at"]) for r in sources})
            count = sum(not r.get("archived_override") for r in sources)
            expect(cards.nth(i).locator("strong")).to_have_text(label)
            expect(cards.nth(i).locator("span")).to_have_text(f"{images} 张截图 · 提取 {batches} 次 · 进账 {count} 笔")
        verify_totals(panel, selected)
        if capture:
            expect(page.locator(".el-loading-mask:visible")).to_have_count(0)
            bounds = tabs.bounding_box()
            table = panel.locator(".el-table__body tbody tr").nth(2).bounding_box()
            bounds["height"] = table["y"] + table["height"] - bounds["y"]
            page.screenshot(path=str(HELP / f"incoming-channels-{SLUGS[group]}.png"),
                            clip=bounds, animations="disabled")
        search = panel.locator(".incoming-search input")
        search.fill("演示客户丙")
        search.press("Enter")
        expect(panel).to_contain_text("进账 1 笔 · CNY 86.25")
        expect(cards.last).to_contain_text("1 张截图 · 提取 1 次 · 进账 1 笔")
        panel.get_by_role("button", name="重置", exact=True).click()
        verify_totals(panel, selected)
    tabs.get_by_role("tab", name="核对汇总", exact=True).click()
    summary = tabs.locator(".el-tab-pane:visible")
    expect(summary).to_contain_text("全部截图匹配查询")
    verify_totals(summary, rows, summary=True)
    expect(summary).not_to_contain_text("仅统计当前有效流水")
    expect(summary).not_to_contain_text("全部提取批次")
    for selector in ('.scope-row', '.query-row', '.status-row'):
        centers = summary.locator('.summary-bank > .toolbar' + selector if selector != '.status-row'
                                  else '.summary-bank > .query-row > .status-row').evaluate(
            """bar => Array.from(bar.children).filter(el => el.offsetWidth && !el.matches('.status-row'))
                .map(el => el.getBoundingClientRect().top + el.offsetHeight / 2)""")
        assert len(centers) >= 4 and max(centers) - min(centers) < 6, (selector, centers)


def verify_diagnostics(page, capture):
    page.set_viewport_size({"width": 2180, "height": 1160})
    page.goto(BASE + PAGE)
    tabs = page.locator(".app-secondary-tabs")
    tabs.get_by_role("tab", name="个人银行", exact=True).click()
    panel = tabs.locator(".incoming-group-summary:visible")
    panel.locator(":scope > summary").click()
    panel.get_by_role("button", name="最大化查看", exact=True).click()
    panel = page.locator(".incoming-review-window.is-maximized:visible")
    table = panel.locator(".bank > .el-table").first
    cells = table.locator(".incoming-result")
    expect(cells).to_have_count(2)
    expect(table.locator(".incoming-result[open]")).to_have_count(0)
    for index, label in enumerate(("客户名：已匹配", "客户名：未匹配")):
        cell = cells.nth(index)
        heading = cell.locator(":scope > summary")
        expect(heading.locator("b")).to_have_text("需人工核对")
        expect(heading.locator(".payer-result")).to_have_text(label)
        expect(cell.locator(".match-step:visible")).to_have_count(0)
        bounds = heading.bounding_box()
        first, second = (heading.locator(k).bounding_box() for k in ("b", ".payer-result"))
        assert first["y"] < second["y"] and bounds["height"] <= first["height"] + second["height"] + 1
        assert cell.bounding_box()["height"] <= bounds["height"] + 1
        heading.click()
        expect(cell.locator('details.check')).to_have_count(3)
        expect(cell.locator('details.check[open]')).to_have_count(0)
        cell.locator('details.check > summary').first.click()
        expect(cell.locator('details.check[open]')).to_have_count(1)
        expect(cell.get_by_text(BOC_WARNING, exact=True)).to_be_visible()
        expect(cell).to_contain_text("付款登记同额 0 条")
        expect(cell).to_contain_text("未匹配到同额应收" if index == 0 else "未核对应收金额")
    if capture:
        expect(page.locator(".el-loading-mask:visible")).to_have_count(0)
        page.wait_for_function("""table => {
            const rows = table.querySelectorAll('.el-table__body tbody tr')
            return rows.length === 2 && rows[1].getBoundingClientRect().bottom <= table.getBoundingClientRect().bottom + 1
        }""", arg=table.element_handle())
        headers = table.locator(".el-table__header-wrapper th")
        start = headers.filter(has_text="账户 / 交易时间").bounding_box()
        end = headers.filter(has_text="核对结果").bounding_box()
        last = table.locator(".el-table__body tbody tr").last.bounding_box()
        bottom = last["y"] + last["height"]
        assert bottom <= table.bounding_box()["y"] + table.bounding_box()["height"] + 1
        page.screenshot(path=str(HELP / "incoming-match-steps.png"), animations="disabled", clip={
            "x": start["x"], "y": start["y"],
            "width": end["x"] + end["width"] - start["x"], "height": bottom - start["y"],
        })
    for cell in (cells.first, cells.last):
        cell.locator(":scope > summary").click()
        expect(cell.get_by_text(BOC_WARNING, exact=True)).not_to_be_visible()
    search = panel.locator(".incoming-search input")
    search.fill("客户名:已匹配 230 交易时间")
    expect(cells).to_have_count(1)
    expect(cells.locator(".payer-result")).to_have_text("客户名：已匹配")
    search.fill("客户名:未匹配 未核对应收金额")
    search.press("Enter")
    expect(cells.locator(".payer-result")).to_have_text("客户名：未匹配")
    search.clear()
    expect(cells).to_have_count(2)
    expect(table.locator(".incoming-result[open]")).to_have_count(0)
    panel.get_by_role("button", name="返回原位置", exact=True).click()
    expect(tabs.locator(".incoming-group-summary:visible .incoming-result")).to_have_count(2)


def verify_assignment(page, responses):
    report = dict(currency='CNY',amount='300.00',receivables=1,registrations=0,near=0,
                  payer_count=1,combined=0,combined_date=0,net_count=1,
                  dates=dict(cutoff='2026-12-10',eligible=1,missing_unit=0))
    entry = dict(receipt='demo',image='image',line=8,account='alipay',bank='演示支付宝',
                 manager_id='manager',manager='演示经理',payer='*春',assigned_client='演示春',own_assignment=True,assignment_token='demo',
                 at='2026-12-09T12:04:45+08:00',fingerprint='demo',mask_priority=True,
                 status='个人账户未匹配',match_status='需人工核对',amount='300.00',currency='CNY',
                 amount_comparison=report,comparison_ref='demo',notes=[],replies=[],
                 match_details=['客户名：需人工核实','星号户名的可见字符和位置与 1 个客户一致'])
    responses['/api/incoming-assignments'] = dict(supervisor=False,items=[entry],matched=[])
    staff=[dict(id='two',name='演示同事',account='demo2',member=True)]
    responses['/api/incoming-assignments/transfer-options']=staff
    responses['/api/incoming-threads/options']=dict(people=staff,all_staff=staff,suggested=[],administration=[],room='demo')
    responses['/api/incoming-assignments/demo/image/8/comparison'] = dict(
        saved=True,restricted=False,report=report,exact=[dict(names=[],label='笔译 · 多单合并 202610-01 · TP-001',clientName='演示甲',primary_names=['张三','李四'],
        module='translation',client='a',key='translation:merged:test',orderNo='TP-001',orders=['TP-001','TP-002'],projectName='演示订单',
        reference='300.00',remaining='300.00',basis='TP-002 项目计费金额',eligible=True,net_exact=True,gap='0.00')],
        projects=[dict(names=['演示春'],clientName='演示春',label='已结清订单',full=True,
                  balances=[dict(currency='CNY',amount='180',received='180',remaining='0')])],
        names={'id':'演示春'},payments=[],near=[dict(names=[],clientName='演示甲',orderNo=f'TP-{n}',
              projectName='示例项目',label=f'笔译 · 示例项目 · TP-{n}',reference='301',remaining='301',gap='1')
              for n in range(1,52)],currency='CNY')
    result=responses['/api/incoming-assignments/demo/image/8/comparison']
    result['order_details']={'translation':{'a':{f'TP-00{i}':dict(id=str(i),name=f'名称{i}') for i in range(1,5)}}}
    page.goto(BASE + PAGE + '?assignment=1')
    expect(page.get_by_text('候选客户：演示春（待核实）',exact=True)).to_be_visible()
    page.get_by_role('button',name='转交',exact=True).click()
    expect(page.get_by_role('button',name='确认转交')).to_be_disabled()
    page.locator('.handoff-form .el-select').click()
    page.get_by_text('演示同事（demo2）',exact=True).click()
    expect(page.get_by_role('button',name='确认转交')).to_be_enabled()
    page.get_by_role('button',name='创建子会话',exact=True).click()
    page.locator('.start .el-select').click()
    page.get_by_text('全体（销售部+客户部）',exact=True).click()
    expect(page.get_by_text('将 @ 销售部和客户部共 1 人')).to_be_visible()
    page.locator('.assigned-incoming .heading strong').click()
    page.get_by_title('只读查看整张流水截图').click()
    expect(page.locator('.el-image-viewer__img')).to_be_visible()
    page.locator('.el-image-viewer__close').click()
    expect(page.locator('.el-image-viewer__img')).to_have_count(0)
    cell = page.locator('.assigned-incoming .incoming-result')
    heading = cell.locator(':scope > summary')
    expect(heading).to_contain_text('需人工核对')
    expect(heading).to_contain_text('客户名：需人工核实')
    heading.click()
    expect(cell).to_contain_text('客户名、金额和日期同时符合 0 个')
    sections = cell.locator('details.check')
    expect(sections.locator(':scope > summary strong')).to_have_text(['金额：','客户名：','日期：'])
    expect(cell.locator('details.check[open]')).to_have_count(0)
    for index in (1,2,0):
        sections.nth(index).locator(':scope > summary').click()
    expect(cell.locator('details.check[open]')).to_have_count(3)
    for index in (1,2):
        sections.nth(index).locator(':scope > summary').click()
    expect(cell.locator('details.check[open]')).to_have_count(1)
    cell.get_by_role('button',name=re.compile('^同额应收')).click()
    panel = page.locator('.comparison:visible')
    panel.get_by_role('button',name='查看流水截图 · 第 8 行').click()
    expect(page.locator('.el-image-viewer__img')).to_be_visible()
    page.locator('.el-image-viewer__close').click()
    expect(page.locator('.el-image-viewer__img')).to_have_count(0)
    expect(panel).to_be_visible()
    expect(panel.locator('nav button').nth(0)).to_have_text('客户名＋金额＋日期 0')
    expect(panel.locator('nav button').nth(1)).to_have_text('客户名＋金额 0')
    expect(panel.locator('nav button').nth(2)).to_have_text('金额＋项目日期符合 1')
    expect(panel.locator('.group-number')).to_have_text('多单合并 202610-01')
    expect(panel).to_contain_text('演示甲（主负责人：张三、李四）')
    expect(panel.locator('.orders')).to_have_count(0)
    basis=panel.get_by_text('比对依据 TP-002 项目计费金额 · CNY 300.00 · 相差 0.00',exact=True)
    expect(basis).to_be_visible()
    panel.locator('.group-number').click()
    expect(basis).to_be_visible()
    expect(panel.locator('.orders .order-number')).to_have_text(['TP-001','TP-002'])
    expect(panel.locator('.project-name')).to_have_count(0)
    panel.locator('.order-number').last.click()
    expect(panel.locator('.project-name')).to_have_text('（名称2）')
    expect(panel.locator('.match-action button')).to_have_css('color','rgb(255, 255, 255)')
    for tab in ('实际待收同额','同额付款登记'):
        panel.locator('nav button').filter(has_text=tab).click()
        expect(panel.locator('.explanation p').first).not_to_be_visible()
        panel.locator('.explanation summary').click()
        expect(panel.locator('.explanation p').first).to_be_visible()
    panel.locator('nav button').filter(has_text='近似金额').click()
    expect(panel.locator('article')).to_have_count(10)
    expect(panel.locator('article .unit-title').first).to_have_text('1. 演示甲（主负责人：未确定） · 笔译 · TP-1')
    panel.locator('.btn-next').click()
    expect(panel.locator('article .unit-title').first).to_have_text('11. 演示甲（主负责人：未确定） · 笔译 · TP-11')
    for size in (20,50,10):
        panel.locator('.el-pagination .el-select').click()
        page.locator('.el-select-dropdown__item:visible').filter(has_text=str(size)).click()
        expect(panel.locator('article')).to_have_count(size)
        expect(panel.locator('article .unit-title').first).to_have_text('1. 演示甲（主负责人：未确定） · 笔译 · TP-1')
        if size == 50:
            panel.locator('.btn-next').click()
            expect(panel.locator('article')).to_have_count(1)
            expect(panel.locator('article .unit-title')).to_have_text('51. 演示甲（主负责人：未确定） · 笔译 · TP-51')
    panel.locator('.btn-next').click()
    panel.get_by_role('button',name='客户名候选项目',exact=False).click()
    expect(panel).to_contain_text('已结清订单')
    panel.get_by_role('button',name='客户名＋金额＋日期',exact=False).click()
    expect(panel).to_contain_text('没有符合条件的记录')
    panel.locator('nav button').filter(has_text='同额单元').click()
    panel.get_by_role('button',name='匹配',exact=True).click()
    expect(page.get_by_role('dialog').filter(has_text='多单合并 202610-01').last).to_be_visible()
    expect(panel).not_to_be_visible()
    page.keyboard.press('Escape')
    expect(page.get_by_role('button',name='关闭匹配')).not_to_be_visible()
    heading.click()
    expect(cell.locator('.breakdown')).not_to_be_visible()
    message = dict(id='100',author='演示人员',text='请核实',at=entry['at'],mentioned=True)
    responses['/api/chat/discussions/demo/group'] = dict(id='demo',name='内部财务群',members=[])
    responses['/api/incoming-threads/demo'] = [dict(id='100',client_id='ref',receipt='demo',payer='*春',
        bank=entry['bank'],names=['演示经理'],status='需人工核对',messages=[message],amount='300',currency='CNY')]
    responses['/api/incoming-threads/demo/ref/review'] = dict(entry,can_match=True,
        amount_comparison=dict(report,registrations=1,near=51,closest='301.00',gap='1.00'))
    merged=result['exact'][0]
    result['exact'].extend([dict(merged,key='single',label='笔译 · 名称3 · TP-003',orderNo='TP-003',
                            orders=[],net_exact=False,basis='应收金额'),dict(merged,key='bill',label='笔译 · 对账单 · TB-004 · TP-004',
                            orderNo='TP-004',orders=['TP-004'],basis='TP-004 项目计费金额')])
    result['ranked']=[dict(item,names=['演示甲'],rule='C',distance=1,created_gap=1,method_same=False,
        difference='建单比交易早 1 个自然日',plan_hints=[],schedule_dates=[],registrations=[])
        for item in result['exact']]
    result['ranked'][1].update(rule='A',method_same=True,registrations=[
        dict(payment_id='reg',method_same=True,method_hint='支付方式一致 · 公司（赵震锋）支付宝',
             stage_label='定金',distance=0,date_hint='付款登记相差 0 个自然日')])
    page.goto(BASE + PAGE + '?thread=1')
    pane=page.locator('.finance-thread')
    expect(pane.locator('.thread-review[open]')).to_have_count(0)
    expect(pane.locator('.incoming-result')).not_to_be_visible()
    pane.locator('.thread-review > summary').click()
    expect(pane.locator('.incoming-result[open]')).to_be_visible()
    expect(pane.locator('details.check[open]')).to_have_count(0)
    pane.locator('details.check > summary').first.click()
    for name,tab in [('同额人工付款登记','同额'),('近似金额','近似金额')]:
        link=pane.get_by_role('button',name=re.compile('^'+name))
        link.click()
        expect(panel.locator('nav button[aria-pressed=true]')).to_contain_text(tab)
        if tab=='同额':
            expect(panel.locator('article')).to_have_count(1)
            expect(panel).to_contain_text('支付方式一致')
            expect(panel.get_by_role('button',name='匹配此登记')).to_be_visible()
        link.click()
        expect(panel).not_to_be_visible()
    pane.get_by_role('button',name=re.compile('^同额应收')).click()
    expect(panel.locator('nav button')).to_have_text(['客户名＋同额＋日期 3','客户名＋同额 0','同额＋日期 0',
          '同额 3','近似金额 51','客户名候选项目 1'])
    expect(panel.locator('nav button[aria-pressed=true]')).to_have_text('同额 3')
    search=panel.locator('.comparison-search input')
    search.fill('演示甲 tp-002 名称2')
    expect(panel.locator('article')).to_have_count(1)
    search.fill('')
    expect(panel.locator('article')).to_have_count(3)
    expect(panel.locator('article').first.locator('.order-number')).to_have_text('TP-003')
    bill=panel.locator('article').nth(1)
    expect(bill).to_contain_text('比对依据 TP-004 项目计费金额')
    bill.locator('.group-number').click()
    bill.locator('.order-number').click()
    expect(bill.locator('.project-name')).to_have_text('（名称4）')
    panel.locator('article').first.locator('.order-number').click()
    expect(panel.locator('article').first.locator('.project-name')).to_have_text('（名称3）')
    panel.get_by_role('button',name='匹配',exact=True).first.click()
    expect(page.get_by_role('dialog').filter(has_text='多单合并 202610-01').last).to_be_visible()
    page.keyboard.press('Escape')
    expect(page.get_by_role('button',name='关闭匹配')).not_to_be_visible()
    page.evaluate("""localStorage.setItem('user_roles','["admin"]')""")
    pane.get_by_role('button',name=re.compile('^同额应收')).click()
    panel.locator('article').first.locator('.order-number').click(button='right')
    expect(page.locator('body')).to_have_attribute('data-price-order','3')
    page.locator('#price-test').click(click_count=2)
    expect(panel).to_be_visible()
    expect(panel.locator('nav button[aria-pressed=true]')).to_have_text('同额 3')
    for item in result['ranked']:
        item['names']=[]
    entry.update(account='lulu',bank='LULU微信')
    result['ranked'][1]['registrations'][0]['method_hint']='支付方式一致 · LULU微信'
    page.goto(BASE + PAGE + '?assignment=1')
    heading.click()
    sections.first.locator(':scope > summary').click()
    cell.get_by_role('button',name=re.compile('^同额应收')).click()
    expect(panel.locator('nav button')).to_have_count(6)
    expect(panel.locator('nav button').nth(3)).to_have_text('同额 0')
    panel.locator('nav button').filter(has_text='同额＋日期 3').click()
    expect(panel.locator('article').first).to_contain_text('支付方式一致 · LULU微信')
    expect(panel.locator('article').first).to_contain_text('日期符合 A')
    entry.update(account='shop',bank='店铺公司微信',payer='',mask_priority=False)
    result.update(projects=[],names={})
    result['ranked'][1]['registrations'][0]['method_hint']='支付方式一致 · 店铺公司微信'
    page.goto(BASE + PAGE + '?assignment=1')
    heading.click()
    cell.get_by_role('button',name='查看同额和日期符合的结算单元').click()
    tabs=panel.locator('nav button')
    expect(tabs).to_have_count(6)
    for index in (0,1,5):
        expect(tabs.nth(index)).to_be_disabled()
        expect(tabs.nth(index)).to_have_css('color','rgb(100, 116, 139)')
    expect(tabs.nth(2)).to_have_attribute('aria-pressed','true')
    expect(panel.locator('article').first).to_contain_text('支付方式一致 · 店铺公司微信')
    for index in (3,4,2):
        tabs.nth(index).click()
        expect(tabs.nth(index)).to_have_attribute('aria-pressed','true')
    for account in ('zzf_icbc','zzf_abc','zzf_boc','ljq_boc','zzf_cmb','ljq_cmb',
                    'gz_gf','sh_gf','sz_pa_web','sz_pa_mobile'):
        entry.update(account=account,bank=account,payer='' if account=='zzf_icbc' else '演示甲')
        page.goto(BASE + PAGE + '?assignment=1')
        heading.click()
        sections.first.locator(':scope > summary').click()
        cell.get_by_role('button',name=re.compile('^同额应收')).click()
        expect(tabs).to_have_count(6)
        expect(panel.locator('nav button:disabled')).to_have_count(3 if account=='zzf_icbc' else 0)
        for index in (0,1,5):
            assert tabs.nth(index).is_disabled()==(account=='zzf_icbc')
        tabs.nth(2).click()
        expect(tabs.nth(2)).to_have_attribute('aria-pressed','true')

    # 列表未带明细标记时，必须等接口确认来源；过期版本不允许反复重试。
    entry.pop('comparison_ref',None)
    pending=[]
    queries=[]
    def handle_comparison(route):
        if 'mode=current' in route.request.url:
            queries.append(route.request.url)
            route.fulfill(json=dict(result,saved=False))
        else:
            pending.append(route)
    page.route('**/api/incoming-assignments/demo/image/8/comparison*',handle_comparison)
    for status in (200,409,204):
        page.goto(BASE + PAGE + '?assignment=1')
        heading.click()
        sections.first.locator(':scope > summary').click()
        cell.get_by_role('button',name=re.compile('^同额应收')).click()
        expect(page.get_by_text('正在读取进账核对明细…')).to_be_visible()
        expect(page.get_by_text('旧记录仅保存了数量')).to_have_count(0)
        request=pending.pop()
        assert 'mode=saved' in request.request.url
        if status==204:
            request.fulfill(json=dict(saved=False,missing=True))
            button=page.get_by_role('button',name='按当前台账查询（只读）')
            expect(button).to_be_visible()
            assert not pending
            with page.expect_request(lambda req:'mode=current' in req.url):
                button.click()
            expect(panel.locator('.comparison-heading')).to_contain_text('台账查询结果')
            expect(panel).to_contain_text('仅在当前窗口内复用')
            tabs.nth(2).click()
            expect(panel.locator('article')).to_have_count(3)
            tabs.nth(3).click()
            expect(panel.locator('article')).to_have_count(0)
            assert len(queries)==1
            continue
        request.fulfill(status=status,json=result if status==200 else {'detail':'核对结果已更新，请刷新后查看'})
        if status==200:
            expect(panel.locator('.comparison-heading')).to_contain_text('核对时保存的明细')
        else:
            expect(page.get_by_text('这笔流水的核对结果已更新',exact=False)).to_be_visible()


def run(capture):
    template = html()
    errors = []
    responses = {
        API: dict(groups=GROUPS, can_write=True, can_confirm=True, can_review_line=True, drafts={}),
        API + "/reconciliation/paid-notices": dict(paid={}, amount_matches={}),
        API + "/reconciliation/outstanding": [],
    }

    def guard(route):
        request = route.request
        url = urlsplit(request.url)
        if url.netloc=='localhost:3000' and url.path=='/api/incoming-assignments/demo/image/8' and request.method=='POST':
            data=request.post_data_json
            assert data['action']=='options' and data['candidate_page']['unit']=='translation:merged:test'
            route.fulfill(json=dict(options=[dict(key='translation:merged:test',label='多单合并 202610-01',clientName='演示甲',
                period='2026-10',module='translation',client='a',amount='300',remaining='300',received='0',gap='0',signature='test')]))
        elif url.netloc != "localhost:3000" or request.method != "GET":
            errors.append(f"拦截非静态请求 {request.method} {url.path}")
            route.abort()
        elif url.path == '/src/views/project/translation/CustomerFinance.vue':
            route.fulfill(content_type='application/javascript',body="""
                export default {render(){return null},methods:{
                  editPaymentProject(row){
                    document.body.dataset.priceOrder=row.id
                    const button=document.createElement('button')
                    button.id='price-test'
                    button.style='position:fixed;top:2px;left:2px;z-index:2147483647'
                    button.textContent='价格窗口'
                    document.body.appendChild(button)
                  }
                }}
            """)
        elif url.path == PAGE:
            body = template.replace('PaymentScreenshotsButton.vue','IncomingAssignments.vue') if url.query=='assignment=1' else template
            if url.query=='thread=1':
                body=template.replace('common/PaymentScreenshotsButton.vue','chat/FinanceThreadPane.vue').replace(
                    'h(Panel)',"h(Panel,{room:'demo',target:'100',seq:1,active:true})").replace(
                    '<div id="app">','<div id="app" style="display:flex;height:950px">')
            route.fulfill(content_type="text/html", body=body)
        elif url.path=='/api/incoming-assignments/demo/image/8/original':
            import base64
            route.fulfill(content_type='image/png',body=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='))
        elif url.path.startswith("/api/"):
            if url.path not in responses:
                errors.append(f"未模拟的 API {url.path}")
            route.fulfill(json=responses.get(url.path, []))
        else:
            route.continue_()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        try:
            context = browser.new_context(viewport={"width": 1760, "height": 1040}, service_workers="block")
            context.route("**/*", guard)
            page = context.new_page()
            page.set_default_timeout(15000)
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            responses[API + "/gz_gf/incoming"] = boc_rows()
            verify_diagnostics(page, capture)
            assert not errors, errors
            print("PASS 同一中行提示下的两种户名结果、默认两行、展开收起及跨字段检索", flush=True)
            page.set_viewport_size({"width": 1760, "height": 1040})
            for skip_first in (False, True):
                rows = demo_rows(skip_first)
                responses[API + "/gz_gf/incoming"] = rows
                verify_page(page, rows, capture and not skip_first)
                assert not errors, errors
                print("PASS 三类进账汇总及核对汇总", "首账户无记录" if skip_first else "全部账户")
            verify_assignment(page,responses)
            assert not errors, errors
            print('PASS 负责人通知、候选客户、同额及交叉比对')
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture-help", action="store_true", help="同步更新三组进账汇总与中行核对说明截图")
    run(parser.parse_args().capture_help)
