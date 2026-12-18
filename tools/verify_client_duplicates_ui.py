"""用模拟档案验证新增、改名及外勤直接选用，不连接业务接口。"""
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from verify_client_finance_tabs_ui import BASE, harness


ENTRY = BASE + '/test-client-duplicates'
SHOTS = Path('frontend/public/help/20261218')


def run():
    html = harness().replace('import Clients from', '''
    import FieldWorkEditor from '/src/views/schedule/components/FieldWorkEditor.vue';
    import Clients from''').replace('h(Clients,props)', '''props.field ? h(FieldWorkEditor, {
        record:{id:'field',type_path:['customer'], companions:[], start_at:'2026-12-18T10:00:00+08:00',
        end_at:'2026-12-18T11:00:00+08:00',location:'演示地点'}
    }) : h(Clients,props)''')
    requests, writes, errors = [], [], []
    same = dict(id='known', client_code='CL-DEMO-001', client_name='星海文化有限公司', client_short_name='星海文化',
                contact_names=['陈老师'], contact_people=[dict(name='陈老师')], client_status='active')
    other = dict(same, id='other', client_code='CL-DEMO-002', client_name='明月出版有限公司', client_short_name='明月出版',
                 contact_names=['林老师'], contact_people=[dict(name='林老师')])
    stale = False

    def candidates(exact, reasons, token='verified'):
        items = [dict(same, exact=exact, reasons=reasons)] if reasons else []
        return dict(items=items, exact_count=int(exact), total=len(items), confirmation=token if exact else None)

    def mock(route):
        request = route.request
        url = urlsplit(request.url)
        path = url.path
        if '/draft' in path:
            return route.fulfill(body='null', content_type='application/json')
        if path == '/api/clients/page':
            data = dict(items=[other], total=1)
        elif path == '/api/clients/duplicate-check':
            params = parse_qs(url.query)
            requests.append(params)
            full = params.get('client_name', [''])[0]
            short = params.get('client_short_name', [''])[0]
            reasons = []
            if full == same['client_name']:
                reasons.append('客户全称相同')
            if short == same['client_short_name']:
                reasons.append('客户简称相同')
            exact = bool(reasons)
            if '陈老师' in json.loads(params['contact_names'][0]):
                reasons.append('客户联系人同名')
            if not reasons and '星海' in full:
                reasons.append('客户名称相似')
            data = candidates(exact, reasons)
        elif path in ('/api/clients/', '/api/clients/other') and request.method in ('POST','PUT'):
            token = request.headers.get('x-client-duplicate-confirmation')
            writes.append((request.method,token,request.headers.get('x-idempotency-key')))
            if stale and token != 'fresh':
                return route.fulfill(status=409, json={'detail':dict(
                    candidates(True, ['客户简称相同'], 'fresh'), code='client_duplicate', message='请确认')})
            data = dict(request.post_data_json, id='saved')
        elif path == '/api/clients/known':
            data = same
        elif path == '/api/clients/other':
            data = other
        elif path == '/api/business-numbers/reserve':
            data = dict(number='CL-DEMO-003', token='mock-only')
        elif path == '/api/attendance/field-work/options':
            data = dict(categories=[dict(value='customer', label='客户类')], people=[])
        else:
            data = []
        route.fulfill(json=data)

    def button(root, name):
        return root.get_by_role('button', name=name, exact=True)

    def field(root, name):
        return root.locator('.el-form-item').filter(has=root.page.locator(
            'label.el-form-item__label', has_text=re.compile('^' + name + '$'))).locator('input').first

    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        context = browser.new_context(viewport=dict(width=1440, height=1000), reduced_motion='reduce')
        context.add_init_script("localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_id','demo')")
        context.route(ENTRY+'*', lambda r:r.fulfill(body=html, content_type='text/html'))
        context.route(re.compile(r'^https?://[^/]+/api/'), mock)
        page = context.new_page()
        page.set_default_timeout(8000)
        page.on('pageerror', lambda error:errors.append(str(error)))
        editors = page.locator('.client-form-dialog:visible')
        main = editors.first
        popup = page.locator('.client-duplicate-confirm:visible')
        preview = main.locator('.client-duplicate-check')
        full = field(main,'客户全称')
        short = field(main,'客户简称')
        try:
            page.goto(ENTRY)
            button(page,'新增客户').click()
            full.fill('星')
            full.fill('星海')
            full.fill('星海文化公司')
            expect(preview).to_contain_text('发现相似客户')
            assert len(requests) == 1, requests
            full.fill('')
            expect(preview).to_have_count(0)
            main.locator('.contact-names-editor summary').click()
            main.get_by_placeholder('请输入联系人姓名').first.fill('陈老师')
            expect(preview).to_contain_text('客户联系人同名')
            short.fill('星海文化')
            full.fill('星海文化有限公司')
            expect(preview).to_contain_text('客户全称相同')
            expect(preview).to_contain_text('客户简称相同')
            expect(preview).to_contain_text('客户联系人同名')
            preview.scroll_into_view_if_needed()
            page.wait_for_timeout(350)
            preview.screenshot(path=str(SHOTS/'client-duplicate-candidates.png'))
            button(preview,'打开已有档案').click()
            expect(editors).to_have_count(2)
            expect(field(editors.last,'客户简称')).to_have_value('星海文化')
            button(editors.last,'取消').click()
            expect(editors).to_have_count(1)
            expect(full).to_have_value('星海文化有限公司')
            button(main,'确定').click()
            expect(popup).to_contain_text('CL-DEMO-001')
            assert not writes
            page.wait_for_timeout(400)
            popup.screenshot(path=str(SHOTS/'client-duplicate-confirm.png'))
            original = popup.bounding_box()
            handle = popup.locator('.el-dialog__header').bounding_box()
            page.mouse.move(handle['x']+90, handle['y']+12)
            page.mouse.down()
            page.mouse.move(1439,999,steps=12)
            page.mouse.up()
            moved = popup.bounding_box()
            assert moved['x']>original['x'] and moved['x']+moved['width']<=1441 and moved['y']+moved['height']<=1001
            button(popup,'关闭窗口').click()
            expect(popup).to_have_count(0)
            expect(full).to_have_value('星海文化有限公司')
            assert not writes
            button(main,'确定').click()
            expect(popup).to_be_visible()
            page.wait_for_timeout(400)
            assert abs(popup.bounding_box()['x'] - original['x']) < 2
            stale = True
            button(popup,'确认不同客户，继续新增').click()
            expect(popup).to_contain_text('客户简称相同')
            expect(popup).not_to_contain_text('客户全称相同')
            button(popup,'确认不同客户，继续新增').click()
            expect(main).to_have_count(0)
            assert [write[:2] for write in writes] == [('POST','verified'),('POST','fresh')], writes
            assert writes[0][2] and writes[0][2] == writes[1][2]
            stale = False
            page.goto(ENTRY+'?editorClientId=other')
            expect(full).to_have_value(other['client_name'])
            full.fill(same['client_name'])
            expect(preview).to_contain_text('客户全称相同')
            assert requests[-1]['exclude_id'] == ['other']
            button(main,'确定').click()
            button(popup,'返回核对').click()
            assert len(writes)==2
            main.locator('.client-basic-region > summary').click()
            main.get_by_role('tab',name='合作信息',exact=True).click()
            button(main,'确定').click()
            button(popup,'确认不同客户，继续保存').click()
            expect(main).to_have_count(0)
            assert writes[-1][:2]==('PUT','verified')
            page.goto(ENTRY+'?field=yes')
            button(page,'新增客户信息').click()
            quick = page.locator('.el-dialog:visible').filter(has_text='保存客户').last
            field(quick,'客户全称').fill(same['client_name'])
            field(quick,'客户简称').fill(same['client_short_name'])
            expect(quick).to_contain_text('客户简称相同')
            button(quick,'保存客户').click()
            expect(popup).to_be_visible()
            page.set_viewport_size(dict(width=480,height=620))
            page.wait_for_timeout(370)
            assert popup.bounding_box()['width'] <= 449
            expect(button(popup,'返回核对')).to_be_in_viewport()
            button(popup,'选用此客户').click()
            expect(popup).to_have_count(0)
            expect(page.locator('.field-work-inline')).to_contain_text('星海文化有限公司')
            assert len(writes)==3 and not errors,(errors,writes)
            print('OK: client creation, contact matching, edit, conflicts, cancellation, drag, mobile, reuse')
        except Exception:
            print('Errors:',errors,'Requests:',requests[-3:],'Writes:',writes)
            page.screenshot(path='tmp/test-client-duplicates-failure.png')
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    run()
