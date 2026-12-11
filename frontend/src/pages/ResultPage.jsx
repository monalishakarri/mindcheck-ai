import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import RetakeModal from '../components/quiz/RetakeModal'
import { getResultById } from '../services/quizService'

export default function ResultPage() {
  const nav = useNavigate()
  const { resultId: paramId } = useParams()
  const { search, state } = useLocation()
  const queryId = new URLSearchParams(search).get('id')
  const resultId = paramId || queryId || state?.result?.result_id || state?.result?.id

  const [result, setResult] = useState(state?.result || null)
  const [loading, setLoading] = useState(!state?.result && Boolean(resultId))
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('all')
  const [retakeModalOpen, setRetakeModalOpen] = useState(false)

  useEffect(() => {
    const loadedId = result?.id || result?.result_id
    if (state?.result && (state.result.id === resultId || state.result.result_id === resultId)) {
      setResult(state.result)
    }
    if (resultId && (loadedId !== resultId || !result?.topic_progress)) {
      if (loadedId !== resultId) {
        setResult(state?.result && (state.result.id === resultId || state.result.result_id === resultId) ? state.result : null)
        setLoading(true)
      }
      setError('')
      getResultById(resultId)
        .then(res => setResult(res.data))
        .catch(err => {
          console.error('Failed to load result:', err)
          setError(err.response?.data?.detail || 'Failed to load quiz result.')
        })
        .finally(() => setLoading(false))
    }
  }, [resultId])

  if (loading) {
    return (
      <div className="max-w-4xl mx-auto px-6 py-20 text-center">
        <div className="inline-block animate-spin rounded-full h-10 w-10 border-4 border-indigo-600 border-t-transparent mb-4" />
        <p className="text-gray-600 font-medium">Loading your evaluation report...</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="max-w-xl mx-auto mt-14 bg-white p-8 rounded-2xl shadow-sm border border-gray-100 text-center">
        <p className="text-red-600 font-semibold mb-4">{error}</p>
        <button
          onClick={() => nav('/history')}
          className="bg-indigo-600 text-white px-6 py-2.5 rounded-xl font-semibold hover:bg-indigo-700 transition"
        >
          Back to History
        </button>
      </div>
    )
  }

  if (!result) {
    return (
      <div className="max-w-xl mx-auto mt-14 bg-white p-8 rounded-2xl shadow-sm border border-gray-100 text-center">
        <div className="text-4xl mb-3">📊</div>
        <h2 className="text-xl font-bold text-gray-900 mb-2">No Quiz Result Selected</h2>
        <p className="text-gray-500 text-sm mb-6">
          Complete a quiz or open an attempt from your Quiz History to view detailed analytics and explanations.
        </p>
        <div className="flex justify-center gap-3">
          <button
            onClick={() => nav('/history')}
            className="bg-indigo-600 text-white px-5 py-2.5 rounded-xl font-semibold hover:bg-indigo-700 transition text-sm"
          >
            View History
          </button>
          <button
            onClick={() => nav('/dashboard')}
            className="bg-gray-100 text-gray-800 px-5 py-2.5 rounded-xl font-semibold hover:bg-gray-200 transition text-sm"
          >
            Dashboard
          </button>
        </div>
      </div>
    )
  }

  const analysis = result.analysis || {}
  const detailed = analysis.detailed_results || []
  const totalQ = analysis.total_questions ?? detailed.length
  const correctCount = analysis.correct_count ?? detailed.filter(d => d.is_correct).length
  const wrongCount = Math.max(0, totalQ - correctCount)
  const overall = analysis.overall_score ?? 0
  const categoryScores = analysis.category_scores || {}
  const topicScores = analysis.topic_scores || {}
  const topicProgressMap = result.topic_progress || {}
  const weakTopics = analysis.weak_topics || Object.entries(topicScores).filter(([, s]) => s < 60).map(([t]) => t)
  const practiceTopics = analysis.needs_practice_topics || []
  const recommendedStudyTopics = [...new Set([...weakTopics, ...practiceTopics])]

  const filteredQuestions = detailed.filter(item => {
    if (filter === 'correct') return item.is_correct
    if (filter === 'incorrect') return !item.is_correct
    return true
  })

  const scoreTone =
    overall >= 80
      ? 'text-emerald-600 bg-emerald-50 border-emerald-200'
      : overall >= 60
      ? 'text-indigo-600 bg-indigo-50 border-indigo-200'
      : 'text-amber-600 bg-amber-50 border-amber-200'

  const openTopicLearning = (topic) => {
    const params = new URLSearchParams({ topic })
    if (result.document_id) params.set('doc_id', result.document_id)
    nav(`/learn?${params.toString()}`)
  }

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-6">
      {/* Score Summary Card */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6 sm:p-8">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div>
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <span
                className={`text-xs font-bold uppercase tracking-wider px-2.5 py-1 rounded-full ${
                  result.mode === 'assessment'
                    ? 'bg-amber-50 text-amber-800 border border-amber-200'
                    : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                }`}
              >
                {result.mode === 'assessment' ? 'Assessment Mode' : 'Practice Mode'}
              </span>
              {result.is_retake && (
                <span className="text-xs font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700">
                  Adaptive Retake
                </span>
              )}
              {result.document_filename && (
                <span className="text-xs text-gray-500 font-medium truncate max-w-xs">
                  📄 {result.document_filename}
                </span>
              )}
              {result.submitted_at && (
                <span className="text-xs text-gray-400">
                  • {new Date(result.submitted_at).toLocaleString()}
                </span>
              )}
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-900">
              Quiz Evaluation Report
            </h1>
            <p className="text-sm text-gray-500 mt-1">
              Accuracy: <span className="font-semibold text-gray-800">{correctCount}</span> correct,{' '}
              <span className="font-semibold text-gray-800">{wrongCount}</span> incorrect out of{' '}
              <span className="font-semibold text-gray-800">{totalQ}</span> questions.
            </p>
          </div>

          <div className={`px-6 py-4 rounded-2xl border text-center shrink-0 ${scoreTone}`}>
            <p className="text-xs font-semibold uppercase tracking-wider opacity-80">Overall Score</p>
            <p className="text-4xl sm:text-5xl font-black mt-1">{overall}%</p>
          </div>
        </div>

        {/* AI Performance Summary */}
        {result.feedback && (
          <div className="mt-6 bg-indigo-50/70 border border-indigo-100 rounded-2xl p-4 sm:p-5">
            <div className="flex items-center gap-2 mb-1.5">
              <span className="text-base">🤖</span>
              <h2 className="text-sm font-bold text-indigo-900 uppercase tracking-wide">
                AI Performance Summary
              </h2>
            </div>
            {result.ai_feedback_available === false && result.ai_feedback_notice && (
              <p className="text-xs font-medium text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-1.5 mb-2.5">
                {result.ai_feedback_notice}
              </p>
            )}
            <p className="text-sm sm:text-base text-gray-800 leading-relaxed">{result.feedback}</p>
          </div>
        )}

        {/* Personalized Learning Recommendations */}
        {recommendedStudyTopics.length > 0 && (
          <div className="mt-5 bg-violet-50/60 border border-violet-100 rounded-2xl p-4 sm:p-5">
            <p className="text-xs font-bold uppercase tracking-wider text-violet-900 mb-2">
              🎓 Recommended Personalized Learning Paths
            </p>
            <div className="flex flex-wrap gap-2">
              {recommendedStudyTopics.map(topic => (
                <button
                  key={topic}
                  onClick={() => openTopicLearning(topic)}
                  className="bg-white hover:bg-violet-600 text-violet-700 hover:text-white border border-violet-200 px-3.5 py-1.5 rounded-xl text-xs font-semibold transition shadow-sm"
                >
                  Study "{topic}" ({topicScores[topic] ?? 0}%) →
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Action Buttons */}
        <div className="flex flex-wrap gap-3 mt-6 pt-5 border-t border-gray-100">
          {resultId && (
            <button
              onClick={() => setRetakeModalOpen(true)}
              className="bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold px-5 py-2.5 rounded-xl shadow-sm transition"
            >
              🎯 Retake Weak Topics
            </button>
          )}
          {result.document_id && (
            <button
              onClick={() => nav(`/quiz?doc=${result.document_id}`)}
              className="bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-sm font-semibold px-5 py-2.5 rounded-xl transition"
            >
              New Quiz on Same Document
            </button>
          )}
          <button
            onClick={() => nav('/history')}
            className="bg-gray-100 hover:bg-gray-200 text-gray-800 text-sm font-semibold px-5 py-2.5 rounded-xl transition"
          >
            Quiz History
          </button>
          <button
            onClick={() => nav('/analytics')}
            className="bg-gray-100 hover:bg-gray-200 text-gray-800 text-sm font-semibold px-5 py-2.5 rounded-xl transition"
          >
            Analytics Dashboard
          </button>
        </div>
      </div>

      {/* Category & Topic Performance */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
          <h2 className="text-lg font-bold text-gray-900 mb-4">Cognitive Level Performance</h2>
          {Object.keys(categoryScores).length === 0 ? (
            <p className="text-sm text-gray-500">No cognitive breakdown recorded.</p>
          ) : (
            <div className="space-y-4">
              {['memory', 'understanding', 'application'].map(cat => {
                if (categoryScores[cat] === undefined || categoryScores[cat] === null) {
                  return (
                    <div key={cat} className="flex justify-between text-xs text-gray-400">
                      <span className="capitalize">{cat}</span>
                      <span>Not tested in this quiz</span>
                    </div>
                  )
                }
                const score = categoryScores[cat]
                const barColor =
                  score >= 80 ? 'bg-emerald-500' : score >= 60 ? 'bg-indigo-500' : 'bg-rose-500'
                return (
                  <div key={cat}>
                    <div className="flex justify-between text-sm font-medium mb-1">
                      <span className="capitalize text-gray-700">{cat}</span>
                      <span className="font-bold text-gray-900">{score}%</span>
                    </div>
                    <div className="w-full bg-gray-100 rounded-full h-2.5 overflow-hidden">
                      <div
                        className={`h-2.5 rounded-full transition-all ${barColor}`}
                        style={{ width: `${Math.min(100, Math.max(0, score))}%` }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>

        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
          <h2 className="text-lg font-bold text-gray-900 mb-1">Topic-Wise Performance</h2>
          <p className="text-xs text-gray-400 mb-4">Click any topic to open its Personalized Learning page.</p>
          {Object.keys(topicScores).length === 0 ? (
            <p className="text-sm text-gray-500">No topic breakdown recorded for this attempt.</p>
          ) : (
            <div className="space-y-3.5 max-h-64 overflow-y-auto pr-1">
              {Object.entries(topicScores).map(([topic, score]) => {
                const prog = topicProgressMap[topic]
                const status = prog?.mastery_status || (score >= 80 ? 'Strong' : score >= 60 ? 'Needs Practice' : 'Weak')
                const imp = prog?.improvement_pct
                const badgeClass =
                  status === 'Weak'
                    ? 'bg-red-50 text-red-700 border-red-200'
                    : status === 'Mastered' || status === 'Strong'
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : 'bg-amber-50 text-amber-700 border-amber-200'
                return (
                  <div key={topic}>
                    <div className="flex justify-between items-center text-sm mb-1 gap-2">
                      <button
                        type="button"
                        onClick={() => openTopicLearning(topic)}
                        className="font-semibold text-indigo-700 hover:underline truncate text-left"
                        title={`Open Personalized Learning for ${topic}`}
                      >
                        {topic}
                      </button>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {typeof imp === 'number' && imp !== 0 && (
                          <span className={`text-[11px] font-bold ${imp > 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                            {imp > 0 ? `+${imp}%` : `${imp}%`}
                          </span>
                        )}
                        <span className={`text-xs font-bold px-2 py-0.5 rounded-full border ${badgeClass}`}>
                          {score}% • {status}
                        </span>
                      </div>
                    </div>
                    <div className="w-full bg-gray-100 rounded-full h-2 overflow-hidden">
                      <div
                        className={`h-2 rounded-full ${
                          score < 60 ? 'bg-red-500' : score < 80 ? 'bg-amber-500' : 'bg-emerald-500'
                        }`}
                        style={{ width: `${Math.min(100, Math.max(0, score))}%` }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {/* Detailed Question Review */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-5">
          <h2 className="text-lg font-bold text-gray-900">Detailed Question Review</h2>
          <div className="flex items-center gap-2">
            {[
              { id: 'all', label: `All (${detailed.length})` },
              { id: 'correct', label: `Correct (${correctCount})` },
              { id: 'incorrect', label: `Incorrect (${wrongCount})` },
            ].map(tab => (
              <button
                key={tab.id}
                onClick={() => setFilter(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  filter === tab.id
                    ? 'bg-indigo-600 text-white'
                    : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {filteredQuestions.length === 0 ? (
          <p className="text-sm text-gray-500 py-6 text-center">No questions match this filter.</p>
        ) : (
          <div className="space-y-4">
            {filteredQuestions.map((d, idx) => (
              <div
                key={d.question_id || idx}
                className={`p-4 sm:p-5 rounded-xl border-l-4 ${
                  d.is_correct ? 'border-emerald-500 bg-emerald-50/40' : 'border-rose-500 bg-rose-50/40'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                  <button
                    type="button"
                    onClick={() => openTopicLearning(d.topic)}
                    className="text-[11px] font-bold uppercase tracking-wider text-indigo-600 hover:underline text-left"
                  >
                    {d.question_type} • {d.topic}
                    {d.subtopic && d.subtopic !== d.topic ? ` (${d.subtopic})` : ''}
                    {d.difficulty ? ` • ${d.difficulty}` : ''}
                  </button>
                  <span
                    className={`text-xs font-bold px-2.5 py-0.5 rounded-full ${
                      d.is_correct ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                    }`}
                  >
                    {d.is_correct ? '✓ Correct' : '✗ Incorrect'}
                  </span>
                </div>

                <p className="font-semibold text-gray-900 mb-2">{d.question}</p>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-sm">
                  <p className="bg-white/80 p-2.5 rounded-lg border border-gray-200/70">
                    <span className="text-gray-500 block text-xs">Your Answer</span>
                    <span className={`font-medium ${d.is_correct ? 'text-emerald-700' : 'text-rose-700'}`}>
                      {d.user_answer || '(Not answered)'}
                    </span>
                  </p>
                  <p className="bg-white/80 p-2.5 rounded-lg border border-gray-200/70">
                    <span className="text-gray-500 block text-xs">Correct Answer</span>
                    <span className="font-medium text-emerald-700">{d.correct_answer}</span>
                  </p>
                </div>

                {!d.is_correct && d.wrong_option_explanation && (
                  <p className="text-xs sm:text-sm text-rose-800 mt-2.5 bg-white/90 p-2.5 rounded-lg border border-rose-200">
                    <span className="font-semibold">Why your selection was wrong:</span> {d.wrong_option_explanation}
                  </p>
                )}

                {d.explanation && (
                  <p className="text-xs sm:text-sm text-gray-700 mt-2 bg-white/90 p-2.5 rounded-lg border border-gray-200/60">
                    <span className="font-semibold text-gray-900">Explanation:</span> {d.explanation}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Adaptive Retake Choice Modal */}
      <RetakeModal
        isOpen={retakeModalOpen}
        onClose={() => setRetakeModalOpen(false)}
        resultId={resultId}
        documentId={result.document_id}
        topicScores={topicScores}
        weakTopics={weakTopics}
      />
    </div>
  )
}
