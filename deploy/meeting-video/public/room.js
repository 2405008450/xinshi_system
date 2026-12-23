'use strict'
const $ = id => document.getElementById(id)
const { Room, RoomEvent: E, Track } = LivekitClient
const id = location.hash.slice(1)
const message = text => { $('message').textContent = text }
let room, host, timer, recording, generation
async function api(action, target) {
  if (!/^[a-f0-9-]{36}$/i.test(id)) throw Error('请从会议安排中进入有效会议')
  const token = localStorage.getItem('token')
  if (!token) throw Error('请先在本网站登录信实系统，再重新加入')
  const result = await fetch('/meeting-video/' + id + '/' + action +
    (target ? '?target=' + encodeURIComponent(target) : ''), {
    method:'POST', headers:{Authorization:'Bearer ' + token}, redirect:'error'
  })
  if (!result.ok) {
    const err = Error(({401:'请重新登录',403:'无参会或管理权限',404:'会议不存在或未获邀请',
      409:'会议状态已改变，请返回会议安排查看',503:'音视频服务尚未开放'})[result.status] || '请求失败，请重试')
    err.status = result.status
    throw err
  }
  return result.json()
}
function bind(id, action) {
  $(id).onclick = async () => {
    $(id).disabled = true
    message('')
    try { await action() }
    catch(e) { message(e.message || '操作失败，请检查设备权限后重试') }
    finally { $(id).disabled = false }
  }
}
function draw() {
  if (!room) return
  const me = room.localParticipant
  const people = [me, ...room.remoteParticipants.values()]
  $('status').textContent = people.length + ' 人在线' + (host ? ' · 主持人' : '')
  const active = new Set()
  for (const p of people) {
    const key = 'person-' + p.sid
    active.add(key)
    let card = $(key)
    if (!card) {
      card = document.createElement('article')
      card.id = key
      card.append(document.createElement('nav'))
      $('people').append(card)
    }
    const nav = card.querySelector('nav')
    nav.textContent = (p.name || '参会人') + (p === me ? '（我）' : '') + (p.isMicrophoneEnabled ? '' : ' · 静音')
    if (host && p !== me) {
      for (const [label, action] of [['静音','mute'],['移出','remove']]) {
        const btn = document.createElement('button')
        btn.textContent = label
        btn.onclick = async () => {
          if (action === 'remove' && !confirm('确认将该成员移出当前通话？')) return
          try { await api(action,p.identity) } catch(e) { message(e.message) }
        }
        nav.append(btn)
      }
    }
    for (const pub of p.trackPublications.values()) {
      const track = pub.track
      if (!track || pub.isMuted || (p === me && track.kind === 'audio')) continue
      const tid = 'track-' + pub.trackSid
      active.add(tid)
      if ($(tid)?.mediaTrack === track) continue
      $(tid)?.remove()
      const el = track.attach()
      el.id = tid
      el.mediaTrack = track
      if (pub.source === Track.Source.ScreenShare) el.className = 'screen'
      card.prepend(el)
    }
  }
  for (const el of document.querySelectorAll('audio,video,article')) {
    if (!active.has(el.id)) { el.mediaTrack?.detach(el); el.remove() }
  }
  for (const [key,on,start,stop] of [
    ['mic',me.isMicrophoneEnabled,'开启麦克风','静音'],
    ['cam',me.isCameraEnabled,'开启摄像头','关闭摄像头'],
    ['share',me.isScreenShareEnabled,'共享屏幕','停止共享']
  ]) {
    $(key).textContent = on ? stop : start
    $(key).classList.toggle('active',on)
  }
  $('audio').hidden = room.canPlaybackAudio
}
function leave(reason) {
  clearInterval(timer)
  const old = room
  room = null
  if (recording?.state === 'recording') recording.stop()
  old?.removeAllListeners()
  old?.disconnect()
  $('people').replaceChildren()
  $('bar').hidden = true
  $('join').hidden = false
  $('status').textContent = reason
}
bind('join',async () => {
  $('status').textContent = '正在连接…'
  try {
    const info = await api('join')
    host = info.host
    generation = info.room
    $('topic').textContent = info.topic
    const current = room = new Room({adaptiveStream:true,dynacast:true,
      videoCaptureDefaults:{resolution:{width:640,height:360,frameRate:20}}})
    for (const event of [E.ParticipantConnected,E.ParticipantDisconnected,E.TrackSubscribed,
      E.TrackUnsubscribed,E.TrackMuted,E.TrackUnmuted,E.LocalTrackPublished,E.LocalTrackUnpublished,
      E.AudioPlaybackStatusChanged,E.Reconnected]) current.on(event,draw)
    current.on(E.Reconnecting,()=>{ $('status').textContent = '网络中断，正在重连…' })
    current.on(E.Disconnected,()=>leave('连接已结束'))
    await current.connect('wss://' + location.host,info.token)
    if (current !== room) return
    $('people').replaceChildren()
    $('join').hidden = true
    $('bar').hidden = false
    draw()
    let failures = 0
    timer = setInterval(async () => {
      try {
        const check = await api('check')
        if (room === current && check.room !== generation) leave('会议已变更')
        failures = 0
      } catch(e) {
        if (room === current && ([401,403,404,409,503].includes(e.status) || ++failures >= 3)) leave('会议已结束或登录失效')
      }
    },30000)
  } catch (e) { leave('未连接'); throw e }
})
bind('leave',()=>leave('已离开'))
for (const [key,prop,fn] of [['mic','isMicrophoneEnabled','setMicrophoneEnabled'],
  ['cam','isCameraEnabled','setCameraEnabled'],['share','isScreenShareEnabled','setScreenShareEnabled']]) {
  bind(key, async () => {
    const me = room.localParticipant
    await me[fn](!me[prop])
    draw()
  })
}
bind('audio',()=>room.startAudio())
bind('copy',async () => {
  await navigator.clipboard.writeText(location.href)
  message('已复制，可粘贴至聊天。仅本场会议受邀账号可以加入。')
})
$('record').hidden = !window.MediaRecorder || !navigator.mediaDevices?.getDisplayMedia
bind('record',async () => {
  if (recording) return recording.stop()
  if (!confirm('请先征得所有参会者同意。选择要录制的标签页并勾选共享音频，仅录制所选画面和共享声音，不含本机麦克风。')) return
  const stream = await navigator.mediaDevices.getDisplayMedia({video:true,audio:true})
  const stop = () => stream.getTracks().forEach(t=>t.stop())
  try {
    if (!room) return stop()
    const parts = []
    const rec = recording = new MediaRecorder(stream)
    rec.ondataavailable = e => parts.push(e.data)
    rec.onstop = () => {
      stop()
      const link = document.createElement('a')
      link.href = URL.createObjectURL(new Blob(parts,{type:rec.mimeType}))
      link.download = '会议录屏.' + (rec.mimeType.includes('mp4') ? 'mp4' : 'webm')
      link.click()
      setTimeout(()=>URL.revokeObjectURL(link.href),30000)
      recording = null
      $('record').textContent = '本机录屏'
    }
    stream.getVideoTracks()[0].onended = () => { if (rec.state==='recording') rec.stop() }
    rec.start(2000)
    $('record').textContent = '停止并下载'
  } catch(e) { stop(); recording = null; throw e }
})
window.addEventListener('pagehide',()=>leave('已离开'))
