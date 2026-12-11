import api from './api'

export const generateQuiz = (data) => api.post('/quizzes/generate', data)
export const submitQuiz = (data) => api.post('/quizzes/submit', data)
export const getDashboard = () => api.get('/analysis/dashboard')
export const getQuizHistory = () => api.get('/quizzes/history')
export const getResultById = (resultId) => api.get(`/quizzes/results/${resultId}`)
export const retakeQuiz = (data) => api.post('/quizzes/retake', data)
export const getQuizById = (quizId) => api.get(`/quizzes/${quizId}`)
