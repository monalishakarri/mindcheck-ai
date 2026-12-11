import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  askTopicDoubt,
  clearTopicDoubt,
  downloadNotesPdf,
  fetchTopicLearning,
  generateFlashcards,
  generateTopicPractice,
  getLearningOverview,
  logStudyActivity,
  updateFlashcardStatus,
  updateStudyPlan,
} from '../services/learningService'

export default function PersonalizedLearningPage() {
  const nav = useNavigate()
  const { topic: paramTopic } = useParams()
  const { search } = useLocation()
  const qs = new URLSearchParams(search)
  const initialTopic = paramTopic ? decodeURIComponent(paramTopic) : qs.get('topic') || ''
  const initialDocId = qs.get('doc_id') || ''

  const [overview, setOverview] = useState(null)
  const [selectedTopic, setSelectedTopic] = useState(initialTopic)
  const [selectedDocId, setSelectedDocId] = useState(initialDocId)
  const [topicData, setTopicData] = useState(null)

  const [loadingOverview, setLoadingOverview] = useState(true)
  const [loadingTopic, setLoadingTopic] = useState(false)
  const [activeSection, setActiveSection] = useState('notes') // 'notes' | 'examples' | 'videos' | 'flashcards' | 'doubt'
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  // Doubt Solver state
  const [doubtInput, setDoubtInput] = useState('')
  const [askingDoubt, setAskingDoubt] = useState(false)

  // Flashcards state
  const [flippedMap, setFlippedMap] = useState({})
  const [generatingCards, setGeneratingCards] = useState(false)

  // Topic practice & PDF export state
  const [generatingPractice, setGeneratingPractice] = useState(false)
  const [downloadingPdf, setDownloadingPdf] = useState(false)

  // Study planner goal edit state
  const [editingGoal, setEditingGoal] = useState(false)
  const [goalForm, setGoalForm] = useState({ daily_goal_topics: 2, daily_goal_quizzes: 1 })

  const loadOverview = async () => {
    setLoadingOverview(true)
    try {
      const res = await getLearningOverview()
      const data = res.data
      setOverview(data)
      if (data?.study_plan) {
        setGoalForm({
          daily_goal_topics: data.study_plan.daily_goal_topics ?? 2,
          daily_goal_quizzes: data.study_plan.daily_goal_quizzes ?? 1,
        })
      }

      // Auto-select first weak/due/unattempted topic if none passed in URL
      if (!selectedTopic && !initialTopic) {
        const candidate =
          data?.weak_topics?.[0] ||
          data?.due_for_revision?.[0] ||
          data?.needs_practice_topics?.[0] ||
          data?.topic_progress?.[0] ||
          data?.unattempted_topics?.[0]
        if (candidate?.topic) {
          setSelectedTopic(candidate.topic)
          setSelectedDocId(candidate.document_id || '')
        }
      }
    } catch (err) {
      console.error('Failed to load learning overview:', err)
      setError(err.response?.data?.detail || 'Failed to load Personalized Learning Hub.')
    } finally {
      setLoadingOverview(false)
    }
  }

  useEffect(() => {
    loadOverview()
  }, [])

  // Sync URL query params if user navigates directly to /learn?topic=...
  useEffect(() => {
    if (initialTopic && initialTopic !== selectedTopic) {
      setSelectedTopic(initialTopic)
      setSelectedDocId(initialDocId)
    }
  }, [initialTopic, initialDocId])

  const loadTopicPack = async (topic, docId = '', forceRefresh = false) => {
    if (!topic) return
    setLoadingTopic(true)
    setError('')
    try {
      const res = await fetchTopicLearning({
        topic,
        document_id: docId,
        force_refresh: forceRefresh,
      })
      setTopicData(res.data)
      setFlippedMap({})
    } catch (err) {
      console.error('Failed to load topic learning pack:', err)
      setError(err.response?.data?.detail || 'Failed to generate personalized learning content.')
    } finally {
      setLoadingTopic(false)
    }
  }

  useEffect(() => {
    if (selectedTopic) {
      loadTopicPack(selectedTopic, selectedDocId, false)
    }
  }, [selectedTopic, selectedDocId])

  const handleSelectTopic = (topic, docId = '') => {
    setSelectedTopic(topic)
    setSelectedDocId(docId)
    const p = new URLSearchParams({ topic })
    if (docId) p.set('doc_id', docId)
    nav(`/learn?${p.toString()}`, { replace: true })
  }

  const handleStartTopicPractice = async () => {
    if (!selectedTopic) return
    setGeneratingPractice(true)
    setError('')
    try {
      const res = await generateTopicPractice({
        topic: selectedTopic,
        document_id: topicData?.document_id || selectedDocId || '',
        num_questions: 5,
        difficulty: 'medium',
      })
      if (res.data?.quiz_id) {
        nav(`/quiz?quiz_id=${res.data.quiz_id}`, { state: { preloadedQuiz: res.data } })
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to generate topic practice questions.')
    } finally {
      setGeneratingPractice(false)
    }
  }

  const handleDownloadPdf = async () => {
    if (!selectedTopic) return
    setDownloadingPdf(true)
    try {
      const res = await downloadNotesPdf(selectedTopic, topicData?.document_id || selectedDocId || '')
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
      const link = document.createElement('a')
      link.href = url
      link.setAttribute('download', `MindCheck_${selectedTopic.replace(/\s+/g, '_')}_Notes.pdf`)
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.URL.revokeObjectURL(url)
      setNotice('Study notes PDF downloaded!')
      setTimeout(() => setNotice(''), 3000)
    } catch (err) {
      setError('Failed to download PDF study notes.')
    } finally {
      setDownloadingPdf(false)
    }
  }

  const handleAskDoubt = async (e) => {
    e.preventDefault()
    const q = doubtInput.trim()
    if (!q || !selectedTopic) return
    setAskingDoubt(true)
    setError('')
    try {
      const res = await askTopicDoubt({
        topic: selectedTopic,
        question: q,
        document_id: topicData?.document_id || selectedDocId || '',
      })
      setTopicData(prev => (prev ? { ...prev, doubt_history: res.data.history } : prev))
      setDoubtInput('')
    } catch (err) {
      setError(err.response?.data?.detail || 'Doubt solver failed to respond.')
    } finally {
      setAskingDoubt(false)
    }
  }

  const handleClearDoubts = async () => {
    if (!selectedTopic) return
    try {
      await clearTopicDoubt(selectedTopic, topicData?.document_id || selectedDocId || '')
      setTopicData(prev => (prev ? { ...prev, doubt_history: [] } : prev))
    } catch (err) {
      console.error(err)
    }
  }

  const handleGenerateFlashcards = async () => {
    if (!selectedTopic) return
    setGeneratingCards(true)
    try {
      const res = await generateFlashcards({
        topic: selectedTopic,
        document_id: topicData?.document_id || selectedDocId || '',
        count: 6,
      })
      setTopicData(prev => (prev ? { ...prev, flashcards: res.data.flashcards } : prev))
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to generate flashcards.')
    } finally {
      setGeneratingCards(false)
    }
  }

  const handleFlashcardStatus = async (cardId, nextStatus) => {
    try {
      await updateFlashcardStatus(cardId, nextStatus)
      setTopicData(prev =>
        prev
          ? {
              ...prev,
              flashcards: (prev.flashcards || []).map(c =>
                c.id === cardId ? { ...c, status: nextStatus } : c
              ),
            }
          : prev
      )
    } catch (err) {
      console.error('Failed to update flashcard status:', err)
    }
  }

  const handleMarkTopicStudied = async () => {
    if (!selectedTopic) return
    try {
      const res = await logStudyActivity({ activity_type: 'studied_topic', topic: selectedTopic })
      setOverview(prev =>
        prev
          ? {
              ...prev,
              study_plan: {
                ...res.data,
                today_activities: (res.data.completed_activities || []).filter(
                  a => a.date === new Date().toISOString().slice(0, 10)
                ),
              },
            }
          : prev
      )
      setNotice(`Logged "${selectedTopic}" in today's study plan!`)
      setTimeout(() => setNotice(''), 3000)
    } catch (err) {
      console.error(err)
    }
  }

  const handleSaveGoal = async (e) => {
    e.preventDefault()
    try {
      const res = await updateStudyPlan(goalForm)
      setOverview(prev =>
        prev ? { ...prev, study_plan: { ...prev.study_plan, ...res.data } } : prev
      )
      setEditingGoal(false)
      setNotice('Daily study goal updated!')
      setTimeout(() => setNotice(''), 3000)
    } catch (err) {
      setError('Failed to update study plan goals.')
    }
  }

  const pack = topicData?.learning_pack || {}
  const ce = pack.concept_explanation || {}
  const notes = pack.study_notes || {}
  const examples = pack.practical_examples || {}
  const visual = pack.visual_learning || {}
  const yt = topicData?.youtube || {}
  const flashcards = topicData?.flashcards || []
  const doubtHistory = topicData?.doubt_history || []
  const progress = topicData?.progress

  const todayTopicsDone = (overview?.study_plan?.today_activities || []).filter(
    a => a.activity_type === 'studied_topic'
  ).length
  const todayQuizzesDone = (overview?.study_plan?.today_activities || []).filter(
    a => a.activity_type === 'completed_quiz'
  ).length

  if (loadingOverview && !overview) {
    return (
      <div className="max-w-6xl mx-auto px-6 py-20 text-center">
        <div className="inline-block animate-spin rounded-full h-10 w-10 border-4 border-indigo-600 border-t-transparent mb-4" />
        <p className="text-gray-600 font-medium">Loading your Personalized Learning Hub...</p>
      </div>
    )
  }

  const allNavTopics = [
    ...(overview?.weak_topics || []),
    ...(overview?.needs_practice_topics || []),
    ...(overview?.mastered_topics || []),
    ...(overview?.unattempted_topics || []),
  ]

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-violet-700 bg-violet-50 px-2.5 py-1 rounded-full border border-violet-200">
            AI Personalized Learning Hub
          </span>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-900 mt-2">
            My Learning Path
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Master weak concepts with guided explanations, simplified notes, visuals, tutorials, flashcards, and an AI Doubt Solver.
          </p>
        </div>

        {/* Compact Study Planner Card */}
        {overview?.study_plan && (
          <div className="bg-white border border-gray-200 rounded-2xl p-4 shadow-sm min-w-[260px]">
            <div className="flex items-center justify-between mb-2">
              <p className="text-xs font-bold uppercase tracking-wider text-gray-500">
                Daily Study Planner
              </p>
              <button
                onClick={() => setEditingGoal(prev => !prev)}
                className="text-xs font-semibold text-indigo-600 hover:underline"
              >
                {editingGoal ? 'Cancel' : 'Edit Goal'}
              </button>
            </div>

            {editingGoal ? (
              <form onSubmit={handleSaveGoal} className="space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span>Topics/day:</span>
                  <input
                    type="number"
                    min="1"
                    max="10"
                    value={goalForm.daily_goal_topics}
                    onChange={e => setGoalForm({ ...goalForm, daily_goal_topics: Number(e.target.value) })}
                    className="w-16 border rounded px-2 py-1"
                  />
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span>Quizzes/day:</span>
                  <input
                    type="number"
                    min="1"
                    max="10"
                    value={goalForm.daily_goal_quizzes}
                    onChange={e => setGoalForm({ ...goalForm, daily_goal_quizzes: Number(e.target.value) })}
                    className="w-16 border rounded px-2 py-1"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full bg-indigo-600 text-white py-1.5 rounded-lg font-semibold"
                >
                  Save Goals
                </button>
              </form>
            ) : (
              <div className="text-xs space-y-1">
                <div className="flex justify-between">
                  <span className="text-gray-600">Topics studied today:</span>
                  <span className="font-bold text-indigo-700">
                    {todayTopicsDone} / {overview.study_plan.daily_goal_topics}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-600">Quizzes completed today:</span>
                  <span className="font-bold text-emerald-700">
                    {todayQuizzesDone} / {overview.study_plan.daily_goal_quizzes}
                  </span>
                </div>
                {(overview.due_for_revision || []).length > 0 && (
                  <p className="text-[11px] text-amber-700 font-semibold pt-1">
                    ⏰ {overview.due_for_revision.length} topic(s) due for spaced-repetition revision
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {notice && (
        <div className="bg-emerald-50 text-emerald-800 border border-emerald-200 px-4 py-3 rounded-xl text-sm font-medium">
          ✓ {notice}
        </div>
      )}

      {error && (
        <div className="bg-red-50 text-red-700 border border-red-200 px-4 py-3 rounded-xl text-sm">
          {error}
        </div>
      )}

      {/* Main Layout: Sidebar Topic Selector + Learning Workspace */}
      {allNavTopics.length === 0 && !selectedTopic ? (
        <div className="bg-white rounded-3xl border-2 border-dashed border-gray-200 p-12 text-center">
          <div className="text-4xl mb-3">🎓</div>
          <h3 className="text-xl font-bold text-gray-900 mb-2">No study topics available yet</h3>
          <p className="text-sm text-gray-500 mb-6 max-w-md mx-auto">
            Upload a study document or complete a quiz first so MindCheck AI can build personalized explanations, notes, and practice paths for your weak topics.
          </p>
          <button
            onClick={() => nav('/upload')}
            className="bg-indigo-600 text-white px-6 py-2.5 rounded-xl font-semibold text-sm hover:bg-indigo-700 transition"
          >
            Upload Study Material
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-6 items-start">
          {/* Left Topic Navigator */}
          <aside className="bg-white rounded-2xl border border-gray-100 shadow-sm p-4 space-y-5 lg:sticky lg:top-20">
            {overview?.weak_topics?.length > 0 && (
              <div>
                <p className="text-[11px] font-bold uppercase tracking-wider text-rose-600 mb-2">
                  Weak Topics (&lt; 60%)
                </p>
                <div className="space-y-1.5">
                  {overview.weak_topics.map(item => (
                    <button
                      key={`w-${item.topic}`}
                      onClick={() => handleSelectTopic(item.topic, item.document_id)}
                      className={`w-full text-left px-3 py-2 rounded-xl text-xs font-semibold flex justify-between items-center transition ${
                        selectedTopic.toLowerCase() === item.topic.toLowerCase()
                          ? 'bg-indigo-600 text-white'
                          : 'bg-rose-50/70 text-rose-800 hover:bg-rose-100'
                      }`}
                    >
                      <span className="truncate pr-2">{item.topic}</span>
                      <span className="shrink-0">{item.accuracy}%</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {overview?.due_for_revision?.length > 0 && (
              <div>
                <p className="text-[11px] font-bold uppercase tracking-wider text-amber-600 mb-2">
                  Due for Revision
                </p>
                <div className="space-y-1.5">
                  {overview.due_for_revision.slice(0, 5).map(item => (
                    <button
                      key={`rev-${item.topic}`}
                      onClick={() => handleSelectTopic(item.topic, item.document_id)}
                      className={`w-full text-left px-3 py-2 rounded-xl text-xs font-semibold flex justify-between items-center transition ${
                        selectedTopic.toLowerCase() === item.topic.toLowerCase()
                          ? 'bg-indigo-600 text-white'
                          : 'bg-amber-50 text-amber-800 hover:bg-amber-100'
                      }`}
                    >
                      <span className="truncate pr-2">{item.topic}</span>
                      <span className="shrink-0">{item.accuracy}%</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {overview?.needs_practice_topics?.length > 0 && (
              <div>
                <p className="text-[11px] font-bold uppercase tracking-wider text-indigo-600 mb-2">
                  Needs Practice (60–79%)
                </p>
                <div className="space-y-1.5">
                  {overview.needs_practice_topics.map(item => (
                    <button
                      key={`np-${item.topic}`}
                      onClick={() => handleSelectTopic(item.topic, item.document_id)}
                      className={`w-full text-left px-3 py-2 rounded-xl text-xs font-semibold flex justify-between items-center transition ${
                        selectedTopic.toLowerCase() === item.topic.toLowerCase()
                          ? 'bg-indigo-600 text-white'
                          : 'bg-indigo-50/70 text-indigo-800 hover:bg-indigo-100'
                      }`}
                    >
                      <span className="truncate pr-2">{item.topic}</span>
                      <span className="shrink-0">{item.accuracy}%</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {overview?.mastered_topics?.length > 0 && (
              <div>
                <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-600 mb-2">
                  Mastered (&ge; 80%)
                </p>
                <div className="space-y-1.5">
                  {overview.mastered_topics.map(item => (
                    <button
                      key={`m-${item.topic}`}
                      onClick={() => handleSelectTopic(item.topic, item.document_id)}
                      className={`w-full text-left px-3 py-2 rounded-xl text-xs font-semibold flex justify-between items-center transition ${
                        selectedTopic.toLowerCase() === item.topic.toLowerCase()
                          ? 'bg-indigo-600 text-white'
                          : 'bg-emerald-50/70 text-emerald-800 hover:bg-emerald-100'
                      }`}
                    >
                      <span className="truncate pr-2">{item.topic}</span>
                      <span className="shrink-0">{item.accuracy}%</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {overview?.unattempted_topics?.length > 0 && (
              <div>
                <p className="text-[11px] font-bold uppercase tracking-wider text-gray-500 mb-2">
                  Library Topics
                </p>
                <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                  {overview.unattempted_topics.map((item, idx) => (
                    <button
                      key={`u-${idx}-${item.topic}`}
                      onClick={() => handleSelectTopic(item.topic, item.document_id)}
                      className={`w-full text-left px-3 py-2 rounded-xl text-xs font-medium transition truncate ${
                        selectedTopic.toLowerCase() === item.topic.toLowerCase()
                          ? 'bg-indigo-600 text-white font-semibold'
                          : 'bg-gray-50 text-gray-700 hover:bg-gray-100'
                      }`}
                      title={item.topic}
                    >
                      {item.topic}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </aside>

          {/* Main Learning Content */}
          <div className="lg:col-span-3 space-y-6">
            {loadingTopic ? (
              <div className="bg-white rounded-2xl border border-gray-100 p-16 text-center shadow-sm">
                <div className="inline-block animate-spin rounded-full h-10 w-10 border-4 border-indigo-600 border-t-transparent mb-4" />
                <p className="font-semibold text-gray-800">
                  Generating personalized study guide for "{selectedTopic}"...
                </p>
                <p className="text-xs text-gray-400 mt-1">
                  Fetching RAG context, notes, solved examples, visuals & tutorials
                </p>
              </div>
            ) : topicData ? (
              <>
                {/* Topic Header & Mastery Tracker */}
                <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 space-y-5">
                  <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2 mb-1.5">
                        {progress ? (
                          <span
                            className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${
                              progress.mastery_status === 'Weak'
                                ? 'bg-rose-50 text-rose-700 border-rose-200'
                                : progress.mastery_status === 'Mastered'
                                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                : 'bg-amber-50 text-amber-700 border-amber-200'
                            }`}
                          >
                            {progress.mastery_status}
                          </span>
                        ) : (
                          <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-gray-100 text-gray-600">
                            New Topic
                          </span>
                        )}
                        {topicData.document_filename && (
                          <span className="text-xs text-gray-500">
                            📄 {topicData.document_filename}
                          </span>
                        )}
                      </div>
                      <h2 className="text-2xl font-extrabold text-gray-900">{topicData.topic}</h2>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <button
                        onClick={handleStartTopicPractice}
                        disabled={generatingPractice}
                        className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-xl shadow-sm transition disabled:opacity-50"
                      >
                        {generatingPractice ? 'Generating Quiz...' : '🎯 Practice This Topic'}
                      </button>
                      <button
                        onClick={handleDownloadPdf}
                        disabled={downloadingPdf}
                        className="bg-white border border-gray-200 hover:border-indigo-300 text-gray-700 text-xs font-semibold px-3.5 py-2.5 rounded-xl transition"
                      >
                        {downloadingPdf ? 'Preparing PDF...' : '⬇️ Download Notes PDF'}
                      </button>
                      <button
                        onClick={handleMarkTopicStudied}
                        className="bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 text-xs font-semibold px-3.5 py-2.5 rounded-xl transition"
                      >
                        ✓ Mark Studied
                      </button>
                      <button
                        onClick={() => loadTopicPack(selectedTopic, selectedDocId, true)}
                        className="bg-gray-50 hover:bg-gray-100 text-gray-600 text-xs font-semibold px-3 py-2.5 rounded-xl border border-gray-200 transition"
                        title="Regenerate study notes"
                      >
                        ↻ Refresh
                      </button>
                    </div>
                  </div>

                  {/* Topic Mastery Stats Strip */}
                  {progress && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-4 border-t border-gray-100">
                      <div className="bg-gray-50 p-3 rounded-xl">
                        <p className="text-[11px] text-gray-500">Previous Accuracy</p>
                        <p className="text-lg font-bold text-gray-800">{progress.previous_accuracy}%</p>
                      </div>
                      <div className="bg-gray-50 p-3 rounded-xl">
                        <p className="text-[11px] text-gray-500">Latest Accuracy</p>
                        <p className="text-lg font-bold text-indigo-600">{progress.latest_accuracy}%</p>
                      </div>
                      <div className="bg-gray-50 p-3 rounded-xl">
                        <p className="text-[11px] text-gray-500">Improvement</p>
                        <p
                          className={`text-lg font-bold ${
                            progress.improvement_pct > 0
                              ? 'text-emerald-600'
                              : progress.improvement_pct < 0
                              ? 'text-rose-600'
                              : 'text-gray-600'
                          }`}
                        >
                          {progress.improvement_pct > 0
                            ? `+${progress.improvement_pct}%`
                            : `${progress.improvement_pct}%`}
                        </p>
                      </div>
                      <div className="bg-gray-50 p-3 rounded-xl">
                        <p className="text-[11px] text-gray-500">Attempts / Questions</p>
                        <p className="text-lg font-bold text-gray-800">
                          {progress.attempt_count} ({progress.correct_answers}/{progress.total_questions})
                        </p>
                      </div>
                    </div>
                  )}

                  {/* Section Tabs */}
                  <div className="flex flex-wrap gap-2 pt-2 border-t border-gray-100">
                    {[
                      { id: 'notes', label: '📖 Concept & Study Notes' },
                      { id: 'examples', label: '💡 Examples & Visuals' },
                      { id: 'videos', label: '▶️ YouTube Tutorials' },
                      { id: 'flashcards', label: `🗂️ Flashcards (${flashcards.length})` },
                      { id: 'doubt', label: '🤖 AI Doubt Solver' },
                    ].map(tab => (
                      <button
                        key={tab.id}
                        onClick={() => setActiveSection(tab.id)}
                        className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
                          activeSection === tab.id
                            ? 'bg-indigo-600 text-white shadow-sm'
                            : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                        }`}
                      >
                        {tab.label}
                      </button>
                    ))}
                  </div>
                </div>

                {/* SECTION A + B: CONCEPT EXPLANATION & SIMPLIFIED STUDY NOTES */}
                {activeSection === 'notes' && (
                  <div className="space-y-6">
                    {/* A. Concept Explanation */}
                    <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 space-y-5">
                      <div className="flex items-center justify-between">
                        <h3 className="text-lg font-bold text-gray-900">Concept Explanation</h3>
                        {ce.difficulty_level && (
                          <span className="text-xs bg-indigo-50 text-indigo-700 px-2.5 py-1 rounded-full font-semibold">
                            Level: {ce.difficulty_level}
                          </span>
                        )}
                      </div>

                      {ce.definition && (
                        <div className="bg-indigo-50/60 border border-indigo-100 p-4 rounded-xl">
                          <p className="text-xs font-bold uppercase text-indigo-700 mb-1">Definition</p>
                          <p className="text-sm text-gray-800 leading-relaxed">{ce.definition}</p>
                        </div>
                      )}

                      {ce.how_it_works && (
                        <div>
                          <h4 className="text-sm font-bold text-gray-900 mb-1">How It Works</h4>
                          <p className="text-sm text-gray-700 leading-relaxed">{ce.how_it_works}</p>
                        </div>
                      )}

                      {ce.basic_concepts?.length > 0 && (
                        <div>
                          <h4 className="text-sm font-bold text-gray-900 mb-2">Basic Concepts</h4>
                          <ul className="list-disc list-inside space-y-1.5 text-sm text-gray-700">
                            {ce.basic_concepts.map((b, i) => <li key={i}>{b}</li>)}
                          </ul>
                        </div>
                      )}

                      {ce.step_by_step?.length > 0 && (
                        <div>
                          <h4 className="text-sm font-bold text-gray-900 mb-2">Step-by-Step Breakdown</h4>
                          <div className="space-y-2">
                            {ce.step_by_step.map((step, i) => (
                              <div key={i} className="bg-gray-50 p-3 rounded-xl text-sm text-gray-800 border border-gray-100">
                                {step}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {ce.important_points?.length > 0 && (
                        <div>
                          <h4 className="text-sm font-bold text-gray-900 mb-2">Important Points to Remember</h4>
                          <ul className="list-disc list-inside space-y-1 text-sm text-gray-700">
                            {ce.important_points.map((pt, i) => <li key={i}>{pt}</li>)}
                          </ul>
                        </div>
                      )}

                      {ce.key_terminology?.length > 0 && (
                        <div>
                          <h4 className="text-sm font-bold text-gray-900 mb-2">Key Terminology</h4>
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            {ce.key_terminology.map((kt, i) => (
                              <div key={i} className="p-3 rounded-xl border border-gray-200 bg-white">
                                <p className="text-xs font-bold text-indigo-700">{kt.term}</p>
                                <p className="text-xs text-gray-600 mt-1">{kt.definition}</p>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>

                    {/* B. Simplified Study Notes */}
                    <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 space-y-5">
                      <h3 className="text-lg font-bold text-gray-900">Simplified Study Notes</h3>
                      {notes.introduction && (
                        <p className="text-sm text-gray-700 leading-relaxed">{notes.introduction}</p>
                      )}

                      {notes.subtopics?.length > 0 && (
                        <div className="space-y-3">
                          {notes.subtopics.map((sub, i) => (
                            <div key={i} className="p-4 rounded-xl bg-gray-50 border border-gray-100">
                              <h4 className="font-bold text-sm text-gray-900">{sub.title}</h4>
                              {sub.summary && <p className="text-xs text-gray-600 mt-1">{sub.summary}</p>}
                              {sub.points?.length > 0 && (
                                <ul className="list-disc list-inside mt-2 space-y-1 text-xs sm:text-sm text-gray-700">
                                  {sub.points.map((pt, j) => <li key={j}>{pt}</li>)}
                                </ul>
                              )}
                            </div>
                          ))}
                        </div>
                      )}

                      {notes.formulas?.length > 0 && (
                        <div className="bg-amber-50 border border-amber-200 p-4 rounded-xl">
                          <h4 className="text-xs font-bold uppercase text-amber-800 mb-2">Key Formulas</h4>
                          <ul className="space-y-1 font-mono text-xs text-gray-900">
                            {notes.formulas.map((f, i) => <li key={i}>{f}</li>)}
                          </ul>
                        </div>
                      )}

                      {(notes.advantages_disadvantages?.advantages?.length > 0 ||
                        notes.advantages_disadvantages?.disadvantages?.length > 0) && (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                          {notes.advantages_disadvantages.advantages?.length > 0 && (
                            <div className="bg-emerald-50/70 border border-emerald-100 p-4 rounded-xl">
                              <h4 className="text-xs font-bold uppercase text-emerald-800 mb-2">Advantages</h4>
                              <ul className="list-disc list-inside text-xs text-gray-700 space-y-1">
                                {notes.advantages_disadvantages.advantages.map((a, i) => <li key={i}>{a}</li>)}
                              </ul>
                            </div>
                          )}
                          {notes.advantages_disadvantages.disadvantages?.length > 0 && (
                            <div className="bg-rose-50/70 border border-rose-100 p-4 rounded-xl">
                              <h4 className="text-xs font-bold uppercase text-rose-800 mb-2">Limitations</h4>
                              <ul className="list-disc list-inside text-xs text-gray-700 space-y-1">
                                {notes.advantages_disadvantages.disadvantages.map((d, i) => <li key={i}>{d}</li>)}
                              </ul>
                            </div>
                          )}
                        </div>
                      )}

                      {notes.summary && (
                        <div className="bg-indigo-50/50 border border-indigo-100 p-4 rounded-xl">
                          <p className="text-xs font-bold uppercase text-indigo-700 mb-1">Summary</p>
                          <p className="text-sm text-gray-800">{notes.summary}</p>
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {/* SECTION C + D: PRACTICAL EXAMPLES & VISUAL LEARNING */}
                {activeSection === 'examples' && (
                  <div className="space-y-6">
                    {/* C. Practical Examples */}
                    <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 space-y-5">
                      <h3 className="text-lg font-bold text-gray-900">Practical & Solved Examples</h3>

                      {examples.simple_examples?.length > 0 && (
                        <div>
                          <h4 className="text-sm font-bold text-gray-800 mb-2">Simple Examples</h4>
                          <ul className="list-disc list-inside space-y-1.5 text-sm text-gray-700">
                            {examples.simple_examples.map((ex, i) => <li key={i}>{ex}</li>)}
                          </ul>
                        </div>
                      )}

                      {examples.solved_examples?.length > 0 && (
                        <div className="space-y-3">
                          <h4 className="text-sm font-bold text-gray-800">Step-by-Step Solved Examples</h4>
                          {examples.solved_examples.map((se, i) => (
                            <div key={i} className="p-4 rounded-xl bg-gray-50 border border-gray-200 space-y-2">
                              <p className="text-sm font-bold text-gray-900">Problem: {se.problem}</p>
                              <ol className="list-decimal list-inside text-xs sm:text-sm text-gray-700 space-y-1">
                                {(se.steps || []).map((st, j) => <li key={j}>{st}</li>)}
                              </ol>
                              <p className="text-xs sm:text-sm font-semibold text-emerald-700 bg-emerald-50 p-2 rounded-lg border border-emerald-200">
                                Answer: {se.answer}
                              </p>
                            </div>
                          ))}
                        </div>
                      )}

                      {examples.real_world_applications?.length > 0 && (
                        <div>
                          <h4 className="text-sm font-bold text-gray-800 mb-2">Real-World Applications</h4>
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            {examples.real_world_applications.map((app, i) => (
                              <div key={i} className="p-3 rounded-xl bg-violet-50/50 border border-violet-100 text-xs sm:text-sm text-gray-800">
                                {app}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>

                    {/* D. Visual Learning */}
                    <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 space-y-6">
                      <h3 className="text-lg font-bold text-gray-900">Visual Concept Flow & Comparison</h3>

                      {visual.flowchart?.length > 0 && (
                        <div>
                          <h4 className="text-xs font-bold uppercase tracking-wider text-gray-500 mb-3">
                            Process Flowchart
                          </h4>
                          <div className="flex flex-col sm:flex-row items-stretch gap-3 overflow-x-auto pb-2">
                            {visual.flowchart.map((node, i) => (
                              <div key={i} className="flex sm:items-center gap-2 flex-1 min-w-[180px]">
                                <div className="flex-1 bg-indigo-50 border border-indigo-200 rounded-xl p-3.5">
                                  <span className="text-[10px] font-bold uppercase text-indigo-600">
                                    Step {node.step || i + 1}
                                  </span>
                                  <p className="font-bold text-sm text-gray-900 mt-0.5">{node.title}</p>
                                  <p className="text-xs text-gray-600 mt-1">{node.detail}</p>
                                </div>
                                {i < visual.flowchart.length - 1 && (
                                  <span className="text-indigo-400 font-bold text-lg self-center hidden sm:inline">→</span>
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {visual.concept_map?.length > 0 && (
                        <div>
                          <h4 className="text-xs font-bold uppercase tracking-wider text-gray-500 mb-3">
                            Concept Relationships
                          </h4>
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                            {visual.concept_map.map((edge, i) => (
                              <div key={i} className="flex items-center gap-2 bg-gray-50 border border-gray-200 rounded-xl p-3 text-xs">
                                <span className="font-bold text-indigo-700">{edge.from_node}</span>
                                <span className="text-gray-400 italic px-1">— {edge.relation} →</span>
                                <span className="font-bold text-gray-900">{edge.to_node}</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {visual.comparison_table?.headers?.length > 0 && (
                        <div>
                          <h4 className="text-xs font-bold uppercase tracking-wider text-gray-500 mb-3">
                            Structured Comparison
                          </h4>
                          <div className="overflow-x-auto border border-gray-200 rounded-xl">
                            <table className="w-full text-left text-xs sm:text-sm">
                              <thead className="bg-gray-50 text-gray-700 font-bold">
                                <tr>
                                  {visual.comparison_table.headers.map((h, i) => (
                                    <th key={i} className="p-3 border-b border-gray-200">{h}</th>
                                  ))}
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-gray-100">
                                {(visual.comparison_table.rows || []).map((row, rIdx) => (
                                  <tr key={rIdx}>
                                    {row.map((cell, cIdx) => (
                                      <td key={cIdx} className="p-3 text-gray-700">{cell}</td>
                                    ))}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {/* SECTION E: YOUTUBE TUTORIALS */}
                {activeSection === 'videos' && (
                  <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 space-y-5">
                    <div>
                      <h3 className="text-lg font-bold text-gray-900">Recommended YouTube Tutorials</h3>
                      {yt.note && (
                        <p className="text-xs text-gray-500 mt-1">{yt.note}</p>
                      )}
                    </div>

                    {yt.videos?.length > 0 && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        {yt.videos.map(v => (
                          <a
                            key={v.video_id}
                            href={v.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="group border border-gray-200 rounded-xl overflow-hidden hover:border-indigo-300 hover:shadow-md transition flex flex-col"
                          >
                            {v.thumbnail && (
                              <div className="relative bg-gray-100">
                                <img src={v.thumbnail} alt={v.title} className="w-full h-40 object-cover" />
                                {v.duration && (
                                  <span className="absolute bottom-2 right-2 bg-black/80 text-white text-[10px] font-bold px-1.5 py-0.5 rounded">
                                    {v.duration}
                                  </span>
                                )}
                              </div>
                            )}
                            <div className="p-3.5 space-y-1">
                              <p className="font-bold text-sm text-gray-900 group-hover:text-indigo-600 line-clamp-2">
                                {v.title}
                              </p>
                              <p className="text-xs text-gray-500">{v.channel_name}</p>
                            </div>
                          </a>
                        ))}
                      </div>
                    )}

                    {/* Direct YouTube Search Links */}
                    <div className="space-y-2.5">
                      <p className="text-xs font-bold uppercase tracking-wider text-gray-500">
                        Verified YouTube Educational Searches
                      </p>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        {(yt.search_links || []).map((link, idx) => (
                          <a
                            key={idx}
                            href={link.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="flex items-center justify-between gap-3 p-4 rounded-xl border border-gray-200 hover:border-red-300 hover:bg-red-50/40 transition"
                          >
                            <div>
                              <span className="text-[10px] font-bold uppercase text-red-600">
                                YouTube Search
                              </span>
                              <p className="text-sm font-semibold text-gray-900">{link.query}</p>
                            </div>
                            <span className="text-red-600 font-bold text-sm shrink-0">Open ↗</span>
                          </a>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                {/* FLASHCARDS */}
                {activeSection === 'flashcards' && (
                  <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 space-y-5">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <h3 className="text-lg font-bold text-gray-900">Topic Flashcards</h3>
                        <p className="text-xs text-gray-500">
                          Click any card to flip between question and answer. Track what you know vs need to revise.
                        </p>
                      </div>
                      <button
                        onClick={handleGenerateFlashcards}
                        disabled={generatingCards}
                        className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2 rounded-xl transition disabled:opacity-50"
                      >
                        {generatingCards ? 'Generating...' : flashcards.length > 0 ? '+ Generate More Cards' : 'Generate Flashcards'}
                      </button>
                    </div>

                    {flashcards.length === 0 ? (
                      <div className="bg-gray-50 rounded-2xl p-8 text-center border border-gray-100">
                        <p className="text-sm text-gray-500 mb-3">
                          No flashcards created for "{topicData.topic}" yet.
                        </p>
                        <button
                          onClick={handleGenerateFlashcards}
                          disabled={generatingCards}
                          className="bg-indigo-600 text-white text-xs font-semibold px-5 py-2.5 rounded-xl"
                        >
                          Create Study Flashcards
                        </button>
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        {flashcards.map(card => {
                          const isFlipped = Boolean(flippedMap[card.id])
                          const isKnown = card.status === 'known'
                          return (
                            <div
                              key={card.id}
                              className={`border rounded-2xl p-4 flex flex-col justify-between gap-4 transition ${
                                isKnown ? 'border-emerald-200 bg-emerald-50/30' : 'border-gray-200 bg-white'
                              }`}
                            >
                              <div
                                onClick={() =>
                                  setFlippedMap(prev => ({ ...prev, [card.id]: !prev[card.id] }))
                                }
                                className="cursor-pointer min-h-[110px] flex flex-col justify-center"
                              >
                                <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600 mb-1">
                                  {isFlipped ? 'Answer (Click to flip)' : 'Question (Click to reveal)'}
                                </span>
                                <p className="text-sm font-semibold text-gray-900">
                                  {isFlipped ? card.back : card.front}
                                </p>
                              </div>

                              <div className="flex items-center justify-between pt-3 border-t border-gray-100">
                                <span
                                  className={`text-[11px] font-bold px-2 py-0.5 rounded-full ${
                                    isKnown ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                                  }`}
                                >
                                  {isKnown ? 'Known' : 'Need Revision'}
                                </span>
                                <div className="flex gap-1.5">
                                  <button
                                    onClick={() => handleFlashcardStatus(card.id, 'known')}
                                    className="text-xs px-2.5 py-1 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 font-semibold"
                                  >
                                    ✓ Known
                                  </button>
                                  <button
                                    onClick={() => handleFlashcardStatus(card.id, 'revision')}
                                    className="text-xs px-2.5 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-700 font-semibold"
                                  >
                                    ↻ Revise
                                  </button>
                                </div>
                              </div>
                            </div>
                          )
                        })}
                      </div>
                    )}
                  </div>
                )}

                {/* AI DOUBT SOLVER */}
                {activeSection === 'doubt' && (
                  <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 space-y-4">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <h3 className="text-lg font-bold text-gray-900">AI Doubt Solver</h3>
                        <p className="text-xs text-gray-500">
                          Ask questions about "{topicData.topic}". Answers are strictly grounded in your uploaded study material.
                        </p>
                      </div>
                      {doubtHistory.length > 0 && (
                        <button
                          onClick={handleClearDoubts}
                          className="text-xs font-semibold text-gray-500 hover:text-red-600 underline"
                        >
                          Clear Chat
                        </button>
                      )}
                    </div>

                    <div className="bg-gray-50 border border-gray-100 rounded-2xl p-4 space-y-3 max-h-[380px] overflow-y-auto">
                      {doubtHistory.length === 0 ? (
                        <p className="text-xs text-gray-500 text-center py-8">
                          No questions asked yet for this topic. Ask anything below — e.g. "Can you give a simple analogy for {topicData.topic}?"
                        </p>
                      ) : (
                        doubtHistory.map((m, idx) => (
                          <div
                            key={idx}
                            className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
                          >
                            <div
                              className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-line ${
                                m.role === 'user'
                                  ? 'bg-indigo-600 text-white'
                                  : 'bg-white border border-gray-200 text-gray-800'
                              }`}
                            >
                              {m.role === 'assistant' && m.grounded_in_material === false && (
                                <span className="block text-[10px] font-bold uppercase text-amber-700 bg-amber-50 px-2 py-0.5 rounded mb-1.5 border border-amber-200 w-fit">
                                  Not fully covered in uploaded material
                                </span>
                              )}
                              {m.content}
                            </div>
                          </div>
                        ))
                      )}
                    </div>

                    <form onSubmit={handleAskDoubt} className="flex gap-2">
                      <input
                        type="text"
                        placeholder={`Ask a question about ${topicData.topic}...`}
                        value={doubtInput}
                        onChange={e => setDoubtInput(e.target.value)}
                        className="flex-1 border border-gray-200 px-4 py-2.5 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      />
                      <button
                        type="submit"
                        disabled={askingDoubt || !doubtInput.trim()}
                        className="bg-indigo-600 hover:bg-indigo-700 text-white px-5 py-2.5 rounded-xl text-sm font-semibold disabled:opacity-50 transition"
                      >
                        {askingDoubt ? 'Thinking...' : 'Ask AI'}
                      </button>
                    </form>
                  </div>
                )}
              </>
            ) : null}
          </div>
        </div>
      )}
    </div>
  )
}
