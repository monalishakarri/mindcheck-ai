import api from './api'

export const uploadDocument = (file, allowDuplicate = false) => {
  const fd = new FormData()
  fd.append('file', file)
  return api.post(`/documents/upload?allow_duplicate=${allowDuplicate}`, fd, {
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

export const uploadPastedText = (data, allowDuplicate = false) =>
  api.post(`/documents/paste?allow_duplicate=${allowDuplicate}`, data)

export const listDocuments = () => api.get('/documents/list')

export const getDocument = (documentId) => api.get(`/documents/${documentId}`)

export const deleteDocument = (documentId) => api.delete(`/documents/${documentId}`)
