"""新增客户不自动带入、清空不恢复旧草稿、联系方式默认折叠；接口全模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';OUT=Path('frontend/public/help/20261201')
source=Path('tools/verify_consultation_pagination_ui.py').read_text(encoding='utf-8')
setup=source[source.index('    compiled ='):source.index('    with sync_playwright() as playwright:')]
scope=dict(urlopen=urlopen,re=re,json=json,BASE=BASE,urlparse=urlparse,parse_qs=parse_qs)
exec('def prepare():\n'+setup+'\n    return locals()\n',scope);state=scope['prepare']()
def api(route):
    path=urlparse(route.request.url).path
    if path=='/api/client-contact-people/access':route.fulfill(json={'can_view_contacts':True});return
    if path=='/api/business-numbers/reserve':route.fulfill(json={'token':'demo-lease','number':'EQ-261201-001'});return
    if path.startswith('/api/business-numbers/'):route.fulfill(json={});return
    state['api'](route)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1500,'height':1050});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.add_init_script("localStorage.setItem('user_id','qa');localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_permissions','[\"consultations:read\",\"consultations:write\"]');localStorage.setItem('form-drafts:consultation:qa',JSON.stringify({create:{ownerId:'qa',savedAt:new Date().toISOString(),form:{consultation_type:'简单咨询',client_short_name:'上次客户，不应自动带入',client_name:'上次全称',remarks:'未完成的说明'}}}))")
    page.route(BASE+'/api/**',api);page.route(BASE+'/consultation-pagination-test',lambda r:r.fulfill(content_type='text/html',body=state['html']))
    page.goto(BASE+'/consultation-pagination-test');page.get_by_role('button',name='新增咨询',exact=True).click()
    dialog=page.locator('.consultation-dialog:visible')
    def field(label):return dialog.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^'+re.escape(label)+'$')))
    short=field('客户简称').locator('input').first
    expect(short).to_have_value('');short.fill('演示客户')
    card=dialog.locator('.contact-person-card').first
    expect(card.locator('.contact-methods-disclosure')).not_to_have_attribute('open','')
    card.scroll_into_view_if_needed();card.screenshot(path=str(OUT/'consultation-contact-collapsed.png'),animations='disabled')
    card.locator('.contact-methods-disclosure>summary').click();expect(card.locator('.contact-methods')).to_be_visible()
    card.screenshot(path=str(OUT/'consultation-contact-expanded.png'),animations='disabled')
    dialog.get_by_role('button',name='清空',exact=True).click();box=page.locator('.el-message-box');expect(box).to_contain_text('全部填写内容')
    box.screenshot(path=str(OUT/'consultation-clear-confirm.png'),animations='disabled');box.get_by_role('button',name='确认清空',exact=True).click()
    expect(short).to_have_value('');page.wait_for_timeout(1000);expect(short).to_have_value('')
    expect(field('客户全称').locator('input').first).to_have_value('')
    expect(dialog.get_by_role('textbox',name='咨询编号',exact=True)).to_have_value('EQ-261201-001')
    dialog.locator('.el-dialog__body').evaluate('el=>el.scrollTop=0');dialog.screenshot(path=str(OUT/'consultation-clear-empty.png'),animations='disabled')
    assert not errors,errors
    browser.close()
print('PASS: fresh customer identity, contact disclosure, clear confirmation, local/cloud draft not restored, generated number preserved; screenshots generated')
