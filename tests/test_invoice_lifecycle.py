from copy import deepcopy
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from uuid import uuid4
import pytest
from fastapi import HTTPException
from invoice_lifecycle_state import write_invoice,finish_adjustment,status_base

TZ=timezone(timedelta(hours=8))


def actor(name='开票人'):
    return SimpleNamespace(id=uuid4(),full_name=name,username='demo')


def test_invoice_cycles_preserve_original_and_red_files_and_reissue_counts():
    who=actor();at=datetime(2026,12,11,10,tzinfo=TZ)
    invoice=write_invoice({},dict(invoice_status='issued',proofs='原发票'),who,at)
    original=deepcopy(invoice)
    invoice=finish_adjustment(invoice,'void','',who,at,'IV-261211-001')
    assert invoice['invoice_status']=='voided' and invoice['cycles'][0]['proofs']=='原发票'
    with pytest.raises(HTTPException):write_invoice(invoice,dict(invoice_status='issued',proofs='新票'),who,at)
    invoice['pending_issue_request']='IR-261211-002'
    invoice=write_invoice(invoice,dict(invoice_status='issued',proofs='第二张发票'),who,at)
    assert invoice['invoice_status']=='reissued_void'
    invoice=finish_adjustment(invoice,'red','第二张对应的红冲票',who,at,'RI-261211-001')
    assert invoice['invoice_status']=='red_credited'
    invoice['pending_issue_request']='IR-261211-003'
    invoice=write_invoice(invoice,dict(invoice_status='issued',proofs='第三张发票'),who,at)
    assert invoice['invoice_status']=='reissued_red:2'
    assert status_base(invoice['invoice_status'])=='reissued_red'
    assert [row['proofs'] for row in invoice['cycles']]==['原发票','第二张发票','第三张发票']
    assert invoice['cycles'][1]['red_proofs']=='第二张对应的红冲票'
    assert original['cycles'][0]['invoice_status']=='issued'
    assert all(event['name']=='开票人' and event['at'].endswith('+08:00') for event in invoice['events'])


def test_zero_mutation_does_not_duplicate_issue_event_or_create_new_cycle():
    who=actor();at=datetime(2026,12,11,10,tzinfo=TZ)
    data=dict(invoice_status='partial',proofs='已开一部分')
    first=write_invoice({},data,who,at)
    second=write_invoice(first,data,who,at)
    assert second==first
    assert len(second['cycles'])==1
    assert len(second['events'])==2


def test_red_credit_requires_file_and_void_date_is_never_invented():
    who=actor();at=datetime(2026,12,11,10,tzinfo=TZ)
    legacy={'invoice_status':'issued','proofs':'历史票','updated_at':at.isoformat()}
    with pytest.raises(HTTPException):finish_adjustment(legacy,'red','',who,at,'RI-261211-001')
    result=finish_adjustment(legacy,'void','',who,at,'IV-261211-001')
    assert result['cycles'][0]['issued_at'] is None


def test_note_only_edit_keeps_actual_issuer_and_unknown_legacy_issue_date():
    who=actor();at=datetime(2026,12,11,10,tzinfo=TZ)
    other=actor('备注编辑人')
    initial=write_invoice({},dict(invoice_status='issued',proofs='开票说明'),who,at)
    edited=write_invoice(initial,dict(invoice_status='issued',proofs='补充说明'),other,at)
    assert edited['issued_by']['id']==str(who.id)
    assert edited['events'][-1]['kind']=='invoice_notes_updated'
    legacy=write_invoice({'invoice_status':'issued','proofs':'旧说明'},dict(invoice_status='issued',proofs='新说明'),other,at)
    assert legacy['issued_at'] is None and legacy['issued_by'] is None


def test_deletion_preserves_issuer_status_and_original_files_and_does_not_relabel_reissues():
    issuer=actor();editor=actor('操作员');at=datetime(2026,12,18,20,tzinfo=TZ)
    first='screenshot://'+str(uuid4())+'#'+'1'*64
    second='screenshot://'+str(uuid4())+'#'+'2'*64
    proofs='原备注\n'+first+'\n'+second
    initial=write_invoice({'multi_request_id':'joint'},dict(invoice_status='issued',proofs=proofs),issuer,at)
    changed=write_invoice(initial,dict(invoice_status='issued',proofs=first),editor,at)
    assert changed['issued_by']==initial['issued_by']
    assert next(e for e in changed['events'] if e['kind']=='invoice_attachments_deleted')['proofs']==proofs
    cleared=write_invoice(changed,dict(invoice_status='issued',proofs=''),editor,at)
    assert cleared['issued_by']==initial['issued_by'] and cleared['invoice_status']=='issued'
    assert cleared['events'][-1]['kind']=='invoice_proofs_deleted' and cleared['events'][-1]['proofs']==first
    assert cleared['cycles'][0]['deleted_by']['name']=='操作员'
    assert write_invoice(cleared,dict(invoice_status='issued',proofs=''),editor,at)==cleared
    again=write_invoice(cleared,dict(invoice_status='issued',proofs=second),issuer,at)
    assert 'deleted_by' not in again['cycles'][0]
    closed=finish_adjustment(again,'void','',editor,at,'IV-261218-001')
    closed.update(pending_issue_request='IR-261218-002',multi_request_id='replacement')
    reissued=write_invoice(closed,dict(invoice_status='issued',proofs=first),issuer,at)
    assert [c['multi_request_id'] for c in reissued['cycles']]==['joint','replacement']
    assert sum(e['kind']=='invoice_proofs_deleted' for e in reissued['events'])==1
