from finance_audit_presentation import attach,business_units,customer_page,filter_units
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project


def test_external_statement_orders_and_special_invoices_use_latest_registration(context,monkeypatch):
    import invoice_special_units as special
    from project_client_manager import ProjectClientManagerChange

    _,db,clients,_,actor=context
    clients[0].client_manager='客户方联系人'
    registered=project(db,clients[0],'001')
    unassigned=project(db,clients[0],'002')
    for revision,name in enumerate(['旧经理',actor.full_name],1):
        db.add(ProjectClientManagerChange(project_type='translation',project_id=registered.id,
            revision=revision,new_manager_id=actor.id,new_manager_name=name,reason='登记客户经理'))
    db.commit()
    ids=[str(registered.id),str(unassigned.id)]
    [unit]=attach([dict(ledger_root_ids=ids)],[],db)
    assert [row['client_manager'] for row in unit['audit_projects']]==[actor.full_name,None]

    doc=dict(client_id=str(clients[0].id),board_id='s',name='特殊单据',totals={},project_ids=ids,
             statement=dict(month='2026-11',rows=[]),invoice_required=True)
    monkeypatch.setattr(special,'documents',lambda *a,**kw:[doc])
    [invoice]=special.units(db,actor,'translation')
    assert [row['client_manager'] for row in invoice['audit_projects']]==[actor.full_name,None]


def row(uid,child=None,required=False):
    return dict(id=uid,client_id='client',client_short_name='客户甲',sub_client_id=child,sub_client_short_name='子客户甲' if child else '',
                project_name='项目'+uid,order_no='TP-261101-'+uid,billing_month='2026-11',first_billing_period={'month':'2026-10','number':1},
                settlement_mode='individual',billing_totals={'CNY':'100'},payload={'settlement':{'statement_required':required},'rates':[]})


def test_projects_first_period_and_customer_paging_keep_complete_group():
    rows=[row('a','child',True),row('b')]
    units=attach([dict(id='u'+r['id'],client_id='client',ledger_root_ids=[r['id']],ledger_amounts={'CNY':'100'}) for r in rows],rows)
    assert units[0]['audit_projects'][0]['first_billing_period']=={'month':'2026-10','number':1}
    assert units[0]['audit_requires_statement'] is True
    assert customer_page(units,0,1)==(units,1)
    assert customer_page(units,1,1)==([],1)
    assert len(filter_units(units,'{"subClient":"子客户甲"}'))==1
    assert len(filter_units(units,'{"subClient":{"op":"is_empty"}}'))==1


def test_generic_active_statement_suppresses_duplicate_project_even_other_month():
    rows=[row('a','A'),row('b','B'),row('c')]
    boards=[dict(id='board',name='有效对账单',project_ids=['a','b'],months=['2026-10'],mode='individual',billing_totals={'CNY':'200'})]
    units=business_units(rows,boards,['a','b'])
    assert len(units)==2
    statement=next(unit for unit in units if unit['ledger_kind']=='statement')
    assert len(statement['audit_projects'])==2
    assert statement['ledger_amounts']=={'CNY':'200'}
    assert [unit['ledger_root_ids'] for unit in units if unit['ledger_kind']!='statement']==[['c']]


def test_payment_counts_deduplicate_each_category_and_preserve_currency_differences():
    from finance_audit_presentation import payment_counts
    units=[dict(id='a',client_id='client',ledger_root_ids=['p1','p2'],ledger_payment_label='已付全款',ledger_payment_difference={'CNY':'10','USD':'-10'}),
           dict(id='b',client_id='client',ledger_root_ids=['p3'],ledger_payment_label='部分已付款'),
           dict(id='c',client_id='client',ledger_root_ids=['p4'],ledger_payment_label='未付款'),
           dict(id='d',client_id='client2',ledger_root_ids=['p5'],payment_status='full',ledger_payment_difference={'CNY':'0'})]
    counts=payment_counts(units)
    assert counts['total']==dict(client_count=2,project_count=5,unit_count=4)
    assert counts['paid']==dict(client_count=2,project_count=4,unit_count=3)
    assert counts['partial']==dict(client_count=1,project_count=1,unit_count=1)
    assert counts['full_difference']==dict(client_count=1,project_count=2,unit_count=1)
    assert counts['unpaid']==dict(client_count=1,project_count=1,unit_count=1)
