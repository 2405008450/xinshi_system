"""只挂载本地 Vue 页面。浏览器业务接口全部模拟，禁止发送实际会话消息。"""
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from verify_client_finance_tabs_ui import BASE, harness

ENTRY = BASE + '/test-client-conversion'
SHOTS = Path('frontend/public/help/20261216')


def run():
    html = harness()
    posts, errors = [], []
    client = dict(id='demo', client_code='CL-DEMO', client_status='active', sub_clients=[],
                  customer_type='个人客户', client_short_name='小林', client_name='林一',
                  contact_people=[dict(name='小林', contact_method='微信：示例账号')], contact_names=['小林'],
                  updated_at='2026-12-16T08:00:00+08:00')
    items, snapshots = [], {}

    def mock(route):
        path = urlsplit(route.request.url).path
        if route.request.method == 'POST':
            posts.append(path)
        api = '/api/clients/demo/conversions'
        if path == '/api/clients/demo':
            data = client
        elif path.startswith(api):
            if route.request.method == 'POST' and path == api:
                req = route.request.post_data_json
                old = dict(client)
                for name in ('client_name', 'client_short_name', 'customer_type', 'full_address'):
                    client[name] = req[name]
                if req['direction'] == 'entity_to_entity':
                    client['contact_people'] = req['contact_people']
                if req['direction'] == 'entity_to_person':
                    client['contact_people'] = [p for p in old['contact_people'] if p['name'] == req['source_contact']]
                client['contact_names'] = [p['name'] for p in client['contact_people']]
                code = str(len(items)+1)
                items.insert(0, dict(id=code, actor_name='演示用户', direction=req['direction'],
                                     before=old['client_short_name'], after=client['client_short_name'],
                                     occurred_at='2026-12-16T09:30:00+08:00', reason=req['reason'], can_adjust=True))
                snapshots[code] = dict(before=old, after=dict(client))
            elif path.endswith('/adjust'):
                items[0].update(can_adjust=False, adjustment=dict(actor_name='演示用户', chat_count=2,
                    occurred_at='2026-12-16T09:40:00+08:00', business_counts={'工作报告':3}, notified_chat_id='demo'))
            elif path != api:
                return route.fulfill(json=snapshots[path.split('/')[-1]])
            data = dict(current=client, items=items, version='v1', contacts_visible=True,
                        suggested_contacts=client['contact_people'] if client['customer_type']=='个人客户' else [])
        else:
            data = []
        route.fulfill(json=data)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        context = browser.new_context(viewport=dict(width=1500, height=960), reduced_motion='reduce')
        context.add_init_script("localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_id','demo')")
        context.route(ENTRY+'*', lambda r:r.fulfill(body=html, content_type='text/html'))
        context.route(re.compile(r'^https?://[^/]+/api/'), mock)
        page = context.new_page()
        page.set_default_timeout(7000)
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(ENTRY+'?editorClientId=demo')
        parent = page.locator('.client-form-dialog:visible')
        parent.get_by_role('tab', name='客户转化/推荐').click()
        section = parent.locator('.client-conversions')
        form = page.locator('.client-conversion-form:visible')

        def button(root, label):
            return root.get_by_role('button', name=label, exact=True)

        def fill(short, name):
            form.get_by_placeholder('填写客户简称', exact=True).fill(short)
            form.get_by_placeholder('填写客户全称', exact=True).fill(name)

        def save():
            button(form, '确认转换').click()
            expect(form).to_have_count(0)

        expect(button(section, '个人转实体')).to_be_enabled()
        expect(button(section, '实体转个人')).to_be_disabled()
        section.get_by_text('个人转实体使用提示').click()
        expect(section).to_contain_text('@所有人')
        section.get_by_text('个人转实体使用提示').click()
        button(section, '个人转实体').click()
        expect(form).to_contain_text('示例账号')
        page.wait_for_timeout(420)
        origin = form.bounding_box()
        handle = form.locator('.el-dialog__header').bounding_box()
        page.mouse.move(handle['x']+260, handle['y']+14)
        page.mouse.down()
        page.mouse.move(1499, 958, steps=15)
        page.mouse.up()
        moved = form.bounding_box()
        assert moved['x'] > origin['x'] and moved['x'] + moved['width'] <= 1501 and moved['y']+moved['height']<=961, (origin, moved)
        button(form, '关闭窗口').click()
        expect(form).to_have_count(0)
        button(section, '个人转实体').click()
        page.wait_for_timeout(420)
        assert abs(origin['x']-form.bounding_box()['x'])<2
        button(form, '确认转换').click()
        expect(form.locator('.is-error').first).to_be_visible()
        fill('示例科技','示例科技有限公司')
        form.get_by_placeholder('可填写核实', exact=False).fill('已与联系人核实，委托方为公司')
        form.locator('.customer-region-section summary').click()
        form.get_by_placeholder('手工填写街道', exact=False).fill('示例路 8 号')
        expect(button(form, '确认转换')).to_be_in_viewport()
        save()
        expect(button(section,'调整过往记录')).to_be_enabled()
        expect(button(section,'实体转实体')).to_be_enabled()
        expect(page.locator('.el-message:visible').first).to_have_count(0)
        parent.screenshot(path=str(SHOTS/'client-conversion.png'))
        button(section, '小林').first.click()
        panel = page.locator('.el-popover:visible').filter(has_text='转换前客户详情')
        expect(panel).to_contain_text('示例账号')
        expect(panel.locator('.conversion-detail')).to_have_css('overflow-y','auto')
        section.locator('header strong').first.click()
        button(section, '调整过往记录').click()
        confirm = page.locator('.el-message-box:visible')
        expect(confirm).to_contain_text('@所有人')
        button(confirm,'取消').click()
        expect(confirm).to_have_count(0)
        assert posts == ['/api/clients/demo/conversions'], posts
        button(section,'调整过往记录').click()
        button(confirm,'确认调整').click()
        expect(section).to_contain_text('已在最新会话通知所有人')
        expect(button(section,'调整过往记录')).to_be_disabled()
        button(section,'实体转实体').click()
        fill('示例学院','示例技术学院')
        form.locator('.contact-names-editor summary').click()
        form.get_by_placeholder('请输入联系人姓名').first.fill('陈老师')
        button(form,'添加客户联系人').click()
        form.get_by_placeholder('请输入联系人姓名').last.fill('李老师')
        save()
        button(section,'实体转个人').click()
        form.locator('.el-select').first.click()
        page.locator('.el-select-dropdown:visible').get_by_text('李老师',exact=True).click()
        expect(form.get_by_placeholder('填写客户简称',exact=True)).to_have_value('李老师')
        page.set_viewport_size(dict(width=620,height=610))
        page.wait_for_timeout(350)
        assert form.bounding_box()['width']<=589, form.evaluate("e=>[e.outerHTML.slice(0,500),getComputedStyle(e).minWidth,getComputedStyle(e).maxWidth,e.getBoundingClientRect().width]")
        expect(button(form,'确认转换')).to_be_in_viewport()
        save()
        page.set_viewport_size(dict(width=1500,height=960))
        parent.get_by_role('tab',name='基本信息',exact=True).click()
        expect(parent.locator('input').filter(visible=True).first).to_be_visible()
        assert '李老师' in parent.locator('input').evaluate_all('els=>els.map(el=>el.value)')
        assert len(posts)==4 and not errors, (posts,errors)
        print('OK: conversions, contact preview, snapshot, confirmation, adjustment, nested form, small viewport')
        browser.close()


if __name__ == '__main__':
    run()
