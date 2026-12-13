"""实组件验收：排名、税价、两组饼图与趋势按需加载；所有API均模拟。"""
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
  if '/exclusion-options' in r.request.url:
   r.fulfill(json=[dict(value='c:11111111-1111-4111-8111-111111111111',label='示例母公司',code='C01',name='示例母公司'),
                   dict(value='s:22222222-2222-4222-8222-222222222222',label='演示集团 / 示例分部',code='S02',name='示例分部')])
   return
  if '/translation-revenue' not in r.request.url:r.fulfill(json={'items':[],'total':0});return
  q=parse_qs(urlsplit(r.request.url).query);queries.append(q)
  result=report(entries,q.get('period',['month'])[0],date.fromisoformat(q['anchor'][0]),'CNY',**{flag:q.get(flag)!=['false'] for flag in ['include_trend','include_ranking','include_tax','include_customer_charts','include_amount_charts']})
  for row in result['distribution_rows']:
   row.update(order_count=1,currency='CNY',cohort='new')
  result.update(currencies=['CNY'],missing_date=0,fallback_date=0,generated_at='2026-11-10T12:00:00+08:00')
  r.fulfill(json={'currency':'ALL','currency_reports':[result],'currencies':['CNY']})
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1000});page.set_default_timeout(15000)
  page.clock.set_fixed_time(datetime(2026,11,10,4,tzinfo=timezone.utc))
  page.route(BASE+'/api/**',api);page.route(BASE+'/revenue-lazy-test',lambda r:r.fulfill(content_type='text/html',body=html))
  page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/revenue-lazy-test')
  dialog=page.locator('.revenue-statistics-dialog');expect(dialog.locator('.revenue-cards')).to_contain_text('1,000.00')
  assert len(queries)==1 and queries[0]['include_trend']==['false'],queries
  for flag in ['include_ranking','include_tax','include_customer_charts','include_amount_charts']:assert queries[0][flag]==['false'],queries
  expect(dialog.locator('.statistics-customer-charts')).to_have_count(0)
  expect(dialog.locator('.statistics-tax-overview')).to_have_count(0)
  expect(dialog.get_by_role('tab',name='客户营收排名',exact=True)).to_have_count(0)
  out=ROOT/'tmp/revenue-section-ui';out.mkdir(exist_ok=True)
  dialog.screenshot(path=str(out/'collapsed.png'),animations='disabled')
  rank=dialog.locator('.revenue-ranking-region');tax=dialog.locator('.revenue-tax-region')
  rank.locator(':scope > summary').click()
  expect(rank.locator('.revenue-ranking-toolbar')).to_be_visible()
  expect(rank.locator('.el-table').first).to_be_visible()
  assert queries[-1]['client_basis']==['{}'],queries
  expect(rank.get_by_role('columnheader',name='统计口径',exact=True)).to_have_count(0)
  help_out=out
  dialog.screenshot(path=str(help_out/'revenue-project-amounts.png'),animations='disabled')
  assert queries[-1]['include_ranking']==['true'] and queries[-1]['include_tax']==['false'],queries
  expect(rank.locator('.statistics-customer-charts')).to_have_count(0)
  rank.locator('.revenue-distribution > summary').click()
  customers=rank.locator('.statistics-customer-charts');expect(customers.locator('h4')).to_have_count(2)
  expect(customers.get_by_role('heading',name='新老客户比例',exact=True)).to_be_visible()
  expect(customers.get_by_role('heading',name='订单数量分布',exact=True)).to_be_visible()
  assert queries[-1]['include_customer_charts']==['true'] and queries[-1]['include_amount_charts']==['false']
  dialog.screenshot(path=str(out/'customer-charts.png'),animations='disabled')
  customers.get_by_role('img',name='订单数量分布饼图',exact=False).locator('circle[role=button]').click()
  detail=page.locator('.el-dialog:visible').filter(has_text='订单数量分布 · 1单 · 客户明细').last
  expect(detail.locator('.customer-amount')).to_have_text('CNY 1,000.00')
  detail.get_by_role('button',name='关闭',exact=True).last.click()
  tax.locator(':scope > summary').click()
  expect(tax.locator('.statistics-tax-overview')).to_be_visible()
  for panel in tax.locator('.tax-panel').all():
   expect(panel.locator('thead')).to_contain_text('客均金额')
   expect(panel.locator('tbody td').nth(2)).to_contain_text('1,000.00')
   pie=panel.locator('.customer-average-pie')
   expect(pie.locator('svg')).to_have_count(0)
   pie.locator('summary').click()
   pie.locator('circle[role=button]').click()
   average_detail=page.locator('.el-dialog:visible').filter(has_text='等于客均金额 · 客户明细').last
   expect(average_detail.locator('.customer-amount')).to_have_text('CNY 1,000.00')
   average_detail.get_by_role('button',name='关闭',exact=True).last.click()
   pie.locator('summary').click()
  expect(tax.locator('.statistics-customer-charts')).to_have_count(0)
  assert queries[-1]['include_tax']==['true'] and queries[-1]['include_amount_charts']==['false']
  tax.locator('.revenue-distribution > summary').click()
  amounts=tax.locator('.statistics-customer-charts');expect(amounts.locator('h4')).to_have_count(2)
  expect(amounts.locator('h4').first).to_contain_text('含税项目金额分布')
  expect(amounts.locator('h4').last).to_contain_text('不含税项目金额分布')
  dialog.screenshot(path=str(out/'amount-charts.png'),animations='disabled')
  count=len(queries);tax.locator('.revenue-distribution > summary').click();tax.locator('.revenue-distribution > summary').click()
  expect(amounts.locator('h4')).to_have_count(2);assert len(queries)==count,queries
  rank.get_by_role('tab',name='周期趋势／客户跟踪',exact=True).click()
  expect(rank.locator('.revenue-chart')).to_be_visible();expect(rank.locator('.revenue-chart rect')).to_have_count(12);assert queries[-1]['include_trend']==['true'],queries
  count=len(queries);rank.get_by_role('tab',name='客户营收排名',exact=True).click()
  expect(rank.locator('.revenue-ranking-toolbar')).to_be_visible()
  expect(rank.locator('.el-table').first).to_be_visible();assert len(queries)==count,queries
  rank.locator(':scope > summary').click();tax.locator(':scope > summary').click()
  # Exercise refresh with both regions closed, independent of Element Plus scrolling the query toolbar.
  with page.expect_response(lambda response:'/api/translation-revenue?' in response.url and 'include_ranking=false' in response.url):
   page.evaluate("()=>{let c=document.querySelector('.revenue-statistics-dialog').__vueParentComponent;while(c&&!c.type.__file?.endsWith('RevenueStatisticsDialog.vue'))c=c.parent;c.setupState.search()}")
  assert queries[-1]['include_ranking']==['false'] and queries[-1]['include_tax']==['false'],queries
  rank.locator(':scope > summary').click()
  expect(rank.locator('.revenue-ranking-toolbar')).to_be_visible()
  expect(rank.locator('.el-table').first).to_be_visible()
  assert queries[-1]['include_ranking']==['true'] and queries[-1]['include_tax']==['false'],queries
  expect(dialog.locator('.revenue-cards')).to_contain_text('1,000.00')
  dialog.locator('.exclude-customers button').first.click()
  popup=page.locator('.finance-exclusion-popup:visible').last
  popup.get_by_text('母客户 · 示例母公司',exact=False).click()
  popup.get_by_text('子客户 · 演示集团',exact=False).click()
  expect(popup.locator('.exclude-tags .el-tag')).to_have_count(2)
  popup.screenshot(path=str(out/'finance-exclusion.png'),animations='disabled')
  with page.expect_response(lambda r:'/api/translation-revenue?' in r.url and 'excluded_customers=' in r.url):
   popup.get_by_role('button',name='确定',exact=True).click()
  assert not errors,errors;browser.close()
 print('PASS: 默认折叠和轻量首屏、排名与税价独立加载、两组饼图各2张、重新展开复用、查询后失效、趋势按需、金额一致')
if __name__=='__main__':run()
