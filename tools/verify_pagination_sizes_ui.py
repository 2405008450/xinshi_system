"""分页行为抽查：本地切片、远程列表和历史小窗；接口全部模拟。"""
import json,re
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://127.0.0.1:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=20).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for component,props,mode in [('components/common/BusinessOptionManager',{'kind':'payment_account'},'local'),('views/resource/ResumeProcessing',{},'remote'),('views/resource/components/TalentEditHistory',{'personId':'talent-a'},'history')]:
            calls=[]
            def api(route):
                path=urlsplit(route.request.url).path;params=parse_qs(urlsplit(route.request.url).query);calls.append((path,params))
                skip=int(params.get('skip',[0])[0]);limit=int(params.get('limit',[20])[0])
                if path.startswith('/api/business-options/'):
                    data={'items':[dict(id=str(i),name='选项'+str(i),active=True,created_at='2026-12-05T12:00:00+08:00') for i in range(53)],'can_add':False,'can_manage':False}
                elif path.endswith('/resume-processing'):
                    data={'items':[dict(id=str(i),full_name='人员'+str(i),contacts={},source_kind='招聘网站') for i in range(skip,min(skip+limit,53))],'total':53}
                elif path.endswith('/edit-history'):
                    data={'items':[dict(id=str(i),actor_name='人员'+str(i),actor_account='actor',source='manual',created_at='2026-12-05T12:00:00+08:00',changes={}) for i in range(skip,min(skip+limit,53))],'total':53}
                else:data={'items':[],'total':0}
                route.fulfill(json=data)
            html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;import Component from COMPONENT;createApp({render:()=>h(Component,PROPS)}).use(createRouter({history:createWebHistory(),routes:[{path:'/pagination-size-test',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router')).replace('from COMPONENT','from '+json.dumps('/src/'+component+'.vue')).replace('PROPS',json.dumps(props))
            page=browser.new_page(viewport={'width':1600,'height':1100});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_id','page-user');localStorage.setItem('user_permissions',JSON.stringify(['talents:read','projects:read']));")
            page.route(BASE+'/api/**',api);page.route(BASE+'/pagination-size-test',lambda route:route.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/pagination-size-test')
            if mode=='history':page.get_by_role('button',name='编辑记录',exact=True).click()
            target=page.locator('.talent-edit-history-popper') if mode=='history' else page.locator('#app')
            rows=target.locator('.history-entry' if mode=='history' else '.el-table__body-wrapper tbody tr')
            expect(rows).to_have_count(20)
            pager=target.locator('.el-pagination')
            for size in [10,50,20]:
                pager.locator('.el-select').click();page.get_by_role('option',name=re.compile('^'+str(size)+r'\D')).click();expect(rows).to_have_count(size)
                if mode!='local':assert calls[-1][1].get('limit')==[str(size)] and calls[-1][1].get('skip')==['0'],calls[-1]
            pager.locator('button.btn-next').click();expect(rows).to_have_count(20)
            expect(rows.first).to_contain_text('选项20' if mode=='local' else '人员20')
            if mode!='local':assert calls[-1][1].get('skip')==['20'],calls[-1]
            page.close();print('PASS',mode,flush=True)
        browser.close()
    assert not errors,errors
    print('PASS: local slicing, server limit/skip and history popover sizes 10/20/50 reset to first page.')
if __name__=='__main__':run()
