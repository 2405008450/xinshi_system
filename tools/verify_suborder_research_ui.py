"""两处子订单情况分析与展开序号回归；全部接口使用演示数据。"""
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from playwright.sync_api import expect, sync_playwright

BASE='http://localhost:3000'
SHOTS=Path(__file__).resolve().parents[1]/'frontend/public/help/20261212'


def run():
    source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
    html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/common.css"><link rel="stylesheet" href="/src/styles/theme.css"><style>html,body{height:100%;margin:0}#app{height:100%;box-sizing:border-box;padding:12px;display:flex;flex-direction:column}</style><div id="app"></div><script type="module">
import{createApp}from VUE;import{createRouter,createWebHistory}from ROUTER;import Projects from '/src/views/project/translation/ProjectDetails.vue';import Children from '/src/views/project/translation/SubOrderManagement.vue';import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';const app=createApp(location.pathname.endsWith('/managed')?Children:Projects,location.pathname.endsWith('/managed')?{projectId:'p1',embedded:true}:{});app.component('AppForm',AppForm);app.component('DraggableFormDialog',Dialog);app.use(createRouter({history:createWebHistory(),routes:[{path:location.pathname,component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    matrix=dict(company=dict(words=415,documents=1))
    children=[dict(id='c'+str(i+1),parent_project_id='p1',sub_order_no=f'TP-261212-001.{i+1:03}',sub_project_name='演示文件.docx',language_pair='中文（简体）→'+language,status='sent_to_client',word_count_matrix=matrix,assigned_translators=[]) for i,language in enumerate(['英语（美国）','日语','韩语'])]
    root=dict(id='p1',order_no='TP-261212-001',project_name='研究演示项目',source_file_name='研究演示项目',project_status='sent_to_client',language_pair='中文（简体）→日语',list_projection=True,sub_order_count=3,sub_order_status_counts=[dict(status='sent_to_client',count=3)])
    saved={};analysis_paths=[];errors=[]
    def api(route):
        path=urlparse(route.request.url).path;result=[]
        if path.endswith('/research'):
            analysis_paths.append(path)
            key=path.split('/')[-2]
            if route.request.method=='PUT':
                payload=route.request.post_data_json
                saved[key]={**payload,'revision':payload['revision']+1}
            result=saved.get(key,dict(rating=None,analysis='',revision=0))
        elif path.endswith('/list-page') or path.endswith('/page'):result=dict(items=[root],total=1)
        elif '/list-children/' in path or path=='/api/sub-orders/project/p1':result=children
        elif path=='/api/projects/translation/p1':result={**root,'sub_orders':children,'list_projection':False}
        elif '/editor-drafts' in path:result=dict(payload=None,revision=0)
        route.fulfill(json=result)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1800,height=1000))
        page.add_init_script("localStorage.setItem('user_id','suborder-research-qa');localStorage.setItem('user_roles','[\"admin\"]')")
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.route(BASE+'/api/**',api);page.route(BASE+'/suborder-research-check/**',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/suborder-research-check/expanded')
        page.get_by_role('button',name='展开子订单',exact=True).first.click()
        table=page.locator('.sub-order-panel .sub-order-table:visible')
        expect(table.get_by_role('columnheader',name='序号',exact=True)).to_be_visible()
        expect(table.get_by_role('button',name='情况分析',exact=True)).to_have_count(3)
        for i,row in enumerate(table.locator('.el-table__body-wrapper tbody tr').all(),1):
            expect(row.locator('td').first).to_have_text(str(i))
        SHOTS.mkdir(parents=True,exist_ok=True)
        table.screenshot(path=str(SHOTS/'expanded-suborder-research.png'))
        table.get_by_role('button',name='情况分析',exact=True).first.click()
        dialog=page.locator('.translation-research-dialog:visible')
        expect(dialog).to_contain_text('TP-261212-001.001')
        dialog.locator('.el-form-item .el-select').click();page.get_by_role('option',name='9分',exact=True).click()
        dialog.get_by_placeholder('填写项目情况、问题、经验及改进建议').fill('第一个子订单：术语已核对，建议复查排版。')
        dialog.get_by_role('button',name='保存',exact=True).click();expect(dialog).to_have_count(0)
        table.get_by_role('button',name='情况分析',exact=True).nth(1).click()
        expect(dialog).to_contain_text('TP-261212-001.002')
        expect(dialog.get_by_placeholder('填写项目情况、问题、经验及改进建议')).to_have_value('')
        dialog.get_by_role('button',name='关闭',exact=True).click()
        page.goto(BASE+'/suborder-research-check/managed')
        managed=page.locator('.suborder-management-table')
        expect(managed.get_by_role('button',name='情况分析',exact=True)).to_have_count(3)
        managed.screenshot(path=str(SHOTS/'suborder-management-research.png'))
        managed.get_by_role('button',name='情况分析',exact=True).first.click()
        expect(dialog.get_by_placeholder('填写项目情况、问题、经验及改进建议')).to_have_value(saved['c1']['analysis'])
        expect(dialog).to_contain_text('9分')
        assert all('/translation/sub-orders/' in path for path in analysis_paths),analysis_paths
        assert set(saved)=={'c1'}
        assert not errors,errors
        browser.close()
    print('PASS: 展开列表序号、两处独立分析列、子单保存、不同子单隔离及跨入口回显；生成2张帮助图。')


if __name__=='__main__':run()
