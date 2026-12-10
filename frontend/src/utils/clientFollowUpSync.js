const eventName='client-follow-up-changed'
export function notifyClientFollowUpChanged(detail={}){window.dispatchEvent(new CustomEvent(eventName,{detail}))}
export function listenClientFollowUpChanges(callback){const listener=event=>callback(event.detail||{});window.addEventListener(eventName,listener);return()=>window.removeEventListener(eventName,listener)}
