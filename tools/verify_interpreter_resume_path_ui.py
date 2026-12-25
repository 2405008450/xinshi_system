"""真实译员安排组件简历路径回归，所有业务接口模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
vue=json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1))
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,reactive} from VUE;import Fields from '/src/views/project/interpretation/InterpreterArrangementFields.vue';import Form from '/src/components/common/AppForm.vue';
const row=reactive({translatorId:'existing',languageIds:['zh','en'],rates:[],hasOvertime:false,contractPath:'合同路径'});window.resumeRow=row;window.pathActions=[];
createApp({render:()=>h(Form,{model:row},()=>[h('button',{onClick:()=>row.translatorId='new'},'新登记译员'),h('button',{onClick:()=>row.translatorId='empty'},'无路径译员'),h('button',{onClick:()=>row.translatorId=''},'清除译员'),h(Fields,{modelValue:row,'onUpdate:modelValue':v=>Object.assign(row,v),directions:[{languageIds:['zh','en'],label:'中文 ↔ 英语'}],prefix:'interpreter',onOpenPath:path=>pathActions.push(['open',path]),onCopyPath:path=>pathActions.push(['copy',path])})])}).mount('#app');</script>'''.replace('from VUE','from '+vue)
requests=[]
def route_api(route):
 path=route.request.url.split('?')[0]
 if '/talent-options/profile/' in path:
  person=path.rsplit('/',1)[-1];requests.append(person)
  result={'id':person,'resume_path':{'existing':r'\\server\人才\已有简历.pdf','new':r'\\server\人才\刚补充简历.pdf','empty':''}[person],'language_skills':[]}
 else:result={}
 route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True);context=browser.new_context(viewport={'width':1200,'height':900},service_workers='block')
 context.route(re.compile(r'^http://localhost:3000/api/'),route_api)
 context.route(BASE+'/interpreter-resume-path-test',lambda r:r.fulfill(content_type='text/html',body=html))
 page=context.new_page();page.set_default_timeout(12000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(BASE+'/interpreter-resume-path-test')
 group=page.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text='译员简历路径'))
 resume=group.locator('input').first
 expect(resume).to_have_value(r'\\server\人才\已有简历.pdf')
 expect(resume).to_have_attribute('readonly','')
 assert requests==['existing']
 group.get_by_title('打开路径',exact=True).click();group.get_by_title('复制路径',exact=True).click()
 assert page.evaluate('pathActions')==[['open',r'\\server\人才\已有简历.pdf'],['copy',r'\\server\人才\已有简历.pdf']]
 labels=page.locator('.el-form-item__label').all_text_contents();assert labels.index('译员简历路径')<labels.index('译员合同路径')
 page.get_by_role('button',name='新登记译员',exact=True).click();expect(resume).to_have_value(r'\\server\人才\刚补充简历.pdf')
 page.get_by_role('button',name='无路径译员',exact=True).click();expect(resume).to_have_value('');expect(group.get_by_title('打开路径',exact=True)).to_be_disabled()
 page.get_by_role('button',name='清除译员',exact=True).click();expect(resume).to_have_value('');expect(resume).to_be_disabled()
 page.set_viewport_size({'width':500,'height':800});group.screenshot(path='scratch/interpreter-resume-path-mobile.png')
 assert not errors,errors
 browser.close()
print('PASS: existing direction still fetches resume, new talent resume, open/copy, order before contract, switch/clear/empty isolation, readonly/mobile')
