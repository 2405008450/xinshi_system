"""个人四级分类、常见类型、复制冲突、发布回执报告和帮助截图；全部业务接口模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
shots=Path('frontend/public/help/20261130');shots.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
catalog=json.loads(Path('frontend/src/data/workReportPresets.json').read_text(encoding='utf-8'))
platform_root='资源与渠道::人才资源开拓::招聘平台'
catalog[platform_root+'::国外平台']=['HiredChina','Proz','领英']
catalog[platform_root+'::全国性平台']=['BOSS直聘']
catalog[platform_root+'::地方性平台']=['温州招聘网']
def task(key,content):return {'source_type':'manual','task_type':'财务工作','task_name':'','progress_content':content,'duration_minutes':15,'display_metadata':{'report_types':['财务工作::付款办理::转账'],'quantity':2,'quantity_unit':'次','_feedback_key':key}}
row=task('today','核对付款资料');writes=[];common=[]
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app" style="padding:16px"></div><script type="module">
import {createApp,h,ref,onMounted} from VUE;
import Editor from '/src/views/schedule/components/DailyReportEditor.vue';import AppForm from '/src/components/common/AppForm.vue';
import Conflict from '/src/views/schedule/components/ReportCopyConflictDialog.vue';import Audit from '/src/views/schedule/components/ReceivedWorkReports.vue';
import Execution from '/src/views/resource/components/RequestExecutionChannels.vue';import PublicExecution from '/src/views/resource/components/PublicRequestExecution.vue';import Report from '/src/views/resource/components/ResourceDispatchReportDialog.vue';import Help from '/src/views/schedule/components/WorkReportHelp.vue';
const page=location.pathname.split('/').at(-1),initial=ROW,categories=CATALOG;
const app=createApp({setup(){const editor=ref(),conflict=ref(),report=ref(null),help=ref(false),common=ref([]);window.rows=()=>editor.value.getRows();
onMounted(()=>{if(page==='conflict'){const copy=JSON.parse(JSON.stringify(initial));copy.display_metadata._feedback_key='copied';copy.progress_content='复核转账结果';window.review=conflict.value.review([initial,copy],['copied']).then(value=>window.resolved=value)}});
return()=>page==='audit'?h(Audit):page==='conflict'?h(Conflict,{ref:conflict}):page.startsWith('execution')?h('div',[h(page==='execution-public'?PublicExecution:Execution,{batchId:'demo-batch','onAdd-report':event=>report.value={kind:page==='execution-public'?'wechat_public':'circle',batchId:'demo-batch',executionId:'demo-execution',content:event.content,snapshot:{currentOrderNo:'AP-DEMO-001',currentProjectName:'演示发布项目'}}}),report.value?h(Report,{context:report.value,onClose:()=>report.value=null}):null]):h('div',[h('button',{onClick:()=>help.value=true},'工作报告帮助'),h(Editor,{ref:editor,editable:true,rows:[initial],categories,commonTypes:common.value,'onCommon-change':value=>common.value=value}),h(Help,{modelValue:help.value,'onUpdate:modelValue':value=>help.value=value})]);}});app.component('AppForm',AppForm);app.mount('#app');
</script>'''.replace('VUE',json.dumps(vue)).replace('ROW',json.dumps(row,ensure_ascii=False)).replace('CATALOG',json.dumps(catalog,ensure_ascii=False))
def api(route):
 u=urlparse(route.request.url);p=u.path;params=parse_qs(u.query)
 if p.endswith('/custom-categories'):
  data=route.request.post_data_json;writes.append(data);parts=[data['parent'],data['secondary']]+[data[k] for k in ('tertiary','quaternary') if data.get(k)]
  for length in range(2,len(parts)+1):catalog.setdefault('::'.join(parts[:length-1]),[]).append(parts[length-1])
  result={'work_categories':catalog,'selected_path':'::'.join(parts),'common_types':common}
 elif p.endswith('/common-types'):
  common[:]=route.request.post_data_json['paths'];result={'paths':common}
 elif p.endswith('/review-directory'):result={'people':[],'departments':[],'can_audit_categories':True}
 elif p.endswith('/category-audit'):result={'items':[{'id':'demo','name':'演示人员','path':'行政与后勤 / 资料整理 / 复核 / 归档','level':4,'created_at':'2026-11-30T01:00:00+08:00'}],'total':1,'people':[{'id':'person','name':'演示人员'}],'basis':'新分类仅创建者本人可选；新增时间按UTC+8记录。'}
 elif p.endswith('/channels'):result={'items':[{'id':'platform','name':'演示发布账号','description':'仅用于界面验证'}],'can_manage':False,'user_id':'demo-user'}
 elif p.endswith('/execution') or p.endswith('/public-execution'):result={'execution_replies':[{'id':'demo-execution','content':route.request.post_data_json['content']}],'recipients':[]}
 elif p.endswith('/daily-reports/preview'):result={'report_date':params['report_date'][0],'status':'draft','items':[],'unfinished_tasks':[]}
 elif p.endswith('/editor-context'):result={'user_name':'演示人员','departments':[]}
 elif p.endswith('/editor-drafts'):result={'payload':None,'revision':0}
 elif p.endswith('/editor-drafts/batch'):result=[{**entry,'revision':1,'updated_at':'2026-11-30T01:00:00+08:00'} for entry in route.request.post_data_json['drafts']]
 else:result={'items':[],'total':0}
 route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1500,'height':1050});page.set_default_timeout(15000);errors=[]
 page.on('pageerror',lambda error:errors.append(str(error)))
 page.add_init_script("localStorage.setItem('user_id',location.pathname.endsWith('execution-public')?'demo-public-user':'demo-user')")
 page.route(re.compile(r'^http://localhost:3000/api/'),api)
 page.route(re.compile(BASE+r'/category-batch/(editor|conflict|audit|execution|execution-public)$'),lambda route:route.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/category-batch/editor');expect(page.locator('[data-report-row]')).to_have_count(1)
 page.set_viewport_size({'width':800,'height':600});page.locator('.report-type-trigger').first.click()
 small=page.locator('.report-type-selector-popover:visible');expect(small.get_by_role('button',name='确认选择',exact=True)).to_be_visible();box=small.bounding_box();assert box['x']>=0 and box['x']+box['width']<=801 and box['width']<=562
 small.get_by_role('button',name='取消',exact=True).click();page.set_viewport_size({'width':1500,'height':1050})
 page.locator('.report-type-trigger').first.click();popover=page.locator('.report-type-selector-popover:visible')
 expect(popover.get_by_role('tab',name='我的常见任务/项目类型',exact=True)).to_have_attribute('aria-selected','true')
 assert popover.bounding_box()['x']>=page.locator('.report-type-trigger').first.bounding_box()['x']+page.locator('.report-type-trigger').first.bounding_box()['width']
 nav=popover.locator('.type-group-tabs').bounding_box();query_box=popover.get_by_role('textbox',name='跨级搜索任务类型').bounding_box();assert abs(nav['y']-query_box['y'])<8
 page.screenshot(path=str(shots/'work-report-type-placement.png'),animations='disabled')
 popover.get_by_role('tab',name='全部常见任务/项目类型',exact=True).click()
 page.wait_for_timeout(350)
 all_types=popover.locator('[data-type-group=all]')
 expect(all_types.locator('.report-type-cascade-column')).to_have_count(1)
 all_types.get_by_role('button',name='展开沟通与协作下级',exact=True).hover()
 expect(all_types.locator('.report-type-cascade-column')).to_have_count(2)
 assert page.evaluate('window.rows()')[0]['display_metadata']['report_types']==['财务工作::付款办理::转账']
 assert not all_types.get_by_role('checkbox',name='沟通与协作 / 电话沟通',exact=True).is_checked()
 all_types.get_by_role('checkbox',name='沟通与协作 / 电话沟通',exact=True).locator('..').click()
 popover.get_by_role('button',name='将所选加入我的常见').click()
 mine=popover.locator('[data-type-group=mine]')
 mine.get_by_role('button',name='展开沟通与协作下级',exact=True).hover()
 expect(mine.get_by_role('button',name='移出常见：沟通与协作 / 电话沟通',exact=True)).to_be_visible()
 popover.get_by_role('button',name='整理选项',exact=True).click()
 mine.get_by_role('checkbox',name='整理：沟通与协作 / 电话沟通',exact=True).locator('..').click()
 mine.get_by_role('button',name='隐藏所选',exact=True).click()
 expect(mine.get_by_role('checkbox',name='整理：沟通与协作 / 电话沟通',exact=True)).to_have_count(0)
 popover.get_by_role('tab',name='全部常见任务/项目类型',exact=True).click()
 all_types.get_by_role('button',name='展开沟通与协作下级',exact=True).hover()
 expect(all_types.get_by_role('checkbox',name='整理：沟通与协作 / 电话沟通',exact=True).locator('..')).to_be_visible()
 popover.get_by_role('tab',name='我的常见任务/项目类型',exact=True).click()
 popover.get_by_role('checkbox',name='显示隐藏选项',exact=True).locator('..').click()
 mine.get_by_role('checkbox',name='整理：沟通与协作 / 电话沟通',exact=True).locator('..').click()
 mine.get_by_role('button',name='恢复所选',exact=True).click()
 popover.get_by_role('checkbox',name='显示隐藏选项',exact=True).locator('..').click()
 popover.get_by_role('button',name='完成整理',exact=True).click()
 popover.get_by_role('tab',name='全部常见任务/项目类型',exact=True).click()
 all_types.get_by_role('button',name='展开人事工作下级',exact=True).hover()
 all_types.get_by_role('button',name='展开人事工作 / 全职人员招聘下级',exact=True).hover()
 expect(all_types.locator('.report-type-cascade-column')).to_have_count(3)
 page.wait_for_timeout(350);popover.locator('.type-group-content').evaluate('el=>el.scrollTop=0');popover.screenshot(path=str(shots/'work-report-type-picker.png'),animations='disabled')
 for path in ['资源与渠道','资源与渠道 / 人才资源开拓','资源与渠道 / 人才资源开拓 / 招聘平台','资源与渠道 / 人才资源开拓 / 招聘平台 / 国外平台']:
  all_types.get_by_role('button',name='展开'+path+'下级',exact=True).hover()
 expect(all_types.locator('.report-type-cascade-column')).to_have_count(5)
 platform=all_types.get_by_role('checkbox',name='资源与渠道 / 人才资源开拓 / 招聘平台 / 国外平台 / Proz',exact=True).locator('..');expect(platform).to_be_visible()
 page.wait_for_timeout(350);popover.screenshot(path=str(shots/'work-report-platform-levels.png'),animations='disabled')
 # Management checkboxes only organize the directory, never select report types.
 popover.get_by_role('button',name='整理选项',exact=True).click()
 for name in ['沟通与协作','管理工作']:
  all_types.get_by_role('checkbox',name='整理：'+name,exact=True).locator('..').click()
 all_types.get_by_role('button',name='上移',exact=True).click()
 labels=all_types.locator('.report-type-cascade-column').first.locator('.cascade-node-label').all_text_contents()
 assert [label.strip().rstrip('›').strip() for label in labels[:3]]==['沟通与协作','管理工作','财务工作']
 popover.screenshot(path=str(shots/'work-report-type-organize.png'),animations='disabled')
 all_types.get_by_role('button',name='隐藏所选',exact=True).click()
 expect(all_types.get_by_role('button',name='展开沟通与协作下级',exact=True)).to_have_count(0)
 popover.get_by_role('checkbox',name='显示隐藏选项',exact=True).locator('..').click()
 for name in ['沟通与协作','管理工作']:
  all_types.get_by_role('checkbox',name='整理：'+name,exact=True).locator('..').click()
 all_types.get_by_role('button',name='恢复所选',exact=True).click()
 popover.get_by_role('checkbox',name='显示隐藏选项',exact=True).locator('..').click()
 popover.get_by_role('button',name='完成整理',exact=True).click()
 assert page.evaluate('window.rows()')[0]['display_metadata']['report_types']==['财务工作::付款办理::转账']
 for path in ['资源与渠道','资源与渠道 / 人才资源开拓','资源与渠道 / 人才资源开拓 / 招聘平台','资源与渠道 / 人才资源开拓 / 招聘平台 / 国外平台']:
  all_types.get_by_role('button',name='展开'+path+'下级',exact=True).hover()
 popover.get_by_role('checkbox',name='下次打开保持本次关闭状态',exact=True).locator('..').click()
 popover.screenshot(path=str(shots/'work-report-type-memory.png'),animations='disabled')
 popover.get_by_role('button',name='取消',exact=True).click();page.locator('.report-type-trigger').first.click()
 popover=page.locator('.report-type-selector-popover:visible');all_types=popover.locator('[data-type-group=all]')
 expect(popover.get_by_role('tab',name='全部常见任务/项目类型',exact=True)).to_have_attribute('aria-selected','true')
 expect(all_types.locator('.report-type-cascade-column')).to_have_count(5)
 popover.get_by_role('tab',name='我的常见任务/项目类型',exact=True).click()
 expect(popover.locator('[data-type-group=mine] .report-type-cascade-column')).to_have_count(2)
 popover.get_by_role('tab',name='全部常见任务/项目类型',exact=True).click()
 assert page.evaluate('window.rows()')[0]['display_metadata']['report_types']==['财务工作::付款办理::转账']
 popover.get_by_role('checkbox',name='下次打开保持本次关闭状态',exact=True).locator('..').click()
 popover.get_by_role('button',name='取消',exact=True).click();page.locator('.report-type-trigger').first.click()
 popover=page.locator('.report-type-selector-popover:visible')
 expect(popover.get_by_role('tab',name='我的常见任务/项目类型',exact=True)).to_have_attribute('aria-selected','true')
 popover.get_by_role('tab',name='全部常见任务/项目类型',exact=True).click()
 search=popover.get_by_role('textbox',name='跨级搜索任务类型');search.fill('入职 人事 合同')
 expect(popover.get_by_role('checkbox',name='人事工作 / 全职人员招聘 / 入职手续 / 合同签署',exact=True).locator('..')).to_be_visible()
 expect(page.get_by_role('dialog',name='开发工作 · 搜索技术开发任务',exact=True)).to_have_count(0)
 popover.screenshot(path=str(shots/'work-report-type-search.png'))
 popover.get_by_role('button',name='新增自定义分类').click();dialog=page.get_by_role('dialog',name='新增自定义分类',exact=True)
 expect(dialog.get_by_text('二级分类名称',exact=True)).to_be_visible()
 dialog.get_by_role('textbox',name='三级分类名称（选填）').fill('资料复核')
 fourth=dialog.get_by_role('textbox',name='四级分类名称（选填）');fourth.fill('附件归档');fourth.press('Enter')
 expect(dialog.get_by_role('button',name='填入工作报告',exact=True)).to_be_visible()
 assert len(writes)==1 and writes[0]['quaternary']=='附件归档'
 dialog.locator('.el-dialog').screenshot(path=str(shots/'work-report-custom-category.png'))
 window=dialog.locator('.el-dialog')
 expect(dialog.locator('.el-dialog__header')).to_be_visible()
 page.wait_for_function("!document.querySelector('.dialog-fade-enter-active')")
 before=window.bounding_box()
 def drag_from_header(dx,dy):
  header=dialog.locator('.app-window-drag-strip').bounding_box()
  x,y=header['x']+40,header['y']+12
  page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+dx,y+dy,steps=8);page.mouse.up()
 drag_from_header(140,58)
 assert abs(dialog.locator('.el-dialog').bounding_box()['x']-before['x'])>30
 drag_from_header(-2000,-2000)
 bounded=dialog.locator('.el-dialog').bounding_box();assert bounded['x']>=0 and bounded['y']>=0
 fourth.press('Enter');expect(dialog).not_to_be_visible()
 assert '财务工作::付款办理::资料复核::附件归档' in page.evaluate('window.rows()')[0]['display_metadata']['report_types']
 page.locator('.report-type-trigger').first.click();popover=page.locator('.report-type-selector-popover:visible');popover.get_by_role('button',name='清空所选',exact=True).click();popover.get_by_role('button',name='确认选择',exact=True).click()
 clear=page.get_by_role('dialog',name='清空后续字段',exact=True);expect(clear).to_be_visible();clear.locator('.el-message-box').screenshot(path=str(shots/'work-report-clear-type.png'),animations='disabled');clear.get_by_role('button',name='保留后续字段',exact=True).click()
 assert page.evaluate('window.rows()')[0]['progress_content']=='核对付款资料'
 # New blank rows do not inherit pending selection or open a task picker.
 page.get_by_role('button',name=re.compile('新增一行')).click();expect(page.locator('[data-report-row]')).to_have_count(2)
 assert not page.locator('.el-overlay-dialog:visible').count()
 page.get_by_role('button',name='工作报告帮助',exact=True).click();help_dialog=page.get_by_role('dialog',name='工作报告帮助',exact=True)
 help_dialog.get_by_role('button',name='个人自定义二至四级分类',exact=True).click()
 page.wait_for_function("document.querySelector('.work-report-help .help-content').scrollTop>100")
 help_dialog.get_by_role('button',name='关闭',exact=True).click()
 page.goto(BASE+'/category-batch/conflict');conflict=page.get_by_role('dialog',name='复制任务重复检查',exact=True)
 conflict.get_by_role('radio',name='合并',exact=True).locator('..').click();conflict.locator('.el-dialog').screenshot(path=str(shots/'work-report-copy-conflicts.png'),animations='disabled')
 conflict.get_by_role('button',name='按所选方式复制').click();page.wait_for_function('window.resolved!=null')
 assert page.evaluate('window.resolved')[0]['duration_minutes']==30
 page.goto(BASE+'/category-batch/audit');page.get_by_role('tab',name='自定义分类新增记录',exact=True).click();expect(page.locator('.el-table').get_by_text('演示人员',exact=True)).to_be_visible();page.locator('.received-reports').screenshot(path=str(shots/'work-report-category-audit.png'))
 page.goto(BASE+'/category-batch/execution');expect(page.get_by_text('演示发布账号',exact=True)).to_be_visible()
 page.locator('.el-table__body-wrapper .el-checkbox').first.click();page.locator('.execution-channels textarea').fill('已按需求发布朋友圈，并核对发布结果')
 page.locator('.execution-channels').screenshot(path=str(shots/'work-report-publication-execution.png'))
 page.get_by_role('button',name='执行＋添加到工作报告',exact=True).click()
 report=page.get_by_role('dialog',name='发布执行工作报告',exact=True);expect(report.locator('[data-report-row]')).to_have_count(1)
 expect(report).to_contain_text('社交媒体协助');expect(report.get_by_role('textbox',name='第1行具体任务',exact=True)).to_have_value('发朋友圈\n已按需求发布朋友圈，并核对发布结果')
 expect(report.locator('.el-loading-mask:visible')).to_have_count(0);report.locator('.el-dialog').screenshot(path=str(shots/'work-report-publication-report.png'),animations='disabled')
 regions=report.locator('.report-meal-regions');left=regions.locator('.lunch-report-tools').bounding_box();right=regions.locator('.report-dinner-region').bounding_box()
 assert right['x']>left['x'] and abs(right['y']-left['y'])<3
 expect(regions.locator('.lunch-report-tools').get_by_role('textbox',name='工作报告项目筛选',exact=True)).to_be_visible()
 expect(regions.locator('.lunch-report-tools')).to_contain_text('仅看中午加班')
 assert report.locator('.report-project-filter:visible').count()==1
 assert report.locator('form form').count()==0,'Dinner and report forms must remain separate'
 regions.screenshot(path=str(shots/'work-report-meal-regions.png'),animations='disabled')
 page.goto(BASE+'/category-batch/execution-public');page.locator('textarea').fill('已发布公众号并核对结果');page.get_by_role('button',name='执行＋添加到工作报告',exact=True).click()
 public_report=page.get_by_role('dialog',name='发布执行工作报告',exact=True);expect(public_report.locator('[data-report-row]')).to_have_count(1);expect(public_report).to_contain_text('发圈（+公众号）')
 assert not errors,errors
 browser.close()
print('PASS: private four-level creation, two Enter actions, favorites, cross-level search, no passive picker, dialog drag/bounds, help navigation, copy merge, category audit and execution report prefill')
