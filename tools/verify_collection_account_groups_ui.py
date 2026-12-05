"""财务设置真实组件验收；全模拟接口，不读写正式资料。"""
import json,re
from base64 import b64encode
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:4179'
COMPANIES={'guangzhou':'广州信实翻译服务有限公司','shenzhen':'广州信实翻译服务有限公司深圳分公司','shanghai':'广州信实翻译服务有限公司上海分公司'}
NAMES=['赵震锋招行','赵震锋工行','赵震锋农行','赵震锋中行','LULU微信','店铺公司微信','公司（赵震锋）支付宝']
IMAGE='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII='


def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode();vue=json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1))
    html='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from '+vue+''';import Component from '/src/components/common/FinanceSettingsDialog.vue';createApp({setup(){return()=>h(Component,{modelValue:true})}}).mount('#app')</script>'''
    summary=[{'id':str(i+1),'name':name,'active':True,'revision':1,'account_type':'bank' if i<4 else 'wallet'} for i,name in enumerate(NAMES)]
    def blank(kind='bank'):
        return {'revision':1,'account_type':kind,'bank_name':'演示开户行' if kind=='bank' else '','account_name':'演示账户' if kind=='bank' else '','account_number':'DEMO-ONLY' if kind=='bank' else '','notes':'演示备注','attachments':[]}
    companies={key:{**blank(),'notes':name+'的原备注'} for key,name in COMPANIES.items()};personal={row['id']:blank(row['account_type']) for row in summary}
    writes=[];errors=[]
    def api(route):
        req=route.request;parsed=urlsplit(req.url);path=parsed.path
        if path.endswith('/statement-access/context'):data={'can_manage':False}
        elif path.endswith('/finance/collection-accounts'):data={'companies':[{'subject_key':key,'name':name} for key,name in COMPANIES.items()],'personal':summary,'editable_environment':True}
        elif '/finance/collection-accounts/companies/' in path:
            key=path.rsplit('/',1)[-1]
            if req.method=='PUT':companies[key]={**req.post_data_json,'revision':req.post_data_json['revision']+1};writes.append((path,req.post_data_json))
            data=companies[key]
        elif path.endswith('/finance/collection-accounts/personal'):
            body=req.post_data_json;key=str(len(summary)+1);row={'id':key,'name':body['name'],'account_type':body['account_type'],'active':True,'revision':1};summary.append(row);personal[key]=blank(body['account_type']);data=row
        elif '/finance/collection-accounts/personal/' in path:
            key=path.rsplit('/',1)[-1]
            if req.method=='PUT':personal[key]={**req.post_data_json,'revision':req.post_data_json['revision']+1};writes.append((path,req.post_data_json))
            data=personal[key]
        elif path.endswith('/customer-statement-settings'):
            key=parse_qs(parsed.query).get('subject_key',['guangzhou'])[0]
            if req.method=='PUT':
                assert set(req.post_data_json)=={'revision','company','stamp_image'};writes.append((path,req.post_data_json))
            data={**companies[key],'company':COMPANIES[key],'stamp_image':'data:image/png;base64,'+IMAGE,'default_stamp':'data:image/png;base64,'+IMAGE,'logo_image':None,'logo_revision':0,'logo_settings_available':True}
        else:data={'items':[]}
        route.fulfill(json=data)
    def production_component(route):
        response=route.fetch();code=re.sub(r'const localEnvironment\s*=.*?(?=\r?\n)','const localEnvironment = false;',response.text());route.fulfill(response=response,body=code)
    out=ROOT/'frontend/public/help/20261204';out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1100});page.set_default_timeout(20000)
        page.add_init_script("localStorage.setItem('user_id','account-groups-test');localStorage.setItem('user_permissions',JSON.stringify(['finance:write','clients:write']));")
        page.route(BASE+'/account-groups-test',lambda route:route.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',api)
        page.route(re.compile(r'/src/components/common/(CollectionAccountDialog|CustomerStatementSettings)\.vue(?:\?.*)?$'),production_component)
        page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/account-groups-test')
        dialog=page.locator('.finance-settings-dialog');top=dialog.locator(':scope > .el-dialog__body > div > .el-collapse')
        expect(top.locator(':scope > .el-collapse-item')).to_have_count(7)
        statement=top.locator(':scope > .el-collapse-item').filter(has=page.get_by_role('button',name='对账单设置',exact=True));statement.get_by_role('button',name='对账单设置',exact=True).click();expect(statement.locator('input')).to_have_count(0);statement.get_by_role('button',name='对账单设置',exact=True).click()
        top.get_by_role('button',name='收款账户管理',exact=True).click()
        account=top.locator(':scope > .el-collapse-item').filter(has=page.get_by_role('button',name='收款账户管理',exact=True))
        account.get_by_role('button',name='公司账户信息',exact=True).click()
        for name in COMPANIES.values():expect(account.get_by_role('button',name=name,exact=True)).to_be_visible()
        expect(account.get_by_role('combobox')).to_have_count(0)
        page.wait_for_timeout(400);page.screenshot(path=str(out/'collection-account-groups.png'))
        def item(parent,name):return parent.locator('.el-collapse-item').filter(has=page.get_by_role('button',name=name,exact=True)).last
        def field(panel,label):return panel.locator('.el-form-item').filter(has=page.get_by_text(label,exact=True)).locator('input,textarea').first
        company=item(account,COMPANIES['guangzhou']);company.get_by_role('button',name=COMPANIES['guangzhou'],exact=True).click();expect(field(company,'开户行')).to_have_value('演示开户行');expect(field(company,'账户备注与附件')).to_have_value(COMPANIES['guangzhou']+'的原备注')
        field(company,'开户行').fill('演示更新银行');field(company,'账户备注与附件').fill('演示公司账户备注');company.locator('input[type=file]').set_input_files({'name':'company-demo.png','mimeType':'image/png','buffer':__import__('base64').b64decode(IMAGE)});expect(company.get_by_role('button',name='company-demo.png',exact=True)).to_be_visible()
        page.wait_for_timeout(400);page.screenshot(path=str(out/'collection-company-editor.png'));company.get_by_role('button',name='保存'+COMPANIES['guangzhou']+'账户资料',exact=True).click();expect(company.get_by_role('button',name='保存'+COMPANIES['guangzhou']+'账户资料',exact=True)).to_be_disabled()
        company.get_by_role('button',name=COMPANIES['guangzhou'],exact=True).click();account.get_by_role('button',name='公司账户信息',exact=True).click();account.get_by_role('button',name='个人账户信息',exact=True).click()
        for name in NAMES:expect(account.get_by_role('button',name=name,exact=True)).to_be_visible()
        for name,kind in [('演示新增银行','bank'),('演示新增微信','wallet')]:
            account.get_by_role('button',name='新增个人账户',exact=True).click();editor=page.locator('.collection-account-create');field(editor,'账户名称').fill(name)
            if kind=='wallet':editor.get_by_text('微信／支付宝（截图、附件与备注）',exact=True).click()
            editor.get_by_role('button',name='新增账户',exact=True).click();expect(editor).not_to_be_visible()
            panel=item(account,name);expect(panel.get_by_role('button',name='保存'+name+'账户资料',exact=True)).to_be_visible()
            if kind=='bank':field(panel,'开户行').fill('新银行');field(panel,'账户名').fill('演示收款人');field(panel,'账号').fill('DEMO-NEW')
            else:expect(panel.get_by_text('开户行',exact=True)).to_have_count(0)
            label='账户备注与附件' if kind=='bank' else '截图、附件与备注';field(panel,label).fill('演示新增账户说明');panel.locator('input[type=file]').set_input_files({'name':kind+'-demo.png','mimeType':'image/png','buffer':__import__('base64').b64decode(IMAGE)})
            expect(panel.get_by_role('button',name=kind+'-demo.png',exact=True)).to_be_visible();page.wait_for_timeout(400);panel.scroll_into_view_if_needed();page.screenshot(path=str(out/('collection-personal-'+kind+'.png')))
            panel.get_by_role('button',name='保存'+name+'账户资料',exact=True).click();expect(panel.get_by_role('button',name='保存'+name+'账户资料',exact=True)).to_be_disabled();panel.get_by_role('button',name=name,exact=True).click()
        top.get_by_role('button',name='收款账户管理',exact=True).click();top.get_by_role('button',name='公司印章管理',exact=True).click()
        stamps=item(top,'公司印章管理');stamps.get_by_role('button',name='公司公章',exact=True).click()
        for name in COMPANIES.values():expect(stamps.get_by_role('button',name=name,exact=True)).to_be_visible()
        stamp=item(stamps,COMPANIES['shenzhen']);stamp.get_by_role('button',name=COMPANIES['shenzhen'],exact=True).click();expect(stamp.get_by_alt_text('对账单印章预览')).to_be_visible();expect(stamp.get_by_text('开户行',exact=True)).to_have_count(0);expect(stamp.get_by_role('combobox')).to_have_count(0)
        page.wait_for_timeout(400);page.screenshot(path=str(out/'company-stamp-management.png'))
        stamp.locator('input[type=file]').set_input_files({'name':'stamp-demo.png','mimeType':'image/png','buffer':__import__('base64').b64decode(IMAGE)});stamp.get_by_role('button',name='保存设置',exact=True).click();expect(stamp.get_by_role('button',name='保存设置',exact=True)).not_to_be_visible()
        assert any(path.endswith('/companies/guangzhou') for path,_ in writes)
        assert any(path=='/api/customer-statement-settings' for path,_ in writes)
        assert not errors,errors
        browser.close()
    print('PASS: 空对账单设置保留；三家公司及个人账户分组、两类新增、附件保存、印章独立保存；帮助截图已生成。')


if __name__=='__main__':run()
