# -*- coding: utf-8 -*-
steps="def openchild(idx):\n    page.get_by_role('button',name='编辑',exact=True).nth(idx).click()\n    page.get_by_role('tab',name='补充子订单').click()\n    page.get_by_role('button',name='小量新增',exact=True).click()\n    page.wait_for_timeout(800)\nd=page.locator('.suborder-editor-dialog:visible')\nopenchild(0)\ndef field(label):\n    return d.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=label)).locator('textarea,input').first\ndef values():\n    return [field(k).input_value() for k in ['文件名称','客户专业要求','客户特殊要求','补充说明','客户交稿时间']]\ndef drafts():\n    return page.evaluate(\"Object.values(JSON.parse(localStorage.getItem('xinshi.autoDraft.v1:qa')||'{}')).filter(r=>r.data?.parentProjectId)\")\ndef close():\n    d.get_by_role('button',name='取消',exact=True).click()\n    page.wait_for_timeout(600)\n    page.locator('.el-dialog:visible').last.get_by_role('button',name='取消',exact=True).last.click()\n    page.wait_for_timeout(700)\nprint('A',values())\nfield('客户专业要求').fill('甲单未保存草稿')\nfield('文件名称').fill('甲文件.docx')\npage.wait_for_timeout(1000)\nprint('drafts',[(r['id'][:180],r['data']['customerRequirementProfessional']) for r in drafts()])\na=values()\nbad.update(page.evaluate(\"\"\"async r=>{\n const {draftHash}=await import('/src/utils/autoDraftStore.js')\n const key='xinshi.autoDraft.v1:qa', db=JSON.parse(localStorage.getItem(key))\n const legacy=r.identity.split('|scope:')[0],id=draftHash(legacy)+':'+legacy\n db[id]={...r,id,identity:legacy}\n const identity=r.identity.replaceAll('p1','p2'), next={...r,id:draftHash(identity)+':'+identity,identity}\n db[next.id]=next\n localStorage.setItem(key,JSON.stringify(db));return next\n}\"\"\",drafts()[0]))\nclose()\nopenchild(1)\nprint('B',values())\nassert values()==['','乙方专业要求','乙方特殊要求','乙方备注','2026-11-12 16:00']\nprint('wrong cloud returned',len(hits))\nassert hits\nfield('客户专业要求').fill('乙单自己的草稿')\nfield('文件名称').fill('乙文件.docx')\nb=values()\npage.wait_for_timeout(1000)\nprint('both',[(r['data']['parentProjectId'],r['data']['customerRequirementProfessional']) for r in drafts() if 'scope:' in r['id']])\nclose()\nopenchild(0)\nprint('A reopen',values())\nassert values()==a\nfield('客户专业要求').scroll_into_view_if_needed()\nd.screenshot(path='outputs/draft-qa-A.png')\npage.reload()\npage.wait_for_timeout(4000)\nopenchild(1)\nprint('B reload',values())\nassert values()==b\nfield('客户专业要求').scroll_into_view_if_needed()\nd.screenshot(path='outputs/draft-qa-B.png')\nassert not errors,errors\nprint('PASS')"
from pathlib import Path
import sys
sys.stdout.reconfigure(encoding='utf-8')
src=Path('tools/verify_translation_submission_ui.py').read_text(encoding='utf-8')
src=src[:src.index("        page.get_by_role('button'")]
src=src.replace("app.mount('#app')","installAutoDrafts(app);app.mount('#app');import {installAutoDrafts} from '/src/utils/autoDrafts.js'").replace('five-level-test','translation-details').replace("channel='msedge'","channel='msedge',headless=True").replace("viewport={'width':1280,'height':850}","viewport={'width':1480,'height':960},service_workers='block'")
src=src.replace("    patches=[]", """    root.update(sub_orders=[],word_count_sub_order_count=0,customer_requirement_professional='甲方专业要求',customer_requirement_special='甲方特殊要求',remarks='甲方备注',project_name='模拟甲项目')
    rows=[]
    other=dict(root,id='p2',order_no='TP-261107-972',client_short_name='测试乙',project_name='模拟乙项目',customer_requirement_professional='乙方专业要求',customer_requirement_special='乙方特殊要求',customer_deadline_time='2026-11-12 16:00:00',remarks='乙方备注')
    blocked=[];bad={};hits=[]
    patches=[]""").replace("data={'items':[root],'total':1}","data={'items':[root,other],'total':2}").replace("        if path=='/api/translation-delivery/p1/counts'", """        if path.endswith('/editor-drafts') and bad:
            from urllib.parse import parse_qs
            key=parse_qs(urlparse(route.request.url).query).get('key',[''])[0]
            if key==bad['id']:
                hits.append(key)
                return route.fulfill(json=dict(payload=bad,revision=2,updated_at='2026-12-29T19:00:00+08:00'))
        if path.endswith('/list-page'):path='/api/projects/translation/page'
        if route.request.method!='GET':
            blocked.append(path)
            return route.fulfill(json={'items':[],'results':[],'revision':1})
        if path=='/api/projects/translation/p2':data=other
        elif path=='/api/translation-delivery/p1/counts'""").replace("        page.route(re.compile", """        def fence(r):
            u=urlparse(r.request.url)
            if u.netloc!='localhost:3000' or r.request.method!='GET' or u.path.startswith('/api'):return r.abort()
            r.continue_()
        page.route('**/*',fence)
        page.route(re.compile""")
src+="""
        page.set_default_timeout(5500)
        page.on('requestfailed',lambda r:print('FAIL',r.url[:90]) if '/src/' not in r.url else None);page.wait_for_timeout(4000)
        try:
            print(errors[:3])
            EXEC
        except Exception:
            print('UI',page.locator('body').inner_text()[-650:],errors[:3])
            raise
        finally:
            print('mocked writes',set(blocked))
            browser.close()
run()
"""
exec(src.replace('            EXEC','\n'.join('            '+x for x in steps.splitlines())))

