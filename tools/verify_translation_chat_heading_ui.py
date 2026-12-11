"""笔译会话头部子类型、订单号去重及详情点击回归；所有业务接口模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
compiled=urlopen(BASE+'/src/components/common/ProjectBillingPeriods.vue',timeout=20).read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h} from VUE;import Heading from '/src/components/chat/TranslationChatHeading.vue';import Technical from '/src/components/chat/ChatTechnicalTaskHeading.vue';import Fields from '/src/components/chat/ChatProjectFields.vue';import Deadline from '/src/components/chat/ChatCustomerDeadline.vue';
createApp({render:()=>h('main',[900,360,'linked'].map(width=>h('header',{class:'preview',style:{width:(width==='linked'?900:width)+'px',padding:'12px',boxSizing:'border-box',marginBottom:'20px',border:'1px solid #ddd'}},width==='linked'?[h('div',{class:'linked-meta'},[h(Fields,{projectId:'discussion-room',projectType:'discussion',orderNo:'TP-261211-022',hideTranslationDiscussion:true}),h(Deadline,{projectId:'discussion-room',projectType:'discussion'})]),h(Technical,{projectId:'discussion-room',projectType:'discussion',active:true},{default:()=>h('strong','TP-261211-022 · 旧标题')})]:[h(Heading,{projectId:'demo-project',orderNo:'TP-261211-022'})])))}).mount('#app');
</script>'''.replace('from VUE','from '+json.dumps(vue))
requests=[]
def api(route):
    path=urlparse(route.request.url).path;requests.append(path)
    detail=dict(applicable=True,id='demo-project',order_no='TP-261211-022',client_name='演示客户有限公司',client_short_name='演示客户',project_name='科技文件.docx',source_file_name='科技文件.docx',service_content='NAATI翻译；盖章',language_pair='英语（美国）→保加利亚语',deadline='2026-12-17T18:00:00+08:00')
    data={'project':{'type':'translation','id':'demo-project','order_no':'TP-261211-022'}} if path.endswith('/project-context') else detail if path.endswith('/deadline-context') or path=='/api/projects/translation/demo-project' else []
    route.fulfill(json=data)

with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1300,'height':900});page.set_default_timeout(20000)
    errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
    page.route(BASE+'/api/**',api)
    page.route(BASE+'/translation-heading-check',lambda r:r.fulfill(content_type='text/html',body=html))
    page.goto(BASE+'/translation-heading-check')
    for header in page.locator('.preview').all():
        meta=header.locator('.translation-chat-heading__meta') if header.locator('.translation-chat-heading__meta').count() else header.locator('.linked-meta')
        title=header.locator('.translation-chat-heading__title')
        expect(meta).to_contain_text('项目子类型：NAATI翻译')
        expect(meta).not_to_contain_text('TP-261211-022')
        expect(meta).to_contain_text('客户交稿时间：')
        text=meta.inner_text()
        assert text.index('客户交稿时间：')<text.index('项目子类型：')<text.index('翻译方向'),text
        expect(title).to_contain_text('TP-261211-022')
        expect(title).to_contain_text('演示客户 · 科技文件.docx')
        assert meta.bounding_box()['y']+meta.bounding_box()['height']<=title.bounding_box()['y']+1
        expect(header.get_by_role('button',name='查看项目详情 TP-261211-022',exact=True)).to_have_count(1)
        header.get_by_role('button',name='查看项目详情 TP-261211-022',exact=True).click()
        panel=page.locator('.chat-project-fields-popover:visible')
        expect(panel).to_contain_text('笔译项目详情')
        expect(panel).to_contain_text('科技文件.docx')
        expect(panel).to_contain_text('NAATI翻译')
        panel.get_by_role('button',name='关闭窗口',exact=True).click()
        expect(panel).to_be_hidden()
    shots=Path(__file__).resolve().parents[1]/'frontend/public/help/20261212';shots.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(shots/'chat-project-subtype-heading.png'))
    assert '/api/projects/translation/demo-project' in requests,requests
    assert not errors,errors
    browser.close()
    print('PASS: subtype visible, metadata has no duplicate order number, lower order opens real project details at normal/small widths')
