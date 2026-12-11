import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { retakeQuiz } from '../../services/quizService'

export default function RetakeModal({
  isOpen,
  onClose,
  resultId,
  documentId = '',
  topicScores = {},
  weakTopics = [],
}) {
  const nav = useNavigate()
  const allTopics = Object.keys(topicScores || {})
  const defaultSelected = weakTopics.length > 0 ? weakTopics : allTopics.slice(0, 2)

  const [selectedTopics, setSelectedTopics] = useState(defaultSelected)
  const [numQuestions, setNumQuestions] = useState(5)
  const [loadingMode, setLoadingMode] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (isOpen) {
      const initial = weakTopics.length > 0 ? weakTopics : Object.keys(topicScores || {}).slice(0, 2)
      setSelectedTopics(initial)
      setError('')
      setLoadingMode('')
    }
  }, [isOpen, resultId])

  if (!isOpen) return null

  const toggleTopic = (topic) => {
    setSelectedTopics(prev =>
      prev.includes(topic) ? prev.filter(t => t !== topic) : [...prev, topic]
    )
  }

  const handleStudyFirst = () => {
    const targetTopic = selectedTopics[0] || weakTopics[0] || allTopics[0]
    if (!targetTopic) {
      nav('/learn')
      onClose()
      return
    }
    const params = new URLSearchParams({ topic: targetTopic })
    if (documentId) params.set('doc_id', documentId)
    onClose()
    nav(`/learn?${params.toString()}`)
  }

  const handleStartRetake = async (mode) => {
    if (selectedTopics.length === 0 && allTopics.length > 0) {
      setError('Please select at least one topic to target.')
      return
    }
    setLoadingMode(mode)
    setError('')
    try {
      const res = await retakeQuiz({
        result_id: resultId,
        topics: selectedTopics,
        mode,
        num_questions: numQuestions,
      })
      if (res.data?.quiz_id) {
        onClose()
        nav(`/quiz?retake_id=${res.data.quiz_id}`)
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to generate adaptive retake quiz.')
    } finally {
      setLoadingMode('')
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl shadow-2xl border border-gray-100 max-w-lg w-full p-6 relative">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-gray-400 hover:text-gray-600 p-1.5 rounded-lg hover:bg-gray-100 transition"
          aria-label="Close modal"
        >
          ✕
        </button>

        <div className="mb-4">
          <span className="text-xs font-bold uppercase tracking-wider text-indigo-600">
            Adaptive Retake Path
          </span>
          <h2 className="text-xl font-extrabold text-gray-900 mt-1">
            Focus on Weak Topics
          </h2>
          <p className="text-xs text-gray-500 mt-1">
            Select the topics you want to improve, then choose whether to study concepts first or retake immediately.
          </p>
        </div>

        {error && (
          <div className="bg-red-50 text-red-700 text-xs p-3 rounded-xl border border-red-200 mb-4">
            {error}
          </div>
        )}

        {/* Topics Selection */}
        <div className="mb-5">
          <p className="text-xs font-semibold text-gray-700 uppercase tracking-wider mb-2">
            Identified Topics ({selectedTopics.length} selected)
          </p>
          {allTopics.length === 0 ? (
            <p className="text-xs text-gray-500 italic">No topic breakdown available; retake will cover the document.</p>
          ) : (
            <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
              {allTopics.map(topic => {
                const score = topicScores[topic] ?? 0
                const isWeak = score < 60
                const isSelected = selectedTopics.includes(topic)
                return (
                  <label
                    key={topic}
                    className={`flex items-center justify-between p-2.5 rounded-xl border cursor-pointer transition text-sm ${
                      isSelected
                        ? 'border-indigo-400 bg-indigo-50/70'
                        : 'border-gray-200 hover:border-gray-300 bg-white'
                    }`}
                  >
                    <div className="flex items-center gap-2.5 overflow-hidden">
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => toggleTopic(topic)}
                        className="rounded text-indigo-600 focus:ring-indigo-500"
                      />
                      <span className="font-medium text-gray-800 truncate">{topic}</span>
                    </div>
                    <span
                      className={`text-xs font-bold px-2 py-0.5 rounded-full shrink-0 ${
                        isWeak
                          ? 'bg-red-100 text-red-700'
                          : score < 80
                          ? 'bg-amber-100 text-amber-700'
                          : 'bg-emerald-100 text-emerald-700'
                      }`}
                    >
                      {score}% {isWeak ? '• Weak' : score < 80 ? '• Practice' : '• Strong'}
                    </span>
                  </label>
                )
              })}
            </div>
          )}
        </div>

        {/* Number of Questions */}
        <div className="mb-6 flex items-center justify-between bg-gray-50 p-3 rounded-xl border border-gray-100">
          <label className="text-xs font-semibold text-gray-700">Retake Questions</label>
          <select
            value={numQuestions}
            onChange={e => setNumQuestions(Number(e.target.value))}
            className="border border-gray-200 rounded-lg px-2.5 py-1 text-xs font-semibold bg-white"
          >
            <option value={3}>3 Questions</option>
            <option value={5}>5 Questions</option>
            <option value={8}>8 Questions</option>
            <option value={10}>10 Questions</option>
          </select>
        </div>

        {/* 3 User Choices */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <button
            type="button"
            onClick={handleStudyFirst}
            disabled={Boolean(loadingMode)}
            className="bg-violet-50 hover:bg-violet-100 text-violet-700 border border-violet-200 py-2.5 px-3 rounded-xl text-xs font-bold transition flex items-center justify-center gap-1.5"
          >
            <span>📘</span>
            <span>Study First</span>
          </button>

          <button
            type="button"
            onClick={() => handleStartRetake('practice')}
            disabled={Boolean(loadingMode)}
            className="bg-indigo-600 hover:bg-indigo-700 text-white py-2.5 px-3 rounded-xl text-xs font-bold transition shadow-sm disabled:opacity-50"
          >
            {loadingMode === 'practice' ? 'Generating...' : 'Practice Now'}
          </button>

          <button
            type="button"
            onClick={() => handleStartRetake('assessment')}
            disabled={Boolean(loadingMode)}
            className="bg-gray-900 hover:bg-gray-800 text-white py-2.5 px-3 rounded-xl text-xs font-bold transition shadow-sm disabled:opacity-50"
          >
            {loadingMode === 'assessment' ? 'Generating...' : 'Retake Assessment'}
          </button>
        </div>
      </div>
    </div>
  )
}
