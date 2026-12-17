from types import SimpleNamespace

import pytest
import invoice_workflow as service


@pytest.fixture
def config(monkeypatch):
    people=[{'id':'default','username':'default','name':'通用'},
            {'id':'liu','username':'liufeng','name':'刘锋'},
            {'id':'test','username':service.TEST_RECIPIENT_USERNAME,'name':'测试'}]
    rows={'invoice':SimpleNamespace(user_ids=['default'],revision=3),
          'invoice:shanghai':SimpleNamespace(user_ids=['liu'],revision=1)}
    monkeypatch.setattr(service,'require_ready',lambda db:None)
    monkeypatch.setattr(service,'directory',lambda db:people)
    return SimpleNamespace(get=lambda model,key:rows.get(key))


def test_subject_recipient_isolation_and_fallback(config):
    shanghai=service.batch_settings(config,'shanghai')
    assert shanghai['user_ids']==['liu','test']
    assert not shanghai['inherited']
    assert shanghai['scope_revision']==1
    shenzhen=service.batch_settings(config,'shenzhen')
    assert shenzhen['user_ids']==['default','test']
    assert shenzhen['inherited'] and shenzhen['scope_revision']==0
    assert service.settings(config)['user_ids']==['default','test']
    assert service.settings(config,'shenzhen')['revision']==3


def test_default_test_account_is_not_duplicated(config):
    config.get(None,'invoice').user_ids=['default','test']
    assert service.batch_settings(config,'shenzhen')['user_ids']==['default','test']
    assert service.batch_settings(config,'shanghai')['user_ids']==['liu','test']


def test_preview_subject_map_uses_independent_revisions(config):
    result=service.recipient_settings_by_subject(config)
    assert [person['id'] for person in result['shanghai']['recipients']]==['liu','test']
    assert result['shanghai']['settings_revision']==1
    assert result['guangzhou']['settings_revision']==3


def test_default_recipient_must_be_active(config,monkeypatch):
    people=service.directory(config)
    monkeypatch.setattr(service,'directory',lambda db:people[:-1])
    assert service.settings(config,'guangzhou')['user_ids']==['default']
    assert service.settings(config,'shanghai')['user_ids']==['liu']
