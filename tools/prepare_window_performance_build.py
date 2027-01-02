"""生成被忽略的生产构建验收入口，使用全部路由模块的真实代码与共享控件。"""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
inventory=json.loads((ROOT/'tmp/window-performance-inventory.json').read_text(encoding='utf-8'))
views=['/src/'+item.removeprefix('../').removeprefix('@/') for item in inventory['modules']]
target=ROOT/'frontend/tmp';target.mkdir(exist_ok=True)
(target/'window-performance.html').write_text('<!doctype html><meta charset="utf-8"><div id="app"></div><script type="module" src="/tmp/window-performance-entry.js"></script>',encoding='utf-8')
source='''import {createApp,h,nextTick} from 'vue';import {createRouter,createMemoryHistory,RouterView} from 'vue-router';
import {preloadNavigationChild} from '/src/utils/navigationPreload.js';
import 'element-plus/dist/index.css';import '/src/styles/theme.css';import '/src/styles/common.css';
import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';import Action from '/src/components/common/TableActionButton.vue';
const views=VIEWS;
const nested={
 '/src/views/resource/ResourceManagement.vue':['/resource-management','talent-overview','/src/views/resource/TalentOverview.vue'],
 '/src/views/hr/HRManagement.vue':['/hr-management','organization','/src/views/system/Organization.vue'],
 '/src/views/technology/TechnologyManagement.vue':['/technology-management','development','/src/views/technology/TechnicalDevelopment.vue'],
 '/src/views/administration/AdministrationManagement.vue':['/administration-management','office','/src/views/administration/Office.vue'],
};
const p=new URLSearchParams(location.search),path=p.get('view'),props=JSON.parse(p.get('props')||'{}'),route=p.get('route')||'/perf-module';
window.preloadModule=()=>Promise.all([views[path](),nested[path]?views[nested[path][2]]():null,preloadNavigationChild({path:route,query:{}})]);
window.metrics={};window.openModule=async()=>{const started=performance.now();window.started=started;const {default:View}=await views[path]();window.metrics.code_ms=performance.now()-started;
const child=nested[path],config=child?{path:child[0],component:View,children:[{path:child[1],component:()=>views[child[2]]()}]}:{path:route.startsWith('/finance-management/')?'/finance-management/:module':route,component:View,props:()=>props};
const router=createRouter({history:createMemoryHistory(),routes:[config]});await router.push(child?child[0]+'/'+child[1]:route);await router.isReady();
window.perfApp=createApp({render:()=>h(RouterView)}).use(router).component('AppForm',AppForm).component('DraggableFormDialog',Dialog).component('TableActionButton',Action);window.perfApp.mount('#app');await nextTick();await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);window.metrics.visible_ms=performance.now()-started;window.metrics.controls=document.querySelectorAll('#app input,#app button,#app th').length;window.metrics.ready=true;};
'''.replace('VIEWS','{'+','.join(json.dumps(view)+':()=>import('+json.dumps(view)+')' for view in views)+'}')
(target/'window-performance-entry.js').write_text(source,encoding='utf-8')
print(f'Prepared {len(views)} real module loaders')
