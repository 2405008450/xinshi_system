"""在本地 Vite 中验证多类项目合开、回执和单类入口。所有 API 均由模拟接口接管。"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import UUID

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
PATH = '/api/interpretation-customer-finance/invoice-requests'
AT = '2026-12-18T10:00:00+08:00'
NUMBER = 'IR-261218-001'
FILE_ID = str(UUID(int=888))
FILE = 'screenshot://' + FILE_ID + '#' + 'a' * 64
MODULES = {'translation': '笔译', 'interpretation': '口译', 'annotation': '标注', 'recruitment': '招聘'}


def run():
    source = urlopen(BASE + '/src/components/common/BusinessInvoiceRequestDialog.vue', timeout=20).read().decode()
    vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', source).group(1)
    refs = [dict(client_id='c', module=module, unit_id='u', version='a' * 64) for module in MODULES]
    buyers = [dict(title='演示母客户'), dict(title='演示子客户', tax_number='DEMO-TAX-100')]
    subject = dict(title='演示主体', key='guangzhou')
    projects = [dict(id=str(UUID(int=index)), module=module, order_no=f'ORDER-{index}', project_name=f'订单{index}',
                     buyer_group='c', buyer_options=buyers, revision=index, client_id='c', totals={'CNY': '10.25'})
                for index, module in enumerate(MODULES, 1)]
    preview = dict(mode='multi', client_name='演示母客户', projects=projects, month='2026-12', subjects=[subject],
                   totals={'CNY': '41.00'}, recipients=[dict(id='receiver', name='接收人')], settings_revision=3)
    request = dict(id=str(UUID(int=500)), module='multi', revision=1, created_at=AT, request_receipts={},
                   completion_receipts={}, is_sender=True, is_recipient=False)
    actions, errors = [], []

    def api(route):
        parsed = urlsplit(route.request.url)
        path = parsed.path
        assert 'module=multi' not in parsed.query
        if path == '/api/invoice-workflow/request-number':
            value = dict(request_number=NUMBER)
        elif path == PATH + '/project/demo/preview':
            assert 'module=annotation' in parsed.query
            value = dict(preview, mode='batch', module='annotation', projects=[projects[2]])
        elif path == PATH + '/project/demo/history':
            value = dict(items=[])
        elif path == PATH + '/multi/preview':
            assert route.request.post_data_json == dict(unit_refs=refs)
            value = preview
        elif path == PATH + '/multi/send':
            data = route.request.post_data_json
            assert data['unit_refs'] == refs and data['buyer_choices'] == {'c': 1}
            assert data['request_number'] == NUMBER and data['issuer_mode'] == 'one'
            assert data['project_revisions'] == {item['id']: item['revision'] for item in projects}
            assert data['expected_user_ids'] == ['receiver'] and data['settings_revision'] == 3
            assert not {'unit_ref', 'project_ids', 'statement_refs'}.intersection(data)
            assert UUID(data['idempotency_key'])
            request['snapshot'] = {**preview, 'sender': '发送人', 'subject': subject, 'invoice_type': '电子普票',
                                   'request_number': NUMBER, 'projects': [dict(p, buyer=buyers[1]) for p in projects]}
            value = request
            actions.append('send')
        elif path == PATH + '/request/' + request['id']:
            if route.request.method == 'POST':
                data = route.request.post_data_json
                assert request['revision'] == data['revision']
                request['revision'] += 1
                action = data['action']
                actions.append(action)
                who = dict(at=AT, name='接收人')
                if action == 'receive':
                    request['has_received_request'] = True
                    request['request_receipts']['receiver'] = who
                elif action == 'upload':
                    assert data['project_id'] == projects[0]['id']
                    assert data['invoice_status'] == 'issued'
                    if data['proofs']:
                        assert FILE in data['proofs']
                    else:
                        saved_proofs = request['invoices'][data['project_id']]['proofs']
                        assert FILE in saved_proofs
                        request['proof_deletions'] = [dict(id='deletion', proofs=saved_proofs, **who)]
                        actions[-1] = 'delete'
                    request['invoices'] = {p['id']: dict(invoice_status='issued', proofs=data['proofs']) for p in projects}
                elif action == 'complete':
                    request['completed_by'] = who
                elif action == 'receive_completion':
                    request['has_received_completion'] = True
            value = request
        elif path == '/api/editor-screenshots/invoice-pdf':
            assert request['id'].encode() in route.request.post_data_buffer
            value = dict(reference=FILE)
        elif '/editor-screenshots/' + FILE_ID in path:
            route.fulfill(body=b'%PDF-1.4\n%demo', content_type='application/pdf',
                          headers={'x-editor-attachment-name': 'demo.pdf'})
            return
        else:
            assert not path.startswith(PATH), path
            value = dict(items=[], allowed=False, ready=True)
        route.fulfill(json=value)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge')
        ctx = browser.new_context(viewport={'width': 1420, 'height': 1180 if '--help-images' in sys.argv else 910}, service_workers='block')
        ctx.route(BASE + '/api/**', api)
        page = ctx.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_default_timeout(10000)
        html = f"""<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
        <div id="app"></div><script type="module">
        import {{createApp,h,shallowRef}} from {json.dumps(vue)}
        import ElementPlus from '/node_modules/.vite/deps/element-plus.js'
        import Request from '/src/components/common/BusinessInvoiceRequestDialog.vue'
        import Lifecycle from '/src/components/common/InvoiceLifecycleDialog.vue'
        const props=shallowRef(null)
        window.show=(value)=>props.value=value
        createApp({{render:()=>props.value?h(props.value.row?Lifecycle:Request,{{...props.value,modelValue:true,
          onSaved:()=>{{props.value={{...props.value,projectIds:[]}}}},
          'onUpdate:modelValue':()=>window.show(null),onClose:()=>window.show(null)}}):null}}).use(ElementPlus).mount('#app')
        </script>"""
        ctx.route(BASE + '/multi-invoice-ui-test', lambda route: route.fulfill(content_type='text/html', body=html))
        page.goto(BASE + '/multi-invoice-ui-test')
        assert not errors, errors
        page.wait_for_function('typeof window.show === "function"', timeout=30000)
        dialog = page.locator('.business-invoice-request')

        def button(name):
            return dialog.get_by_role('button', name=name, exact=True)

        def show(props):
            page.evaluate('(props) => window.show(props)', props)
            expect(dialog.locator('.multi-total')).to_contain_text('CNY 41.00')
            for label in MODULES.values():
                expect(dialog.locator('.el-table')).to_contain_text(label)

        def close():
            button('关闭窗口').click()
            expect(dialog).to_have_count(0)

        selection = dict(module='multi', unitRefs=refs)
        show(selection)
        expect(dialog.get_by_text('多主体多客户')).to_have_count(0)
        initial = dialog.bounding_box()
        handle = dialog.locator('.app-window-drag-strip').bounding_box()
        x, y = handle['x'] + 40, handle['y'] + 4
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 90, y + 25, steps=8)
        assert dialog.bounding_box()['x'] > initial['x'] + 45
        page.mouse.move(-1500, -1500, steps=8)
        page.mouse.up()
        assert min(dialog.bounding_box()[coord] for coord in ('x', 'y')) >= -1
        close()
        show(selection)
        assert abs(dialog.bounding_box()['x'] - initial['x']) < 3
        dialog.locator('.el-form-item').filter(has_text='合开发票抬头').locator('.el-select').click()
        page.get_by_role('option', name='演示子客户').click()
        if '--help-images' in sys.argv:
            path = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261218'
            path.mkdir(parents=True, exist_ok=True)
            dialog.screenshot(path=path/'multi-invoice-request.png', animations='disabled')
        button('发送开票需求').click()
        expect(dialog).to_contain_text('办理中')
        close()

        request.update(is_sender=False, is_recipient=True)
        show(dict(requestId=request['id']))
        expect(dialog.get_by_text('登记项目发票')).to_have_count(0)
        expect(dialog.locator('.app-screenshot-input')).to_have_count(1)
        button('演示子客户').first.click()
        expect(page.locator('.invoice-request-buyer:visible')).to_contain_text('DEMO-TAX-100')
        dialog.locator('.multi-total').click()
        button('发送收到回执').click()
        expect(button('已发送收到回执')).to_be_disabled()
        expect(button('开票完成')).to_be_disabled()
        def upload():
            dialog.locator('input[type=file]').first.set_input_files(
                dict(name='demo.pdf', mimeType='application/pdf', buffer=b'%PDF-1.4\n%demo'))
            button('登记已开票及附件').click()
            expect(button('开票完成')).to_be_enabled()

        upload()
        button('删除存储框').click()
        confirmation = page.locator('.el-message-box')
        expect(confirmation).to_contain_text('所有结算单元')
        if '--help-images' in sys.argv:
            confirmation.screenshot(path=path/'multi-invoice-delete.png', animations='disabled')
        confirmation.get_by_role('button', name='确认删除').click()
        expect(button('开票完成')).to_be_disabled()
        dialog.get_by_text('发票删除记录（1）').click()
        expect(dialog.locator('details[open]').filter(has_text='发票删除记录')).to_contain_text('接收人')
        upload()
        button('开票完成').click()
        expect(dialog).to_contain_text('已完成开票')
        close()

        request.update(is_sender=True, is_recipient=False)
        event = dict(id='event', kind='issue_requested', module='multi', request_id=request['id'], at=AT)
        row = dict(label='笔译单元', unit={'unit_invoice': dict(invoice_status='issued', events=[event])})
        page.evaluate('(row) => window.show({row,module:"translation"})', row)
        page.get_by_role('button', name='查看需求与回执').click()
        expect(dialog.locator('.multi-total')).to_contain_text('CNY 41.00')
        button('确认收到发票').click()
        expect(button('已确认收到发票')).to_be_disabled()
        close()
        expect(page.locator('.invoice-lifecycle-dialog')).to_be_visible()
        assert actions == ['send', 'receive', 'upload', 'delete', 'upload', 'complete', 'receive_completion'], actions
        page.evaluate('() => window.show(null)')
        page.set_viewport_size({'width': 398, 'height': 720})
        show(selection)
        expect(button('发送开票需求')).to_be_in_viewport()
        assert dialog.bounding_box()['width'] <= 367
        close()
        page.set_viewport_size({'width': 1420, 'height': 910})
        page.evaluate('() => window.show({projectId:"demo",module:"annotation"})')
        expect(dialog.get_by_text('多主体多客户')).to_be_visible()
        expect(dialog.locator('.multi-total')).to_have_count(0)
        expect(button('发送开票需求')).to_be_enabled()
        close()
        assert not errors, errors
        browser.close()
    print('四类合开、统一子客户抬头、一次上传、删除留痕、回执、笔译流程回查、弹窗拖动复位、窄屏和标注原入口通过')


if __name__ == '__main__':
    run()
