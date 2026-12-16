"""Actual Vue components, mock APIs only; title toggles and contact field layout."""
import json
import re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

BASE = 'http://localhost:3000'
compiled = urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
dep = lambda n: json.dumps(re.search(r'from ["\']([^"\']*/'+n+r'\.js[^"\']*)', compiled).group(1))
html = '''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{padding:24px;font-family:Arial}#app{max-width:1400px}</style><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import {createRouter,createMemoryHistory} from ROUTER;
import Finance from '/src/views/project/translation/CustomerFinance.vue';import Backup from '/src/components/common/statementBackup/BackupCustomerFinance.vue';import Matcher from '/src/components/common/ClientFollowUpMatcher.vue';import Missing from '/src/views/schedule/components/ReportMissingAlerts.vue';import Members from '/src/components/chat/ChatParticipantsPopover.vue';import Contacts from '/src/components/common/ClientContactNamesEditor.vue';import AppForm from '/src/components/common/AppForm.vue';
const mode=ref(new URLSearchParams(location.search).get('mode')||'finance'),selected=ref([]),people=ref([{name:'Amanda-曼达',contact_method:'微信: amanda-demo',company:'演示公司',description:''}]);window.contactValue=()=>people.value;
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});router.push('/clients');
createApp({render:()=> mode.value==='finance'?h(Finance,{clientId:'c1',clientScope:true,collapsible:true}):mode.value==='backup'?h(Backup,{clientId:'c1',collapsible:true}):mode.value==='matcher'?h(Matcher,{canWrite:true,actionId:'a1'}):mode.value==='missing'?h(Missing,{enabled:false}):mode.value==='members'?h(Members,{members:Array.from({length:8},(_,i)=>({id:'m'+i,name:'成员'+i})),invitableUsers:[{id:'u1',name:'同事甲',department_name:'演示部门'},{id:'u2',name:'同事乙',department_name:'演示部门'}],modelValue:selected.value,'onUpdate:modelValue':v=>selected.value=v},{reference:()=>h('button','会话成员')}):h(AppForm,{model:{}},()=>h(Contacts,{modelValue:people.value,'onUpdate:modelValue':v=>people.value=v}))}).use(router).mount('#app');</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))

def api(route):
    path = urlsplit(route.request.url).path
    if path.endswith('/access'): data = {'can_view_contacts':True}
    elif path.endswith('/organization'): data = {'departments':[],'members':[]}
    elif path.endswith('/page'): data = {'items':[],'total':0}
    elif '/customer-finance' in path: data = {'items':[],'total':0}
    elif path.endswith('/totals'): data = {}
    else: data = []
    route.fulfill(json=data)

out = Path('frontend/public/help/20261216'); out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge')
    page=browser.new_page(viewport={'width':1500,'height':1000})
    errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('user_id','demo');localStorage.setItem('user_roles',JSON.stringify(['admin']))")
    page.route(BASE+'/title-contact-check*',lambda r:r.fulfill(body=html,content_type='text/html'))
    page.route(re.compile(r'^http://localhost:3000/api/'),api)
    for mode,label in [('finance','笔译项目'),('backup','笔译'),('matcher','复制客户名单匹配'),('missing','近期缺报提醒')]:
        page.goto(BASE+'/title-contact-check?mode='+mode)
        title=page.get_by_role('button',name=label,exact=True)
        expect(title).to_be_visible(); before=title.get_attribute('aria-expanded')
        title.click();expect(title).to_have_attribute('aria-expanded','false' if before=='true' else 'true')
        title.focus();page.keyboard.press('Enter');expect(title).to_have_attribute('aria-expanded',before)
        title.focus();page.keyboard.press('Space');expect(title).to_have_attribute('aria-expanded','false' if before=='true' else 'true')
        if mode=='finance':
            if title.get_attribute('aria-expanded')=='false':title.click()
            page.locator('.customer-finance').screenshot(path=str(out/'finance-title-toggle.png'))
        if mode=='matcher':page.locator('.follow-up-matcher').screenshot(path=str(out/'matcher-title-toggle.png'))
        expect(page.get_by_role('button',name=re.compile('^(展开笔译|折叠笔译|展开名单|折叠名单)$'))).to_have_count(0)
    page.goto(BASE+'/title-contact-check?mode=members');page.get_by_role('button',name='会话成员',exact=True).click()
    members=page.get_by_role('button',name='已加入 · 8 人',exact=True);expect(members).to_have_attribute('aria-expanded','false');members.click();expect(members).to_have_attribute('aria-expanded','true')
    expect(page.locator('.participants-members button')).to_have_count(8)
    group=page.locator('.participants-department').first; heading=group.locator('.section-toggle-title');heading.click();expect(heading).to_have_attribute('aria-expanded','true')
    group.locator('.participants-department__heading .el-checkbox').click();expect(heading).to_have_attribute('aria-expanded','true')
    page.goto(BASE+'/title-contact-check?mode=contacts')
    contacts=page.locator('.contact-names-editor');contacts.locator(':scope > summary').click()
    field=page.get_by_role('textbox',name='联系人1所在微信（即公司手机）',exact=True);field.fill('公司手机01 / 微信A')
    assert page.evaluate('window.contactValue()[0].company_wechat')=='公司手机01 / 微信A'
    expect(page.get_by_text('所在微信（即公司手机）',exact=True)).to_be_visible()
    contacts.locator('.contact-methods-disclosure > summary').click()
    contacts.screenshot(path=str(out/'contact-company-wechat.png'))
    page.set_viewport_size({'width':540,'height':1000});expect(field).to_be_visible()
    assert not errors, errors
    print('PASS title click/Enter/Space: finance, backup, matcher, report reminder; chat groups preserve checkbox behavior; company WeChat field input and mobile layout; mock APIs only')
    browser.close()
