"""发票设置层级验收及帮助截图；接口全部模拟，不读写业务库。"""
import json
import re
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:4179'


def run():
    compiled = urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=30).read().decode()
    vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', compiled).group(1)
    html = '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;
import Component from '/src/components/common/FinanceSettingsDialog.vue';
createApp({setup(){const open=ref(true);return()=>h('div',[h('button',{onClick:()=>open.value=true},'重新打开'),h(Component,{modelValue:open.value,'onUpdate:modelValue':v=>open.value=v})])}}).mount('#app');</script>'''.replace('VUE', json.dumps(vue))
    counts = {'subjects': 0, 'recipients': 0}
    errors = []
    logo_saves=[]
    logo_value={'logo_image':None,'logo_revision':0,'logo_settings_available':True,'company':'广州信实翻译服务有限公司'}
    out = ROOT / 'frontend/public/help/20261204'
    out.mkdir(parents=True, exist_ok=True)

    def api(route):
        path = urlsplit(route.request.url).path
        if path.endswith('/statement-access/context'):
            data = {'can_manage': False}
        elif path.endswith('/invoice-parties/subjects'):
            counts['subjects'] += 1
            data = {'items': [{'key': 'guangzhou', 'name': '演示公司', 'complete': False, 'party': {}, 'revision': 1}]}
        elif path.endswith('/invoice-workflow/settings'):
            counts['recipients'] += 1
            data = {'user_ids': ['demo-a'], 'revision': 1, 'users': [
                {'id': 'demo-a', 'name': '演示接收人甲', 'customer_department': True},
                {'id': 'demo-b', 'name': '演示接收人乙', 'customer_department': True},
            ]}
        elif path.endswith('/company-logo-settings'):
            if route.request.method=='PUT':
                body=route.request.post_data_json;assert set(body)=={'logo_image','logo_revision'};logo_saves.append(body);logo_value.update(body);logo_value['logo_revision']+=1
            data=logo_value
        else:
            data = {'items': []}
        route.fulfill(json=data)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge')
        page = browser.new_page(viewport={'width': 1400, 'height': 1000})
        page.set_default_timeout(20000)
        page.add_init_script("localStorage.setItem('user_id','11111111-1111-4111-8111-111111111111');localStorage.setItem('user_permissions',JSON.stringify(['finance:write','clients:write']));")
        # 仅在模拟接口验收时模拟正式OA环境；不改变实际环境保护。
        def production_component(route):
            response=route.fetch();code=response.text();code=re.sub(r'const localEnvironment\s*=.*?(?=\r?\n)', 'const localEnvironment = false;',code)
            route.fulfill(response=response,body=code)
        page.route(re.compile(r'/src/components/common/CustomerStatementSettings\.vue(?:\?.*)?$'),production_component)
        page.route(BASE + '/invoice-settings-test', lambda route: route.fulfill(content_type='text/html', body=html))
        page.route(BASE + '/api/**', api)
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(BASE + '/invoice-settings-test')
        dialog = page.locator('.finance-settings-dialog')
        top = dialog.locator(':scope > .el-dialog__body > div > .el-collapse')
        expect(top.locator(':scope > .el-collapse-item')).to_have_count(7)
        expect(top.get_by_role('button',name='公司Logo',exact=True)).to_be_visible()
        top.get_by_role('button', name='发票设置', exact=True).click()
        group = dialog.locator('.invoice-settings-group')
        expect(group.locator(':scope > .el-collapse-item')).to_have_count(2)
        expect(group.locator(':scope > .el-collapse-item.is-active')).to_have_count(0)
        assert counts == {'subjects': 0, 'recipients': 0}, counts
        page.screenshot(path=str(out / 'invoice-settings-collapsed.png'))
        group.get_by_role('button', name='开票主体', exact=True).click()
        expect(group.get_by_text('演示公司', exact=True)).to_be_visible()
        group.get_by_role('button', name='开票主体', exact=True).click()
        group.get_by_role('button', name='开票接收人', exact=True).click()
        expect(group.get_by_role('button', name='保存接收人', exact=True)).to_be_visible()
        page.screenshot(path=str(out / 'invoice-settings-recipients.png'))
        select = group.get_by_role('combobox', name='开票接收人', exact=True)
        select.click()
        page.get_by_role('option', name='演示接收人乙', exact=True).click()
        # 公共多选控件可能要求确认，不提交业务设置。
        confirm = page.get_by_role('button', name='确认', exact=True)
        if confirm.count() and confirm.last.is_visible():
            confirm.last.click()
        group.get_by_role('button', name='开票接收人', exact=True).click()
        dialog.locator(':scope > .el-dialog__footer').get_by_role('button', name='关闭', exact=True).click()
        expect(page.get_by_text('开票接收人有未保存的修改，是否放弃？', exact=True)).to_be_visible()
        page.get_by_role('button', name='继续编辑', exact=True).click()
        expect(dialog).to_be_visible()
        dialog.locator(':scope > .el-dialog__footer').get_by_role('button', name='关闭', exact=True).click()
        page.get_by_role('button', name='放弃修改', exact=True).click()
        expect(dialog).not_to_be_visible()
        page.get_by_role('button', name='重新打开', exact=True).click()
        expect(top.locator(':scope > .el-collapse-item.is-active')).to_have_count(0)
        top.get_by_role('button', name='发票设置', exact=True).click()
        expect(group.locator(':scope > .el-collapse-item.is-active')).to_have_count(0)
        top.get_by_role('button',name='发票设置',exact=True).click()
        top.get_by_role('button',name='公司Logo',exact=True).click()
        logo_panel=top.locator(':scope > .el-collapse-item').filter(has=page.get_by_role('button',name='公司Logo',exact=True))
        expect(logo_panel.get_by_role('group',name='公司Logo拖入或粘贴区域')).to_be_visible()
        expect(logo_panel.get_by_text('开户行',exact=True)).to_have_count(0)
        image=BytesIO();Image.new('RGB',(240,60),(20,80,150)).save(image,format='PNG')
        logo_panel.locator('input[type=file]').set_input_files({'name':'demo-logo.png','mimeType':'image/png','buffer':image.getvalue()})
        expect(logo_panel.get_by_alt_text('公司Logo预览')).to_be_visible()
        page.wait_for_timeout(500)  # 等待折叠展开动画完成，避免帮助截图截到高度过渡。
        page.screenshot(path=str(out/'company-logo-settings.png'))
        logo_panel.get_by_role('button',name='保存设置',exact=True).click()
        expect(logo_panel.get_by_role('group',name='公司Logo拖入或粘贴区域')).not_to_be_visible()
        assert len(logo_saves)==1 and logo_saves[0]['logo_image'].startswith('data:image/png;base64,')
        assert not errors, errors
        browser.close()
    print('PASS: 发票设置子分组默认折叠、按需加载、未保存提示、重新打开复位；帮助截图已生成。')


if __name__ == '__main__':
    run()
