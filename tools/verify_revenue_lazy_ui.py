"""实组件验收：排名轻量查询，趋势按需加载；所有API均模拟。"""
import json,re,sys
from pathlib import Path
from datetime import date,datetime,timezone
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));BASE='http://localhost:3000'

def run():
 from translation_revenue import report
 compiled=urlopen(BASE+'/src/components/common/RevenueStatisticsDialog.vue').read().decode()
 vue=json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1))
 html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import Revenue from '/src/components/common/RevenueStatisticsDialog.vue';createApp({setup(){return()=>h(Revenue,{modelValue:true})}}).mount('#app')</script>'''.replace('from VUE','from '+vue)
 entries=[{'key':'c1','client_id':'c1','module':'translation','client_name':'演示客户','client_short_name':'演示客户','day':date.fromisoformat(day),'billing_totals':{'CNY':amount},'totals_excl_tax':{'CNY':amount},'totals_incl_tax':{'CNY':amount}} for day,amount in [('2026-11-01','1000'),('2026-10-01','500'),('2025-11-01','250')]]
 queries=[];errors=[]
 def api(r):
  if '/translation-revenue' not in r.request.url:r.fulfill(json={'items':[],'total':0});return
  q=parse_qs(urlsplit(r.request.url).query);queries.append(q)
  result=report(entries,q.get('period',['month'])[0],date.fromisoformat(q['anchor'][0]),'CNY',include_trend=q.get('include_trend')!=['false'])
  result.update(currencies=['CNY'],missing_date=0,fallback_date=0,generated_at='2026-11-10T12:00:00+08:00')
  r.fulfill(json={'currency':'ALL','currency_reports':[result],'currencies':['CNY']})
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1000});page.set_default_timeout(15000)
  page.clock.set_fixed_time(datetime(2026,11,10,4,tzinfo=timezone.utc))
  page.route(BASE+'/api/**',api);page.route(BASE+'/revenue-lazy-test',lambda r:r.fulfill(content_type='text/html',body=html))
  page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/revenue-lazy-test')
  dialog=page.locator('.revenue-statistics-dialog');expect(dialog.locator('.revenue-cards')).to_contain_text('1,000.00')
  assert len(queries)==1 and queries[0]['include_trend']==['false'],queries
  expect(dialog.locator('.statistics-customer-charts')).to_be_visible()
  dialog.screenshot(path=str(ROOT/'frontend/public/help/20261205/revenue-ranking-lazy.png'),animations='disabled')
  dialog.get_by_role('tab',name='周期趋势／客户跟踪',exact=True).click()
  expect(dialog.locator('.revenue-chart')).to_be_visible();assert queries[-1]['include_trend']==['true'],queries
  count=len(queries);dialog.screenshot(path=str(ROOT/'frontend/public/help/20261205/revenue-trend-demand.png'),animations='disabled')
  dialog.get_by_role('tab',name='客户营收排名',exact=True).click();page.wait_for_timeout(250)
  assert len(queries)==count,queries
  expect(dialog.locator('.revenue-cards')).to_contain_text('1,000.00')
  assert not errors,errors;browser.close()
 print('PASS: 排名仅发轻量请求、饼图保留、趋势切换按需查询、返回排名不重复加载、金额一致')
if __name__=='__main__':run()
