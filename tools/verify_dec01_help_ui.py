"""检查今日帮助入口、截图放大和小屏操作栏；所有业务接口模拟。"""
import json
import re
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE='http://localhost:3000'
compiled=urlopen(BASE+'/src/main.js').read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
cases=[('/consultations','新咨询管理','consultation-translation-orders',5),('/translation-details','笔译项目','translation-mother-entry-dec01',2),('/finance-management/translation','笔译财务','statement-materials-dec01',2),('/finance-management/translation','笔译财务','statement-pending-reasons',1),('/hr-management/attendance','考勤管理','attendance-linked-correction',2)]
cases.extend([('/hr-management/attendance','考勤管理','attendance-temporary-shift',3),('/hr-management/attendance','考勤管理','attendance-correction-review',3),('/hr-management/attendance','考勤管理','attendance-flexible-rules',4),('/hr-management/attendance','考勤管理','attendance-export',1),('/consultations','新咨询管理','consultation-clear-fresh',4),('/change-history','修改记录','system-change-history',2)])
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1440,'height':1000})
    errors=[];requests=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.route(re.compile(r'^http://localhost:3000/api/'),lambda route:(requests.append(route.request.url),route.fulfill(content_type='application/json',body='[]')))
    for path,title,section,count in cases:
        html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import Help from '/src/components/common/ModuleHelpDialog.vue';createApp({render:()=>h(Help,{modelValue:true,context:CONTEXT})}).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('CONTEXT',json.dumps({'path':path,'title':title},ensure_ascii=False))
        page.route(BASE+'/dec01-help-check',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/dec01-help-check')
        dialog=page.get_by_role('dialog',name=title+'帮助',exact=True)
        expect(dialog).to_contain_text('2026-12-01')
        target=dialog.locator('#module-help-'+section)
        expect(target).to_have_count(1)
        search=dialog.get_by_role('textbox',name='搜索'+title+'帮助',exact=True)
        heading=target.locator('h3').inner_text()
        search.fill(heading);search.press('Enter')
        expect(target).to_be_visible()
        images=target.locator('.el-image')
        assert images.count()>=count
        images.first.scroll_into_view_if_needed();images.first.click()
        viewer=page.locator('.el-image-viewer__wrapper');expect(viewer).to_be_visible()
        expect(viewer.locator('img').first).to_be_visible()
        page.wait_for_function("document.querySelector('.el-image-viewer__wrapper img')?.naturalWidth>0")
        viewer.locator('.el-image-viewer__close').click()
        page.set_viewport_size({'width':560,'height':780})
        expect(dialog.locator('.el-dialog__footer')).to_be_visible()
        assert dialog.bounding_box()['width']<=560
        page.set_viewport_size({'width':1440,'height':1000})
        page.unroute(BASE+'/dec01-help-check')
    assert not errors,errors
    assert not requests,requests
    browser.close()
print('PASS: consultation / translation / finance help, dates, section deduplication, search, image zoom, small viewport footer; no business API requests')
