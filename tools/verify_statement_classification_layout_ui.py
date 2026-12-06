"""真实四类对账单分类工具条：说明位置、按钮间距、窄屏及重置；接口全部模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]
def run():
 compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
 dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
 prefix='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:20px;font-family:Arial}</style><div id="app"></div><script type="module">import {createApp,h} from '+dep('vue')+';import {createRouter,createWebHistory} from '+dep('vue-router')+';'
 suffix=".use(createRouter({history:createWebHistory(),routes:[{path:'/statement-classification-test',component:{render:()=>null}}]})).mount('#app')</script>"
 out=ROOT/'frontend/public/help/20261205';out.mkdir(parents=True,exist_ok=True);errors=[]
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge')
  for module in ['translation','interpretation','annotation','recruitment']:
   for special in [False,True]:
    component='CustomerStatementClients' if module=='translation' else 'BusinessStatementWorkspace'
    props={'settlementScope':'special' if special else 'standard','billingMonth':'2026-12'} if module=='translation' else {'modelValue':True,'module':module,'initialMode':'special' if special else 'standard'}
    html=prefix+f"import Component from '/src/components/common/{component}.vue';createApp({{setup(){{return()=>h(Component,{json.dumps(props)})}}}})"+suffix
    page=browser.new_page(viewport={'width':1550,'height':1050});page.set_default_timeout(15000)
    page.add_init_script("localStorage.setItem('user_id','layout-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:write']));")
    page.route(BASE+'/statement-classification-test',lambda r:r.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',lambda r:r.fulfill(json={'items':[],'total':0,'documents':[],'warning_client_ids':[],'clients':[]}));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/statement-classification-test')
    controls=page.locator('.statement-classification-controls');expect(controls).to_be_visible();hint=controls.locator('.statement-classification-hint');expect(hint).to_be_visible()
    group=controls.locator('.el-radio-group');reset=controls.get_by_role('button',name='重置',exact=True);a=group.bounding_box();b=reset.bounding_box();c=hint.bounding_box();assert 10<=b['x']-(a['x']+a['width'])<=14,(module,a,b);assert 4<=c['y']-max(a['y']+a['height'],b['y']+b['height'])<=10
    controls.get_by_text('并列打开',exact=True).click();reset.click();expect(controls.get_by_role('radio',name='特殊结算客户' if special else '需对账单客户',exact=True)).to_be_checked()
    if not special:page.wait_for_timeout(300);page.screenshot(path=str(out/f'statement-classification-{module}.png'))
    if module=='interpretation':
     field=page.locator('.statement-client-filters .el-form-item').filter(has=page.locator('.el-form-item__label',has_text='项目状态'))
     field.locator('.el-select__wrapper').click();popup=field.get_by_role('combobox').get_attribute('aria-controls');option=page.locator('[id="'+popup+'"]').get_by_role('option',name='已结款',exact=True)
     expect(option).to_have_attribute('aria-selected','true');option.scroll_into_view_if_needed()
     if not special:page.locator('.el-select-dropdown:visible').screenshot(path=str(out/'statement-default-settled.png'),animations='disabled')
     option.click();expect(option).to_have_attribute('aria-selected','false');page.keyboard.press('Escape');reset.click()
     field.locator('.el-select__wrapper').click();expect(option).to_have_attribute('aria-selected','true');page.keyboard.press('Escape')
    for width in [760,440]:
     page.set_viewport_size({'width':width,'height':1000});page.wait_for_timeout(100);box=controls.bounding_box();assert box['x']>=0 and box['x']+box['width']<=width+2,(module,width,box);expect(reset).to_be_visible();expect(hint).to_be_visible()
    page.close()
  browser.close()
 assert not errors,errors
 print('PASS: 四类普通／特殊对账单提示位于分类下方，重置间距12px，分类重置正常，760／440窄屏无溢出；截图已更新。')
if __name__=='__main__':run()
