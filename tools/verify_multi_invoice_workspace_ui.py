"""使用本地 Vite 和隔离接口验证多类项目发票入口、筛选和跨页合开。"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'
TYPES = {'translation': '笔译', 'interpretation': '口译', 'annotation': '标注', 'recruitment': '招聘'}


def unit(module, index=0, customer='client', currency='CNY'):
    name = TYPES[module] + '示例' + str(index)
    project = dict(id=module + str(index), project_name=name, order_no='DEMO-' + module + str(index),
                   client_id=customer, client_short_name='演示客户' if customer == 'client' else '其他客户',
                   sub_client_id=module, sub_client_short_name=name + '子客户', billing_month='2026-12',
                   invoice_required=True)
    return dict(id='shared' + str(index), ledger_root_ids=[project['id']], audit_projects=[project],
                client_id=customer, invoice_version='a' * 64, ledger_months=['2026-12'],
                invoice_required=True, unit_invoice={'invoice_status': 'unissued'}, ledger_label=name,
                ledger_amounts={currency: '10.25'})


def run():
    source = urlopen(BASE+'/src/views/project/FinanceWorkspace.vue', timeout=25).read().decode()
    vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', source).group(1)
    router = re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)', source).group(1)
    html = f"""<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
        <div id="app"></div><script type="module">
        import {{createApp}} from {json.dumps(vue)}
        import {{createRouter,createMemoryHistory}} from {json.dumps(router)}
        import ElementPlus from '/node_modules/.vite/deps/element-plus.js'
        import Finance from '/src/views/project/FinanceWorkspace.vue'
        localStorage.setItem('user_permissions',JSON.stringify(['finance:write','finance:read']))
        const router=createRouter({{history:createMemoryHistory(), routes:[{{path:'/',component:Finance}}]}})
        createApp(Finance).use(router).use(ElementPlus).mount('#app')
        </script>"""
    errors, loaded, previews = [], set(), []

    def api(route):
        path = urlsplit(route.request.url).path
        if path.startswith('/api/invoice-parties/settlement-units/'):
            module = path.split('/')[-1]
            loaded.add(module)
            items = [unit(module)]
            if module == 'translation':
                items += [unit(module, 1, currency='USD'), unit(module, 2, customer='other')]
                items += [unit(module, i) for i in range(3, 24)]
            value = {'items': items}
        elif path.endswith('/invoice-workflow/request-number'):
            value = {'request_number': 'IR-261218-001'}
        elif path.endswith('/multi/preview'):
            refs = route.request.post_data_json['unit_refs']
            previews.append(refs)
            value = dict(mode='multi', projects=[], recipients=[], subjects=[], totals={'CNY': '41.00'})
        else:
            value = dict(items=[], allowed=False, ready=True)
        route.fulfill(json=value)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge')
        ctx = browser.new_context(viewport={'width': 1580, 'height': 890}, service_workers='block')
        ctx.route(BASE + '/api/**', api)
        ctx.route(BASE + '/multi-invoice-list-test', lambda r: r.fulfill(content_type='text/html', body=html))
        page = ctx.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_default_timeout(12000)
        page.goto(BASE + '/multi-invoice-list-test')
        entry = page.get_by_role('button', name='多类项目', exact=True)
        expect(entry).to_be_visible()
        assert entry.bounding_box()['x'] < page.get_by_role('button', name='查账追账').bounding_box()['x']
        dialog = page.locator('.settlement-invoice-workspace')
        entry.click()
        expect(dialog.get_by_role('tab', name='发票')).to_be_visible()
        dialog.evaluate('(el)=>Promise.all(el.parentElement.parentElement.getAnimations({subtree:true}).filter(a=>a.effect.getTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{})))')
        initial = dialog.bounding_box()
        handle = dialog.locator('.app-window-drag-strip').bounding_box()
        x, y = handle['x'] + 100, handle['y'] + 4
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x, y + 40, steps=8)
        assert dialog.bounding_box()['y'] > initial['y'] + 10
        page.mouse.move(-1200, -1200, steps=8)
        page.mouse.up()
        assert min(dialog.bounding_box()[coord] for coord in ['x','y']) >= -1
        dialog.get_by_role('button', name='关闭窗口', exact=True).click()
        expect(dialog).to_have_count(0)
        entry.click()
        expect(dialog.get_by_role('tab', name='发票')).to_be_visible()
        dialog.evaluate('(el)=>Promise.all(el.parentElement.parentElement.getAnimations({subtree:true}).filter(a=>a.effect.getTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{})))')
        assert abs(dialog.bounding_box()['y'] - initial['y']) < 3, (dialog.bounding_box(), initial)
        expect(dialog.locator('.el-table__body tr')).to_have_count(20)
        assert loaded == set(TYPES)
        expect(dialog.locator('.el-table__header')).to_contain_text('项目类型')
        keyword = dialog.get_by_placeholder('搜索对账单、订单号、项目名称、类型')
        def checkbox(name):
            return dialog.get_by_role('checkbox', name='选择 ' + name, exact=True)

        checkbox('笔译示例0').locator('..').click()
        expect(checkbox('笔译示例0')).to_be_checked()
        expect(checkbox('笔译示例1')).to_be_disabled()
        dialog.locator('.btn-next').click()
        expect(checkbox('笔译示例2')).to_be_disabled()
        for label in ['口译', '标注', '招聘']:
            keyword.fill(label + ' DEMO')
            expect(dialog.locator('.el-table__body tr')).to_have_count(1)
            checkbox(label + '示例0').locator('..').click()
            expect(checkbox(label + '示例0')).to_be_checked()
        keyword.clear()
        expect(dialog.locator('.combined-amount')).to_contain_text('41.00')
        dialog.get_by_role('button',name='查看已选',exact=True).click()
        chosen = page.locator('.combined-selection:visible')
        expect(chosen.locator('div')).to_have_count(4)
        for label in TYPES.values():
            expect(chosen).to_contain_text(label)
        if '--help-images' in sys.argv:
            path = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261218'
            path.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=path/'multi-invoice-selection.png', animations='disabled',
                            clip=dict(x=0,y=0,width=1580,height=665))
        dialog.locator('.combined-amount').click()
        dialog.get_by_role('button', name='开票需求', exact=True).click()
        expect(page.locator('.business-invoice-request')).to_contain_text('IR-261218-001')
        assert len(previews)==1 and {ref['module'] for ref in previews[0]}==set(TYPES)
        assert {ref['unit_id'] for ref in previews[0]}=={'shared0'}
        assert not errors, errors
        browser.close()
        print('通过：多类项目入口，四类搜索，同编号跨页勾选，同母客户和币种限制，合计与开票预览。')


if __name__ == '__main__':
    run()
