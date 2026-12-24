from uuid import uuid4
from unittest.mock import patch

from fastapi.testclient import TestClient
from jose import jwt
import pytest
import bridge


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path/'enabled').touch()
    (tmp_path/'secret').write_text('test-only-'*6)
    monkeypatch.setattr(bridge, 'root', tmp_path)
    return TestClient(bridge.app)


def meeting(status='in_progress'):
    return dict(organizer_id='organizer',participants=[{'user_id':'member'}],
                topic='QA',status=status,status_version=3)


@pytest.mark.parametrize('status',['pending','ended','cancelled'])
def test_closed(client,status):
    with patch('bridge.read', side_effect=[dict(user_id='organizer'),meeting(status)]):
        assert request(client).status_code == 409


def request(client,action='join'):
    return client.post(f'/meeting-video/{uuid4()}/{action}',headers={'Authorization':'Bearer fake'})


def test_unauthorized(client):
    assert client.post(f'/meeting-video/{uuid4()}/join').status_code == 401
    with patch('bridge.read', side_effect=[dict(user_id='outsider'),meeting()]):
        assert request(client).status_code == 403


@pytest.mark.parametrize('action',['mute','remove'])
def test_member_cannot_administer(client,action):
    with patch('bridge.read', side_effect=[dict(user_id='member'),meeting()]):
        assert request(client,action+'?target='+str(uuid4())).status_code == 403


@pytest.mark.parametrize('uid',['organizer','member'])
def test_scoped(client,uid):
    with patch('bridge.read', side_effect=[dict(user_id=uid,full_name='QA'),meeting()]):
        info = request(client).json()
    claims = jwt.decode(info['token'],'test-only-'*6,algorithms=['HS256'])
    assert info['host'] == (uid=='organizer')
    assert claims['sub']==uid and claims['video']['room']==info['room']
    assert claims['exp']-claims['nbf'] <= 95
    assert not claims['video'].get('roomAdmin')
    assert info['room'].endswith('-3')


def test_temporary_multi_device(client,tmp_path):
    grant = tmp_path/'test-link'
    room = uuid4()
    headers = {'X-Test-Link':'x'*48}
    grant.write_text(f"{'x'*48} {room} 4102444800")
    path = '/meeting-video/test/'
    assert client.post(path+'join').status_code == 403
    assert client.post(path+'remove',headers=headers).status_code == 404
    assert client.post(f'/meeting-video/{room}/join',headers=headers).status_code == 401
    identities = set()
    for _ in range(2):
        data = client.post(path+'join',headers=headers).json()
        claims = jwt.decode(data['token'],'test-only-'*6,algorithms=['HS256'])
        assert claims['video']['room'] == f'test-{room}' and not data['host']
        identities.add(claims['sub'])
    assert len(identities)==2
    grant.write_text(f"{'x'*48} {room} 1")
    for action in ['join','check']:
        assert client.post(path+action,headers=headers).status_code == 410
