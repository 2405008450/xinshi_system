"""不同组合单价合计框显示条件、边框和实际金额；全部演示数据。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://127.0.0.1:3000';ROOT=Path(__file__).resolve().parents[1]
def run():
 compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode();vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
 html='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:24px;font-family:Arial}#app{max-width:1150px;margin:auto}</style><div id="app"></div><script type="module">import {createApp,h,reactive,ref} from '+json.dumps(vue)+""";import Fields from '/src/components/common/InterpretationFinanceFields.vue';import AppForm from '/src/components/common/AppForm.vue';import {emptyInterpretationFinance} from '/src/utils/interpretationCustomerFinance.js';createApp({setup(){const model=reactive(emptyInterpretationFinance()),reference=ref(false);window.loadRates=rows=>model.rates=rows;window.referenceMode=value=>reference.value=value;return()=>h(AppForm,{model},()=>h(Fields,{modelValue:model,hideTotals:true,referenceOnly:reference.value,directions:['中 ↔ 英','中 ↔ 日'].map(label=>({label}))}))}}).mount('#app')</script>"""
 out=ROOT/'frontend/public/help/20261205';out.mkdir(parents=True,exist_ok=True);errors=[]
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1450,'height':1100});page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/grand-total-test',lambda r:r.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',lambda r:r.fulfill(json={'items':[],'total':0}));page.goto(BASE+'/grand-total-test')
  card=page.locator('.combination-grand-total-card')
  first={'direction':'中 ↔ 英','currency':'CNY','unit':'天','quantity':2,'taxPrices':{'unitPriceExclTax':800,'unitPriceInclTax':880}}
  second={'direction':'中 ↔ 日','currency':'CNY','unit':'小时','quantity':3,'taxPrices':{}}
  load=lambda rows:page.evaluate('rows=>window.loadRates(rows)',rows)
  expect(card).to_have_count(0);load([first]);expect(card).to_have_count(0);load([first,{**first,'unit':'小时'}]);expect(page.locator('.combination-rate-group')).to_have_count(1);expect(card).to_have_count(0)
  load([first,second]);expect(page.locator('.combination-rate-group')).to_have_count(2);expect(card).to_have_count(0);page.screenshot(path=str(out/'combination-grand-total-hidden.png'),animations='disabled')
  second={**second,'taxPrices':{'unitPriceExclTax':300,'unitPriceInclTax':330}};load([first,second]);expect(card).to_be_visible();title=card.get_by_role('heading',name='不同组合单价合计',exact=True);expect(title).to_be_visible();assert int(title.evaluate('el=>getComputedStyle(el).fontWeight'))>=600;assert card.evaluate('el=>getComputedStyle(el).borderTopStyle')=='solid';assert card.evaluate('el=>getComputedStyle(el).borderTopColor')==page.locator('.overtime-region').evaluate('el=>getComputedStyle(el).borderTopColor');expect(card.locator('input').first).to_have_value('2500.00');expect(card.locator('input').nth(3)).to_have_value('2750.00')
  card.screenshot(path=str(out/'combination-grand-total-card.png'),animations='disabled')
  load([first,{**second,'taxPrices':{'unitPriceExclTax':0}}]);expect(card).to_be_visible();load([first,{**second,'taxPrices':{}}]);expect(card).to_have_count(0);load([first,second]);expect(card).to_be_visible();page.evaluate('window.referenceMode(true)');expect(card).to_have_count(0);page.evaluate('window.referenceMode(false)');expect(card).to_be_visible();load([first]);expect(card).to_have_count(0)
  load([first,second]);page.set_viewport_size({'width':600,'height':1000});card.scroll_into_view_if_needed();box=card.bounding_box();assert box['x']>=0 and box['x']+box['width']<=600
  assert not errors,errors;browser.close()
 print('PASS: 单组、多单位、两组一组有价不显示；两组分别有税价才显示，零价有效、清空移除隐藏、参考价模式隐藏、金额与边框正确、窄屏正常。')
if __name__=='__main__':run()
