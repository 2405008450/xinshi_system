"""Mock APIs: saved contacts must win over old local/cloud editor drafts."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

ctx = {}
exec(Path('tools/verify_client_source_tabs_ui.py').read_text(encoding='utf-8-sig').split('with sync_playwright()')[0], ctx)
client = ctx['client']
names = ['德氛', 'Whitney', 'Cora', 'Mia', 'Esther', 'Ruina', 'luna', 'Cedar']
client.update(contact_names=names, contact_people=[dict(name=n, contact_method='', description='') for n in names])
old_form = dict(client, contact_names=names[:4], contact_people=client['contact_people'][:4])
draft = dict(ownerId='demo', savedAt='2026-12-12T16:00:00+08:00', form=old_form)
draft_reads = []

def api(route):
    if urlsplit(route.request.url).path == '/api/editor-drafts' and route.request.method == 'GET':
        draft_reads.append(route.request.url)
        route.fulfill(json=dict(payload=draft, revision=1))
    else:
        ctx['api'](route)

with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge')
    page = browser.new_page(viewport={'width':1600, 'height':1100})
    page.add_init_script("localStorage.setItem('user_roles',JSON.stringify(['admin']));localStorage.setItem('user_id','demo');localStorage.setItem('form-drafts:client:demo'," + json.dumps(json.dumps({'edit:c1': draft})) + ")")
    page.route(ctx['BASE']+'/client-saved-baseline', lambda r: r.fulfill(body=ctx['html'], content_type='text/html'))
    page.route(re.compile(r'^http://localhost:3000/api/'), api)
    page.goto(ctx['BASE']+'/client-saved-baseline')
    dialog = page.locator('.client-form-dialog:visible')
    contacts = dialog.locator('details.contact-names-editor')
    contacts.locator(':scope > summary').click()
    expect(contacts.locator('.contact-person-card')).to_have_count(8)
    expect(contacts.get_by_role('textbox', name='客户联系人8', exact=True)).to_have_value('Cedar')
    assert not draft_reads, draft_reads
    contacts.get_by_role('button', name='移除联系人2', exact=True).click()
    expect(contacts.locator('.contact-person-card')).to_have_count(7)
    dialog.locator('.el-dialog__footer').get_by_role('button', name='确定', exact=True).click()
    expect(dialog).not_to_be_visible()
    saved = ctx['updates'][-1]
    assert [p['name'] for p in saved['contact_people']] == [n for n in names if n != 'Whitney']
    assert 'client_manager' not in saved
    # Reopening starts from the server response again, regardless of stored drafts.
    page.reload()
    contacts = page.locator('.client-form-dialog:visible details.contact-names-editor')
    contacts.locator(':scope > summary').click()
    expect(contacts.locator('.contact-person-card')).to_have_count(8)
    print('PASS: saved 8 contacts override old 4-contact drafts; intentional deletion saves 7; reopen reads saved API data')
    client.update(contact_names=[],contact_people=[],manager_contact='原有联系方式',
                  client_manager='历史员工',unverified_legacy_name='历史员工')
    page.reload()
    dialog = page.locator('.client-form-dialog:visible')
    contacts = dialog.locator('details.contact-names-editor')
    contacts.locator(':scope > summary').click()
    expect(contacts).to_contain_text('历史姓名「历史员工」身份待核实')
    expect(contacts.get_by_role('textbox', name='客户联系人1', exact=True)).to_have_value('')
    dialog.locator('.el-dialog__footer').get_by_role('button', name='确定', exact=True).click()
    expect(dialog).not_to_be_visible()
    assert len(ctx['updates']) == 2
    assert not {'contact_names','contact_people','manager_contact','client_manager','unverified_legacy_name'}.intersection(ctx['updates'][-1])
    print('PASS: historical names are displayed for verification only; untouched contact fields are not sent')
    browser.close()
