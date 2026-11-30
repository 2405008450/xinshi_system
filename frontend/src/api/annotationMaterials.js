import {openFilePreview,downloadBlob} from '@/utils/filePreview'
import api from './index'

const base = '/projects/annotation'
export const listMaterials = (projectId, config = {}) => api.get(`${base}/${projectId}/materials`, config)
export const listMaterialFolders = projectId => api.get(`${base}/${projectId}/material-folders`)
export const listMaterialVersions = (projectId, fileId) => api.get(`${base}/${projectId}/materials/${fileId}/versions`)
export const cancelMaterialUpload = id => api.delete(`${base}/material-uploads/${id}`, { timeout: 300000 })

export function uploadMaterial(file, onUploadProgress, signal) {
  const data = new FormData()
  data.append('file', file)
  return api.post(`${base}/material-uploads`, data, {
    headers: { 'Content-Type': 'multipart/form-data' }, timeout: 300000, onUploadProgress, signal,
  })
}

export async function downloadMaterial(projectId, row, preview=false) {
  const blob = await api.get(`${base}/${projectId}/materials/${row.file_id}/versions/${row.id}/download`, {
    responseType: 'blob', timeout: 300000,
  })
  if(preview)openFilePreview(blob,row.original_name);else downloadBlob(blob,row.original_name)
}
