"""非中英研究页与情况分析回归；全部API为模拟数据，帮助截图不含真实业务资料。"""
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen
from playwright.sync_api import expect, sync_playwright

BASE='http://localhost:3000'
SHOTS=Path(__file__).resolve().parents[1]/'frontend/public/help/20261212'


def run():
    source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
    html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/common.css"><style>html,body,#app{height:100%;margin:0}#app{padding:12px;box-sizing:border-box}</style><div id="app"></div><script type="module">
import {createApp} from VUE;import {createRouter,createWebHistory} from ROUTER;import Workspace from '/src/views/project/ProjectWorkspace.vue';import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';const app=createApp(Workspace,{module:'translation'});app.component('AppForm',AppForm);app.component('DraggableFormDialog',Dialog);app.use(createRouter({history:createWebHistory(),routes:[{path:location.pathname,component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    records=[dict(id='research-'+str(i),order_no='TP-261212-00'+str(i+1),project_name=name,source_file_name=name,client_short_name='演示客户',service_content='翻译；修订',project_manager_name='演示经理',client_manager='演示客户经理',project_status='confirmed',language_pair=direction,list_projection=True,sub_order_count=0,sub_order_status_counts=[],assigned_translators=[],word_count=3000) for i,(name,direction) in enumerate([
        ('技术资料（演示）.docx','中文（简体）→德语'),('手册（演示）.docx','英语（美国）→法语'),('中英样例（演示）.docx','中文（简体）→英语（美国）')])]
    requests=[];errors=[];saved=dict(rating=None,analysis='',revision=0)
    def api(route):
        parsed=urlparse(route.request.url);path=parsed.path;result=[]
        if path.endswith('/research'):
            if route.request.method=='PUT':
                payload=route.request.post_data_json
                if payload['revision']!=saved['revision']:route.fulfill(status=409,json=dict(detail='情况分析已被其他人修改，请重新打开'));return
                saved.update(payload);saved['revision']+=1
            result=saved
        elif path.endswith('/list-page') or path.endswith('/page'):
            params=parse_qs(parsed.query);filters=json.loads(params.get('field_filters',['{}'])[0]);requests.append((params,filters))
            result=dict(items=records[:2] if filters.get('non_zh_en_research',{}).get('value') else records,total=2 if filters.get('non_zh_en_research',{}).get('value') else 3)
        elif '/editor-drafts' in path:result=dict(payload=None,revision=0)
        route.fulfill(json=result)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=2200,height=1050))
        page.add_init_script("localStorage.setItem('user_id','research-qa');localStorage.setItem('user_roles','[\"admin\"]')")
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.route(BASE+'/api/**',api);page.route(BASE+'/research-help-check**',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/research-help-check?section=research')
        expect(page.get_by_role('tab',name='非中英项目研究',exact=True)).to_be_visible(timeout=30000)
        expect(page.get_by_role('button',name='情况分析',exact=True).first).to_be_visible(timeout=30000)
        assert requests[-1][1]['non_zh_en_research']==dict(op='eq',value=True)
        fields=requests[-1][0]['fields'][0].split(',')
        assert set(['orderNo','sourceFileName','clientShortName','serviceContent','projectManagerName','projectStatus','languagePair','wordCountMatrix','assignedTranslators'])<=set(fields),fields
        expect(page.locator('.el-pagination[data-auto-draft="off"]').first).to_contain_text('共 2 个母订单')
        SHOTS.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(SHOTS/'translation-research-list.png'))
        page.set_viewport_size(dict(width=1500,height=1000))
        page.get_by_role('button',name='情况分析',exact=True).first.click()
        dialog=page.locator('.translation-research-dialog:visible')
        expect(dialog).to_be_visible();expect(dialog.locator('.el-dialog__footer')).to_be_in_viewport()
        dialog.get_by_role('button',name='保存',exact=True).click()
        expect(dialog).to_contain_text('请选择1—10分的总体评价')
        dialog.locator('.el-form-item .el-select').click();page.get_by_role('option',name='8分',exact=True).click()
        dialog.get_by_placeholder('填写项目情况、问题、经验及改进建议').fill('演示分析：术语覆盖较好，建议提前安排母语审核。\n改进建议：补充术语表，核对地区用语和交付格式。')
        dialog.locator('p').first.click()
        expect(dialog.locator('.el-form-item__error')).to_have_count(0)
        page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS/'translation-research-analysis.png'))
        dialog.get_by_role('button',name='保存',exact=True).click();expect(dialog).to_have_count(0)
        page.get_by_role('button',name='情况分析',exact=True).first.click()
        expect(dialog.get_by_placeholder('填写项目情况、问题、经验及改进建议')).to_have_value(saved['analysis'])
        expect(dialog).to_contain_text('8分')
        dialog.get_by_role('button',name='关闭',exact=True).click()
        page.get_by_role('tab',name='笔译项目管理',exact=True).click()
        expect(page.locator('.el-pagination[data-auto-draft="off"]').first).to_contain_text('共 3 个母订单')
        assert 'non_zh_en_research' not in requests[-1][1]
        page.get_by_role('tab',name='非中英项目研究',exact=True).click()
        expect(page.locator('.el-pagination[data-auto-draft="off"]').first).to_contain_text('共 2 个母订单')
        assert not errors,errors
        browser.close()
    print('PASS: 独立选项卡、默认字段、服务端范围、评分校验、保存回显及切换隔离；已生成2张演示截图。')


if __name__=='__main__':run()
