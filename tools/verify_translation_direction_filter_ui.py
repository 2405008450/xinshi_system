"""翻译方向漏斗复用简称搜索；所有业务请求模拟。"""
import json
import re
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

BASE='http://localhost:3000'


def run():
    source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
    html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>html,body,#app{height:100%;margin:0}#app{display:flex;flex-direction:column}</style><div id="app"></div><script type="module">
import {createApp} from VUE;import {createRouter,createWebHistory} from ROUTER;import Projects from '/src/views/project/translation/ProjectDetails.vue';import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';const app=createApp(Projects);app.component('AppForm',AppForm);app.component('DraggableFormDialog',Dialog);app.use(createRouter({history:createWebHistory(),routes:[{path:location.pathname,component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    languages=[dict(id=str(i),code=code,label=label,shortcuts=shortcuts) for i,(code,label,shortcuts) in enumerate([
        ('zh-CN','中文（简体）',['中','简中']),('en-US','英语（美国）',['英','美英']),('en-GB','英语（英国）',['英','英英']),('fr-FR','法语',['法']),('task','校对',[])])]
    values=['中文（简体）→英语（美国）','英语（美国）→中文（简体）','中文（简体）→法语','']
    records=[dict(id=str(i),order_no=f'TP-261211-00{i+1}',project_name=f'筛选样例{i}',source_file_name=f'样例{i}.docx',language_pair=value,project_status='confirmed',list_projection=True,sub_order_count=0,sub_order_status_counts=[]) for i,value in enumerate(values)]
    requests=[];errors=[]
    def api(route):
        parsed=urlparse(route.request.url);result=[]
        if parsed.path=='/api/projects/languages':result=languages
        elif parsed.path.endswith('/list-page') or parsed.path.endswith('/page'):
            params=parse_qs(parsed.query);filters=json.loads(params.get('field_filters',['{}'])[0]);requests.append((params,filters))
            rule=filters.get('language_pair');matches=records
            if rule:matches=[row for row in records if not row['language_pair']] if rule['op']=='is_empty' else [row for row in records if rule['value'] in row['language_pair']]
            result=dict(items=matches,total=len(matches))
        elif '/editor-drafts' in parsed.path:result=dict(payload=None,revision=0)
        route.fulfill(json=result)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1440,height=960))
        page.add_init_script("localStorage.setItem('user_id','direction-filter-qa');localStorage.setItem('user_roles','[\"admin\"]')")
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.route(BASE+'/api/**',api);page.route(BASE+'/direction-filter-check',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/direction-filter-check')
        trigger=page.get_by_role('button',name='翻译方向筛选',exact=True).first
        popup=page.locator('.column-header-filter-popover:visible')
        expect(trigger).to_be_visible(timeout=30000)
        # 独立组件页未载入工作台外壳，列表固定栏可能与分页区重叠；直接触发漏斗入口。
        trigger.dispatch_event('click')
        expect(popup.get_by_role('button',name='校对',exact=True)).to_have_count(0)
        expect(popup.get_by_placeholder('输入翻译方向或校对')).to_have_count(0)
        for term in ['中英','中译英']:
            popup.get_by_role('combobox').fill(term)
            expect(page.get_by_role('option',name=re.compile('^中文（简体）→英语（美国）'))).to_be_visible()
            expect(page.get_by_role('option',name=re.compile('^中文（简体）→英语（英国）'))).to_be_visible()
            expect(page.get_by_role('option',name='校对',exact=True)).to_have_count(0)
        shots=Path(__file__).resolve().parents[1]/'frontend/public/help/20261212'
        shots.mkdir(parents=True,exist_ok=True)
        popup.screenshot(path=str(shots/'translation-direction-shortcut-filter.png'))
        before=len(requests)
        page.get_by_role('option',name=re.compile('^中文（简体）→英语（美国）')).click()
        expect(popup).to_be_visible();assert len(requests)==before
        popup.get_by_role('button',name='确定',exact=True).click()
        expect(page.locator('.el-pagination[data-auto-draft="off"]').first).to_contain_text('共 1 个母订单')
        assert requests[-1][1]['language_pair']==dict(op='contains',value='中文（简体）→英语（美国）')
        assert requests[-1][0]['skip']==['0']
        trigger.dispatch_event('click');expect(popup.locator('.language-pair-select')).to_contain_text('中文（简体）→英语（美国）')
        popup.locator('.list-filter-blank .el-checkbox').click()
        popup.get_by_role('button',name='确定',exact=True).click()
        page.wait_for_timeout(300);assert requests[-1][1]['language_pair']==dict(op='is_empty')
        trigger.dispatch_event('click');popup.get_by_role('button',name='取消筛选',exact=True).click()
        expect(page.locator('.el-pagination[data-auto-draft="off"]').first).to_contain_text('共 4 个母订单')
        assert not errors,errors
        browser.close()
    print('PASS: 无校对项；中英/中译英候选、确认筛选、回显、空白及清空正常。')


if __name__=='__main__':run()
