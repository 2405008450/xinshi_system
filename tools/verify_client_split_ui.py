"""在本地 Vite 客户梳理页面验证拆分。所有业务接口由模拟数据拦截。"""
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from verify_client_finance_tabs_ui import BASE, harness


ENTRY = BASE + '/test-client-split'
SHOTS = Path('frontend/public/help/20261223')
SOURCE = dict(id='demo-original', client_code='CL-DEMO-001', client_name='星海文化有限公司',
              client_short_name='星海文化', english_name='Star Sea Culture', english_short_name='')
TARGET = dict(id='demo-new', client_code='CL-DEMO-002', client_name='星海教育有限公司',
              client_short_name='星海教育', english_name='Star Sea Education', english_short_name='')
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
    dict(key='project:2', section='关联项目', label='口译 · IP-DEMO-002', value='海外课程研讨会'),
]


def button(root, name):
    return root.get_by_role('button', name=name, exact=True)


def run():
    html = harness().replace('<div id="app">', '<div id="app" style="height:100vh">')
    html = html.replace("import '/src/styles/theme.css';", '').replace(
        'const router=', "import '/src/styles/theme.css'; const router=")
    searches, previews, writes, histories, errors = [], [], [], [], []
    stale = False

    def mock(route):
        req = route.request
        url = urlsplit(req.url)
        path = url.path.removeprefix('/api/clients/')
        params = parse_qs(url.query)
        if path == 'options':
            keyword = params.get('keyword', [''])[0]
            searches.append(keyword)
            data = [SOURCE] if keyword in SOURCE['client_name'] + SOURCE['client_code'] else []
        elif path == 'page':
            data = dict(total=0, items=[])
        elif path == 'split/prepare':
            assert req.post_data_json == {'client_id': SOURCE['id']}
            data = dict(source=SOURCE, new_code='CL-DEMO-003' if stale else TARGET['client_code'],
                        items=ITEMS, token='prepare', revision='same-source')
        elif path == 'split/preview':
            previews.append(req.post_data_json)
            if stale:
                return route.fulfill(status=409, json={'detail': '客户编号已变化，请重新加载后核对'})
            counts = list(previews[-1]['assignments'].values())
            data = dict(token=f'confirm-{len(previews)}', counts=dict(original=counts.count(1), created=counts.count(2)),
                        warnings=['分给新客户的资料将从原客户移出。已生成的财务单据和历史记录保留原归属。'])
        elif path == 'split/apply':
            writes.append(req.post_data_json)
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
        history = page.locator('.consolidation-history:visible')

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
            choose(2, 1)
            choose(5, 2)
            expect(rows.nth(6)).to_contain_text('2 星海教育')
            choose(6, 1)
            expect(rows.nth(5)).to_contain_text('1 星海文化')
            choose(8, 1)
            choose(9, 2)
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
            review.click()
            expect(preview).to_contain_text('原客户保留 6 项')
            expect(preview).to_contain_text('新客户接收 4 项')
            assert not writes
            initial_x = drag_and_close()
            review.click()
            expect(preview).to_be_visible()
            page.wait_for_timeout(420)
            assert abs(preview.bounding_box()['x'] - initial_x) < 2
            preview.screenshot(path=str(SHOTS / 'client-split-preview.png'))
            button(preview, '返回调整').click()
            assert not writes
            page.set_viewport_size(dict(width=480, height=620))
            page.wait_for_timeout(300)
            assert panel.evaluate('el => el.scrollWidth <= el.clientWidth + 1')
            choose(7, 2)
            expect(rows.nth(7)).to_contain_text('2 星海教育')
            choose(7, 1)
            review.click()
            expect(confirm).to_be_in_viewport()
            assert preview.bounding_box()['width'] <= 449
            preview.locator('.el-dialog__body').evaluate('el => { el.scrollTop = el.scrollHeight }')
            expect(confirm).to_be_in_viewport()
            confirm.click()
            expect(preview).to_have_count(0)
            expect(panel).to_contain_text('已完成拆分')
            expected = dict(client_id=SOURCE['id'], new_code=TARGET['client_code'],
                            client_name=TARGET['client_name'], client_short_name=TARGET['client_short_name'],
                            english_name=TARGET['english_name'], english_short_name='',
                            assignments={row['key']: 2 if i in (1, 3, 4, 9) else 1 for i, row in enumerate(ITEMS)})
            assert previews == [dict(expected, token='prepare')] * 3
            assert writes == [dict(expected, token='confirm-3')]
            for client in (SOURCE, TARGET):
                button(panel, client['client_short_name'] + ' · 调整/修改记录').click()
                expect(history).to_contain_text('演示人员')
                expect(history).to_contain_text('客户拆分')
                button(history, '关闭').click()
            assert histories == [SOURCE['id'], SOURCE['id'], TARGET['id']]
            select()
            names.nth(0).fill('另一家有限公司')
            names.nth(1).fill('另一家')
            names.nth(2).fill('')
            for i in range(len(ITEMS)):
                if i != 6:
                    choose(i, 1)
            expect(review).to_be_disabled()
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
            assert len(writes) == 1 and not errors, errors
            print('OK: instructions, search, names, drag, linked assignments, preview, mobile, save, history, conflicts')
        finally:
            browser.close()


if __name__ == '__main__':
    run()
