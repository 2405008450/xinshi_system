"""Isolated LiveKit token broker. No database or OA signing key access."""
import time
from pathlib import Path
from uuid import UUID

import httpx
from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from jose import jwt

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
root = Path(__file__).parent
media = 'http://xinshi_meeting_media:7880'
oa = 'http://backend:8000'
key = 'xinshimeet'


def role(detail, user_id):
    if detail['status'] != 'in_progress':
        raise HTTPException(409, '会议尚未开始或已结束')
    if detail['organizer_id'] == user_id:
        return True
    if not any(p['user_id'] == user_id for p in detail['participants']):
        raise HTTPException(403, '仅限受邀人员')
    return False


def sign(claims):
    now = int(time.time())
    secret = (root / 'secret').read_text().strip()
    return jwt.encode(dict(iss=key, nbf=now-5, exp=now+90, **claims), secret, algorithm='HS256')


@app.get('/meeting-video/ready')
async def ready():
    if not (root / 'enabled').is_file():
        raise HTTPException(503)
    async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
        if (await client.get(media)).status_code != 200:
            raise HTTPException(503)
    return Response(status_code=204)


async def read(client, path, auth):
    r = await client.get(oa + path, headers={'Authorization': auth})
    if r.status_code != 200:
        raise HTTPException(r.status_code if r.status_code in (401,403,404) else 503)
    return r.json()


@app.post('/meeting-video/{meeting_id}/{action}')
async def meeting(meeting_id: UUID, action: str, response: Response,
                  authorization: str = Header(default=''), target: UUID | None = None):
    if not authorization.startswith('Bearer '):
        raise HTTPException(401)
    if action not in ('join','check','mute','remove'):
        raise HTTPException(404)
    if not (root / 'enabled').is_file():
        raise HTTPException(503)
    async with httpx.AsyncClient(timeout=8, trust_env=False) as client:
        user = await read(client, '/auth/session', authorization)
        detail = await read(client, f'/meetings/{meeting_id}', authorization)
        uid = user['user_id']
        host = role(detail, uid)
        room = f"oa-{meeting_id}-{detail['status_version']}"
        response.headers['Cache-Control'] = 'no-store'
        if action == 'check':
            return {'room':room}
        if action == 'join':
            token = sign(dict(sub=uid, name=user['full_name'], video=dict(
                roomJoin=True, room=room, canPublish=True, canSubscribe=True,
                canPublishData=False, canUpdateOwnMetadata=False)))
            return dict(token=token, host=host, topic=detail['topic'], room=room)
        if not host or not target or str(target) == uid:
            raise HTTPException(403)
        headers = {'Authorization': 'Bearer ' + sign(dict(video=dict(room=room, roomAdmin=True)))}
        async def rpc(method, **extra):
            result = await client.post(media + '/twirp/livekit.RoomService/' + method,
                headers=headers, json=dict(room=room, identity=str(target), **extra))
            if not result.is_success:
                raise HTTPException(409)
            return result.json()
        if action == 'remove':
            await rpc('RemoveParticipant')
        else:
            person = await rpc('GetParticipant')
            for track in person.get('tracks', []):
                if track.get('source') in ('MICROPHONE', 2):
                    await rpc('MutePublishedTrack', track_sid=track['sid'], muted=True)
        return {'ok': True}


app.mount('/meeting-video', StaticFiles(directory=root/'public', html=True))
