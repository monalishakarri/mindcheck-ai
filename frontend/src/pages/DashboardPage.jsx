import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getDashboard } from '../services/quizService'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ResponsiveContainer, BarChart, Bar
} from 'recharts'

export default function DashboardPage() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const nav = useNavigate()

  const loadAnalytics = () => {
    setLoading(true)
    setError('')
    getDashboard()
      .then(r => setData(r.data))
      .catch(err => {
        console.error('Failed to load analytics:', err)
        setError(err.response?.data?.detail || 'Failed to load analytics dashboard.')
      })
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadAnalytics()
  }, [])

  if (loading) {
    return (
      <div className="max-w-6xl mx-auto px-6 py-20 text-center">
        <div className="inline-block animate-spin rounded-full h-10 w-10 border-4 border-indigo-600 border-t-transparent mb-4" />
        <p className="text-gray-600 font-medium">Loading your performance analytics...</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="max-w-xl mx-auto mt-14 bg-white p-8 rounded-2xl shadow-sm border border-gray-100 text-center">
        <p className="text-red-600 font-semibold mb-4">{error}</p>
        <button
          onClick={loadAnalytics}
          className="bg-indigo-600 text-white px-6 py-2.5 rounded-xl font-semibold hover:bg-indigo-700 transition"
        >
          Retry
        </button>
      </div>
    )
  }

  const topicDetails = data?.topic_details || []
  const topicEntries = topicDetails.map(t => ({
    topic: t.topic.length > 18 ? `${t.topic.slice(0, 16)}...` : t.topic,
    fullTopic: t.topic,
    score: t.accuracy,
    attempts: t.attempt_count,
  }))

  const categoryChartData = ['memory', 'understanding', 'application']
    .filter(cat => data?.category_averages?.[cat] !== null && data?.category_averages?.[cat] !== undefined)
    .map(cat => ({
      category: cat.charAt(0).toUpperCase() + cat.slice(1),
      score: data.category_averages[cat],
    }))

  const modeComparisonData = [
    ...(data?.practice_stats?.count > 0
      ? [{ mode: `Practice (${data.practice_stats.count})`, avg: data.practice_stats.average_score, best: data.practice_stats.best_score }]
      : []),
    ...(data?.assessment_stats?.count > 0
      ? [{ mode: `Assessment (${data.assessment_stats.count})`, avg: data.assessment_stats.average_score, best: data.assessment_stats.best_score }]
      : []),
  ]

  const openTopic = (topic, documentId = '') => {
    if (!topic) {
      nav('/learn')
      return
    }
    const params = new URLSearchParams({ topic })
    if (documentId) params.set('doc_id', documentId)
    nav(`/learn?${params.toString()}`)
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-900">
            Performance & Learning Analytics
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Real-time metrics across quizzes, Practice vs Assessment performance, topic mastery, and AI study suggestions.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            onClick={() => nav('/learn')}
            className="bg-violet-50 border border-violet-200 hover:bg-violet-100 text-violet-700 px-4 py-2 rounded-xl text-sm font-semibold transition"
          >
            🎓 Learning Hub
          </button>
          <button
            onClick={() => nav('/history')}
            className="bg-white border border-gray-200 hover:border-indigo-300 text-gray-700 px-4 py-2 rounded-xl text-sm font-semibold transition"
          >
            Quiz History
          </button>
          <button
            onClick={() => nav('/dashboard')}
            className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-xl text-sm font-semibold transition"
          >
            Documents
          </button>
        </div>
      </div>

      {/* Performance KPI Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
        <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm">
          <p className="text-[11px] font-semibold uppercase text-gray-400">Quizzes Taken</p>
          <p className="text-3xl font-black text-indigo-600 mt-1">{data?.quiz_count ?? 0}</p>
        </div>
        <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm">
          <p className="text-[11px] font-semibold uppercase text-gray-400">Average Score</p>
          <p className="text-3xl font-black text-emerald-600 mt-1">
            {data?.quiz_count > 0 ? `${data.average_score}%` : '—'}
          </p>
        </div>
        <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm">
          <p className="text-[11px] font-semibold uppercase text-gray-400">Best Score</p>
          <p className="text-3xl font-black text-violet-600 mt-1">
            {data?.quiz_count > 0 ? `${data.best_score}%` : '—'}
          </p>
        </div>
        <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm">
          <p className="text-[11px] font-semibold uppercase text-gray-400">Recent Score</p>
          <div className="flex items-baseline gap-1.5 mt-1">
            <p className="text-3xl font-black text-gray-900">
              {data?.quiz_count > 0 ? `${data.recent_score}%` : '—'}
            </p>
            {data?.quiz_count > 1 && typeof data?.score_delta === 'number' && data.score_delta !== 0 && (
              <span className={`text-xs font-bold ${data.score_delta > 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                {data.score_delta > 0 ? `+${data.score_delta}%` : `${data.score_delta}%`}
              </span>
            )}
          </div>
        </div>
        <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm">
          <p className="text-[11px] font-semibold uppercase text-gray-400">Topics Mastered</p>
          <p className="text-3xl font-black text-emerald-600 mt-1">
            {data?.mastered_topics?.length ?? 0}
            <span className="text-sm font-semibold text-gray-400"> / {topicDetails.length}</span>
          </p>
        </div>
        <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm">
          <p className="text-[11px] font-semibold uppercase text-gray-400">Study Streak</p>
          <p className="text-3xl font-black text-amber-500 mt-1">
            {data?.learning_streak ?? 0} <span className="text-xs font-semibold text-gray-400">days</span>
          </p>
        </div>
      </div>

      {data?.quiz_count === 0 ? (
        <div className="bg-white rounded-3xl border-2 border-dashed border-gray-200 p-12 text-center">
          <div className="text-4xl mb-3">📈</div>
          <h3 className="text-xl font-bold text-gray-900 mb-2">No analytics data yet</h3>
          <p className="text-sm text-gray-500 mb-6">
            Complete at least one quiz to unlock progress trends, Practice vs Assessment comparisons, and AI recommendations.
          </p>
          <button
            onClick={() => nav('/dashboard')}
            className="bg-indigo-600 text-white px-6 py-2.5 rounded-xl text-sm font-semibold hover:bg-indigo-700 transition"
          >
            Take a Quiz
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          {/* AI Recommendations Banner */}
          {data?.ai_recommendations?.length > 0 && (
            <div className="bg-gradient-to-r from-indigo-50 to-violet-50 border border-indigo-100 rounded-2xl p-6">
              <h2 className="text-sm font-bold uppercase tracking-wider text-indigo-900 mb-3">
                🤖 AI Personalized Recommendations
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {data.ai_recommendations.map((rec, i) => (
                  <div
                    key={i}
                    className="bg-white p-3.5 rounded-xl border border-indigo-100 flex items-center justify-between gap-3 shadow-sm"
                  >
                    <p className="text-xs sm:text-sm text-gray-800 font-medium">{rec.message}</p>
                    {rec.topic && (
                      <button
                        onClick={() => openTopic(rec.topic, rec.document_id)}
                        className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-3 py-1.5 rounded-lg shrink-0 transition"
                      >
                        {rec.action_label || 'Study'}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Charts Row 1 */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="bg-white p-6 rounded-2xl border border-gray-100 shadow-sm lg:col-span-2">
              <h2 className="font-bold text-gray-900 mb-4">Progress Over Time</h2>
              <ResponsiveContainer width="100%" height={290}>
                <LineChart data={data.history}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis
                    dataKey="date"
                    tickFormatter={d => (d ? new Date(d).toLocaleDateString() : '')}
                    tick={{ fontSize: 11 }}
                  />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                  <Tooltip labelFormatter={d => (d ? new Date(d).toLocaleString() : '')} />
                  <Legend />
                  <Line type="monotone" dataKey="overall" stroke="#4f46e5" strokeWidth={2.5} name="Overall (%)" connectNulls />
                  <Line type="monotone" dataKey="memory" stroke="#10b981" name="Memory (%)" connectNulls />
                  <Line type="monotone" dataKey="understanding" stroke="#f59e0b" name="Understanding (%)" connectNulls />
                  <Line type="monotone" dataKey="application" stroke="#ef4444" name="Application (%)" connectNulls />
                </LineChart>
              </ResponsiveContainer>
            </div>

            <div className="bg-white p-6 rounded-2xl border border-gray-100 shadow-sm space-y-4">
              <h2 className="font-bold text-gray-900">Cognitive Skill Averages</h2>
              {categoryChartData.length > 0 ? (
                <ResponsiveContainer width="100%" height={250}>
                  <BarChart data={categoryChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                    <Tooltip formatter={v => [`${v}%`, 'Accuracy']} />
                    <Bar dataKey="score" fill="#4f46e5" radius={[8, 8, 0, 0]} name="Avg Score (%)" />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <p className="text-sm text-gray-500">No cognitive skill stats recorded yet.</p>
              )}
            </div>
          </div>

          {/* Charts Row 2: Practice vs Assessment + Topic Mastery */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="bg-white p-6 rounded-2xl border border-gray-100 shadow-sm">
              <h2 className="font-bold text-gray-900 mb-4">Practice vs Assessment</h2>
              {modeComparisonData.length > 0 ? (
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={modeComparisonData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis dataKey="mode" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="avg" fill="#6366f1" radius={[6, 6, 0, 0]} name="Average (%)" />
                    <Bar dataKey="best" fill="#10b981" radius={[6, 6, 0, 0]} name="Best (%)" />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <p className="text-sm text-gray-500">Complete quizzes to compare modes.</p>
              )}
            </div>

            <div className="bg-white p-6 rounded-2xl border border-gray-100 shadow-sm lg:col-span-2">
              <h2 className="font-bold text-gray-900 mb-4">Average Score by Topic</h2>
              {topicEntries.length > 0 ? (
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={topicEntries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis dataKey="topic" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                    <Tooltip
                      formatter={(val, _, item) => [`${val}% (${item.payload.attempts} attempts)`, 'Accuracy']}
                      labelFormatter={(_, payload) => payload?.[0]?.payload?.fullTopic || ''}
                    />
                    <Bar dataKey="score" fill="#6366f1" radius={[8, 8, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <p className="text-sm text-gray-500">No topic data available yet.</p>
              )}
            </div>
          </div>

          {/* Clickable Topic Progress & Mastery Breakdown */}
          <div className="bg-white p-6 rounded-2xl border border-gray-100 shadow-sm">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
              <div>
                <h2 className="font-bold text-gray-900">Topic Mastery & Learning Progress</h2>
                <p className="text-xs text-gray-500">Click any topic to open its Personalized Learning page.</p>
              </div>
              <div className="flex gap-3 text-xs font-semibold">
                <span className="text-rose-600">Weak: {data?.weak_topics?.length ?? 0}</span>
                <span className="text-amber-600">Needs Practice: {data?.needs_practice_topics?.length ?? 0}</span>
                <span className="text-emerald-600">Mastered: {data?.mastered_topics?.length ?? 0}</span>
              </div>
            </div>

            {topicDetails.length === 0 ? (
              <p className="text-sm text-gray-500">No topic attempts recorded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-gray-100 text-xs uppercase text-gray-400">
                      <th className="py-2.5 pr-4">Topic</th>
                      <th className="py-2.5 px-3">Attempts</th>
                      <th className="py-2.5 px-3">Previous</th>
                      <th className="py-2.5 px-3">Latest</th>
                      <th className="py-2.5 px-3">Overall Accuracy</th>
                      <th className="py-2.5 px-3">Change</th>
                      <th className="py-2.5 pl-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-50">
                    {topicDetails.map(t => {
                      const badge =
                        t.mastery_status === 'Weak'
                          ? 'bg-rose-50 text-rose-700 border-rose-200'
                          : t.mastery_status === 'Mastered'
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          : 'bg-amber-50 text-amber-700 border-amber-200'
                      return (
                        <tr key={t.id || t.topic} className="hover:bg-gray-50/70">
                          <td className="py-3 pr-4">
                            <button
                              onClick={() => openTopic(t.topic, t.document_id)}
                              className="font-semibold text-indigo-700 hover:underline text-left"
                            >
                              {t.topic}
                            </button>
                          </td>
                          <td className="py-3 px-3 text-gray-600">
                            {t.attempt_count} ({t.correct_answers}/{t.total_questions} Qs)
                          </td>
                          <td className="py-3 px-3 text-gray-600">
                            {t.attempt_count >= 2 ? `${t.previous_accuracy}%` : '—'}
                          </td>
                          <td className="py-3 px-3 font-semibold text-gray-900">{t.latest_accuracy}%</td>
                          <td className="py-3 px-3 font-bold text-indigo-600">{t.accuracy}%</td>
                          <td className="py-3 px-3">
                            {t.improvement_pct === 0 ? (
                              <span className="text-gray-400">—</span>
                            ) : (
                              <span className={`font-bold ${t.improvement_pct > 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                                {t.improvement_pct > 0 ? `+${t.improvement_pct}%` : `${t.improvement_pct}%`}
                              </span>
                            )}
                          </td>
                          <td className="py-3 pl-3">
                            <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${badge}`}>
                              {t.mastery_status}
                            </span>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
