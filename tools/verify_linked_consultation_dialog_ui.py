"""关联咨询四类项目入口：不跳转、父窗口不关闭且保留输入；全部API模拟。"""
import json
import re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect

BASE='http://127.0.0.1:3000'
ROOT=Path(__file__).resolve().parents[1]

def run():
    source=urlopen(BASE+'/src/components/consultation/ProjectConsultationLinkBar.vue',timeout=20).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,reactive} from VUE;import Bar from '/src/components/consultation/ProjectConsultationLinkBar.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
window.demo=reactive({type:'translation',open:true,text:'项目未保存的说明'});
createApp({render:()=>h(Dialog,{modelValue:demo.open,'onUpdate:modelValue':v=>demo.open=v,title:'项目编辑 · 演示',width:1100,class:'parent-project-dialog'},{default:()=>[h('textarea',{'aria-label':'项目说明',value:demo.text,onInput:e=>demo.text=e.target.value}),h(Bar,{projectType:demo.type,projectId:'project-demo'})]})}).mount('#app');
</script>'''.replace('from VUE','from '+json.dumps(vue))
    record={'id':'consultation-demo','consultation_code':'EQ-261206-001','client_name':'演示客户有限公司','client_short_name':'演示客户','consultation_type':'interpretation','status':'success','project_name':'演示口译项目','consultation_description':'核对客户需求，保留当前项目填写内容。','consultation_time':'2026-12-06T10:30:00+08:00','customer_service_id':'user-demo','linked_project_order_no':'IP-261206-001','linked_project_name':'演示项目','project_intake':{}}
    state={'fail':False,'details':0,'writes':[]}
    def api(route):
        path=urlparse(route.request.url).path
        if route.request.method!='GET':state['writes'].append(path)
        if '/project-link/' in path:data={'can_link':True,'linked_consultation':record}
        elif path=='/api/consultations/consultation-demo':
            state['details']+=1
            if state['fail']:
                route.fulfill(status=400,content_type='application/json',body=json.dumps({'detail':'模拟加载失败，请重试'}));return
            data=record
        elif path.rstrip('/')=='/api/users':data=[{'id':'user-demo','full_name':'演示客户经理'}]
        else:data=[]
        route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1280,'height':960});errors=[]
        page.on('pageerror',lambda reason:errors.append(str(reason)))
        page.add_init_script("localStorage.setItem('user_id','user-demo');localStorage.setItem('user_roles','[\"超级管理员\"]');localStorage.setItem('user_permissions','[\"*\"]')")
        page.route(BASE+'/api/**',api)
        page.route(BASE+'/linked-consultation-test',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/linked-consultation-test');original=page.url
        parent=page.locator('.parent-project-dialog');expect(parent).to_be_visible()
        page.get_by_role('textbox',name='项目说明').fill('未保存说明：不要丢失')
        for kind in ['translation','interpretation','annotation','recruitment']:
            page.evaluate('kind=>demo.type=kind',kind)
            parent.locator('.consultation-link-trigger').click()
            page.get_by_role('menuitem',name='查看关联咨询',exact=True).click()
            detail=page.locator('.linked-consultation-dialog');expect(detail).to_be_visible()
            expect(detail).to_contain_text('演示客户有限公司');expect(detail).to_contain_text('已确认')
            assert page.url==original
            assert page.evaluate('demo.text')=='未保存说明：不要丢失'
            expect(parent).to_be_visible()
            if kind=='interpretation':
                page.wait_for_timeout(350)
                output=ROOT/'frontend/public/help/20261206/project-linked-consultation-dialog.png';output.parent.mkdir(parents=True,exist_ok=True)
                page.screenshot(path=str(output))
            detail.get_by_role('button',name='关闭',exact=True).click();expect(detail).to_have_count(0)
        state['fail']=True
        parent.locator('.consultation-link-trigger').click();page.get_by_role('menuitem',name='查看关联咨询',exact=True).click()
        detail=page.locator('.linked-consultation-dialog');expect(detail).to_contain_text('模拟加载失败')
        state['fail']=False
        detail.get_by_role('button',name='重试').click();expect(detail).to_contain_text('演示客户有限公司')
        assert page.url==original and not state['writes'] and not errors,(state,errors)
        # 同时核对真实口译模板和字段设置，保留需求发布而去掉三个旧入口。
        oral=(ROOT/'frontend/src/views/project/interpretation/InterpretationProjectDetails.vue').read_text(encoding='utf-8')
        for label in ['口译内容','发圈请求','资源请求']:assert f'label="{label}"' not in oral and f"label: '{label}'" not in oral
        assert 'label="需求发布"' in oral
        print(json.dumps({'project_types':4,'no_route_change':True,'draft_preserved':True,'retry':'passed','oral_fields_removed':True},ensure_ascii=False))
        browser.close()

if __name__=='__main__':run()
