"""待确认上班申请可被补下班选择；模拟接口验证请求并生成帮助截图。"""
import json,re,base64
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000';OUT=Path('frontend/public/help/20261201')
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import Panel from '/src/views/schedule/components/ClockCorrections.vue';import AppForm from '/src/components/common/AppForm.vue';createApp({render:()=>h(Panel)}).component('AppForm',AppForm).mount('#app')</script>'''.replace('VUE',json.dumps(vue))
source_id='00000000-0000-4000-8000-000000000001';writes=[]
proof_id='00000000-0000-4000-8000-000000000099'
from io import BytesIO
from PIL import Image,ImageDraw
proof=Image.new('RGB',(260,90),'white');ImageDraw.Draw(proof).text((12,30),'Attendance proof - demo',fill='black');buffer=BytesIO();proof.save(buffer,'PNG');png=buffer.getvalue()
def api(route):
    if '/api/editor-screenshots' in route.request.url:
        if route.request.method=='GET':route.fulfill(content_type='image/png',body=png);return
        route.fulfill(content_type='application/json',body=json.dumps({'id':proof_id,'reference':'screenshot://'+proof_id+'#'+'a'*64}));return
    if route.request.method=='POST':writes.append(route.request.post_data_json);value={'message':'已提交'}
    else:value={'items':[],'adjustments':[],'clock_records':[{'id':'correction:'+source_id,'correction_id':source_id,'pending_correction':True,'day':'2026-11-04','segment':0,'check_in':'2026-11-04T10:30:00+08:00','shift':{'label':'顺延班'}}]}
    route.fulfill(content_type='application/json',body=json.dumps(value,ensure_ascii=False))
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1250,'height':1050})
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api)
    page.route(BASE+'/linked-correction-check',lambda route:route.fulfill(content_type='text/html',body=html))
    page.goto(BASE+'/linked-correction-check')
    page.get_by_role('button',name='补下班打卡',exact=True).click()
    dialog=page.get_by_role('dialog',name='补下班打卡',exact=True)
    def item(label):return dialog.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^'+re.escape(label)+'$')))
    def filldate(label,value):
        control=item(label).locator('input');control.fill(value);control.press('Enter');control.press('Tab')
    item('选择原上班记录').locator('.el-select').click()
    option=page.get_by_role('option',name=re.compile('补上班申请（待行政确认）'));expect(option).to_be_visible()
    page.screenshot(path=str(OUT/'attendance-linked-correction-options.png'),animations='disabled')
    option.click();expect(dialog).to_contain_text('可先提交补下班')
    filldate('实际应补下班时间','2026年11月04日 22:11:00')
    filldate('下次/第二天上班时间（顺延时间）','2026年11月05日 10:30:00')
    item('向行政与财务部说明原因').locator('textarea').fill('演示：漏打上班卡，已提交补上班申请；现在补下班并登记顺延时间。')
    item('证据截图及说明（必须有截图）').locator('input[type=file]').set_input_files({'name':'演示补卡证据.png','mimeType':'image/png','buffer':png})
    expect(item('证据截图及说明（必须有截图）')).to_contain_text('以下为图文顺序预览')
    for label,answer in [('提前到达的时间是否确实已在工作','否'),('是否在早餐后打卡','是'),('是否用晚餐（实际签退超过18:50）','无')]:
        item(label).get_by_text(answer,exact=True).click()
    dialog.locator('.el-dialog__body').evaluate('el=>el.scrollTop=0')
    dialog.screenshot(path=str(OUT/'attendance-linked-correction-form.png'),animations='disabled')
    dialog.get_by_role('button',name='提交并通知行政与财务部',exact=True).click()
    expect(dialog).not_to_be_visible()
    assert writes[-1]['record_id'] is None
    assert writes[-1]['check_in_correction_id']==source_id
    assert writes[-1]['day']=='2026-11-04'
    assert writes[-1]['requested_at']=='2026-11-04T22:11:00+08:00'
    assert writes[-1]['next_start']=='2026-11-05T10:30:00+08:00'
    assert not errors,errors
    browser.close()
print('PASS: pending check-in option, explanation, checkout submission with linked ID and UTC+8; screenshots generated; mocked APIs only')
