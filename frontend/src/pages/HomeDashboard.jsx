import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listDocuments, deleteDocument } from '../services/documentService'
import { useAuth } from '../context/AuthContext'

export default function HomeDashboard() {
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [deletingId, setDeletingId] = useState(null)
  const [searchTerm, setSearchTerm] = useState('')
  const [statusFilter, setStatusFilter] = useState('All')
  const [typeFilter, setTypeFilter] = useState('All')
  const { user } = useAuth()
  const nav = useNavigate()

  useEffect(() => {
    fetchDocuments()
  }, [])

  const fetchDocuments = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await listDocuments()
      setDocuments(res.data || [])
    } catch (err) {
      console.error('Failed to load documents:', err)
      setError(err.response?.data?.detail || 'Failed to fetch uploaded documents.')
    } finally {
      setLoading(false)
    }
  }

  const handleDelete = async (docId, filename) => {
    const confirmed = window.confirm(`Are you sure you want to delete "${filename}"? This removes the document from your library.`)
    if (!confirmed) return

    setDeletingId(docId)
    try {
      await deleteDocument(docId)
      await fetchDocuments()
    } catch (err) {
      console.error('Delete failed:', err)
      alert(err.response?.data?.detail || 'Failed to delete document.')
    } finally {
      setDeletingId(null)
    }
  }

  const getFileTypeBadge = (fileType = '') => {
    const type = fileType.toLowerCase()
    if (type.includes('pdf')) return { text: 'PDF', bg: 'bg-red-100 text-red-700 border-red-200' }
    if (type.includes('doc')) return { text: 'DOCX', bg: 'bg-blue-100 text-blue-700 border-blue-200' }
    if (type.includes('ppt')) return { text: 'PPTX', bg: 'bg-amber-100 text-amber-700 border-amber-200' }
    if (type.includes('txt')) return { text: 'TXT', bg: 'bg-gray-100 text-gray-700 border-gray-200' }
    return { text: type.toUpperCase() || 'FILE', bg: 'bg-indigo-100 text-indigo-700 border-indigo-200' }
  }

  const getStatusBadge = (status = 'Not Started') => {
    switch (status) {
      case 'Mastered':
        return 'bg-emerald-50 text-emerald-700 border-emerald-200'
      case 'Needs Improvement':
        return 'bg-rose-50 text-rose-700 border-rose-200'
      case 'In Progress':
        return 'bg-amber-50 text-amber-700 border-amber-200'
      default:
        return 'bg-gray-50 text-gray-600 border-gray-200'
    }
  }

  const recentlyStudied = [...documents]
    .filter(d => d.attempts_count > 0 && d.last_attempted_at)
    .sort((a, b) => new Date(b.last_attempted_at) - new Date(a.last_attempted_at))
    .slice(0, 3)

  const filteredDocs = documents.filter(doc => {
    if (statusFilter !== 'All' && (doc.learning_status || 'Not Started') !== statusFilter) {
      return false
    }
    if (typeFilter !== 'All' && (doc.file_type || '').toLowerCase() !== typeFilter.toLowerCase()) {
      return false
    }
    const q = searchTerm.trim().toLowerCase()
    if (!q) return true
    const nameMatch = (doc.filename || '').toLowerCase().includes(q)
    const topicMatch = (doc.topics || []).some(t => t.toLowerCase().includes(q))
    return nameMatch || topicMatch
  })

  if (loading) {
    return (
      <div className="max-w-6xl mx-auto px-6 py-20 text-center">
        <div className="inline-block animate-spin rounded-full h-10 w-10 border-4 border-indigo-600 border-t-transparent mb-4"></div>
        <p className="text-gray-600 font-medium text-base">Loading your study materials...</p>
      </div>
    )
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-8">
      {/* Welcome Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-900 tracking-tight">
            Welcome back, {user?.name || 'Student'}! 👋
          </h1>
          <p className="text-gray-500 mt-1 text-sm sm:text-base">
            Pick a study material to take a quiz, track mastery, or jump into your Personalized Learning Hub.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={() => nav('/learn')}
            className="inline-flex items-center gap-2 bg-violet-50 border border-violet-200 text-violet-700 px-4 py-2.5 rounded-xl font-semibold hover:bg-violet-100 transition text-sm"
          >
            <span>🎓</span> Learning Hub
          </button>
          <button
            onClick={() => nav('/analytics')}
            className="inline-flex items-center gap-2 bg-white border border-gray-200 text-gray-700 px-4 py-2.5 rounded-xl font-semibold hover:border-indigo-300 hover:text-indigo-600 transition text-sm"
          >
            <span>📊</span> Analytics
          </button>
          <button
            onClick={() => nav('/upload')}
            className="inline-flex items-center gap-2 bg-indigo-600 text-white px-5 py-2.5 rounded-xl font-semibold shadow hover:bg-indigo-700 transition text-sm"
          >
            <span>+</span> Upload Document
          </button>
        </div>
      </div>

      {error && (
        <div className="bg-red-50 text-red-700 p-4 rounded-xl border border-red-200 flex justify-between items-center text-sm">
          <span>{error}</span>
          <button onClick={fetchDocuments} className="underline font-semibold">Retry</button>
        </div>
      )}

      {/* Recently Studied Materials */}
      {recentlyStudied.length > 0 && (
        <section>
          <h2 className="text-sm font-bold uppercase tracking-wider text-gray-500 mb-3">
            Recently Studied Materials
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {recentlyStudied.map(doc => (
              <div
                key={`recent-${doc.id}`}
                className="bg-gradient-to-br from-white to-indigo-50/40 border border-indigo-100 rounded-2xl p-4 shadow-sm flex items-center justify-between gap-3"
              >
                <div className="overflow-hidden">
                  <p className="font-bold text-gray-900 text-sm truncate" title={doc.filename}>
                    {doc.filename}
                  </p>
                  <p className="text-xs text-gray-500 mt-0.5">
                    Last score: <span className="font-bold text-indigo-700">{doc.last_score}%</span> •{' '}
                    {doc.attempts_count} {doc.attempts_count === 1 ? 'quiz' : 'quizzes'}
                  </p>
                  <p className="text-[11px] text-gray-400 mt-0.5">
                    {new Date(doc.last_attempted_at).toLocaleDateString()}
                  </p>
                </div>
                <button
                  onClick={() => nav(`/quiz?doc=${doc.id}`)}
                  className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-3.5 py-2 rounded-xl shrink-0 transition"
                >
                  Continue
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Search & Filters */}
      {documents.length > 0 && (
        <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="relative w-full lg:max-w-sm">
            <input
              type="text"
              placeholder="Search by document name or topic..."
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              className="w-full pl-10 pr-4 py-2 bg-gray-50 border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm"
            />
            <svg
              className="w-4 h-4 text-gray-400 absolute left-3.5 top-2.5"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={statusFilter}
              onChange={e => setStatusFilter(e.target.value)}
              className="border border-gray-200 rounded-xl px-3 py-2 text-xs font-semibold text-gray-700 bg-white"
              aria-label="Filter by learning status"
            >
              <option value="All">All Statuses</option>
              <option value="Not Started">Not Started</option>
              <option value="In Progress">In Progress</option>
              <option value="Needs Improvement">Needs Improvement</option>
              <option value="Mastered">Mastered</option>
            </select>

            <select
              value={typeFilter}
              onChange={e => setTypeFilter(e.target.value)}
              className="border border-gray-200 rounded-xl px-3 py-2 text-xs font-semibold text-gray-700 bg-white"
              aria-label="Filter by file type"
            >
              <option value="All">All Types</option>
              <option value="pdf">PDF</option>
              <option value="docx">DOCX</option>
              <option value="pptx">PPTX</option>
              <option value="txt">TXT</option>
            </select>

            <span className="text-xs text-gray-500 font-medium pl-1">
              {filteredDocs.length} / {documents.length}
            </span>
          </div>
        </div>
      )}

      {/* Empty State */}
      {documents.length === 0 ? (
        <div className="bg-white border-2 border-dashed border-gray-200 rounded-3xl p-12 text-center max-w-lg mx-auto mt-6 shadow-sm">
          <div className="w-16 h-16 bg-indigo-50 text-indigo-600 rounded-2xl flex items-center justify-center mx-auto mb-4 text-3xl">
            📚
          </div>
          <h3 className="text-xl font-bold text-gray-900 mb-2">No documents uploaded yet</h3>
          <p className="text-gray-500 text-sm mb-6">
            Upload PDF, DOCX, PPTX, TXT files or paste study notes to generate AI quizzes and learning paths.
          </p>
          <button
            onClick={() => nav('/upload')}
            className="inline-flex items-center gap-2 bg-indigo-600 text-white px-6 py-3 rounded-xl font-semibold shadow hover:bg-indigo-700 transition"
          >
            Upload Document
          </button>
        </div>
      ) : filteredDocs.length === 0 ? (
        <div className="bg-white rounded-2xl p-10 text-center border border-gray-100 text-gray-500 text-sm">
          No study materials match your current search or filter settings.
        </div>
      ) : (
        /* Document Cards Grid */
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
          {filteredDocs.map(doc => {
            const badge = getFileTypeBadge(doc.file_type)
            const statusClass = getStatusBadge(doc.learning_status)
            const isDeleting = deletingId === doc.id

            return (
              <div
                key={doc.id}
                className="bg-white border border-gray-200 rounded-2xl p-5 shadow-sm hover:shadow-md hover:border-indigo-200 transition-all flex flex-col justify-between relative min-h-[295px]"
              >
                {/* Top: Type Badge, Learning Status & Delete */}
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded border uppercase tracking-wider ${badge.bg}`}>
                      {badge.text}
                    </span>
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${statusClass}`}>
                      {doc.learning_status || 'Not Started'}
                    </span>
                  </div>

                  <button
                    onClick={() => handleDelete(doc.id, doc.filename)}
                    disabled={isDeleting}
                    title="Delete document"
                    className="text-gray-400 hover:text-red-600 p-1.5 rounded-lg hover:bg-red-50 transition disabled:opacity-40 shrink-0"
                  >
                    {isDeleting ? (
                      <span className="inline-block animate-spin w-4 h-4 border-2 border-red-600 border-t-transparent rounded-full" />
                    ) : (
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth="2"
                          d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                        />
                      </svg>
                    )}
                  </button>
                </div>

                {/* Middle: Title & Clickable Extracted Topics */}
                <div className="my-3 overflow-hidden">
                  <h3
                    className="font-bold text-gray-900 text-base line-clamp-2 hover:text-indigo-600 transition cursor-pointer mb-2"
                    title={doc.filename}
                    onClick={() => nav(`/quiz?doc=${doc.id}`)}
                  >
                    {doc.filename}
                  </h3>

                  <div className="flex flex-wrap gap-1.5 mt-2">
                    {doc.topics && doc.topics.length > 0 ? (
                      <>
                        {doc.topics.slice(0, 3).map((topic, idx) => (
                          <button
                            type="button"
                            key={idx}
                            onClick={() => nav(`/learn?topic=${encodeURIComponent(topic)}&doc_id=${doc.id}`)}
                            className="text-[11px] bg-indigo-50 hover:bg-indigo-100 text-indigo-700 px-2 py-0.5 rounded-md font-medium truncate max-w-[140px] transition"
                            title={`Study ${topic} in Learning Hub`}
                          >
                            {topic}
                          </button>
                        ))}
                        {doc.topics.length > 3 && (
                          <span className="text-[11px] text-gray-400 px-1 py-0.5 font-medium">
                            +{doc.topics.length - 3} more
                          </span>
                        )}
                      </>
                    ) : (
                      <span className="text-[11px] text-gray-400 italic">No topics extracted</span>
                    )}
                  </div>
                </div>

                {/* Real Attempt Stats & Action Buttons */}
                <div className="pt-3 border-t border-gray-100 space-y-2.5">
                  <div className="text-[11px] text-gray-500 space-y-0.5">
                    <div className="flex justify-between">
                      <span>Quizzes attempted:</span>
                      <span className="font-semibold text-gray-800">{doc.attempts_count ?? 0}</span>
                    </div>
                    {doc.attempts_count > 0 && (
                      <>
                        <div className="flex justify-between">
                          <span>Last score:</span>
                          <span className="font-bold text-indigo-600">{doc.last_score}%</span>
                        </div>
                        {doc.last_attempted_at && (
                          <div className="flex justify-between">
                            <span>Last attempt:</span>
                            <span className="text-gray-600">
                              {new Date(doc.last_attempted_at).toLocaleDateString()}
                            </span>
                          </div>
                        )}
                      </>
                    )}
                  </div>

                  <div className="flex gap-2">
                    <button
                      onClick={() => nav(`/quiz?doc=${doc.id}`)}
                      className="flex-1 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold py-2.5 px-3 rounded-xl shadow-sm transition flex items-center justify-center gap-1"
                    >
                      <span>{doc.attempts_count > 0 ? 'Continue Learning' : 'Take Quiz'}</span>
                      <span>→</span>
                    </button>
                    {doc.topics?.length > 0 && (
                      <button
                        onClick={() =>
                          nav(`/learn?topic=${encodeURIComponent(doc.topics[0])}&doc_id=${doc.id}`)
                        }
                        title="Open Personalized Learning Hub"
                        className="bg-violet-50 hover:bg-violet-100 text-violet-700 text-xs font-semibold py-2.5 px-3 rounded-xl border border-violet-200 transition"
                      >
                        Study
                      </button>
                    )}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
