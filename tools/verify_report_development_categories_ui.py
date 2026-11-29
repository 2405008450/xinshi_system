"""报告开发任务搜索/新增与自定义分类两次Enter；全部接口模拟。"""
import json,re
from pathlib import Path
shots=Path("frontend/public/help/20261129");shots.mkdir(parents=True,exist_ok=True)
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
compiled=urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js';import Editor from '/src/views/schedule/components/DailyReportEditor.vue';import AppForm from '/src/components/common/AppForm.vue';const app=createApp({setup(){const editor=ref();window.rows=()=>editor.value.getRows();return()=>h(Editor,{ref:editor,editable:true,rows:[{source_type:'manual',task_type:'非项目工作',task_name:'',progress_content:'',duration_minutes:0,display_metadata:{report_types:[]}}]})}});app.component('AppForm',AppForm);app.use(createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('VUE',json.dumps(vue))
person='11111111-1111-4111-8111-111111111111'
task={'id':'22222222-2222-4222-8222-222222222222','task_no':'DT-261129-001','name':'搜索开发任务','content':'修复搜索功能','arranger_id':person,'arranger_name':'测试安排人','executor_id':person,'executor_name':'测试安排人'}
writes=[];categories=[]
def api(route):
 path=urlparse(route.request.url).path
 if path.endswith('/technical-development/tasks'):
  if route.request.method=='POST':
   value=route.request.post_data_json;writes.append(value);data={**task,**value,'task_no':'DT-261129-002','id':'33333333-3333-4333-8333-333333333333'}
  else:data={'items':[task],'enabled':True}
 elif path.endswith('/technical-development/people'):data={'arrangers':[{'id':person,'name':'测试安排人'}],'executors':[{'id':person,'name':'测试安排人'}]}
 elif path.endswith('/category-groups'):
  value=route.request.post_data_json;categories.append(value);data={'work_categories':{value['name']:[value['content']] if value['content'] else []}}
 elif 'reserve' in path or 'reservation' in path:data={'number':'DT-261129-002','task_no':'DT-261129-002','token':'mock'}
 else:data={'items':[],'total':0}
 route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True)
 page=browser.new_page(viewport={'width':1800,'height':1100});errors=[]
 page.add_init_script(f"localStorage.setItem('user_id','{person}');localStorage.setItem('user_roles',JSON.stringify(['超级管理员']));")
 page.set_default_timeout(15000)
 page.on('pageerror',lambda error:errors.append(str(error)))
 page.route(re.compile(r'^http://localhost:3000/api/'),api)
 page.route(BASE+'/development-report-check',lambda route:route.fulfill(content_type='text/html',body=html))
 def choose(label):
  control=page.locator('.el-cascader').first;control.click();control.locator('.el-cascader__search-input').fill(label)
  page.locator('.el-cascader__suggestion-item').filter(has_text=re.compile('^'+re.escape(label)+'$')).click()
 page.goto(BASE+'/development-report-check');choose('开发工作')
 picker=page.get_by_role('dialog',name='开发工作 · 搜索技术开发任务',exact=True)
 picker.locator('.el-dialog').screenshot(path=str(shots/'work-report-development-picker.png'))
 picker.get_by_role('textbox',name='搜索报告开发任务').fill('修复 搜索')
 picker.get_by_role('button',name='选定',exact=True).click()
 assert page.evaluate('window.rows()')[0]['display_metadata']['technical_task_id']==task['id']
 expect(page.get_by_role('textbox',name='第1行具体任务',exact=True)).to_have_value('修复搜索功能')
 expect(page.get_by_role('button',name='选择或新增开发任务',exact=True)).to_have_count(0)
 expect(page.get_by_role('button',name='搜索开发任务',exact=True)).to_have_count(0)
 page.reload();choose('开发工作')
 picker.get_by_role('button',name='新增开发任务（自行填写）',exact=True).click()
 editor=page.get_by_role('dialog',name='新增技术开发任务',exact=True)
 editor.get_by_label('任务名称',exact=True).fill('新增搜索任务')
 editor.get_by_label('具体任务',exact=True).fill('新增任务内容')
 for label in ['安排人','执行人']:
  editor.locator('.el-form-item').filter(has_text=label).locator('.el-select__wrapper').first.click()
  page.get_by_role('option',name='测试安排人',exact=True).last.click()
 editor.locator('.el-dialog').screenshot(path=str(shots/'work-report-development-create.png'))
 editor.get_by_role('button',name='保存',exact=True).click()
 expect(picker).not_to_be_visible()
 assert writes and writes[-1]['name']=='新增搜索任务'
 assert page.evaluate('window.rows()')[0]['display_metadata']['technical_task_no']=='DT-261129-002'
 choose('＋ 新增自定义分类')
 category=page.get_by_role('dialog',name='新增自定义分类',exact=True)
 field=category.get_by_label('一级分类名称',exact=True);field.fill('临时工作分类');field.press('Enter')
 expect(category.get_by_role('button',name='填入工作报告',exact=True)).to_be_visible()
 assert categories==[{'name':'临时工作分类','content':''}]
 assert '临时工作分类' not in page.evaluate('window.rows()')[0]['display_metadata']['report_types']
 field.press('Enter');expect(category).not_to_be_visible()
 assert '临时工作分类' in page.evaluate('window.rows()')[0]['display_metadata']['report_types']
 assert not errors,errors
 browser.close()
print('PASS: development task multiword search, existing/new task binding, number returned, root category optional child and two Enter actions')
