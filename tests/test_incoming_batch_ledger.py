from types import SimpleNamespace
from uuid import uuid4

import incoming_batch_ledger as ledger
import incoming_payments as payments
from icbc_matching import _units


def test_batch_isolation_expiry_and_payment_changes(monkeypatch):
    db=SimpleNamespace(get_bind=lambda:'isolated')
    user=SimpleNamespace(id=uuid4())
    batch_id=uuid4()
    loaded=[]
    previous=[]
    monkeypatch.setattr(payments,'records',lambda db:previous)
    monkeypatch.setattr(ledger,'monotonic',lambda:10)
    def load():
        loaded.append(1)
        return [{'roots':['x']}]
    def read(kind='retry',uid=user,bid=batch_id):
        with ledger.batch(db,uid,kind,bid):
            return ledger.read_units(db,{},load)
    read()[0]['roots'].clear()
    assert read()[0]['roots']==['x'] and len(loaded)==1
    previous.append(dict(image='a',line=1,target={'key':'paid'}))
    read()
    assert len(loaded)==2
    monkeypatch.setattr(ledger,'monotonic',lambda:131)
    read()
    read(('upload','lulu'))
    read(uid=SimpleNamespace(id=uuid4()))
    read(bid=uuid4())
    read(bid=None)
    read(bid=None)
    assert len(loaded)==8


def test_snapshot_cannot_book_stale_target(monkeypatch):
    db=SimpleNamespace(get_bind=lambda:'isolated')
    user=SimpleNamespace(id=uuid4())
    batch_id=uuid4()
    monkeypatch.setattr(payments,'records',lambda db:[])
    loads=iter([[dict(key='old')],[]])
    monkeypatch.setattr(payments,'candidates',lambda *args,**kwargs:next(loads))
    def resolve(db,user,row,previous,cache,choice):
        units=_units(db,user,cache)
        return dict(target=units[0]) if units else dict(reason='no longer available')
    monkeypatch.setattr(payments,'_resolve_current',resolve)
    with ledger.batch(db,user,'retry',batch_id):
        assert _units(db,user,{})
    with ledger.batch(db,user,'retry',batch_id):
        assert 'target' not in payments.resolve(db,user,{},[],{})
        assert _units(db,user,{})==[]
