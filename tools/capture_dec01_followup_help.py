"""本轮考勤、审计、咨询帮助截图；接口全模拟，使用演示数据。"""
import json,re,sys
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
BASE='http://localhost:3000';OUT=ROOT/'frontend/public/help/20261201'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)

def html(component,props=None):
    return '''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><style>body{margin:0;padding:20px;box-sizing:border-box}#app{min-height:600px}</style><div id="app"></div><script type="module">import {createApp,h} from VUE;import AppForm from '/src/components/common/AppForm.vue';import Panel from COMPONENT;createApp({render:()=>h(Panel,PROPS)}).component('AppForm',AppForm).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('COMPONENT',json.dumps('/src/'+component)).replace('PROPS',json.dumps(props or {},ensure_ascii=False))

def mount(browser,component,api,props=None):
    page=browser.new_page(viewport={'width':1580,'height':1080});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.add_init_script("localStorage.setItem('user_id','help-demo');localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_permissions','[\"attendance:read\",\"projects:read\"]')")
    content=html(component,props)
    page.route(re.compile(r'^http://localhost:3000/api/'),api)
    page.route(BASE+'/followup-help-check',lambda r:r.fulfill(content_type='text/html',body=content))
    page.goto(BASE+'/followup-help-check');return page,errors

def fulfill(route,value):route.fulfill(content_type='application/json',body=json.dumps(value,ensure_ascii=False))
def shot(locator,name):locator.screenshot(path=str(OUT/(name+'.png')),animations='disabled')

def temporary(browser):
    early={'code':'early','label':'早班','periods':['09:00–12:00','13:30–18:30']};late={'code':'late','label':'晚班','periods':['10:30–12:00','13:30–20:00']}
    state={'ready':True,'current_shift':early,'original_shift':early,'revision':None,'active':False,'choices':[early,late],'history':[]}
    def api(route):
        if route.request.method=='POST':
            body=route.request.post_data_json
            assert body['shift_code']=='late' and body['reason']
            state.update(current_shift=late,revision=body['client_id'],active=True,history=[{'before':'早班','after':'晚班','reason':body['reason'],'actor_name':'演示人员','at':'2026-12-01T16:00:00+08:00'}])
        fulfill(route,{**state,'message':'临时班次已生效，考勤已按新班次重算'})
    page,errors=mount(browser,'views/schedule/components/TemporaryShiftDialog.vue',api)
    page.get_by_role('button',name='临时调整班次',exact=True).click();dialog=page.get_by_role('dialog',name='临时调整班次',exact=True)
    dialog.locator('.el-select').click();page.get_by_role('option',name=re.compile('晚班')).click()
    dialog.locator('textarea').fill('演示：因工作安排，本日由早班调整为晚班。')
    shot(dialog,'temporary-shift-dialog');dialog.get_by_role('button',name='确认调整并重算').click()
    confirm=page.locator('.el-message-box');expect(confirm).to_contain_text('早班');expect(confirm).to_contain_text('晚班');shot(confirm,'temporary-shift-confirm')
    confirm.get_by_role('button',name='确认调整',exact=True).click();expect(dialog).not_to_be_visible()
    page.get_by_role('button',name='临时调整班次',exact=True).click();expect(dialog).to_contain_text('本日由早班调整为晚班');shot(dialog,'temporary-shift-history')
    assert not errors,errors;page.close()

def correction(browser):
    rows=[{'id':'request-1','name':'演示申请人','day':'2026-11-04','kind':'in','requested_at':'2026-11-04T10:30:00+08:00','reason':'演示：漏打上班卡','evidence':'历史演示记录','status':'pending','history':[{'action':'submitted','actor_name':'演示申请人','at':'2026-12-01T10:00:00+08:00'}]}]
    def api(route):
        if route.request.method=='POST':
            values=route.request.post_data_json
            assert values['action']=='returned' and values['reason']
            rows[0]['status']='returned';rows[0]['history'].append({'action':'returned','actor_name':'演示行政','at':'2026-12-01T16:10:00+08:00','reason':values['reason'],'before':{'status':'pending'},'after':{'status':'returned'}})
            fulfill(route,{'message':'已退回修改'});return
        fulfill(route,{'items':rows,'clock_records':[],'adjustments':[]})
    page,errors=mount(browser,'views/schedule/components/ClockCorrections.vue',api,{'admin':True})
    page.get_by_role('button',name='退回修改',exact=True).click();dialog=page.get_by_role('dialog',name='退回补卡修改',exact=True)
    dialog.get_by_role('button',name='确认退回').click();expect(dialog.locator('.el-form-item__error')).to_have_count(1)
    dialog.locator('textarea').fill('演示：请核对实际下班时间并补充对应截图，修改后重新提交。');shot(dialog,'attendance-correction-return')
    dialog.get_by_role('button',name='确认退回').click();expect(dialog).not_to_be_visible()
    page.get_by_role('button',name='查看记录',exact=True).first.click();detail=page.locator('.correction-detail:visible');expect(detail).to_contain_text('演示行政');shot(page,'attendance-correction-history')
    assert not errors,errors;page.close()

def audit(browser):
    record={'id':'change-1','resource':'consultation','record_key':'demo-consultation','record_label':'EQ-261201-001 · 演示客户','operation':'update','actor_name':'演示人员','occurred_at':'2026-12-01T16:20:00+08:00','before':{'remarks':'原来约定本周交付','status':'following'},'after':{'remarks':'改为下周交付，已与客户核实','status':'confirmed'},'changed_fields':['remarks','status']}
    page,errors=mount(browser,'views/system/ChangeHistory.vue',lambda r:fulfill(r,{'ready':True,'items':[record],'total':1,'resources':['consultation']}))
    expect(page.get_by_text('EQ-261201-001 · 演示客户',exact=True)).to_be_visible();shot(page,'system-change-list')
    page.locator('.el-table__expand-icon').first.click();expect(page.get_by_text('原来约定本周交付',exact=True)).to_be_visible();shot(page,'system-change-compare')
    assert not errors,errors;page.close()

def personnel(browser):
    content=html('components/common/ArrangementPersonnel.vue',{'monthly':True})
    content=content.replace('h(Panel,{"monthly": true})',"h(Panel,{monthly:true,directoryLoader:async()=>({ready:true,items:[{id:'customer',name:'客户/销售部'}],people:[{id:'demo-flexible',name:'演示灵活人员',username:'demo-flexible',active:true,fixed_only:true,departments:[{id:'customer',name:'客户/销售部'}]},{id:'demo-trainee',name:'演示管培生',username:'demo-trainee',active:true,fixed_only:true,departments:[{id:'customer',name:'客户/销售部'}]}]})})")
    page=browser.new_page(viewport={'width':700,'height':850});page.route(BASE+'/personnel-help-check',lambda r:r.fulfill(content_type='text/html',body=content));page.route(BASE+'/api/**',lambda r:fulfill(r,{'items':[]}));page.goto(BASE+'/personnel-help-check')
    page.get_by_role('textbox',name='搜索安排人员').fill('演示灵活');expect(page.get_by_text('演示灵活人员',exact=True).first).to_be_visible();shot(page,'attendance-fixed-people');page.close()

def fixed_search(browser):
    person={'user_id':'demo-flexible','name':'演示灵活人员','username':'demo-flexible','department':'customer','shift':'flexible','fixed':True,'active':True}
    def api(route):
        if '/monthly-shifts/weekly' in route.request.url:fulfill(route,{'ready':True,'published':True,'week_start':'2026-11-30','week_end':'2026-12-06','assignments':[],'searchable_assignments':[person],'searchable_shifts':[{'code':'flexible','label':'灵活班次','periods':[]}],'shifts':[],'departments':[{'code':'customer','label':'客户/销售部'}]})
        else:fulfill(route,{'ready':True,'items':[],'people':[],'records':[],'departments':[],'rows':[],'totals':{},'summary':{},'monthly_balances':[],'clock_records':[],'adjustments':[]})
    page,errors=mount(browser,'views/schedule/components/MyMonthlyShift.vue',api)
    page.get_by_role('button',name='班次安排',exact=True).click()
    page.get_by_role('textbox',name='搜索班次人员').fill('演示灵活');expect(page.get_by_text('演示灵活人员',exact=True).first).to_be_visible();shot(page,'attendance-fixed-search')
    assert not errors,errors;page.close()

def statistics(browser):
    session={'id':'demo-clock','segment':1,'check_in':'2026-12-01T13:30:00+08:00','check_out':'2026-12-01T20:00:00+08:00','shift':{'code':'flexible','label':'灵活班次','periods':[],'flexible':True},'late_minutes':0,'raw_overtime_minutes':90,'overtime_minutes':70,'effective_work_minutes':370,'work_minutes':390,'dinner_deduction_minutes':20,'deduction_details':[{'reason':'同日有效工时合并，超过8小时','minutes':70,'kind':'credit'}]}
    record={**session,'user_id':'demo-user','name':'演示灵活人员','department':'客户/销售部','day':'2026-12-01','sessions':[session],'leave_minutes':0,'late_count':0}
    person={**record,'overtime_net_minutes':70,'violation_count':0}
    report={'people':[person],'records':[record],'departments':[{'id':'customer','name':'客户/销售部'}],'department_names':{'demo-user':'客户/销售部'},'total':1,'totals':{'overtime_minutes':70,'late_minutes':0,'leave_minutes':0,'dinner_deduction_minutes':20},'monthly_balances':[]}
    def api(route):
        path=urlparse(route.request.url).path
        fulfill(route,report if path.endswith('/report') or path.endswith('/mine') else {'ready':True,'items':[],'employees':[],'rows':[],'years':[],'totals':{},'summary':{},'allowances':[]})
    page,errors=mount(browser,'views/schedule/components/AttendanceOverview.vue',api,{'admin':True})
    expect(page.get_by_role('button',name='导出考勤（汇总＋明细）')).to_be_visible();expect(page.get_by_text('演示灵活人员',exact=True).first).to_be_visible();shot(page,'attendance-statistics-export')
    assert not errors,errors;page.close()

def flexible_leave(browser):
    content=html('views/schedule/components/AttendanceLeaveDialog.vue',{'modelValue':True})
    page=browser.new_page(viewport={'width':1300,'height':1000});page.route(BASE+'/leave-help-check',lambda r:r.fulfill(content_type='text/html',body=content))
    page.route(BASE+'/api/**',lambda r:fulfill(r,{'minutes':215,'days':[{'day':'2026-11-27','shift':{'label':'灵活班次'},'minutes':215}],'note':'灵活班次按所选区间扣除午休，工作日单日最多8小时、周末最多7小时。'}))
    page.goto(BASE+'/leave-help-check');dialog=page.get_by_role('dialog',name='请假',exact=True)
    inputs=dialog.locator('.el-date-editor input')
    for index,value in enumerate(['2026年11月27日 15:25','2026年11月27日 19:00']):inputs.nth(index).fill(value);inputs.nth(index).press('Enter');inputs.nth(index).press('Tab')
    dialog.locator('textarea').fill('演示：临时有事，请假。');expect(dialog).to_contain_text('3小时35分钟');shot(dialog,'attendance-flexible-leave');page.close()

def run():
    OUT.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        for case in [temporary,correction,audit,personnel,fixed_search,statistics,flexible_leave]:
            case(browser);print(case.__name__+' PASS',flush=True)
        browser.close()
if __name__=='__main__':run()
