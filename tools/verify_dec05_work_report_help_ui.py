"""核对当天报告分类与未完成任务页签；模拟全部业务请求并生成帮助截图。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
    report=dict(id='demo-report',user_name='演示人员',report_date='2026-12-05',items=[],clock_sessions=[],unfinished_tasks=[dict(task_type='个人总结与思考::个人思考',task_name='整理待复核事项',progress_content='明日继续核对演示项目资料',display_metadata={'report_types':['个人总结与思考::个人思考'],'estimated_duration':'30-60分钟'})])
    html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{padding:60px;font-family:Arial}</style><div id="app"></div><script type="module">import {createApp,h} from VUE;import Review from '/src/views/schedule/components/ReportReviewWindow.vue';import Selector from '/src/views/schedule/components/ReportTypeSelector.vue';import {defaultWorkCategories} from '/src/utils/workReportForm.js';createApp({render:()=>location.search.includes('types')?h(Selector,{categories:defaultWorkCategories,label:'选择任务类型'}):h(Review,{identity:{id:'demo-report',user_name:'演示人员',report_date:'2026-12-05'}})}).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
    out=ROOT/'frontend/public/help/20261205'
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1700,'height':1050});errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.route(BASE+'/api/**',lambda route:route.fulfill(json=report if '/received/demo-report' in route.request.url else {'items':[],'total':0}))
        page.route(BASE+'/report-help-test*',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/report-help-test');expect(page.get_by_role('tab',name='未完成任务（1项）',exact=True)).to_be_visible()
        page.get_by_role('dialog').screenshot(path=str(out/'report-review-tabs.png'))
        page.get_by_role('tab',name='未完成任务（1项）',exact=True).click();expect(page.get_by_role('textbox',name='第1行项目名称',exact=True)).to_have_value('整理待复核事项')
        page.get_by_role('dialog').screenshot(path=str(out/'report-review-unfinished.png'))
        page.goto(BASE+'/report-help-test?types');page.get_by_role('button',name='选择任务类型',exact=True).click()
        page.get_by_role('tab',name='全部常用任务/项目类型',exact=True).click();page.get_by_role('textbox',name='跨级搜索任务类型',exact=True).fill('工作报告')
        panel=page.locator('.report-type-selector-popover:visible');expect(panel).to_contain_text('填写工作报告');expect(panel).to_contain_text('查看工作报告')
        panel.screenshot(path=str(out/'report-type-categories.png'))
        assert not errors,errors
        browser.close()
    print('PASS: 工作报告未完成任务独立页签、内容与新任务类型目录。')

if __name__=='__main__':run()
