'use strict'
const $ = id => document.getElementById(id)
const { Room, RoomEvent: E, Track } = LivekitClient
const fragment = location.hash.slice(1)
const testLink = /^test-[a-f0-9]{48}$/.test(fragment) ? fragment.slice(5) : ''
const id = testLink ? 'test' : fragment
const inviteUrl = location.href
if (testLink) {
  $('topic').textContent = '多设备连通测试 · 无需登录'
  $('testCopy').hidden = false
  $('join').textContent = '加入测试房间'
}
const message = text => { $('message').textContent = text }
let room, host, timer, recording, generation
async function api(action, target) {
  if (!testLink && !/^[a-f0-9-]{36}$/i.test(id)) throw Error('请从会议安排中进入有效会议')
  const token = testLink ? '' : localStorage.getItem('token')
  if (!testLink && !token) throw Error('请先在本网站登录信实系统，再重新加入')
  const result = await fetch('/meeting-video/' + id + '/' + action +
    (target ? '?target=' + encodeURIComponent(target) : ''), {
    method:'POST', headers:testLink ? {'X-Test-Link':testLink} : {Authorization:'Bearer ' + token}, redirect:'error'
  })
  if (!result.ok) {
    if (testLink && [403,404,410].includes(result.status)) throw Object.assign(Error('测试链接已失效'),{status:410})
    const err = Error(({401:'请重新登录',403:'无参会或管理权限',404:'会议不存在或未获邀请',
      409:'会议状态已改变，请返回会议安排查看',503:'音视频服务尚未开放'})[result.status] || '请求失败，请重试')
    err.status = result.status
    throw err
  }
  return result.json()
}
function operationError(id, error) {
  const denied = ['SecurityError','NotAllowedError','PermissionDeniedError'].includes(error.name)
    || /permission denied|permission dismissed|notallowederror/i.test(error.message)
  const device = {mic:'麦克风',cam:'摄像头'}[id]
  if (denied && device) return device + '未获授权。点击地址栏左侧的站点权限，允许使用' + device + '，再重试。若已允许，请检查系统隐私设置。'
  if (denied && (id === 'share' || id === 'record')) {
    const label = id === 'record' ? '录屏' : '屏幕共享'
    return label + '未开始。可能已取消或浏览器不允许共享。请重新选择窗口、标签页或屏幕，再点「共享」。'
  }
  if (denied && ['copy','testCopy'].includes(id)) return '浏览器未允许写入剪贴板，请直接复制地址栏中的完整链接。'
  if (denied && id === 'audio') return '浏览器未允许播放声音，请检查本站声音权限后重试。'
  if (device && error.name === 'NotFoundError') return '未检测到' + device + '，请确认设备已连接。'
  if (device && error.name === 'NotReadableError') return device + '暂时不可用，可能正被其他窗口或程序占用。'
  return error.message || '操作失败，请检查设备权限后重试'
}
function bind(id, action) {
  $(id).onclick = async () => {
    $(id).disabled = true
    message('')
    try { await action() }
    catch(e) { message(operationError(id, e)) }
    finally { $(id).disabled = false }
  }
}
let presentation = null
function nativeFull() {
  return document.fullscreenElement || document.webkitFullscreenElement
}
function restoreView() {
  if (!presentation) return
  const {card, wasExpanded, trigger, video} = presentation
  presentation = null
  video?.removeEventListener('webkitendfullscreen',restoreView)
  card?.classList.remove('presenting')
  if (!wasExpanded) card?.classList.remove('expanded')
  document.body.classList.remove('immersive')
  $('exitFull').hidden = true
  if (trigger?.isConnected) trigger.focus({preventScroll:true})
}
function exitFull() {
  const video = presentation?.video
  restoreView()
  try {
    if (video?.webkitDisplayingFullscreen) video.webkitExitFullscreen()
    else if (nativeFull()) {
      const exit = document.exitFullscreen || document.webkitExitFullscreen
      exit?.call(document)?.catch(()=>{})
    }
  } catch { /* The browser may have exited when the track ended. */ }
}
async function enterFull(card, trigger) {
  if (presentation) return
  const video = card?.querySelector('video.screen')
  const state = presentation = {card,video,trigger,wasExpanded:card?.classList.contains('expanded')}
  document.body.classList.add('immersive')
  card?.classList.add('expanded','presenting')
  $('exitFull').hidden = false
  $('exitFull').textContent = '退出全屏'
  const root = document.documentElement
  const request = root.requestFullscreen || root.webkitRequestFullscreen
  try {
    if (request && (document.fullscreenEnabled ?? document.webkitFullscreenEnabled) !== false) {
      await request.call(root)
      if (!presentation && nativeFull()) exitFull()
      return
    }
  } catch { /* A video-only fullscreen API may still be available. */ }
  if (presentation !== state) return
  try {
    // Some mobile browsers support native fullscreen only on a video element.
    if (video?.webkitEnterFullscreen && video.webkitSupportsFullscreen !== false) {
      video.addEventListener('webkitendfullscreen',restoreView,{once:true})
      video.webkitEnterFullscreen()
      return
    }
  } catch { /* Keep the viewport-sized view when native fullscreen is denied. */ }
  if (presentation === state) $('exitFull').textContent = '退出铺满窗口'
}
$('fullscreen').onclick = () => enterFull(document.querySelector('article video.screen')?.closest('article'),$('fullscreen'))
$('exitFull').onclick = exitFull
for (const event of ['fullscreenchange','webkitfullscreenchange']) {
  document.addEventListener(event,()=>{ if (!nativeFull()) restoreView() })
}
function toggleScreen(card) {
  if (presentation) return exitFull()
  card.classList.toggle('expanded')
  const btn = card.querySelector('.expand-screen')
  btn.textContent = card.classList.contains('expanded') ? '退出放大' : '放大共享画面'
}
window.addEventListener('keydown', event => {
  if (event.key === 'Escape' && presentation) return exitFull()
  const card = document.querySelector('article.expanded')
  if (event.key === 'Escape' && card) toggleScreen(card)
})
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
      if (!track || pub.isMuted || track.mediaStreamTrack.readyState === 'ended' || (p === me && track.kind === 'audio')) continue
      if (pub.source === Track.Source.ScreenShare) {
        const full = document.createElement('button')
        full.className = 'full-screen'
        full.textContent = '全屏'
        full.onclick = () => enterFull(card,full)
        nav.append(full)
        const btn = document.createElement('button')
        btn.className = 'expand-screen'
        btn.textContent = card.classList.contains('expanded') ? '退出放大' : '放大共享画面'
        btn.onclick = () => toggleScreen(card)
        nav.append(btn)
      }
      const tid = 'track-' + pub.trackSid
      active.add(tid)
      if ($(tid)?.mediaTrack === track) continue
      $(tid)?.remove()
      const el = track.attach()
      el.id = tid
      el.mediaTrack = track
      if (pub.source === Track.Source.ScreenShare) {
        el.className = 'screen'
        el.ondblclick = () => toggleScreen(card)
      }
      card.prepend(el)
    }
    if (!nav.querySelector('.expand-screen')) card.classList.remove('expanded')
  }
  for (const el of document.querySelectorAll('audio,video,article')) {
    if (!active.has(el.id)) { el.mediaTrack?.detach(el); el.remove() }
  }
  if (presentation?.video && !presentation.video.isConnected) exitFull()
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
  if (presentation) exitFull()
  $('fullscreen').hidden = true
  clearInterval(timer)
  const old = room
  room = null
  if (recording?.state === 'recording') recording.stop()
  old?.removeAllListeners()
  old?.disconnect()
  $('people').replaceChildren()
  $('bar').hidden = true
  $('join').hidden = false
  $('testCopy').hidden = !testLink
  $('status').textContent = reason
}
function mediaFailure(error) {
  return /could not establish pc connection|negotiation timed out|ice connection failed/i.test(error.message)
}
async function mediaHint() {
  let probe
  try {
    probe = new RTCPeerConnection({iceServers:[]})
    probe.createDataChannel('check')
    const found = new Promise(resolve => {
      probe.onicecandidate = e => resolve(Boolean(e.candidate))
      setTimeout(() => resolve(null), 2500)
    })
    await probe.setLocalDescription(await probe.createOffer())
    if (await found === false) return '浏览器未提供本地连接地址，请检查 WebRTC 隐私设置或使用无扩展窗口重试。'
  } catch {
    return '浏览器无法创建 WebRTC 连接，请检查隐私设置或浏览器策略。'
  } finally {
    probe?.close()
  }
  return '入会验证通过，但两种音视频连接方式均失败。请用无扩展窗口重试，或检查代理是否允许 UDP 7882 或 TCP 7881。'
}
async function connectRoom(info, retry) {
  const current = room = new Room({adaptiveStream:true,dynacast:true,singlePeerConnection:!retry,
    videoCaptureDefaults:{resolution:{width:640,height:360,frameRate:20}}})
  try {
    await current.connect('wss://' + location.host,info.token,
      retry ? {disableIceLite:true,peerConnectionTimeout:20000} : {})
    return current
  } catch (e) {
    if (room !== current) throw e
    room = null
    await current.disconnect()
    if (retry || !mediaFailure(e)) throw e
    $('status').textContent = '首次连接失败，正在尝试兼容模式…'
    // A failed test participant can still be present at the SFU when retrying.
    const fresh = await api('join')
    if (fresh.room !== info.room || fresh.host !== info.host) throw Error('会议已变更，请重新加入。')
    return connectRoom(fresh,true)
  }
}
bind('join',async () => {
  $('status').textContent = '正在连接…'
  try {
    const info = await api('join')
    host = info.host
    generation = info.room
    $('topic').textContent = info.topic
    const current = await connectRoom(info,false)
    if (current !== room) return
    for (const event of [E.ParticipantConnected,E.ParticipantDisconnected,E.TrackSubscribed,
      E.TrackUnsubscribed,E.TrackMuted,E.TrackUnmuted,E.LocalTrackPublished,E.LocalTrackUnpublished,
      E.TrackUnpublished,E.AudioPlaybackStatusChanged,E.Reconnected]) current.on(event,() => queueMicrotask(draw))
    current.on(E.Reconnecting,()=>{ $('status').textContent = '网络中断，正在重连…' })
    current.on(E.Disconnected,()=>leave('连接已结束'))
    $('people').replaceChildren()
    $('join').hidden = true
    $('testCopy').hidden = true
    $('bar').hidden = false
    $('fullscreen').hidden = false
    draw()
    let failures = 0
    timer = setInterval(async () => {
      try {
        const check = await api('check')
        if (room === current && check.room !== generation) leave('会议已变更')
        failures = 0
      } catch(e) {
        if (room === current && ([401,403,404,409,410,503].includes(e.status) || ++failures >= 3)) leave(testLink ? '测试已结束或连接中断' : '会议已结束或登录失效')
      }
    },30000)
  } catch (e) {
    leave('未连接')
    if (mediaFailure(e)) throw Error(await mediaHint())
    throw e
  }
})
bind('leave',()=>leave('已离开'))
for (const [key,prop,fn] of [['mic','isMicrophoneEnabled','setMicrophoneEnabled'],
  ['cam','isCameraEnabled','setCameraEnabled'],['share','isScreenShareEnabled','setScreenShareEnabled']]) {
  bind(key, async () => {
    const me = room.localParticipant
    if (key === 'share' && !me.isScreenShareEnabled) {
      // Keep text sharp while scrolling. Leave camera defaults and bandwidth adaptation intact.
      await me.setScreenShareEnabled(true, {
        resolution:{width:1920,height:1080,frameRate:20}, contentHint:'text'
      }, {
        screenShareEncoding:{maxBitrate:6000000,maxFramerate:20,priority:'medium'},
        degradationPreference:'maintain-resolution', simulcast:true
      })
    } else {
      await me[fn](!me[prop])
    }
    draw()
  })
}
bind('audio',()=>room.startAudio())
async function copyInvite() {
  await navigator.clipboard.writeText(inviteUrl)
  message(testLink ? '已复制，持链接者无需登录即可加入测试房间。' : '已复制，可粘贴至聊天。仅本场会议受邀账号可以加入。')
}
bind('testCopy',copyInvite)
bind('copy',copyInvite)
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
