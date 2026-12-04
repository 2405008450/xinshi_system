"""部门内增减参会人员与班次请假提示，模拟接口验收。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
    html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref,onMounted} from VUE;import Form from '/src/components/meetings/MeetingForm.vue';createApp({setup(){const visible=ref(false);onMounted(()=>visible.value=true);return ()=>h(Form,{modelValue:visible.value,'onUpdate:modelValue':v=>visible.value=v})}}).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
    people=[{'id':'p'+str(i),'name':'演示员工'+str(i),'username':'demo'+str(i),'department_ids':['it'],'department':'IT部'} for i in range(1,4)]
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1450,'height':1050});page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_id','meeting-demo');localStorage.setItem('user_permissions',JSON.stringify(['meetings:write','meetings:read']));")
        def api(route):
            path=urlsplit(route.request.url).path
            if path.endswith('/meetings/context'):data={'people':people,'departments':[{'id':'it','name':'IT部'}]}
            elif path.endswith('/meetings/availability'):data=[{'user_id':person['id'],'in_shift':i!=2,'shift':'早班 09:00–18:00' if i!=2 else '休息','on_leave':i==1} for i,person in enumerate(people)]
            elif path.endswith('/technical-development/access'):data={'can_enter':False}
            else:data=[]
            route.fulfill(json=data)
        page.route(BASE+'/meeting-department-test',lambda route:route.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',api);page.on('pageerror',lambda e:errors.append(e.stack));page.goto(BASE+'/meeting-department-test')
        picker=page.get_by_role('combobox',name='会议参与部门或人员');page.locator('.meeting-people .el-select').click()
        page.get_by_role('option',name='部门 · IT部（全员）',exact=True).click();page.get_by_role('button',name='确认',exact=True).click();page.locator('.meeting-form-dialog .el-dialog__footer').click(position={'x':20,'y':10})
        group=page.locator('.meeting-department-people');expect(group).to_contain_text('演示员工1');expect(group).to_contain_text('3 / 3')
        # 输入日期触发现有实时班次/请假核对接口。
        inputs=page.locator('.el-date-editor input');inputs.nth(0).fill('2026-12-04 15:00');inputs.nth(0).press('Enter');inputs.nth(1).fill('2026-12-04 18:00');inputs.nth(1).press('Enter');page.locator('.meeting-form-dialog .el-dialog__footer').click(position={'x':20,'y':10})
        expect(group).to_contain_text('有请假冲突');expect(group).to_contain_text('早班');expect(group).to_contain_text('休息')
        page.get_by_role('button',name='确认',exact=True).click() if page.get_by_role('button',name='确认',exact=True).is_visible() else None;group.scroll_into_view_if_needed();page.screenshot(path=str(ROOT/'tmp/meeting-dept-debug.png'));group.locator('.el-checkbox').filter(has_text='演示员工2').locator('.el-checkbox__label').click();expect(group).to_contain_text('2 / 3');expect(page.locator('.meeting-selected-people')).not_to_contain_text('演示员工2')
        group.scroll_into_view_if_needed();page.wait_for_timeout(300);page.screenshot(path=str(ROOT/'frontend/public/help/20261204/meeting-department-people.png'))
        group.locator('.el-checkbox').filter(has_text='演示员工2').locator('.el-checkbox__input').click();expect(group).to_contain_text('3 / 3')
        page.set_viewport_size({'width':700,'height':850});page.get_by_role('button',name='确认',exact=True).click() if page.get_by_role('button',name='确认',exact=True).is_visible() else None;group.scroll_into_view_if_needed();page.screenshot(path=str(ROOT/'frontend/public/help/20261204/meeting-department-people-mobile.png'))
        assert page.get_by_role('button',name='确认并发送会议安排').is_visible()
        browser.close()
    assert not errors,errors
    print('PASS: department member exclusion/restoration, shift and leave hints, mobile fixed footer')
if __name__=='__main__':run()
