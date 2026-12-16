"""Verify fourth client tab and shared notices UI using mock APIs only."""
import re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

ctx={}
exec(Path('tools/verify_client_source_tabs_ui.py').read_text(encoding='utf-8-sig').split('with sync_playwright()')[0],ctx)
html=ctx['html'].replace("{editorClientId:'c1'}", "{}")
requests=[]
node=dict(id='section-demo',title='沟通须知',has_content=True,sort_order=0,parent_id=None,children=[],section_key='customer-demo',updated_at=None,structure_updated_at=None)

def api(route):
    path=urlsplit(route.request.url).path
    if path.startswith('/api/project-notices/'):
        requests.append(path)
        assert '/customer/' in path
        if path.endswith('/tree'):data=[node]
        elif path.endswith('/section-demo'):data=dict(node,content_json={'type':'doc','content':[{'type':'paragraph','content':[{'type':'text','text':'演示客户沟通流程：核对需求后登记。'}]}]},search_text='演示客户沟通流程')
        elif path.endswith('/attachments'):data=[]
        else:data=[]
    elif path=='/api/clients':data={'items':[],'total':0}
    else:return ctx['api'](route)
    route.fulfill(json=data)

with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1000})
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.add_init_script("localStorage.setItem('user_roles',JSON.stringify(['admin']));localStorage.setItem('user_id','demo')")
    page.route(ctx['BASE']+'/customer-notices-check',lambda r:r.fulfill(body=html,content_type='text/html'))
    page.route(re.compile(r'^http://localhost:3000/api/'),api)
    page.goto(ctx['BASE']+'/customer-notices-check')
    tabs=page.get_by_role('tab').all_text_contents()
    assert tabs[:4]==['客户列表','外勤管理','客户跟进','客户须知'],tabs
    assert not requests
    page.get_by_role('tab',name='客户须知',exact=True).click()
    expect(page.get_by_text('沟通须知',exact=True).first).to_be_visible()
    page.get_by_text('沟通须知',exact=True).first.click()
    expect(page.get_by_text('演示客户沟通流程：核对需求后登记。',exact=True).first).to_be_visible()
    assert '/api/project-notices/customer/tree' in requests
    expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
    Path('frontend/public/help/20261216').mkdir(parents=True,exist_ok=True)
    page.screenshot(path='frontend/public/help/20261216/customer-notices.png')
    page.get_by_role('tab',name='客户列表',exact=True).click()
    expect(page.get_by_role('button',name='新增客户',exact=True)).to_be_visible()
    page.get_by_role('tab',name='客户须知',exact=True).click()
    expect(page.get_by_text('演示客户沟通流程：核对需求后登记。',exact=True).first).to_be_visible()
    assert not errors,errors
    print('PASS fourth tab; lazy customer notice requests; drilldown content; switching tabs preserves section; mock APIs only')
    browser.close()
