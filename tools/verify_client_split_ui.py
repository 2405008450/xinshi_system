"""在本地 Vite 客户梳理页面验证拆分。所有业务接口由模拟数据拦截。"""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from verify_client_finance_tabs_ui import BASE, harness


ENTRY = BASE + '/test-client-split'
SHOTS = Path('frontend/public/help/20261223')
WORKSPACE = ('form:client-split', 'workspace')
LOCAL_DRAFT = 'form-drafts:client-split:demo'
SOURCE = dict(id='demo-original', client_code='CL-DEMO-001', client_name='星海文化有限公司',
              client_short_name='星海文化', english_name='Star Sea Culture', english_short_name='')
TARGET = dict(id='demo-new', client_code='CL-DEMO-002', client_name='星海教育有限公司',
              client_short_name='星海教育', english_name='Star Sea Education', english_short_name='')
DUPLICATE = dict(id='demo-existing', client_code='CL-DEMO-009', client_name='星海教学有限公司',
                 client_short_name='星海教学', reasons=['客户简称相同'])
ITEMS = [
    dict(key='sector', section='基本信息', label='客户领域一级', value='文化传媒'),
    dict(key='address', section='客户地域', label='详细地址', value='海滨路 80 号'),
    dict(key='contact:1', section='客户联系人', label='陈老师', value='国际合作部 · 负责文化交流活动'),
    dict(key='contact:2', section='客户联系人', label='吴老师', value='教研部 · 负责课程资料'),
    dict(key='note', section='其他资料', label='备注', value='译稿交付前请先发一份样稿。'),
    dict(key='period', section='财务信息', label='付款账期', value='月结 30 天', group='settlement'),
    dict(key='mode', section='财务信息', label='结算模式', value='多单合并结算', group='settlement'),
    dict(key='invoice', section='财务信息', label='开票抬头', value='星海文化有限公司'),
    dict(key='project:1', section='关联项目', label='笔译 · TP-DEMO-001', value='国际文化交流活动手册'),
    dict(key='project:2', section='关联项目', label='口译 · IP-DEMO-002',
         value='海外课程研讨会\n新咨询 · EQ-DEMO-002 · 海外课程研讨会 · 客户来源 转介绍\n只选 2 时，以上记录一并转移。'),
]
RECEIPTS = [
    dict(label='进账核对 · IP-DEMO-002', detail='进账匹配、原付款登记关联、分派客户随项目转移，原凭证、流水和分派人员保留。'),
    dict(label='付款户名绑定 · 星海课程中心',
         detail='进账核对 · IP-DEMO-002。绑定转给新客户后，同一收款账户下该付款户名的后续进账将按新归属自动匹配。'),
]
for item in ITEMS:
    item['share_mode'] = {'contact': 'single', 'project': 'reference'}.get(item['key'].split(':')[0], 'copy')


def button(root, name):
    return root.get_by_role('button', name=name, exact=True)


def run():
    html = harness().replace('<div id="app">', '<div id="app" style="height:100vh">')
    html = html.replace("import '/src/styles/theme.css';", '').replace(
        'const router=', "import '/src/styles/theme.css'; const router=")
    searches, previews, writes, histories, errors = [], [], [], [], []
    drafts, details, prepares = {}, [], []
    stale = False

    def mock(route):
        req = route.request
        url = urlsplit(req.url)
        path = url.path.removeprefix('/api/clients/')
        params = parse_qs(url.query)
        if url.path == '/api/editor-drafts':
            key = (params['namespace'][0], params['key'][0])
            data = drafts.get(key, dict(payload=None, revision=0))
        elif url.path == '/api/editor-drafts/batch':
            data = []
            for change in req.post_data_json['drafts']:
                key = (change['namespace'], change['key'])
                revision = drafts.get(key, {}).get('revision', 0)
                if change['revision'] != revision:
                    data.append(dict(change, conflict=True, revision=revision))
                    continue
                drafts[key] = dict(change, revision=revision + 1,
                                   updated_at=datetime.now(timezone(timedelta(hours=8))).isoformat())
                data.append(drafts[key])
        elif path == 'options':
            keyword = params.get('keyword', [''])[0]
            searches.append(keyword)
            data = [SOURCE] if keyword in SOURCE['client_name'] + SOURCE['client_code'] else []
        elif path == 'page':
            data = dict(total=0, items=[])
        elif path == DUPLICATE['id']:
            details.append((req.method, path))
            data = dict(DUPLICATE, sub_clients=[], contact_names=[], contact_people=[], customer_type='企业客户',
                        cohort_info=dict(project_modules=[]))
        elif path == 'duplicate-check' or path.endswith(('/history', '/records', '/page')) and path != 'consolidation/history':
            data = dict(total=0, items=[])
        elif path == 'split/prepare':
            assert req.post_data_json == {'client_id': SOURCE['id']}
            prepares.append(req.post_data_json)
            data = dict(source=SOURCE, new_code='CL-DEMO-003' if stale else TARGET['client_code'],
                        items=ITEMS, token=f'prepare-{len(prepares)}', revision='same-source')
        elif path == 'split/preview':
            previews.append(req.post_data_json)
            assert previews[-1]['token'] == f'prepare-{len(prepares)}'
            if previews[-1]['client_short_name'] == DUPLICATE['client_short_name']:
                detail = dict(code='client_duplicate', message='新客户的全称或简称与已有客户重复，请核对后修改',
                              items=[DUPLICATE])
                return route.fulfill(status=422, json=dict(detail=detail))
            if stale:
                return route.fulfill(status=409, json={'detail': '客户编号已变化，请重新加载后核对'})
            assignments = previews[-1]['assignments']
            counts = list(assignments.values())
            transfers_receipts = assignments['project:2'] == 2
            data = dict(token=f'confirm-{len(previews)}',
                        receipts=RECEIPTS if transfers_receipts else [], binding_count=int(transfers_receipts),
                        counts=dict(original=counts.count(1) + counts.count('both'),
                                    created=counts.count(2) + counts.count('both')),
                        warnings=['只选 2 的资料将转入新客户。原始凭证、流水和历史记录保留，转移不重复记账。',
                                  '双选的 4 项资料将保留在原客户，并复制到新客户。',
                                  '双选的 1 组项目或新咨询可在双方的「合作项目」中查看，仍归原客户，不重复统计。'])
        elif path == 'split/apply':
            writes.append(req.post_data_json)
            if writes[-1]['assignments']['project:2'] == 2 and any(
                    writes[-1].get(field) is not True for field in ('confirm_receipts', 'confirm_bindings')):
                return route.fulfill(status=422, json={'detail': '请确认收款资料及付款户名绑定'})
            data = dict(client_id=SOURCE['id'], new_client_id=TARGET['id'], new_code=TARGET['client_code'],
                        message='已拆分客户')
        elif path == 'consolidation/history':
            histories.append(params['client_id'][0])
            change = dict(section='客户拆分', label='新增客户', before=SOURCE['client_short_name'],
                          after=TARGET['client_short_name'], source_code=SOURCE['client_code'])
            record = dict(id='event', occurred_at='2026-12-23T10:15:00+08:00', actor_name='演示人员',
                          target_code=TARGET['client_code'], target_name=TARGET['client_name'],
                          sources=[SOURCE], changes=[change])
            data = dict(total=int(bool(writes)), items=[record] if writes else [])
        else:
            data = []
        route.fulfill(json=data)

    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        context = browser.new_context(viewport=dict(width=1440, height=1120), reduced_motion='reduce')
        context.add_init_script("localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_id','demo')")
        context.route(ENTRY + '*', lambda route: route.fulfill(body=html, content_type='text/html'))
        context.route(re.compile(r'^https?://[^/]+/api/'), mock)
        page = context.new_page()
        page.expose_function('hasSplitDraft', lambda: drafts.get(WORKSPACE, {}).get('payload') is not None)
        page.set_default_timeout(9000)
        page.on('pageerror', lambda error: errors.append(str(error)))
        panel = page.get_by_role('region', name='客户拆分')
        instructions = panel.locator('.instructions')
        search = panel.get_by_role('textbox', name='查找要拆分的客户')
        names = panel.locator('.split-names input')
        handles = panel.locator('.split-handle')
        rows = panel.locator('.split-item')
        review = button(panel, '预览拆分')
        preview = page.locator('.client-split-preview:visible')
        confirm = button(preview, '确认拆分并保存')
        receipts = preview.locator('.receipt-review')
        receipt_check = receipts.locator('label').filter(has_text='已核对以上收款资料')
        binding_check = receipts.locator('label').filter(has_text='确认转移 1 个付款户名绑定')
        history = page.locator('.consolidation-history:visible')
        message = page.locator('.el-message-box:visible')

        def select():
            search.fill('星海')
            search.press('Enter')
            panel.locator('.search-results button').filter(has_text=SOURCE['client_code']).click()
            expect(rows).to_have_count(len(ITEMS))
            expect(names.nth(0)).to_have_value(SOURCE['client_name'])
            expect(names.nth(1)).to_have_value(SOURCE['client_short_name'])
            expect(names.nth(2)).to_have_value(SOURCE['english_name'])

        def choose(index, side):
            rows.nth(index).locator(f'[data-choice="{side}"]').click()

        def expect_choice(index, *sides):
            row = rows.nth(index)
            for side in (1, 2):
                expect(row.locator(f'[data-choice="{side}"]')).to_have_attribute(
                    'aria-pressed', 'true' if side in sides else 'false')
            expect(row.locator('.assigned-name')).to_have_count(len(sides))

        def double_choice(notice, *, accept=True):
            expect(message).to_contain_text('确认同时选择两家客户')
            expect(message).to_contain_text(notice)
            button(message, '确认双选' if accept else '取消').click()
            expect(message).to_have_count(0)

        def reopen(*, reload=True):
            if reload:
                page.reload()
            else:
                page.get_by_role('tab', name='客户列表', exact=True).click()
                expect(panel).to_be_hidden()
            page.get_by_role('tab', name='客户梳理', exact=True).click()
            expect(panel).to_be_visible()
            expect(preview).to_have_count(0)

        def expect_draft(present):
            page.wait_for_function("""([key, present]) =>
                !!JSON.parse(localStorage.getItem(key) || '{}').workspace === present""",
                arg=[LOCAL_DRAFT, present])
            page.wait_for_function('async present => await window.hasSplitDraft() === present', arg=present)

        def expect_cleared():
            expect_draft(False)
            before = len(prepares)
            reopen()
            expect(panel).to_contain_text('选择需要拆分的客户')
            expect(rows).to_have_count(0)
            expect(search).to_have_value('')
            expect_draft(False)
            assert len(prepares) == before

        def check_receipts(*, binding_first=False):
            expect(receipts).to_contain_text('随项目转移的收款资料')
            expect(receipts).to_contain_text('星海文化（CL-DEMO-001） → 星海教育（CL-DEMO-002）')
            expect(receipts).not_to_contain_text('TP-DEMO-001')
            for item in RECEIPTS:
                expect(receipts).to_contain_text(item['label'])
                expect(receipts).to_contain_text(item['detail'])
            first, second = (binding_check, receipt_check) if binding_first else (receipt_check, binding_check)
            for label in (first, second):
                expect(label.get_by_role('checkbox')).not_to_be_checked()
            expect(confirm).to_be_disabled()
            first.click()
            expect(first.get_by_role('checkbox')).to_be_checked()
            expect(confirm).to_be_disabled()
            second.click()
            expect(second.get_by_role('checkbox')).to_be_checked()
            expect(confirm).to_be_enabled()
            assert not writes

        def drag_and_close():
            page.wait_for_timeout(420)
            original = preview.bounding_box()
            handle = preview.locator('.el-dialog__header').bounding_box()
            page.mouse.move(handle['x'] + 85, handle['y'] + 12)
            page.mouse.down()
            page.mouse.move(1439, 1119, steps=12)
            page.mouse.up()
            moved = preview.bounding_box()
            assert moved['x'] > original['x'] and moved['x'] + moved['width'] <= 1441
            assert moved['y'] + moved['height'] <= 1121
            button(preview, '关闭窗口').click()
            expect(preview).to_have_count(0)
            return original['x']

        try:
            page.goto(ENTRY)
            page.get_by_role('tab', name='客户梳理').click()
            expect(panel.get_by_role('heading', name='客户拆分')).to_be_visible()
            expect(instructions.locator('ol')).to_be_hidden()
            instructions.locator('summary').click()
            expect(instructions.locator('ol')).to_be_visible()
            expect(instructions).to_contain_text('数字只用于区分客户')
            expect(instructions).to_contain_text('确认拆分并保存')
            instructions.locator('summary').click()
            expect(instructions.locator('ol')).to_be_hidden()
            select()
            assert '星海' in searches
            button(panel, '调整/修改记录').click()
            expect(history).to_contain_text('暂无调整记录')
            button(history, '关闭').click()
            columns = panel.locator('.split-column')
            for i, client in enumerate((SOURCE, TARGET)):
                expect(columns.nth(i).locator('.split-item')).to_have_count(5)
                code = panel.locator('.code-field input').nth(i)
                expect(code).to_have_value(client['client_code'])
                expect(code).not_to_be_editable()
            expect(review).to_be_disabled()
            expect(rows.first.locator('button').first).to_be_disabled()
            names.nth(0).fill(TARGET['client_name'])
            expect(rows.first.locator('button').first).to_be_disabled()
            names.nth(1).fill(TARGET['client_short_name'])
            names.nth(2).fill(TARGET['english_name'])
            expect(rows.first.locator('button').first).to_be_enabled()
            handles.nth(0).drag_to(rows.nth(0))
            handles.nth(1).drag_to(rows.nth(1))
            handles.nth(1).drag_to(rows.nth(3))
            expect(handles.nth(0)).to_contain_text('星海文化')
            expect(handles.nth(1)).to_contain_text('星海教育')
            expect(rows.nth(0)).to_contain_text('1 星海文化')
            expect(rows.nth(1)).to_contain_text('2 星海教育')
            choose(0, 2)
            double_choice('原客户保留此项', accept=False)
            expect_choice(0, 1)
            handles.nth(1).drag_to(rows.nth(0))
            double_choice('原客户保留此项')
            expect_choice(0, 1, 2)
            choose(0, 2)
            expect_choice(0, 1)
            expect(rows.nth(2)).to_contain_text('仅单选')
            choose(2, 2)
            choose(2, 1)
            expect_choice(2, 1)
            expect(message).to_have_count(0)
            choose(5, 2)
            expect(rows.nth(6)).to_contain_text('2 星海教育')
            choose(6, 1)
            double_choice('联动资料（共 2 项）')
            expect_choice(5, 1, 2)
            expect_choice(6, 1, 2)
            choose(8, 1)
            choose(8, 2)
            double_choice('不重复统计')
            expect_choice(8, 1, 2)
            expect(rows.nth(8)).to_contain_text('（归属）')
            expect(rows.nth(8)).to_contain_text('（仅查看）')
            choose(9, 2)
            expect(rows.nth(9)).to_contain_text('新咨询 · EQ-DEMO-002')
            expect(rows.nth(9)).to_contain_text('只选 2 时，以上记录一并转移。')
            for refresh in (False, True):
                reopen(reload=refresh)
                expect(panel).to_contain_text('已恢复拆分草稿')
                expect(names.nth(0)).to_have_value(TARGET['client_name'])
                expect(names.nth(1)).to_have_value(TARGET['client_short_name'])
                expect(names.nth(2)).to_have_value(TARGET['english_name'])
                expect_choice(2, 1)
                expect_choice(3, 2)
                expect_choice(4)
                for i in (5, 6, 8):
                    expect_choice(i, 1, 2)
                expect_choice(9, 2)
                expect(message).to_have_count(0)
            expect(review).to_be_disabled()
            button(panel, '定位未分配（2）').click()
            expect(rows.nth(4)).to_be_focused()
            assert not previews and not writes
            page.mouse.move(1, 1)
            page.wait_for_timeout(400)
            panel.screenshot(path=str(SHOTS / 'client-split.png'))
            choose(4, 2)
            choose(7, 1)
            expect(review).to_be_enabled()
            choose(7, 1)
            expect(review).to_be_disabled()
            choose(7, 1)
            # 重名详情展开后打开现有档案。返回修改名字，已分配的资料仍完整。
            names.nth(1).fill(DUPLICATE['client_short_name'])
            review.click()
            duplicate = panel.locator('.duplicate-panel')
            expect(duplicate.locator('summary')).to_contain_text('查看重名客户（1）')
            expect(duplicate.locator('.duplicate-candidates')).to_be_hidden()
            duplicate.locator('summary').click()
            expect(duplicate).to_contain_text(DUPLICATE['client_code'])
            expect(duplicate).to_contain_text(DUPLICATE['client_name'])
            expect(duplicate).to_contain_text('客户简称相同')
            duplicate.screenshot(path=str(SHOTS / 'client-split-duplicate.png'))
            button(duplicate, '打开已有档案').click()
            editor = page.locator('.client-form-dialog:visible')
            expect(editor).to_be_visible()
            expect(editor.get_by_role('tab', name='基本信息', exact=True)).to_have_attribute('aria-selected', 'true')
            expect(editor.locator('.el-form-item').filter(has_text='客户全称').locator('input').first).to_have_value(
                DUPLICATE['client_name'])
            button(editor, '关闭窗口').click()
            expect(editor).to_have_count(0)
            assert details == [('GET', DUPLICATE['id'])] and not writes
            names.nth(1).fill(TARGET['client_short_name'])
            expect(duplicate).to_have_count(0)
            expect_choice(8, 1, 2)
            expect_draft(True)
            review.click()
            expect(preview).to_contain_text('原客户保留 6 项')
            expect(preview).to_contain_text('新客户接收 7 项')
            expect(preview.locator('.preview-item').filter(has_text='两边各一份')).to_have_count(4)
            expect(preview.locator('.preview-item').filter(has_text='实际归属')).to_have_count(1)
            expect(preview.locator('.preview-item').filter(has_text='仅查看')).to_have_count(1)
            expect(preview.locator('article[data-side="1"]')).not_to_contain_text('EQ-DEMO-002')
            expect(preview.locator('article[data-side="2"]')).to_contain_text('EQ-DEMO-002')
            assert not writes
            initial_x = drag_and_close()
            review.click()
            expect(preview).to_be_visible()
            page.wait_for_timeout(420)
            assert abs(preview.bounding_box()['x'] - initial_x) < 2
            preview.screenshot(path=str(SHOTS / 'client-split-preview.png'))
            check_receipts()
            page.mouse.move(1, 1)
            receipts.screenshot(path=str(SHOTS / 'client-split-receipts.png'))
            button(preview, '返回调整').click()
            expect(preview).to_have_count(0)
            review.click()
            check_receipts(binding_first=True)
            # 刷新时保留选择，重新取编号和预览凭据，不能自动提交。
            reopen()
            expect(panel).to_contain_text('已恢复拆分草稿')
            expect(review).to_be_enabled()
            expect_choice(8, 1, 2)
            assert not writes
            page.set_viewport_size(dict(width=480, height=620))
            page.wait_for_timeout(300)
            assert panel.evaluate('el => el.scrollWidth <= el.clientWidth + 1')
            choose(7, 2)
            double_choice('原客户保留此项')
            expect(rows.nth(7)).to_contain_text('2 星海教育')
            choose(7, 2)
            expect_choice(7, 1)
            review.click()
            expect(confirm).to_be_in_viewport()
            assert preview.bounding_box()['width'] <= 449
            check_receipts()
            preview.locator('.el-dialog__body').evaluate('el => { el.scrollTop = el.scrollHeight }')
            expect(confirm).to_be_in_viewport()
            confirm.click()
            expect(preview).to_have_count(0)
            expect(panel).to_contain_text('已完成拆分')
            expected = dict(client_id=SOURCE['id'], new_code=TARGET['client_code'],
                            client_name=TARGET['client_name'], client_short_name=TARGET['client_short_name'],
                            english_name=TARGET['english_name'], english_short_name='',
                            assignments={row['key']: 'both' if i in (5, 6, 8) else 2 if i in (1, 3, 4, 9) else 1
                                         for i, row in enumerate(ITEMS)})
            assert len(previews) == 5 and previews[-1]['token'] != previews[-2]['token']
            assert all({k: v for k, v in payload.items() if k != 'token'} == expected for payload in previews[1:])
            assert writes == [dict(expected, token='confirm-5', confirm_receipts=True, confirm_bindings=True)]
            for client in (SOURCE, TARGET):
                button(panel, client['client_short_name'] + ' · 调整/修改记录').click()
                expect(history).to_contain_text('演示人员')
                expect(history).to_contain_text('客户拆分')
                button(history, '关闭').click()
            assert histories == [SOURCE['id'], SOURCE['id'], TARGET['id']]
            expect_cleared()
            select()
            names.nth(0).fill('另一家有限公司')
            names.nth(1).fill('另一家')
            names.nth(2).fill('')
            for i in range(len(ITEMS)):
                if i != 6:
                    choose(i, 1)
            expect(review).to_be_disabled()
            choose(4, 1)
            choose(4, 2)
            stale = True
            review.click()
            expect(panel).to_contain_text('客户编号已变化')
            expect(review).to_be_disabled()
            button(panel, '重新加载').click()
            expect(review).to_be_enabled()
            expect(names.nth(1)).to_have_value('另一家')
            expect(rows.nth(4)).to_contain_text('2 另一家')
            expect(panel.locator('.code-field input').nth(1)).to_have_value('CL-DEMO-003')
            expect_draft(True)
            button(panel, '清空').click()
            button(message, '继续').click()
            expect(rows).to_have_count(0)
            expect_cleared()
            assert len(writes) == 1 and not errors, errors
            print('OK: search, drag, double confirmation, exclusive contacts, shared references, duplicate details, '
                  'draft restore/clear, preview, receipt and payer confirmations, mobile, save, history, conflicts')
        except Exception:
            print('Errors:', errors, 'Previews:', previews, 'Writes:', writes)
            page.screenshot(path=str(SHOTS / 'client-split-failure.png'))
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    run()
