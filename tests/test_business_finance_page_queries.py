from uuid import uuid4
from sqlalchemy import event
from annotation_models import AnnotationProject
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed
import business_finance as finance


def test_independent_clients_load_settings_and_references_in_batches(environment):
    from models import Client
    from interpretation_customer_finance import InterpretationCustomerFinance
    db,_=environment
    projects=[]
    for i in range(20):
        client=Client(id=uuid4(),client_code=f'PERF-{i}',client_name=f'演示客户{i}')
        db.add(client)
        if i==0:
            db.add(InterpretationCustomerFinance(client_id=client.id,payload={
                '_annotation_settlement_settings':{'customer':{'payment_method':'monthly'}}}))
        for j in range(2 if i==1 else 1):
            projects.append(AnnotationProject(id=uuid4(),order_no=f'AP-261201-{i:02}{j}',
                project_name='演示项目',client_id=client.id,project_types=['text']))
    db.add_all(projects)
    db.commit()
    import project_customer_finance as source
    targets=source.project_query(db,'annotation').order_by(AnnotationProject.order_no).all()
    reads=[]
    def capture(conn,cursor,sql,*args):
        if sql.lstrip().upper().startswith('SELECT'):reads.append(sql)
    event.listen(db.bind,'before_cursor_execute',capture)
    try:
        values=finance.records(db,'annotation',targets)
    finally:
        event.remove(db.bind,'before_cursor_execute',capture)
    modes=[values[p.id].payload['settlement']['payment_method'] for p in targets]
    assert modes[:4]==['monthly','monthly','monthly','individual']
    assert len(reads)<15, len(reads)


def test_annotation_page_batches_hierarchy_reads(environment):
    db,users=environment
    client,parent,_=seed(db)
    for i in range(24):
        db.add(AnnotationProject(id=uuid4(),order_no=f'AP-PERF-{i:03}',project_name='performance child',client_id=client.id,parent_project_id=parent.id,child_sequence_no=i+1,project_types=['text']))
    db.commit();db.expire_all()
    statements=[]
    def capture(connection,cursor,statement,parameters,context,many):
        if statement.lstrip().upper().startswith('SELECT'):statements.append(statement)
    event.listen(db.bind,'before_cursor_execute',capture)
    try:
        result=finance.page('annotation',skip=0,limit=20,db=db,user=users[0])
    finally:event.remove(db.bind,'before_cursor_execute',capture)
    assert result['total']==1
    assert len(result['items'][0]['children'])==24
    history_reads=[s for s in statements if 'project_customer_finance_history' in s]
    child_reads=[s for s in statements if 'annotation_project.parent_project_id =' in s]
    print('SELECTS',len(statements),'HISTORY',len(history_reads),'CHILDREN',len(child_reads))
    assert len(statements)<60
    assert len(history_reads)<=4
    assert len(child_reads)<=2
    assert 'revenue_annotation_hierarchy' not in db.info


def test_annotation_ledger_and_settlement_units_batch_hierarchy_reads(environment):
    import invoice_settlement_units as units
    db,users=environment
    client,parent,_=seed(db)
    for i in range(24):
        db.add(AnnotationProject(id=uuid4(),order_no=f'AP-LEDGER-{i:03}',project_name='ledger child',client_id=client.id,parent_project_id=parent.id,child_sequence_no=i+1,project_types=['text']))
    db.commit();db.expire_all()
    statements=[]
    def capture(connection,cursor,statement,parameters,context,many):
        if statement.lstrip().upper().startswith('SELECT'):statements.append(statement)
    event.listen(db.bind,'before_cursor_execute',capture)
    try:
        items=units.present(db,'annotation',units.ledger(db,users[0],'annotation'))
    finally:event.remove(db.bind,'before_cursor_execute',capture)
    assert items
    history_reads=[s for s in statements if 'project_customer_finance_history' in s]
    child_reads=[s for s in statements if 'annotation_project.parent_project_id =' in s]
    assert len(statements)<60, f'Expected batched SELECTs (<60), got {len(statements)}'
    assert len(history_reads)<=4, f'Expected batched history reads (<=4), got {len(history_reads)}'
    assert len(child_reads)<=2, f'Expected batched child reads (<=2), got {len(child_reads)}'
    assert 'revenue_annotation_hierarchy' not in db.info


def test_finance_manager_options_keep_department_scope_and_inactive_people(environment):
    from models import AppUser
    from department_models import Department,DepartmentMember
    from translation_customer_finance import manager_options
    db,_=environment
    customer=AppUser(id=uuid4(),username='customer-manager',full_name='Customer manager',password_hash='disabled',department='客户部',is_active=True)
    sales=AppUser(id=uuid4(),username='sales-manager',full_name='Sales manager',password_hash='disabled',department='其他',is_active=False)
    deleted=AppUser(id=uuid4(),username='deleted-manager',password_hash='disabled',department='客户部',is_deleted=True)
    department=Department(id=uuid4(),name='销售部',aliases=['销售'])
    db.add_all([customer,sales,deleted,department]);db.flush()
    db.add(DepartmentMember(department_id=department.id,user_id=sales.id));db.commit()
    def ids(scope):return {row['id'] for row in manager_options(db,scope)['items']}
    assert str(customer.id) in ids('customer') and str(sales.id) not in ids('customer')
    assert str(sales.id) in ids('sales') and str(customer.id) not in ids('sales')
    both=manager_options(db,'both')['items']
    assert {str(customer.id),str(sales.id)}.issubset({row['id'] for row in both})
    assert str(deleted.id) not in ids('both')
    assert next(row for row in both if row['id']==str(sales.id))['active'] is False


def test_annotation_detail_batches_hierarchy_reads(environment):
    db,users=environment
    client,parent,_=seed(db)
    for i in range(24):
        db.add(AnnotationProject(id=uuid4(),order_no=f'AP-PERF-{i:03}',project_name='performance child',client_id=client.id,parent_project_id=parent.id,child_sequence_no=i+1,project_types=['text']))
    db.commit();db.expire_all()
    statements=[]
    def capture(connection,cursor,statement,parameters,context,many):
        if statement.lstrip().upper().startswith('SELECT'):statements.append(statement)
    uid=parent.id
    event.listen(db.bind,'before_cursor_execute',capture)
    try:
        result=finance.read('annotation',uid,db=db,user=users[0])
    finally:
        event.remove(db.bind,'before_cursor_execute',capture)
    assert len(result['children'])==24
    assert len(statements)<60, len(statements)
    assert 'revenue_annotation_hierarchy' not in db.info
