"""定点修正旧单据项目月份；默认只读，应用时保留完整前后快照。"""
from copy import deepcopy
from uuid import uuid4


def repair(db, order_no, expected_month, target_month, *, expected_revision=None, apply=False):
    from models import TranslationProject, SubClient
    from customer_statement_workspace import StatementWorkspace, StatementWorkspaceHistory
    from annotation_progress_time import business_now
    project=db.query(TranslationProject).filter_by(order_no=order_no).one()
    client_id=project.client_id or db.get(SubClient,project.sub_client_id).parent_client_id
    query=db.query(StatementWorkspace).filter_by(client_id=client_id)
    row=(query.with_for_update() if apply else query).one()
    if apply and (expected_revision is None or row.revision!=expected_revision):
        raise ValueError('工作区版本变化，必须重新只读核对')
    before=deepcopy(row.payload);after=deepcopy(before)
    tasks=[task for task in after['tasks'].values() if any(line.get('order_no')==order_no for line in task['rows'])]
    if len(tasks)!=1:raise ValueError('目标项目必须仅对应一条单据任务')
    task=tasks[0]
    board=next(board for board in after['boards'] if board['id']==task.get('board_id'))
    if task.get('pending') or task['month']!=expected_month:raise ValueError('当前月份或待入账状态与预期不符')
    if (task.get('original') or {}).get('month')!=target_month or board.get('billing_months')!=[target_month]:
        raise ValueError('原始项目月份与单据声明月份必须同时等于目标月份')
    result={'order_no':order_no,'revision':row.revision,'before':expected_month,'after':target_month,'applied':apply}
    if apply:
        task['month']=target_month
        moment=business_now()
        row.payload=after;row.revision+=1;row.updated_at=moment;row.updated_by=None
        db.add(StatementWorkspaceHistory(id=uuid4(),client_id=client_id,revision=row.revision,actor_id=None,
            actor_name='Codex（用户授权修正）',action='修正项目单内月份',created_at=moment,
            before=before,after=deepcopy(after),changes={'order_no':order_no,'before':{'month':expected_month},
            'after':{'month':target_month},'reason':'清除旧对账单内与订单正式账期不一致的月份标记；不修改订单正式账期'}))
        db.flush();result['revision']=row.revision
    return result


if __name__=='__main__':
    import argparse,json,sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import main  # 注册模型，不运行服务启动或迁移钩子
    from database import SessionLocal,engine
    from sqlalchemy import text
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('order_no');parser.add_argument('--expected-month',required=True)
    parser.add_argument('--target-month',required=True);parser.add_argument('--expected-revision',type=int)
    parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    with SessionLocal() as db:
        if not args.apply:db.execute(text('SET TRANSACTION READ ONLY'))
        result=repair(db,args.order_no,args.expected_month,args.target_month,expected_revision=args.expected_revision,apply=args.apply)
        if args.apply:db.commit()
        else:db.rollback()
        print(json.dumps({'database':{'host':engine.url.host,'port':engine.url.port,'database':engine.url.database},**result},ensure_ascii=True))
