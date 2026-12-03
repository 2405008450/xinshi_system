"""公共窗口缩放/全屏及客户类型提示；隔离浏览器，所有业务接口均拦截。"""
import json
import re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE = 'http://127.0.0.1:3000'
ROOT = Path(__file__).resolve().parents[1]


def run():
    source = urlopen(BASE + '/src/components/common/ClientLinkFormItem.js').read().decode()
    dep = lambda name: re.search(r'from ["\']([^"\']*/' + name + r'\.js[^"\']*)', source).group(1)
    html = '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div>
<style>body{margin:0;background:#f1f5f9}.fixture-dialog{max-width:calc(100vw - 32px)!important;max-height:90vh}#tip{max-width:560px;padding:20px;background:white}#target{position:fixed;left:160px;top:70px;width:700px;height:500px}</style>
<script type="module">
import {createApp,h,reactive} from VUE;import {ElForm,ElSelect,ElOption} from ELEMENT;
import Dialog from '/src/components/common/DraggableFormDialog.vue';import Field from '/src/components/common/ClientLinkFormItem.js';
import Popover from '/src/components/common/WindowPopover.vue';
import {CUSTOMER_TYPES} from '/src/utils/customerTypes.js';import {applyUiZoom} from '/src/composables/useUiZoom.js';
window.fixture=reactive({open:true,append:false,pop:false,fullscreen:false,target:'',value:'企业客户'});const f=window.fixture;
const field=()=>h(Field,{label:'客户类型',prop:'value'},{default:()=>h(ElSelect,{modelValue:f.value,'onUpdate:modelValue':v=>f.value=v},()=>CUSTOMER_TYPES.map(v=>h(ElOption,{label:v,value:v})))});
createApp({render:()=>h('div',{},[h('div',{id:'target'}),h(Popover,{title:'字段详情',visible:f.pop,teleported:false,width:500},{reference:()=>h('button',{},'浮窗'),default:()=>h('p',{},'浮窗内容')}),h(Dialog,{modelValue:f.open,'onUpdate:modelValue':v=>f.open=v,title:'客户资料 · 窗口适配验收',width:'900px',class:'fixture-dialog',appendToBody:f.append,fullscreen:f.fullscreen,maximizeTarget:f.target},{default:()=>[h('section',{id:'tip'},[h(ElForm,{model:f,labelPosition:'top'},()=>field())]),h('div',{style:'height:1400px'},'滚动内容')],footer:()=>h('button',{},'保存')})])}).mount('#app');window.zoom=applyUiZoom;window.zoom(0.8);
</script>'''.replace('from VUE', 'from ' + json.dumps(dep('vue'))).replace('from ELEMENT', 'from ' + json.dumps(dep('element-plus')))
    output = ROOT / 'frontend/public/help/20261203'
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 1280, 'height': 900})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.route(BASE + '/api/**', lambda route: route.fulfill(content_type='application/json', body='[]'))
        page.route(BASE + '/window-geometry-test', lambda route: route.fulfill(content_type='text/html', body=html))
        page.goto(BASE + '/window-geometry-test')
        dialog = page.locator('.fixture-dialog')
        expect(dialog).to_be_visible()
        page.wait_for_timeout(400)
        hint = dialog.locator('details.customer-type-hint')
        assert hint.get_attribute('open') is None
        page.locator('#tip').screenshot(path=str(output / 'customer-type-hint-collapsed.png'))
        hint.locator('summary').click()
        expect(hint.locator('dt')).to_have_count(6)
        page.set_viewport_size({'width':1280,'height':1800})
        page.wait_for_timeout(150)
        page.locator('#tip').screenshot(path=str(output / 'customer-type-hint-expanded.png'))
        hint.locator('summary').click()
        page.set_viewport_size({'width':1280,'height':900})
        cases = 0
        for append in (False, True):
            for zoom in (0.8, 1, 1.25):
                page.evaluate('fixture.open=false')
                page.wait_for_timeout(350)
                page.evaluate('args=>{fixture.append=args[0];zoom(args[1]);fixture.open=true}', [append, zoom])
                expect(dialog).to_be_visible()
                page.wait_for_timeout(350)
                assert hint.get_attribute('open') is None
                for _ in range(3):
                    before = dialog.bounding_box()
                    grip = dialog.locator('.app-window-drag-strip').bounding_box()
                    page.mouse.move(grip['x'] + 60, grip['y'] + 12)
                    page.mouse.down(); page.mouse.move(grip['x'] + 80, grip['y'] + 22, steps=4); page.mouse.up()
                    after = dialog.bounding_box()
                    assert abs(before['width'] - after['width']) < 2, (append, zoom, before, after)
                    assert abs(before['height'] - after['height']) < 2, (append, zoom, before, after)
                dialog.get_by_role('button', name='最大化窗口').click()
                rect = dialog.bounding_box()
                assert abs(rect['x']) < 1 and abs(rect['y']) < 1 and abs(rect['width'] - 1280) < 2 and abs(rect['height'] - 900) < 2, (append, zoom, rect)
                grip = dialog.locator('.app-window-drag-strip').bounding_box()
                page.mouse.move(grip['x'] + 60, grip['y'] + 12); page.mouse.down(); page.mouse.move(200, 100); page.mouse.up()
                assert dialog.bounding_box() == rect
                if not append and zoom == 0.8:
                    page.screenshot(path=str(output / 'window-maximized.png'))
                page.set_viewport_size({'width': 390, 'height': 844})
                page.wait_for_timeout(150)
                small = dialog.bounding_box()
                assert abs(small['width'] - 390) < 2 and abs(small['height'] - 844) < 2, small
                expect(dialog.get_by_role('button', name='还原窗口')).to_be_in_viewport()
                dialog.get_by_role('button', name='还原窗口').click()
                small = dialog.bounding_box()
                assert small['x'] >= 0 and small['y'] >= 0 and small['x'] + small['width'] <= 391 and small['y'] + small['height'] <= 845, small
                page.set_viewport_size({'width': 1280, 'height': 900})
                cases += 1
        page.evaluate('fixture.fullscreen=true')
        page.wait_for_timeout(150)
        assert abs(dialog.bounding_box()['width'] - 1280) < 2
        expect(dialog.get_by_role('button', name='还原窗口')).to_be_visible()
        page.evaluate('fixture.fullscreen=false;fixture.target="#target"')
        page.wait_for_timeout(100)
        dialog.get_by_role('button', name='最大化窗口').click()
        actual = dialog.bounding_box(); target = page.locator('#target').bounding_box()
        assert all(abs(actual[key] - target[key]) < 2 for key in ('x','y','width')), (actual, target)
        assert abs(actual['y']+actual['height']-900)<2
        page.evaluate('fixture.open=false;zoom(0.8);fixture.pop=true')
        pop=page.locator('.app-window-popover')
        expect(pop).to_be_visible()
        page.wait_for_timeout(350)
        before=pop.bounding_box();header=pop.locator('header').bounding_box()
        page.mouse.move(header['x']+5,header['y']+15);page.mouse.down();page.mouse.move(header['x']+35,header['y']+45,steps=4);page.mouse.up()
        after=pop.bounding_box()
        assert abs(before['width']-after['width'])<2, (before,after)
        pop.get_by_role('button',name='最大化窗口').click()
        actual=pop.bounding_box()
        assert abs(actual['width']-1280)<2 and abs(actual['height']-900)<2, actual
        assert not errors, errors
        print(json.dumps({'passed_zoom_dialog_cases': cases, 'native_fullscreen_and_target': 'passed', 'customer_hint': 'passed'}, ensure_ascii=False))
        browser.close()


if __name__ == '__main__':
    run()
