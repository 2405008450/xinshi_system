"""咨询编号：编辑沿用原编号且不申请新号；接口全部模拟。"""
import json,re
from pathlib import Path
from urllib.parse import parse_qs,urlparse
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
source=Path('tools/verify_consultation_pagination_ui.py').read_text(encoding='utf-8')
setup=source[source.index('    compiled ='):source.index('    with sync_playwright() as playwright:')]
scope=dict(urlopen=urlopen,re=re,json=json,BASE=BASE,urlparse=urlparse,parse_qs=parse_qs)
exec('def prepare():\n'+setup+'\n    return locals()\n',scope)
state=scope['prepare']()
state['rows'].clear()
state['rows'].extend([{'id':'c1','consultation_code':'EQ-261201-006','client_short_name':'甲客户','status':'following','consultation_type':'简单咨询'},{'id':'c2','consultation_code':'EQ-261201-005','client_short_name':'乙客户','status':'following','consultation_type':'简单咨询'}])
reserves=[];errors=[]
def api(route):
 path=urlparse(route.request.url).path
 if path=='/api/business-numbers/reserve':
  reserves.append(route.request.post_data_json);route.fulfill(json={'token':'mock-token','number':'EQ-261201-007'});return
 if path.startswith('/api/business-numbers/'):
  route.fulfill(json={});return
 state['api'](route)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 page=browser.new_page(viewport={'width':1500,'height':1000});page.set_default_timeout(8000)
 page.on('pageerror',lambda error:errors.append(str(error)))
 page.add_init_script("localStorage.setItem('user_id','qa');localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_permissions','[\"consultations:read\",\"consultations:write\"]')")
 page.add_init_script("localStorage.setItem('form-drafts:consultation:qa',JSON.stringify({'edit:c1':{ownerId:'qa',savedAt:new Date().toISOString(),form:{id:null,consultation_code:'EQ-OLD-999',remarks:'旧草稿补充'}}}))")
 page.route(BASE+'/api/**',api)
 page.route(BASE+'/consultation-pagination-test',lambda route:route.fulfill(content_type='text/html',body=state['html']))
 page.goto(BASE+'/consultation-pagination-test')
 table=page.locator('.consultation-list-table')
 dialog=page.locator('.consultation-dialog:visible')
 code=dialog.get_by_role('textbox',name='咨询编号',exact=True)
 for index,number in [(0,'EQ-261201-006'),(1,'EQ-261201-005'),(0,'EQ-261201-006')]:
  table.get_by_role('button',name='编辑',exact=True).nth(index).click()
  expect(code).to_have_value(number)
  assert code.get_attribute('readonly') is not None
  expect(code).not_to_have_attribute('disabled','')
  assert not reserves,reserves
  dialog.get_by_role('button',name='关闭窗口',exact=True).click()
  expect(dialog).not_to_be_visible()
 page.get_by_role('button',name='新增咨询',exact=True).click()
 expect(code).to_have_value('EQ-261201-007')
 assert len(reserves)==1 and reserves[0]['kind']=='consultation',reserves
 dialog.get_by_role('button',name='关闭窗口',exact=True).click()
 table.get_by_role('button',name='编辑',exact=True).first.click()
 expect(code).to_have_value('EQ-261201-006')
 assert len(reserves)==1,reserves
 assert not errors,errors
 browser.close()
print('PASS edit number, stale draft identity, record switch, readonly copy, new reservation and reopen edit')
