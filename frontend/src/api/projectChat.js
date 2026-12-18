import api from './index'
import {messageTextFormat} from '@/utils/chatTextFormat'

function toCamelCase(str) {
  return str.replace(/([-_][a-z])/g, (group) => group.toUpperCase().replace('-', '').replace('_', ''))
}

function toSnakeCase(str) {
  return str.replace(/[A-Z]/g, letter => `_${letter.toLowerCase()}`)
}

function convertKeys(obj, converter) {
  if (Array.isArray(obj)) {
    return obj.map(v => convertKeys(v, converter))
  }
  if (obj !== null && obj?.constructor === Object) {
    return Object.keys(obj).reduce((result, key) => {
      result[converter(key)] = convertKeys(obj[key], converter)
      return result
    }, {})
  }
  return obj
}

export const annotationChatRequest = (projectId, suffix, { method = 'get', data, params, signal, responseType, onUploadProgress, timeout } = {}) =>
  api.request({ url: `/project-chat/annotation/${projectId ? `${projectId}/` : ''}${suffix}`,
    method, data: data instanceof FormData ? data : convertKeys(data, toSnakeCase), params, signal, responseType, onUploadProgress, timeout: timeout ?? (responseType === 'blob' ? 300000 : 10000),
    ...(data instanceof FormData ? { timeout: 300000, headers: { 'Content-Type': 'multipart/form-data' } } : {})
  }).then(res => responseType === 'blob' ? res : convertKeys(res, toCamelCase))

export const chatRequest = (suffix, { method = 'get', data, params, signal, responseType, onUploadProgress, timeout } = {}) =>
  api.request({ url: `/chat/${suffix}`, method, data: data instanceof FormData ? data : convertKeys(data, toSnakeCase),
    params, signal, responseType, onUploadProgress, timeout: timeout ?? (responseType === 'blob' ? 300000 : 10000), ...(data instanceof FormData ? { timeout: 300000, headers: { 'Content-Type': 'multipart/form-data' } } : {})
  }).then(res => responseType === 'blob' ? res : convertKeys(res, toCamelCase))
export const directChatRequest = (id, suffix, options) => chatRequest(`direct/${id}/${suffix}`, options)

export const uploadTranslationChatFile = (id, file) => {
  const data = new FormData(); data.append('file', file)
  return api.post(`/project-chat/translation/${id}/files`, data, {timeout:60000, headers:{'Content-Type':'multipart/form-data'}}).then(res=>convertKeys(res,toCamelCase))
}

export const getProjectChatSettings = (projectId) => {
  return api.get(`/project-chat/${projectId}/settings`).then(res => convertKeys(res, toCamelCase))
}

export const recallProjectChatMessage = (projectId,messageId) => api.post(`/project-chat/${projectId}/messages/${messageId}/recall`).then(res=>convertKeys(res,toCamelCase))

export const editProjectChatMessage = (projectId, messageId, data) => api.patch(`/project-chat/${projectId}/messages/${messageId}`, convertKeys(data, toSnakeCase)).then(res => convertKeys(res, toCamelCase))

export const updateProjectChatSettings = (projectId, data) => {
  return api.post(`/project-chat/${projectId}/settings`, convertKeys(data, toSnakeCase)).then(res => convertKeys(res, toCamelCase))
}

const messageBasePath = (projectId, projectType = 'translation') => (
  projectType === 'direct' ? `/chat/direct/${projectId}` : projectType === 'annotation'
    ? `/project-chat/annotation/${projectId}`
    : `/project-chat/${projectId}`
)

export const getProjectChatMessages = (projectId, params = {}, projectType = 'translation', signal) => {
  return api.get(`${messageBasePath(projectId, projectType)}/messages`, { params, signal }).then(res => convertKeys(res, toCamelCase))
}

export const searchProjectChatHistory = (projectId, params = {}, projectType = 'translation', signal) => {
  return api.get(`${messageBasePath(projectId, projectType)}/history`, { params, signal }).then(res => convertKeys(res, toCamelCase))
}

export const createProjectChatMessage = (projectId, data, projectType = 'translation') => {
  const payload={...data,contentJson:messageTextFormat(data.content,data.contentJson)}
  return api.post(`${messageBasePath(projectId, projectType)}/messages`, convertKeys(payload, toSnakeCase)).then(res => convertKeys(res, toCamelCase))
}

export const favoriteProjectChatMessage = (messageId) => {
  return api.put(`/project-chat/messages/${messageId}/favorite`).then(res => convertKeys(res, toCamelCase))
}

export const unfavoriteProjectChatMessage = (messageId) => {
  return api.delete(`/project-chat/messages/${messageId}/favorite`).then(res => convertKeys(res, toCamelCase))
}

export const acknowledgeProjectChatMessage = (messageId) => {
  return api.put(`/project-chat/messages/${messageId}/acknowledgement`).then(res => convertKeys(res, toCamelCase))
}

export const unacknowledgeProjectChatMessage = (messageId) => {
  return api.delete(`/project-chat/messages/${messageId}/acknowledgement`).then(res => convertKeys(res, toCamelCase))
}

export const uploadProjectChatAttachment = (file, retention='business') => {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('retention',retention)
  return api.post('/project-chat/attachments', formData, {
    timeout: 60000,
    headers: { 'Content-Type': 'multipart/form-data' }
  }).then(res => convertKeys(res, toCamelCase))
}

export const getProjectChatAttachmentBlob = (attachmentId) =>
  api.get(`/project-chat/attachments/${attachmentId}`, { responseType: 'blob', timeout: 60000 })
