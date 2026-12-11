import api from './api'

export const getLearningOverview = () => api.get('/learning/overview')

export const fetchTopicLearning = (data) => api.post('/learning/topic', data)

export const generateTopicPractice = (data) => api.post('/learning/topic/practice', data)

export const askTopicDoubt = (data) => api.post('/learning/doubt/ask', data)

export const clearTopicDoubt = (topic, documentId = '') =>
  api.delete('/learning/doubt/clear', { params: { topic, document_id: documentId } })

export const generateFlashcards = (data) => api.post('/learning/flashcards/generate', data)

export const updateFlashcardStatus = (flashcardId, status) =>
  api.patch(`/learning/flashcards/${flashcardId}`, { status })

export const updateStudyPlan = (data) => api.put('/learning/study-plan', data)

export const logStudyActivity = (data) => api.post('/learning/study-plan/activity', data)

export const downloadNotesPdf = (topic, documentId = '') =>
  api.get('/learning/notes/pdf', {
    params: { topic, document_id: documentId },
    responseType: 'blob'
  })
