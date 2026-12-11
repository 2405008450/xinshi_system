"""Invoice-only opening notice, removed duplicate records, and urgent avatars. Mock APIs only."""
import json,re,sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tools.verify_invoice_lifecycle_ui import fixtures
BASE='http://localhost:3000';OUT=ROOT/'frontend/public/help/20261211'


def run():
    source=urlopen(BASE+'/src/components/common/FinanceInvoiceWorkspace.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ('translation','interpretation','annotation','recruitment'):
            units,_,_=fixtures(module)
            def api(route):
                assert route.request.method=='GET','UI checks must not send business requests'
                path=urlsplit(route.request.url).path
                route.fulfill(json={'items':units} if path.endswith('/settlement-units/'+module) else {'items':[],'allowed':False,'ready':True})
            ctx=browser.new_context(viewport={'width':1800,'height':1100});ctx.add_init_script("localStorage.setItem('user_id','demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']))")
            ctx.route(BASE+'/api/**',api)
            html='''<meta charset="UTF-8"><script type="module" src="/@vite/client"></script><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';import Workspace from '/src/components/common/FinanceInvoiceWorkspace.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';const visible=ref(false),title=ref('');createApp({render:()=>h('main',{},[...['价格与付款','发送开票需求','发票开具 · DEMO','查看文件 · 发票.pdf'].map(text=>h('button',{onClick:()=>{title.value=text;visible.value=true}},text)),h(Dialog,{modelValue:visible.value,'onUpdate:modelValue':value=>visible.value=value,title:title.value,invoiceGuidance:true,class:'notice-other-dialog'},{default:()=>h('p','演示窗口'),footer:()=>h('button',{onClick:()=>visible.value=false},'关闭')}),h(Workspace,{modelValue:invoice.value,'onUpdate:modelValue':value=>invoice.value=value,module:MODULE}),h('button',{onClick:()=>invoice.value=true},'打开发票窗口')])}).use(ElementPlus).mount('#app');const invoice=ref(false);</script>'''
            # invoice must be initialized before mounting the render function.
            html=html.replace("const visible=ref(false),title=ref('');", "const invoice=ref(false),visible=ref(false),title=ref('');").replace(";const invoice=ref(false);</script>",';</script>').replace('from VUE','from '+json.dumps(vue)).replace('module:MODULE','module:'+json.dumps(module))
            ctx.route(BASE+'/invoice-notice-check',lambda route:route.fulfill(content_type='text/html',body=html))
            page=ctx.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)));page.goto(BASE+'/invoice-notice-check')
            for title in ('价格与付款','发送开票需求','发票开具 · DEMO','查看文件 · 发票.pdf'):
                page.get_by_role('button',name=title,exact=True).click()
                expect(page.locator('.notice-other-dialog')).to_be_visible()
                expect(page.locator('.el-message').filter(has_text='开票主体选择')).to_have_count(0)
                page.locator('.notice-other-dialog .el-dialog__footer').get_by_role('button',name='关闭',exact=True).click()
            page.get_by_role('button',name='打开发票窗口',exact=True).click()
            expect(page.locator('.el-message').filter(has_text='开票主体选择')).to_be_visible()
            table=page.locator('.finance-audit-table');expect(table).to_be_visible()
            expect(page.get_by_text('客户项目开票记录',exact=True)).to_have_count(0)
            OUT.mkdir(exist_ok=True);page.screenshot(path=str(OUT/f'invoice-{module}-simplified-window.png'),animations='disabled')
            expect(page.locator('.el-message').filter(has_text='开票主体选择')).to_have_count(0)
            table.get_by_role('button',name='已开票',exact=True).first.click()
            expect(page.locator('.invoice-lifecycle-dialog')).to_be_visible()
            expect(page.locator('.el-message').filter(has_text='开票主体选择')).to_have_count(0)
            assert not errors,errors
            ctx.close()
        sessions=[dict(key='annotation:'+str(i),projectType='annotation',projectId=str(i),title=title,subtitle='AP-DEMO-00'+str(i),opened=True,memberCount=54,lastMessage={'senderName':'演示经理','preview':preview,'createdAt':'2026-12-11T18:47:00+08:00'}) for i,(title,preview) in enumerate([('【紧急预告演示项目】','（紧急）项目预告知：演示内容'),('【普通项目】','项目资料已确认'),('【普通讨论】','请查看紧急项目预告知的帮助说明'),('【历史紧急预告】','**急** 项目资料待补充')])]
        html='''<meta charset="UTF-8"><script type="module" src="/@vite/client"></script><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app" style="width:400px;height:850px"></div><script type="module">import {createApp,h} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';import Recent from '/src/components/chat/ChatRecentGroups.vue';createApp({render:()=>h(Recent,{sessions:SESSIONS})}).use(ElementPlus).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('sessions:SESSIONS','sessions:'+json.dumps(sessions))
        page=browser.new_page(viewport={'width':480,'height':900});page.route(BASE+'/urgent-avatar-check',lambda route:route.fulfill(content_type='text/html',body=html));page.goto(BASE+'/urgent-avatar-check')
        rows=page.locator('.chat-recent-groups__row');expect(rows).to_have_count(4)
        for index in (0,3):
            avatar=page.locator(f'[data-session-key="annotation:{index}"] .chat-recent-groups__avatar')
            expect(avatar).to_have_text('急');expect(avatar).to_have_css('color','rgb(220, 38, 38)')
        for index in (1,2):expect(page.locator(f'[data-session-key="annotation:{index}"] .chat-recent-groups__avatar')).not_to_have_text('急')
        page.screenshot(path=str(OUT/'chat-urgent-project-notice-avatar.png'),animations='disabled')
        browser.close()
    print('PASS four invoice windows: opening notice only in main invoice; duplicate records removed; child windows silent; urgent notice avatars red; ordinary mentions unchanged')


if __name__=='__main__':run()
