"""共用账户实际组件验收；模拟服务端、四类窗口、旧选项导入及帮助截图。"""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:4179'
UID='11111111-1111-4111-8111-111111111111'


def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    vue=json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1))
    prefix='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from '+vue+';'
    html=prefix+'''import Manager from '/src/components/common/BusinessOptionManager.vue';import Account from '/src/components/common/PaymentAccountSelect.vue';
createApp({setup(){const values=ref(['历史账户','','','']);return()=>h('main',{style:'padding:24px'},[h(Manager,{kind:'payment_account',title:'收款账户／付款方式选项'}),...['笔译','口译','标注','招聘'].map((label,i)=>h('section',{style:'margin:16px 0',class:'module-'+i},[h('h4',label),h(Account,{modelValue:values.value[i],'onUpdate:modelValue':v=>values.value[i]=v}),h('output',values.value[i])]))])}}).mount('#app')</script>'''
    rows=[{'id':'preset','name':'演示公司公账','active':True,'builtin':True,'revision':1,'creator_name':'系统预置','created_at':'2026-12-04T10:00:00+08:00'}]
    imports=[];errors=[]
    def route_api(route):
        req=route.request;parsed=urlsplit(req.url);path=parsed.path
        if path.endswith('/business-options/payment_account/import'):
            imports.append(req.post_data_json)
            for item in req.post_data_json['names']:
                if not any(row['name']==item['name'] for row in rows):rows.append({**rows[0],'id':str(len(rows)), 'name':item['name'],'builtin':False,'creator_name':'演示导入人'})
            data={'imported':1,'retained':0,'inactive':0}
        elif path.endswith('/history'):data={'items':[{'action':'create','actor_name':'演示操作人','operated_at':'2026-12-04T11:00:00+08:00'}]}
        elif req.method=='PATCH':
            row=next(row for row in rows if path.endswith('/'+row['id']));row['active']=req.post_data_json['active'];row['revision']+=1;data=row
        elif req.method=='POST':
            data={**rows[0],'id':str(len(rows)),'name':req.post_data_json['name'],'builtin':False,'creator_name':'演示操作人'};rows.append(data)
        else:data={'items':[row for row in rows if row['active'] or parse_qs(parsed.query).get('include_inactive')==['true']],'can_add':True,'can_manage':True}
        route.fulfill(json=data)
    out=ROOT/'frontend/public/help/20261204'
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1450,'height':1100});page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_id',"+json.dumps(UID)+");localStorage.setItem('user_permissions',JSON.stringify(['finance:write']));localStorage.setItem('payment-account-options:'+localStorage.getItem('user_id'),JSON.stringify(['演示旧浏览器账户']))")
        page.route(BASE+'/business-options-test',lambda route:route.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',route_api);page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/business-options-test')
        expect(page.get_by_role('cell',name='演示旧浏览器账户',exact=True)).to_be_visible()
        assert len(imports)==1,imports
        assert page.evaluate("localStorage.getItem('payment-account-options:'+localStorage.getItem('user_id'))") is None
        page.get_by_role('button',name='新增选项',exact=True).click();prompt=page.locator('.el-message-box');prompt.locator('input').fill('演示共享新账户');prompt.get_by_role('button',name='保存',exact=True).click()
        expect(page.get_by_role('cell',name='演示共享新账户',exact=True)).to_be_visible()
        for i in range(4):
            module=page.locator('.module-'+str(i));module.get_by_role('combobox').click();page.wait_for_timeout(500)
            page.screenshot(path=str(ROOT/'tmp/shared-account-select-debug.png'))
            page.get_by_role('option',name='演示共享新账户',exact=True).filter(visible=True).click();expect(module.locator('output')).to_have_text('演示共享新账户')
        row=page.get_by_role('row').filter(has=page.get_by_role('cell',name='演示共享新账户',exact=True));row.get_by_role('button',name='停用',exact=True).click();page.locator('.el-message-box').get_by_role('button',name='确定',exact=True).click()
        expect(page.get_by_role('cell',name='演示共享新账户',exact=True)).not_to_be_visible()
        page.get_by_text('显示已停用',exact=True).click();expect(page.get_by_role('cell',name='演示共享新账户',exact=True)).to_be_visible()
        expect(row.get_by_role('cell',name='停用',exact=True)).to_be_visible()
        page.screenshot(path=str(out/'shared-payment-options.png'))
        row.get_by_role('button',name='查看详情',exact=True).click();expect(page.get_by_text('演示操作人',exact=True).last).to_be_visible();page.screenshot(path=str(out/'shared-payment-options-history.png'))
        assert not errors,errors
        browser.close()
    print('PASS: 本机旧选项确认后导入清理、共享新增、四类窗口选择、停用保留历史值、操作记录。')


if __name__=='__main__':run()
