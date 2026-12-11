import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { uploadDocument, uploadPastedText, listDocuments } from '../services/documentService'
import { generateQuiz } from '../services/quizService'

export default function UploadPage() {
  const [activeTab, setActiveTab] = useState('file')
  const [file, setFile] = useState(null)
  const [pasteTitle, setPasteTitle] = useState('')
  const [pasteText, setPasteText] = useState('')
  const [docs, setDocs] = useState([])
  const [uploading, setUploading] = useState(false)
  const [progressText, setProgressText] = useState('')
  const [error, setError] = useState('')
  const [duplicateInfo, setDuplicateInfo] = useState(null)

  // Step 2: Extracted document review + pre-quiz configuration
  const [extractedDoc, setExtractedDoc] = useState(null)
  const [selectedTopics, setSelectedTopics] = useState([])
  const [quizConfig, setQuizConfig] = useState({
    num_questions: 5,
    difficulty: 'medium',
    mode: 'practice',
  })
  const [generatingQuiz, setGeneratingQuiz] = useState(false)

  const nav = useNavigate()

  const loadDocs = async () => {
    try {
      const res = await listDocuments()
      setDocs(res.data || [])
    } catch (err) {
      console.error('Failed to load documents:', err)
    }
  }

  useEffect(() => {
    loadDocs()
  }, [])

  const handleExtractionSuccess = async (docData) => {
    setExtractedDoc(docData)
    setSelectedTopics(docData?.topics || [])
    setDuplicateInfo(null)
    await loadDocs()
  }

  const handleApiError = (err, fallbackMsg) => {
    const detail = err.response?.data?.detail
    if (err.response?.status === 409 && detail && typeof detail === 'object') {
      setDuplicateInfo(detail)
      setError(detail.message || 'Duplicate study material detected.')
    } else {
      setDuplicateInfo(null)
      setError(typeof detail === 'string' ? detail : fallbackMsg)
    }
  }

  const handleFileUpload = async (e, allowDuplicate = false) => {
    if (e) e.preventDefault()
    if (!file) return

    if (file.size === 0) {
      setError('Selected file is empty (0 bytes). Please select a valid study document.')
      return
    }
    if (file.size > 20 * 1024 * 1024) {
      setError('Selected file exceeds the 20 MB size limit. Please upload a smaller file.')
      return
    }

    setUploading(true)
    setError('')
    setDuplicateInfo(null)
    setProgressText('Uploading document & extracting text...')

    try {
      const progressTimer = setTimeout(() => {
        setProgressText('Identifying key topics & indexing vectors for RAG...')
      }, 1200)
      const res = await uploadDocument(file, allowDuplicate)
      clearTimeout(progressTimer)
      setFile(null)
      await handleExtractionSuccess(res.data)
    } catch (err) {
      console.error('File Upload Error:', err)
      handleApiError(err, 'File extraction failed. Please check the file and try again.')
    } finally {
      setUploading(false)
      setProgressText('')
    }
  }

  const handlePasteSubmit = async (e, allowDuplicate = false) => {
    if (e) e.preventDefault()
    const trimmedTitle = pasteTitle.trim()
    const trimmedText = pasteText.trim()

    if (!trimmedTitle) {
      setError('Please provide a title for your pasted study material.')
      return
    }
    if (trimmedText.length < 20) {
      setError('Pasted text is too short. Please provide at least 20 characters.')
      return
    }

    setUploading(true)
    setError('')
    setDuplicateInfo(null)
    setProgressText('Analyzing study notes, extracting topics & building RAG index...')

    try {
      const res = await uploadPastedText(
        { title: trimmedTitle, text: trimmedText },
        allowDuplicate
      )
      setPasteTitle('')
      setPasteText('')
      await handleExtractionSuccess(res.data)
    } catch (err) {
      console.error('Paste Upload Error:', err)
      handleApiError(err, 'Failed to process pasted text. Please try again.')
    } finally {
      setUploading(false)
      setProgressText('')
    }
  }

  const toggleTopic = (topic) => {
    setSelectedTopics(prev =>
      prev.includes(topic) ? prev.filter(t => t !== topic) : [...prev, topic]
    )
  }

  const handleGenerateConfiguredQuiz = async () => {
    if (!extractedDoc?.id) return
    setGeneratingQuiz(true)
    setError('')
    try {
      const res = await generateQuiz({
        document_id: extractedDoc.id,
        num_questions: quizConfig.num_questions,
        difficulty: quizConfig.difficulty,
        mode: quizConfig.mode,
        topics: selectedTopics.length > 0 ? selectedTopics : extractedDoc.topics,
        question_types: ['memory', 'understanding', 'application'],
      })
      if (res.data?.quiz_id) {
        nav(`/quiz?quiz_id=${res.data.quiz_id}`, { state: { preloadedQuiz: res.data } })
      } else {
        nav(`/quiz?doc=${extractedDoc.id}`)
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to generate quiz.')
    } finally {
      setGeneratingQuiz(false)
    }
  }

  const getFileTypeBadge = (fileType = '') => {
    const type = fileType.toLowerCase()
    if (type.includes('pdf')) return { text: 'PDF', bg: 'bg-red-100 text-red-700' }
    if (type.includes('doc')) return { text: 'DOCX', bg: 'bg-blue-100 text-blue-700' }
    if (type.includes('ppt')) return { text: 'PPTX', bg: 'bg-amber-100 text-amber-700' }
    if (type.includes('txt')) return { text: 'TXT', bg: 'bg-gray-100 text-gray-700' }
    return { text: type.toUpperCase() || 'FILE', bg: 'bg-indigo-100 text-indigo-700' }
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-8">
      <div>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-900 tracking-tight">
          Add Study Material
        </h1>
        <p className="text-gray-500 mt-1 text-sm sm:text-base">
          Upload PDF, Word, PowerPoint, TXT files or paste notes. Review extracted topics before starting a quiz.
        </p>
      </div>

      {/* Step 2 View: Topic Review & Quiz Configuration after Extraction */}
      {extractedDoc && (
        <div className="bg-white rounded-2xl shadow-sm border-2 border-indigo-200 p-6 sm:p-8 space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-gray-100">
            <div>
              <span className="text-xs font-bold uppercase tracking-wider text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-full border border-emerald-200">
                ✓ Extraction & RAG Indexing Complete
              </span>
              <h2 className="text-xl font-extrabold text-gray-900 mt-2">
                {extractedDoc.filename}
              </h2>
              <p className="text-xs text-gray-500 mt-0.5">
                {extractedDoc.char_count?.toLocaleString()} characters extracted •{' '}
                {extractedDoc.topics?.length || 0} topics identified
              </p>
            </div>
            <button
              type="button"
              onClick={() => setExtractedDoc(null)}
              className="text-xs font-semibold text-gray-500 hover:text-gray-800 underline self-start"
            >
              Upload Another File
            </button>
          </div>

          {/* Selectable Topics */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-bold uppercase tracking-wider text-gray-700">
                Extracted Topics ({selectedTopics.length}/{extractedDoc.topics?.length || 0} selected)
              </label>
              <button
                type="button"
                onClick={() =>
                  setSelectedTopics(
                    selectedTopics.length === (extractedDoc.topics?.length || 0)
                      ? []
                      : extractedDoc.topics || []
                  )
                }
                className="text-xs font-semibold text-indigo-600 hover:underline"
              >
                {selectedTopics.length === (extractedDoc.topics?.length || 0)
                  ? 'Deselect All'
                  : 'Select All'}
              </button>
            </div>

            <div className="flex flex-wrap gap-2">
              {(extractedDoc.topics || []).map(topic => {
                const active = selectedTopics.includes(topic)
                return (
                  <button
                    type="button"
                    key={topic}
                    onClick={() => toggleTopic(topic)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition ${
                      active
                        ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm'
                        : 'bg-gray-50 text-gray-600 border-gray-200 hover:border-indigo-300'
                    }`}
                  >
                    {active ? '✓ ' : ''}{topic}
                  </button>
                )
              })}
            </div>
          </div>

          {/* Quiz Options */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 bg-gray-50 p-4 rounded-xl border border-gray-100">
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">Difficulty</label>
              <select
                value={quizConfig.difficulty}
                onChange={e => setQuizConfig({ ...quizConfig, difficulty: e.target.value })}
                className="w-full border border-gray-200 p-2 rounded-lg text-sm bg-white"
              >
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">Questions</label>
              <input
                type="number"
                min="1"
                max="20"
                value={quizConfig.num_questions}
                onChange={e =>
                  setQuizConfig({
                    ...quizConfig,
                    num_questions: Math.min(20, Math.max(1, Number(e.target.value) || 1)),
                  })
                }
                className="w-full border border-gray-200 p-2 rounded-lg text-sm bg-white"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">Quiz Mode</label>
              <select
                value={quizConfig.mode}
                onChange={e => setQuizConfig({ ...quizConfig, mode: e.target.value })}
                className="w-full border border-gray-200 p-2 rounded-lg text-sm bg-white"
              >
                <option value="practice">Practice (Instant Feedback)</option>
                <option value="assessment">Assessment (Timed, End Report)</option>
              </select>
            </div>
          </div>

          {error && (
            <div className="bg-red-50 text-red-700 p-3 rounded-xl border border-red-200 text-sm">
              {error}
            </div>
          )}

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={handleGenerateConfiguredQuiz}
              disabled={generatingQuiz}
              className="bg-indigo-600 hover:bg-indigo-700 text-white font-semibold px-6 py-3 rounded-xl shadow-sm transition disabled:opacity-50 text-sm"
            >
              {generatingQuiz ? 'Generating AI Quiz...' : 'Generate & Start Quiz →'}
            </button>
            {extractedDoc.topics?.length > 0 && (
              <button
                type="button"
                onClick={() =>
                  nav(
                    `/learn?topic=${encodeURIComponent(
                      selectedTopics[0] || extractedDoc.topics[0]
                    )}&doc_id=${extractedDoc.id}`
                  )
                }
                className="bg-violet-50 hover:bg-violet-100 text-violet-700 font-semibold px-5 py-3 rounded-xl border border-violet-200 transition text-sm"
              >
                🎓 Study Topics First
              </button>
            )}
            <button
              type="button"
              onClick={() => nav('/dashboard')}
              className="bg-gray-100 hover:bg-gray-200 text-gray-800 font-semibold px-5 py-3 rounded-xl transition text-sm"
            >
              Go to Dashboard
            </button>
          </div>
        </div>
      )}

      {/* Upload / Paste Card */}
      {!extractedDoc && (
        <div className="bg-white rounded-2xl shadow-sm border border-gray-200 overflow-hidden">
          <div className="flex border-b border-gray-200 bg-gray-50/50">
            <button
              type="button"
              onClick={() => { setActiveTab('file'); setError(''); setDuplicateInfo(null) }}
              className={`flex-1 py-3.5 px-6 font-semibold text-sm flex items-center justify-center gap-2 border-b-2 transition ${
                activeTab === 'file'
                  ? 'border-indigo-600 text-indigo-600 bg-white shadow-sm'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              <span>📄</span> Upload File
            </button>

            <button
              type="button"
              onClick={() => { setActiveTab('paste'); setError(''); setDuplicateInfo(null) }}
              className={`flex-1 py-3.5 px-6 font-semibold text-sm flex items-center justify-center gap-2 border-b-2 transition ${
                activeTab === 'paste'
                  ? 'border-indigo-600 text-indigo-600 bg-white shadow-sm'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              <span>📝</span> Paste Text
            </button>
          </div>

          {/* Processing Progress Banner */}
          {uploading && progressText && (
            <div className="mx-6 mt-6 bg-indigo-50 border border-indigo-200 rounded-xl p-4 flex items-center gap-3">
              <span className="inline-block animate-spin w-5 h-5 border-2 border-indigo-600 border-t-transparent rounded-full shrink-0" />
              <div className="text-sm">
                <p className="font-semibold text-indigo-900">{progressText}</p>
                <p className="text-xs text-indigo-600">Extracting concepts and creating embeddings...</p>
              </div>
            </div>
          )}

          {activeTab === 'file' && (
            <form onSubmit={e => handleFileUpload(e, false)} className="p-6 md:p-8 space-y-6">
              <div>
                <label className="block text-sm font-semibold text-gray-700 mb-2">
                  Supported formats: PDF, Word (.docx), PowerPoint (.pptx), Text (.txt)
                </label>

                <div className="border-2 border-dashed border-gray-300 rounded-2xl p-8 text-center hover:border-indigo-500 transition-colors bg-gray-50/50">
                  <div className="w-12 h-12 bg-indigo-50 text-indigo-600 rounded-xl flex items-center justify-center mx-auto mb-3 text-xl">
                    ⬆️
                  </div>
                  <input
                    type="file"
                    id="file-upload"
                    accept=".pdf,.docx,.pptx,.txt"
                    onChange={e => {
                      setFile(e.target.files[0] || null)
                      setError('')
                      setDuplicateInfo(null)
                    }}
                    className="hidden"
                  />
                  <label htmlFor="file-upload" className="cursor-pointer font-semibold text-indigo-600 hover:text-indigo-700">
                    Click to select a file
                  </label>
                  <span className="text-gray-500 text-sm"> from your device</span>
                  <p className="text-xs text-gray-400 mt-2">PDF, DOCX, PPTX, or TXT</p>

                  {file && (
                    <div className="mt-4 inline-flex items-center gap-2 bg-indigo-50 border border-indigo-200 text-indigo-800 px-4 py-2 rounded-xl text-sm font-medium">
                      <span>📄 {file.name}</span>
                      <span className="text-xs text-gray-500">
                        ({(file.size / 1024 / 1024).toFixed(2)} MB)
                      </span>
                    </div>
                  )}
                </div>
              </div>

              {error && (
                <div className="bg-red-50 text-red-700 p-4 rounded-xl border border-red-200 text-sm space-y-2">
                  <p className="font-medium">{error}</p>
                  {duplicateInfo?.existing_document_id && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => nav(`/quiz?doc=${duplicateInfo.existing_document_id}`)}
                        className="bg-indigo-600 text-white text-xs font-semibold px-3 py-1.5 rounded-lg"
                      >
                        Open Existing Material
                      </button>
                      <button
                        type="button"
                        onClick={() => handleFileUpload(null, true)}
                        className="bg-white border border-red-200 text-red-700 text-xs font-semibold px-3 py-1.5 rounded-lg"
                      >
                        Upload Copy Anyway
                      </button>
                    </div>
                  )}
                </div>
              )}

              <button
                type="submit"
                disabled={!file || uploading}
                className="w-full sm:w-auto bg-indigo-600 hover:bg-indigo-700 text-white font-semibold py-3 px-8 rounded-xl shadow-sm disabled:opacity-50 transition"
              >
                {uploading ? 'Extracting & Analyzing...' : 'Upload & Extract Topics'}
              </button>
            </form>
          )}

          {activeTab === 'paste' && (
            <form onSubmit={e => handlePasteSubmit(e, false)} className="p-6 md:p-8 space-y-5">
              <div>
                <label className="block text-sm font-semibold text-gray-700 mb-1.5">
                  Material Title
                </label>
                <input
                  type="text"
                  placeholder="e.g. Neural Networks & Backpropagation Notes"
                  value={pasteTitle}
                  onChange={e => setPasteTitle(e.target.value)}
                  required
                  className="w-full border border-gray-200 p-3 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm"
                />
              </div>

              <div>
                <div className="flex justify-between items-center mb-1.5">
                  <label className="block text-sm font-semibold text-gray-700">
                    Study Content / Notes
                  </label>
                  <span className="text-xs text-gray-400">{pasteText.length} characters</span>
                </div>
                <textarea
                  rows={8}
                  placeholder="Paste your lecture notes, textbook chapters, or summary here..."
                  value={pasteText}
                  onChange={e => setPasteText(e.target.value)}
                  required
                  className="w-full border border-gray-200 p-3.5 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm"
                />
              </div>

              {error && (
                <div className="bg-red-50 text-red-700 p-4 rounded-xl border border-red-200 text-sm space-y-2">
                  <p className="font-medium">{error}</p>
                  {duplicateInfo?.existing_document_id && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => nav(`/quiz?doc=${duplicateInfo.existing_document_id}`)}
                        className="bg-indigo-600 text-white text-xs font-semibold px-3 py-1.5 rounded-lg"
                      >
                        Open Existing Material
                      </button>
                      <button
                        type="button"
                        onClick={() => handlePasteSubmit(null, true)}
                        className="bg-white border border-red-200 text-red-700 text-xs font-semibold px-3 py-1.5 rounded-lg"
                      >
                        Save Copy Anyway
                      </button>
                    </div>
                  )}
                </div>
              )}

              <button
                type="submit"
                disabled={uploading || !pasteTitle.trim() || !pasteText.trim()}
                className="w-full sm:w-auto bg-indigo-600 hover:bg-indigo-700 text-white font-semibold py-3 px-8 rounded-xl shadow-sm disabled:opacity-50 transition"
              >
                {uploading ? 'Analyzing Notes...' : 'Save & Extract Topics'}
              </button>
            </form>
          )}
        </div>
      )}

      {/* Existing Uploaded Documents List */}
      <div>
        <h2 className="text-xl font-bold text-gray-900 mb-4">Your Uploaded Materials</h2>
        {docs.length === 0 ? (
          <p className="text-sm text-gray-500 bg-white p-6 rounded-2xl border border-gray-100 text-center">
            No study materials yet. Upload a file or paste text above to get started!
          </p>
        ) : (
          <div className="space-y-3">
            {docs.map(d => {
              const badge = getFileTypeBadge(d.file_type)
              return (
                <div
                  key={d.id}
                  className="bg-white p-4 rounded-xl border border-gray-100 shadow-sm flex items-center justify-between gap-4 hover:border-indigo-100 transition"
                >
                  <div className="flex items-center gap-3 overflow-hidden">
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase tracking-wider ${badge.bg}`}>
                      {badge.text}
                    </span>
                    <div className="overflow-hidden">
                      <p className="font-semibold text-gray-800 text-sm truncate" title={d.filename}>
                        {d.filename}
                      </p>
                      <p className="text-xs text-gray-500 truncate mt-0.5">
                        {d.topics && d.topics.length > 0 ? d.topics.join(', ') : 'Topics detected'}
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => nav(`/quiz?doc=${d.id}`)}
                    className="bg-indigo-50 hover:bg-indigo-600 text-indigo-700 hover:text-white text-xs font-semibold px-4 py-2 rounded-lg transition shrink-0"
                  >
                    Take Quiz
                  </button>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
