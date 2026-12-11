import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import RetakeModal from '../components/quiz/RetakeModal'
import { getQuizHistory } from '../services/quizService'

export default function HistoryPage() {
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(true)
  const [modeFilter, setModeFilter] = useState('all')
  const [searchTerm, setSearchTerm] = useState('')
  const [error, setError] = useState('')
  const [retakeTarget, setRetakeTarget] = useState(null)
  const nav = useNavigate()

  const loadHistory = () => {
    setLoading(true)
    setError('')
    getQuizHistory()
      .then(res => setHistory(res.data || []))
      .catch(err => {
        console.error('Failed to load quiz history:', err)
        setError(err.response?.data?.detail || 'Failed to load quiz history. Please try again.')
      })
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadHistory()
  }, [])

  const filteredHistory = history.filter(item => {
    if (modeFilter !== 'all' && (item.mode || 'practice') !== modeFilter) return false
    const q = searchTerm.trim().toLowerCase()
    if (!q) return true
    const docMatch = (item.document_filename || '').toLowerCase().includes(q)
    const topicMatch = Object.keys(item.topic_scores || {}).some(t => t.toLowerCase().includes(q))
    return docMatch || topicMatch
  })

  if (loading) {
    return (
      <div className="p-16 text-center text-gray-500">
        <div className="inline-block animate-spin rounded-full h-9 w-9 border-4 border-indigo-600 border-t-transparent mb-3"></div>
        <p className="font-medium">Loading quiz history...</p>
      </div>
    )
  }

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-8 sm:py-10">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-900">Quiz History</h1>
          <p className="text-sm text-gray-500 mt-1">
            Compare Practice and Assessment attempts, review weak topics, or launch an adaptive retake.
          </p>
        </div>
        <button
          onClick={() => nav('/analytics')}
          className="self-start sm:self-auto bg-white border border-gray-200 hover:border-indigo-300 text-gray-700 hover:text-indigo-600 px-4 py-2 rounded-xl text-sm font-semibold transition"
        >
          View Analytics
        </button>
      </div>

      {error && (
        <div className="bg-red-50 text-red-700 p-3.5 rounded-xl mb-5 text-sm border border-red-200 flex justify-between items-center">
          <span>{error}</span>
          <button onClick={loadHistory} className="underline font-semibold">Retry</button>
        </div>
      )}

      {history.length > 0 && (
        <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm mb-6 flex flex-col sm:flex-row gap-3 justify-between items-stretch sm:items-center">
          <input
            type="text"
            placeholder="Filter by document or topic..."
            value={searchTerm}
            onChange={e => setSearchTerm(e.target.value)}
            className="w-full sm:max-w-xs border border-gray-200 px-3.5 py-2 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
          <div className="flex items-center gap-2">
            {['all', 'practice', 'assessment'].map(m => (
              <button
                key={m}
                onClick={() => setModeFilter(m)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold capitalize transition ${
                  modeFilter === m
                    ? 'bg-indigo-600 text-white'
                    : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                }`}
              >
                {m}
              </button>
            ))}
          </div>
        </div>
      )}

      {history.length === 0 ? (
        <div className="bg-white p-10 rounded-2xl border border-gray-100 shadow-sm text-center">
          <div className="text-4xl mb-3">📝</div>
          <h3 className="text-lg font-bold text-gray-900 mb-1">No quizzes taken yet</h3>
          <p className="text-sm text-gray-500 mb-5">
            Upload study material or pick one from your dashboard to start your first quiz.
          </p>
          <button
            onClick={() => nav('/dashboard')}
            className="bg-indigo-600 text-white px-6 py-2.5 rounded-xl font-semibold hover:bg-indigo-700 transition text-sm"
          >
            Go to Dashboard
          </button>
        </div>
      ) : filteredHistory.length === 0 ? (
        <div className="bg-white p-8 rounded-2xl border border-gray-100 text-center text-sm text-gray-500">
          No quiz attempts match your current filters.
        </div>
      ) : (
        <div className="space-y-4">
          {filteredHistory.map(item => (
            <div
              key={item.id}
              className="bg-white p-5 rounded-2xl border border-gray-100 shadow-sm hover:border-indigo-100 transition flex flex-col md:flex-row justify-between items-start md:items-center gap-4"
            >
              <div className="space-y-1.5 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-bold text-gray-900 text-base">
                    {item.document_filename || 'Study Material'}
                  </span>
                  <span
                    className={`text-[10px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full ${
                      item.mode === 'assessment'
                        ? 'bg-amber-50 text-amber-700 border border-amber-200'
                        : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                    }`}
                  >
                    {item.mode || 'practice'}
                  </span>
                  {item.is_retake && (
                    <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700">
                      Adaptive Retake
                    </span>
                  )}
                </div>

                <p className="text-xs text-gray-400">
                  Taken on {item.submitted_at ? new Date(item.submitted_at).toLocaleString() : 'N/A'}
                </p>

                <div className="flex flex-wrap items-center gap-4 pt-1">
                  <span className="text-xl font-extrabold text-indigo-600">
                    {item.overall_score}% Overall
                  </span>
                  <div className="flex flex-wrap gap-3 text-xs text-gray-600">
                    {item.category_scores?.memory !== undefined && (
                      <span>Memory: <b>{item.category_scores.memory}%</b></span>
                    )}
                    {item.category_scores?.understanding !== undefined && (
                      <span>Understanding: <b>{item.category_scores.understanding}%</b></span>
                    )}
                    {item.category_scores?.application !== undefined && (
                      <span>Application: <b>{item.category_scores.application}%</b></span>
                    )}
                  </div>
                </div>

                {item.weak_topics && item.weak_topics.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-1">
                    <span className="text-[11px] font-semibold text-red-600">Weak topics:</span>
                    {item.weak_topics.slice(0, 4).map(wt => (
                      <button
                        type="button"
                        key={wt}
                        onClick={() =>
                          nav(
                            `/learn?topic=${encodeURIComponent(wt)}${
                              item.document_id ? `&doc_id=${item.document_id}` : ''
                            }`
                          )
                        }
                        className="text-[11px] bg-red-50 hover:bg-red-100 text-red-700 px-2 py-0.5 rounded-md border border-red-100 transition"
                        title={`Study ${wt} in Learning Hub`}
                      >
                        {wt}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2.5 shrink-0">
                <button
                  onClick={() => nav(`/result?id=${item.id}`)}
                  className="bg-gray-100 text-gray-800 px-4 py-2 rounded-xl text-xs font-semibold hover:bg-gray-200 transition"
                >
                  View Result
                </button>
                <button
                  onClick={() => setRetakeTarget(item)}
                  className="bg-indigo-600 text-white px-4 py-2 rounded-xl text-xs font-semibold hover:bg-indigo-700 transition whitespace-nowrap"
                >
                  Retake Weak Topics
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Enhanced Adaptive Retake Choice Modal */}
      <RetakeModal
        isOpen={Boolean(retakeTarget)}
        onClose={() => setRetakeTarget(null)}
        resultId={retakeTarget?.id}
        documentId={retakeTarget?.document_id || ''}
        topicScores={retakeTarget?.topic_scores || {}}
        weakTopics={retakeTarget?.weak_topics || []}
      />
    </div>
  )
}
