from test_technical_development import environment,setup,payload
import technical_development as tasks
from technical_progress_tests import ProgressTestDetails,TestProjectResult as Result
from pydantic import ValidationError
import pytest

def test_progress_test_snapshots_are_append_only_and_task_scoped(setup):
    db,(owner,executor,_)=setup
    task=tasks.create_task(db,owner,payload(owner,executor))
    doc={'type':'doc','content':[{'type':'paragraph','content':[{'type':'text','text':'表现良好','marks':[{'type':'bold'},{'type':'highlight','attrs':{'color':'#dbeafe'}},{'type':'textColor','attrs':{'color':'#dc2626'}}]}]}]}
    detail=Result(model_name='模型A',vendor='厂商A',parameters='32B',test_project='表格测试',performance=doc)
    saved=tasks.update_task(db,owner,task['id'],tasks.ProgressWrite(percentage=20,content='初步结果',test_details=[detail],revision=task['revision']))
    assert saved['progress_history'][0]['test_details'][0]['performance']==doc
    second=tasks.update_task(db,owner,task['id'],tasks.ProgressWrite(percentage=30,content='第二次更新',revision=saved['revision']))
    assert second['progress_history'][0]['test_details']==[] and second['progress_history'][1]['test_details'][0]['model_name']=='模型A'
    other=tasks.create_task(db,owner,payload(owner,executor,'另一任务'))
    assert not other['progress_history']
    assert db.query(ProgressTestDetails).count()==1

@pytest.mark.parametrize('node',[{'type':'script','text':'alert(1)'},{'type':'paragraph','content':None},{'type':'text','text':'异常格式','marks':[{'type':'highlight','attrs':['color']}]}])
def test_rich_test_results_reject_unknown_nodes(node):
    with pytest.raises(ValidationError):Result(performance={'type':'doc','content':[node]})

def test_progress_tests_migration_idempotent(setup):
    db,_=setup
    from tools.apply_technical_progress_tests_migration import apply_migration
    ProgressTestDetails.__table__.drop(db.connection());db.commit()
    with db.bind.begin() as connection:apply_migration(connection)
    with db.bind.begin() as connection:apply_migration(connection)
