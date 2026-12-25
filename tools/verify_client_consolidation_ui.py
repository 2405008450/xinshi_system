"""在本地 Vite 挂载客户管理，模拟客户梳理接口，业务请求均由测试拦截。"""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from verify_client_finance_tabs_ui import BASE, harness


ENTRY = BASE + '/test-client-consolidation'
SHOTS = Path('frontend/public/help/20261218')
WORKSPACE = ('form:client-consolidation', 'workspace')
LOCAL_DRAFT = 'form-drafts:client-consolidation:demo'


def item(key, section, label, value, multiple=False, selectable=True):
    return dict(key=key, section=section, label=label, value=value, multiple=multiple, selectable=selectable)


def client(n, district, person, memo):
    contact = item('contact:1', '客户联系人', person, f'联系人：{person}\n部门：国际合作部', True)
    return dict(id=str(n), client_name='星海文化有限公司', client_short_name='星海文化',
                client_code=f'CL-DEMO-00{n}', items=[
                    item('address', '客户地域', '详细地址', district),
                    contact, item('note', '其他资料', '备注', memo, True),
                    item('projects:all', '关联项目', '全部项目（共 1 个）', f'笔译（1） TP-DEMO-00{n}', True),
                ])


def run():
    html = harness().replace('<div id="app">', '<div id="app" style="height:100vh">')
    html = html.replace("import '/src/styles/theme.css';", '').replace(
        'const router=', "import '/src/styles/theme.css'; const router=")
    clients = {c['id']: c for c in [
        client(1, '海滨路 80 号', '陈老师', '按月对账'),
        client(2, '海滨路 86 号', '吴老师', '译稿保留原文排版'),
        client(3, '海滨路 88 号', '陈老师', '按月发送项目清单'),
        client(4, '海滨路 90 号', '叶老师', '交稿前请先电话确认'),
    ]}
    clients['2']['items'].append(item('domain', '基本信息', '客户领域一级', '文化传媒'))
    clients['2']['items'].append(item('empty', '基本信息', '空白资料', ''))
    changes = [
        dict(section='客户地域', label='详细地址', before='海滨路 80 号', after='海滨路 86 号', source_code='CL-DEMO-002'),
        dict(section='客户联系人', label='吴老师', before='', after='联系人：吴老师\n部门：国际合作部', source_code='CL-DEMO-002'),
        dict(section='基本信息', label='客户领域一级', before='', after='文化传媒', source_code='CL-DEMO-002'),
        dict(section='其他资料', label='备注', before='按月对账', after='按月对账\n按月发送项目清单', source_code='CL-DEMO-003'),
        *[dict(section='关联项目', label=f'笔译 · TP-DEMO-00{i}', before=f'星海文化（CL-DEMO-00{i}）', after='星海文化（CL-DEMO-001）',
               source_code=f'CL-DEMO-00{i}') for i in (2, 3)],
    ]
    requests, previews, writes, errors, histories = [], [], [], [], []
    drafts = {}
    stale = True

    def brief(c):
        return {k: v for k, v in c.items() if k != 'items'}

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
            requests.append(keyword)
            data = [brief(c) for c in clients.values() if keyword in c['client_name'] + c['client_code']]
        elif path == 'page':
            data = dict(total=0, items=[])
        elif path == 'consolidation/compare':
            data = dict(clients=[clients[id_] for id_ in req.post_data_json['client_ids']])
        elif path == 'consolidation/preview':
            previews.append(req.post_data_json)
            if len(previews) == 5:
                data = dict(changes=[], token=None, warnings=[])
            else:
                count = 1 if len(previews) == 1 else 2
                data = dict(changes=changes[-1:] if count == 1 else changes, token='mock-' + str(len(previews)),
                            warnings=[f'将把 {count} 个项目转给目标客户。来源客户档案保留，原归属保存在调整记录中。'])
        elif path == 'consolidation/apply':
            writes.append(req.post_data_json)
            if stale:
                return route.fulfill(status=409, json={'detail': '客户资料已发生变化，请重新比对。'})
            clients['1']['items'][0]['value'] = '海滨路 86 号'
            for source in ('2', '3'):
                clients[source]['items'] = [i for i in clients[source]['items'] if i['key'] != 'projects:all']
            data = {'message': '已合并客户资料'}
        elif path == 'consolidation/history':
            histories.append(params)
            data = dict(total=1, items=[dict(id='event', occurred_at='2026-12-18T01:25:00+00:00',
                        actor_name='演示人员', target_code='CL-DEMO-001', target_name='星海文化',
                        sources=[brief(clients['2']), brief(clients['3'])],
                        changes=changes + [dict(changes[-1], label=f'笔译 · TP-HISTORY-{n}') for n in range(20)])])
        else:
            data = []
        route.fulfill(json=data)

    def button(root, name):
        return root.get_by_role('button', name=name, exact=True)

    def drag_and_close(dialog):
        page.wait_for_timeout(370)
        original = dialog.bounding_box()
        handle = dialog.locator('.el-dialog__header').bounding_box()
        page.mouse.move(handle['x'] + 85, handle['y'] + 12)
        page.mouse.down()
        page.mouse.move(1439, 999, steps=12)
        page.mouse.up()
        moved = dialog.bounding_box()
        assert moved['x'] > original['x'] and moved['x'] + moved['width'] <= 1441 and moved['y'] + moved['height'] <= 1001
        button(dialog, '关闭窗口').click()
        expect(dialog).to_have_count(0)
        return original['x']

    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        context = browser.new_context(viewport=dict(width=1440, height=1000), reduced_motion='reduce')
        context.add_init_script("localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_id','demo')")
        context.route(ENTRY + '*', lambda r: r.fulfill(body=html, content_type='text/html'))
        context.route(re.compile(r'^https?://[^/]+/api/'), mock)
        page = context.new_page()
        page.expose_function('hasMergeDraft', lambda: drafts.get(WORKSPACE, {}).get('payload') is not None)
        page.set_default_timeout(9000)
        page.on('pageerror', lambda error: errors.append(str(error)))
        panel = page.locator('.client-consolidation')
        search = panel.get_by_placeholder('搜索客户编号、简称或全称')
        results = panel.locator('.search-results')
        cards = panel.locator('.profile')
        target = panel.locator('.target')
        preview = page.locator('.consolidation-preview:visible')
        history = page.locator('.consolidation-history:visible')

        def add(n):
            search.fill('星海')
            search.press('Enter')
            results.get_by_role('button').filter(has_text='CL-DEMO-00' + str(n)).click()
            expect(cards).to_have_count(n)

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
            page.wait_for_function('async present => await window.hasMergeDraft() === present', arg=present)

        def expect_cleared():
            expect_draft(False)
            reopen()
            expect(panel).to_contain_text('搜索并加入需要对比的客户')
            expect(cards).to_have_count(0)
            expect(button(panel, '预览合并')).to_be_disabled()
            expect_draft(False)

        try:
            page.goto(ENTRY)
            page.get_by_role('tab', name='客户梳理').click()
            expect(panel.get_by_role('heading', name='客户合并')).to_be_visible()
            split = page.get_by_role('region', name='客户拆分')
            expect(split).to_be_in_viewport()
            expect(split.locator('.consolidation-search')).to_be_visible()
            instructions = panel.locator('.instructions')
            expect(instructions.locator('ol')).to_be_hidden()
            expect(panel.locator('.merge-notice')).to_contain_text('全部项目')
            instructions.locator('summary').click()
            expect(instructions.locator('ol')).to_be_visible()
            expect(instructions).to_contain_text('预览合并')
            instructions.locator('summary').click()
            expect(instructions.locator('ol')).to_be_hidden()
            assert not previews and not writes
            search.fill('星')
            search.fill('星海')
            expect(results.get_by_role('button')).to_have_count(4)
            assert requests.count('星海') == 1 and '星' not in requests
            search.fill('')
            expect(results.get_by_role('button')).to_have_count(4)
            assert requests[-1] == ''
            for i in (1, 2, 3, 4):
                add(i)
            board = panel.locator('.board')
            expect(target).to_be_in_viewport()
            expect(cards.nth(3)).to_be_in_viewport()
            board.evaluate('el => { el.scrollLeft = 0 }')
            button(cards.nth(1), '设为目标').click()
            expect(target).to_contain_text('CL-DEMO-002')
            # 非首位客户作为目标，两个来源分别选资料。立即切换选项卡也应保留。
            original = cards.filter(has=page.locator('.profile-code').filter(has_text='CL-DEMO-001'))
            third = cards.filter(has=page.locator('.profile-code').filter(has_text='CL-DEMO-003'))
            original.get_by_role('checkbox', name='详细地址').check()
            third.get_by_role('checkbox', name='备注').check()
            for refresh in (False, True):
                reopen(reload=refresh)
                expect(cards).to_have_count(4)
                expect(target.locator('.profile-code')).to_contain_text('CL-DEMO-002')
                expect(original.get_by_role('checkbox', name='详细地址')).to_be_checked()
                expect(third.get_by_role('checkbox', name='备注')).to_be_checked()
                expect(original.get_by_role('checkbox', name='全部项目')).to_be_disabled()
                expect(target.locator('.pending')).to_have_count(2)
                expect(panel).to_contain_text('已选 2 项')
                assert not previews and not writes
            button(panel, '取消选择').click()
            button(cards.nth(1), '设为目标').click()
            expect(target).to_contain_text('CL-DEMO-001')
            button(cards.nth(3), '移除').click()
            expect(cards).to_have_count(3)
            expect(panel).not_to_contain_text('空白资料')
            expect(cards.nth(2).get_by_role('checkbox', name='陈老师')).to_be_enabled()
            cards.nth(2).locator('.data-row').filter(has_text='TP-DEMO-003').drag_to(target.locator('.drop-hint'))
            expect(panel).to_contain_text('已选 1 项')
            button(panel, '预览合并').click()
            expect(preview).to_contain_text('本次转移 1 个项目')
            assert previews[-1] == dict(target_id='1', selections=[dict(source_id='3', key='projects:all')])
            # 刷新仅恢复对比和已选项，不能恢复预览确认或触发正式写入。
            preview.locator('.acknowledge input').check()
            reopen()
            expect(cards).to_have_count(3)
            expect(target.locator('.profile-code')).to_contain_text('CL-DEMO-001')
            expect(panel).to_contain_text('已选 1 项')
            expect(third.get_by_role('checkbox', name='全部项目')).to_be_checked()
            assert len(previews) == 1 and not writes
            button(target, '撤销').click()
            cards.nth(2).get_by_role('checkbox', name='详细地址').check()
            cards.nth(1).get_by_role('checkbox', name='详细地址').check()
            expect(cards.nth(2).get_by_role('checkbox', name='详细地址')).not_to_be_checked()
            expect(target).to_contain_text('将替换')
            cards.nth(1).get_by_role('checkbox', name='吴老师').check()
            cards.nth(1).locator('.data-row').filter(has_text='文化传媒').drag_to(target.locator('.drop-hint'))
            expect(target).to_contain_text('文化传媒')
            cards.nth(2).get_by_role('checkbox', name='备注').check()
            expect(panel).to_contain_text('已选 4 项')
            assert len(previews) == 1 and not writes
            expect(cards.nth(1).get_by_role('checkbox', name='全部项目')).to_be_checked()
            expect(cards.nth(1).get_by_role('checkbox', name='全部项目')).to_be_disabled()
            expect(page.locator('.el-message')).to_have_count(0)
            panel.locator('.profile-body').evaluate_all('panes => panes.forEach(pane => { pane.scrollTop = 0 })')
            page.locator('.clients-page').screenshot(path=str(SHOTS / 'client-consolidation-compare.png'))
            button(panel, '预览合并').click()
            expect(preview).to_contain_text('全称或简称相同，请核对编号。CL-DEMO-002、CL-DEMO-003')
            expect(preview.locator('.acknowledge input')).not_to_be_checked()
            expect(button(preview, '确认合并')).to_be_disabled()
            expected_request = dict(target_id='1', selections=[
                dict(source_id='2', key=key) for key in ['address', 'contact:1', 'domain']
            ] + [dict(source_id='3', key='note')])
            assert previews[-1] == expected_request
            left = drag_and_close(preview)
            assert not writes
            button(panel, '预览合并').click()
            expect(preview).to_be_visible()
            page.wait_for_timeout(390)
            assert abs(preview.bounding_box()['x'] - left) < 2
            preview.screenshot(path=str(SHOTS / 'client-consolidation-preview.png'))
            preview.locator('.acknowledge input').check()
            button(preview, '确认合并').click()
            expect(preview).to_contain_text('客户资料已发生变化')
            expect(button(preview, '确认合并')).to_be_disabled()
            button(preview, '返回对比').click()
            expect_draft(True)
            reopen()
            expect(panel).to_contain_text('已选 4 项')
            expect(target.locator('.pending')).to_have_count(4)
            assert len(writes) == 1
            stale = False
            button(panel, '预览合并').click()
            preview.locator('.acknowledge input').check()
            button(preview, '确认合并').click()
            expect(preview).to_have_count(0)
            expect(panel).to_contain_text('已选 0 项')
            expect(target).to_contain_text('海滨路 86 号')
            expect(target).not_to_contain_text('海滨路 80 号')
            assert writes == [dict(expected_request, token='mock-3'), dict(expected_request, token='mock-4')]
            expect_cleared()
            for i in (1, 2, 3):
                add(i)
            cards.nth(2).get_by_role('checkbox', name='陈老师').check()
            button(panel, '预览合并').click()
            expect(preview).to_contain_text('没有可合并的变更')
            expect(button(preview, '确认合并')).to_be_disabled()
            button(preview, '返回对比').click()
            button(panel, '取消选择').click()
            button(target, '调整/修改记录').click()
            expect(history).to_contain_text('演示人员')
            history.locator('summary').filter(has_text='演示人员').click()
            expect(history.get_by_text('TP-DEMO-002', exact=False)).to_be_visible()
            expect(history.locator('tbody tr')).to_have_count(20)
            history.locator('.change-pages .btn-next').click()
            expect(history.locator('tbody tr')).to_have_count(6)
            expect(history.get_by_text('TP-HISTORY-19', exact=False)).to_be_visible()
            left = drag_and_close(history)
            button(cards.nth(1), '调整/修改记录').click()
            expect(history).to_contain_text('演示人员')
            page.wait_for_timeout(390)
            assert abs(history.bounding_box()['x'] - left) < 2
            assert [r['client_id'] for r in histories] == [['1'], ['2']]
            page.set_viewport_size(dict(width=480, height=620))
            page.wait_for_timeout(400)
            assert history.bounding_box()['width'] <= 449
            expect(button(history, '关闭')).to_be_in_viewport()
            button(history, '关闭').click()
            expect_draft(True)
            button(panel, '清空对比').click()
            expect(cards).to_have_count(0)
            expect_cleared()
            assert len(previews) == 5 and len(writes) == 2
            instructions.locator('summary').click()
            expect(instructions.locator('ol')).to_be_visible()
            expect(split).to_be_visible()
            assert panel.evaluate('section => section.scrollWidth <= section.clientWidth + 1')
            assert not errors, errors
            print('OK: search, compare, target switch, drag, overwrite, deduplication, preview, conflict, apply, '
                  'refresh/tab draft recovery, clear after success or manual reset, history')
        except Exception:
            print('Errors:', errors, 'Queries:', requests, 'Previews:', previews, 'Writes:', writes)
            Path('tmp').mkdir(exist_ok=True)
            page.screenshot(path='tmp/test-client-consolidation-failure.png')
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    run()
