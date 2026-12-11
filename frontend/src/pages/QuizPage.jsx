import { useState, useEffect, useRef } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { generateQuiz, submitQuiz, getQuizById } from '../services/quizService'
import { getDocument } from '../services/documentService'

const ALL_TYPES = [
  { id: 'memory', label: 'Memory (Recall)' },
  { id: 'understanding', label: 'Understanding (Why/How)' },
  { id: 'application', label: 'Application (Scenarios)' },
]

export default function QuizPage() {
  const nav = useNavigate()
  const { search, state } = useLocation()

  const params = new URLSearchParams(search)
  const docId = params.get('doc')
  const retakeId = params.get('retake_id')
  const directQuizId = params.get('quiz_id')
  const activeQuizId = retakeId || directQuizId

  const [docMeta, setDocMeta] = useState(null)
  const [selectedTopics, setSelectedTopics] = useState([])

  const [config, setConfig] = useState({
    num_questions: 5,
    difficulty: 'medium',
    question_types: ['memory', 'understanding', 'application'],
    mode: 'practice',
  })

  const [quiz, setQuiz] = useState(state?.preloadedQuiz || null)
  const [currentIndex, setCurrentIndex] = useState(0)
  const [answers, setAnswers] = useState({})
  const [revealedAnswers, setRevealedAnswers] = useState({})
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [timeLeft, setTimeLeft] = useState(300)
  const [showConfirmSubmit, setShowConfirmSubmit] = useState(false)

  const handleSubmitRef = useRef(null)
  const submittingRef = useRef(false)

  // Fetch document metadata for quiz configuration
  useEffect(() => {
    if (docId && !activeQuizId) {
      if (!state?.preloadedQuiz) {
        setQuiz(null)
        setAnswers({})
        setRevealedAnswers({})
        setError('')
      }
      getDocument(docId)
        .then(res => {
          setDocMeta(res.data)
          setSelectedTopics(res.data?.topics || [])
        })
        .catch(err => console.error('Failed to load document details:', err))
    }
  }, [docId, activeQuizId])

  // Fetch pre-generated quiz (Retake / Direct from Upload / Topic Practice)
  useEffect(() => {
    if (state?.preloadedQuiz) {
      setQuiz(state.preloadedQuiz)
      setConfig(prev => ({
        ...prev,
        mode: state.preloadedQuiz.mode || 'practice',
        difficulty: state.preloadedQuiz.difficulty || 'medium',
      }))
      setCurrentIndex(0)
      setAnswers({})
      setRevealedAnswers({})
      setTimeLeft(300)
      submittingRef.current = false
      return
    }

    if (activeQuizId) {
      setLoading(true)
      setError('')
      getQuizById(activeQuizId)
        .then(res => {
          setQuiz(res.data)
          setConfig(prev => ({
            ...prev,
            mode: res.data?.mode || 'practice',
            difficulty: res.data?.difficulty || 'medium',
          }))
          setCurrentIndex(0)
          setAnswers({})
          setRevealedAnswers({})
          setTimeLeft(300)
          submittingRef.current = false
        })
        .catch(err => {
          console.error('Failed to load quiz:', err)
          setError(err.response?.data?.detail || 'Failed to load quiz. It may have been deleted.')
        })
        .finally(() => setLoading(false))
    }
  }, [activeQuizId])

  // Countdown Timer (Assessment Mode only)
  useEffect(() => {
    if (!quiz || config.mode !== 'assessment') return

    const timer = setInterval(() => {
      setTimeLeft(prev => {
        if (prev <= 1) {
          clearInterval(timer)
          return 0
        }
        return prev - 1
      })
    }, 1000)

    return () => clearInterval(timer)
  }, [quiz, config.mode])

  // Auto-submit when timer expires in Assessment Mode
  useEffect(() => {
    if (config.mode === 'assessment' && quiz && !loading && timeLeft === 0) {
      if (handleSubmitRef.current) {
        handleSubmitRef.current()
      }
    }
  }, [timeLeft, config.mode, quiz, loading])

  const toggleTopic = (topic) => {
    setSelectedTopics(prev =>
      prev.includes(topic) ? prev.filter(t => t !== topic) : [...prev, topic]
    )
  }

  const toggleQuestionType = (qtype) => {
    setConfig(prev => {
      const exists = prev.question_types.includes(qtype)
      if (exists && prev.question_types.length === 1) return prev
      return {
        ...prev,
        question_types: exists
          ? prev.question_types.filter(t => t !== qtype)
          : [...prev.question_types, qtype],
      }
    })
  }

  const handleGenerate = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await generateQuiz({
        document_id: docId,
        num_questions: config.num_questions,
        difficulty: config.difficulty,
        question_types: config.question_types,
        mode: config.mode,
        topics: selectedTopics.length > 0 ? selectedTopics : undefined,
      })
      setQuiz(res.data)
      setCurrentIndex(0)
      setAnswers({})
      setRevealedAnswers({})
      setTimeLeft(300)
      submittingRef.current = false
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to generate quiz')
    } finally {
      setLoading(false)
    }
  }

  // Option selection: NEVER reveals answer before submission/check
  const handleSelectOption = (qId, option) => {
    if (config.mode === 'practice' && revealedAnswers[qId]) return
    setAnswers(prev => ({ ...prev, [qId]: option }))
  }

  // Practice Mode explicit "Check Answer" action (blocks duplicate checks)
  const handleCheckPracticeAnswer = (qId) => {
    if (!answers[qId] || revealedAnswers[qId]) return
    setRevealedAnswers(prev => ({ ...prev, [qId]: true }))
  }

  const isCorrectOption = (option, correctAnswer) => {
    if (!option || !correctAnswer) return false
    const optClean = option.trim().toLowerCase()
    const ansClean = correctAnswer.trim().toLowerCase()
    if (optClean === ansClean) return true
    const stripPrefix = (str) =>
      str.replace(/^(\([A-Za-z0-9]+\)|\[[A-Za-z0-9]+\]|[A-Za-z0-9]+[\.\)\:\-])\s*/, '').trim().toLowerCase()
    return stripPrefix(optClean) === stripPrefix(ansClean)
  }

  const resolveWrongExplanation = (q, selectedOpt) => {
    const map = q.wrong_option_explanations || {}
    if (selectedOpt && map[selectedOpt]) return map[selectedOpt]
    const key = Object.keys(map).find(k => k.trim().toLowerCase() === (selectedOpt || '').trim().toLowerCase())
    if (key) return map[key]
    return `'${selectedOpt}' does not match the concept covered in ${q.subtopic || q.topic}.`
  }

  const handleSubmit = async () => {
    if (submittingRef.current || loading || !quiz) return
    submittingRef.current = true
    setShowConfirmSubmit(false)
    setLoading(true)
    setError('')
    try {
      const ansArr = quiz.questions.map(q => ({
        question_id: q.id,
        answer: answers[q.id] || '',
      }))

      const res = await submitQuiz({
        quiz_id: quiz.quiz_id,
        answers: ansArr,
        mode: config.mode,
      })

      const resultId = res.data?.result_id
      if (resultId) {
        nav(`/result?id=${resultId}`, { state: { result: res.data } })
      } else {
        nav('/result', { state: { result: res.data } })
      }
    } catch (err) {
      submittingRef.current = false
      setError(err.response?.data?.detail || 'Submission failed')
    } finally {
      setLoading(false)
    }
  }

  handleSubmitRef.current = handleSubmit

  const formatTime = (seconds) => {
    const mins = Math.floor(seconds / 60)
    const secs = seconds % 60
    return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }

  if (loading && !quiz) {
    return (
      <div className="max-w-xl mx-auto mt-20 text-center px-4">
        <div className="inline-block animate-spin rounded-full h-10 w-10 border-4 border-indigo-600 border-t-transparent mb-4"></div>
        <p className="text-gray-700 font-medium">
          {retakeId ? 'Loading your adaptive retake quiz...' : 'Generating AI quiz questions...'}
        </p>
        <p className="text-xs text-gray-400 mt-1">Retrieving relevant context via FAISS RAG</p>
      </div>
    )
  }

  if (error && !quiz && activeQuizId) {
    return (
      <div className="max-w-xl mx-auto mt-10 bg-white p-8 rounded-2xl shadow-sm border border-gray-100 text-center">
        <p className="text-red-600 font-medium mb-4">{error}</p>
        <button
          onClick={() => nav('/history')}
          className="bg-indigo-600 text-white px-6 py-2.5 rounded-xl font-semibold hover:bg-indigo-700 transition"
        >
          Back to History
        </button>
      </div>
    )
  }

  if (!docId && !activeQuizId && !quiz) {
    return (
      <div className="max-w-lg mx-auto mt-16 bg-white p-8 rounded-2xl shadow-sm border border-gray-100 text-center">
        <p className="text-gray-600 mb-5">No study material or quiz selected.</p>
        <div className="flex justify-center gap-3">
          <button onClick={() => nav('/dashboard')} className="bg-indigo-600 text-white px-5 py-2.5 rounded-xl text-sm font-semibold">
            Dashboard
          </button>
          <button onClick={() => nav('/history')} className="bg-gray-100 text-gray-800 px-5 py-2.5 rounded-xl text-sm font-semibold">
            Quiz History
          </button>
        </div>
      </div>
    )
  }

  // ================= CONFIG VIEW =================
  if (!quiz) {
    const docTopics = docMeta?.topics || []
    return (
      <div className="max-w-2xl mx-auto mt-8 sm:mt-10 px-4">
        <div className="bg-white p-6 sm:p-8 rounded-2xl shadow-sm border border-gray-100">
          <div className="mb-6">
            <span className="text-xs font-bold uppercase tracking-wider text-indigo-600">
              Quiz Configuration
            </span>
            <h2 className="text-2xl font-extrabold text-gray-900 mt-1">
              {docMeta?.filename ? `Quiz for ${docMeta.filename}` : 'Configure Your Quiz'}
            </h2>
          </div>

          {error && (
            <div className="bg-red-50 text-red-700 p-3.5 rounded-xl border border-red-200 mb-5 text-sm">
              {error}
            </div>
          )}

          <div className="space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wider mb-1.5">
                  Number of Questions
                </label>
                <input
                  type="number"
                  min="1"
                  max="20"
                  value={config.num_questions}
                  onChange={e =>
                    setConfig({
                      ...config,
                      num_questions: Math.min(20, Math.max(1, Number(e.target.value) || 1)),
                    })
                  }
                  className="w-full border border-gray-200 p-2.5 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wider mb-1.5">
                  Difficulty
                </label>
                <select
                  value={config.difficulty}
                  onChange={e => setConfig({ ...config, difficulty: e.target.value })}
                  className="w-full border border-gray-200 p-2.5 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wider mb-1.5">
                Quiz Mode
              </label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {[
                  {
                    id: 'practice',
                    title: 'Practice Mode',
                    desc: 'Immediate check, explanations & concept links after each answer.',
                  },
                  {
                    id: 'assessment',
                    title: 'Assessment Mode',
                    desc: 'Timed (5 mins), answers hidden until final submission.',
                  },
                ].map(m => (
                  <button
                    type="button"
                    key={m.id}
                    onClick={() => setConfig({ ...config, mode: m.id })}
                    className={`p-3.5 rounded-xl border text-left transition ${
                      config.mode === m.id
                        ? 'border-indigo-600 bg-indigo-50/70 ring-1 ring-indigo-600'
                        : 'border-gray-200 hover:border-indigo-300'
                    }`}
                  >
                    <p className="font-bold text-sm text-gray-900">{m.title}</p>
                    <p className="text-xs text-gray-500 mt-0.5">{m.desc}</p>
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wider mb-2">
                Cognitive Question Types
              </label>
              <div className="flex flex-wrap gap-2">
                {ALL_TYPES.map(t => {
                  const active = config.question_types.includes(t.id)
                  return (
                    <button
                      type="button"
                      key={t.id}
                      onClick={() => toggleQuestionType(t.id)}
                      className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition ${
                        active
                          ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm'
                          : 'bg-gray-50 text-gray-600 border-gray-200 hover:border-indigo-300'
                      }`}
                    >
                      {active ? '✓ ' : ''}{t.label}
                    </button>
                  )
                })}
              </div>
            </div>

            {docTopics.length > 0 && (
              <div>
                <div className="flex items-center justify-between mb-2">
                  <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    Focus Topics ({selectedTopics.length}/{docTopics.length} selected)
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      setSelectedTopics(selectedTopics.length === docTopics.length ? [] : docTopics)
                    }
                    className="text-xs font-semibold text-indigo-600 hover:underline"
                  >
                    {selectedTopics.length === docTopics.length ? 'Clear All' : 'Select All'}
                  </button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {docTopics.map(topic => {
                    const selected = selectedTopics.includes(topic)
                    return (
                      <button
                        type="button"
                        key={topic}
                        onClick={() => toggleTopic(topic)}
                        className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition ${
                          selected
                            ? 'bg-indigo-50 text-indigo-700 border-indigo-300 font-semibold'
                            : 'bg-white text-gray-500 border-gray-200 hover:border-gray-300'
                        }`}
                      >
                        {selected ? '✓ ' : ''}{topic}
                      </button>
                    )
                  })}
                </div>
              </div>
            )}

            <button
              onClick={handleGenerate}
              disabled={loading}
              className="w-full bg-indigo-600 text-white py-3 rounded-xl font-semibold hover:bg-indigo-700 disabled:opacity-50 transition shadow-sm"
            >
              {loading ? 'Generating AI Questions...' : 'Generate Quiz'}
            </button>
          </div>
        </div>
      </div>
    )
  }

  // ================= ACTIVE QUIZ VIEW =================
  const isPracticeMode = config.mode === 'practice'
  const questions = quiz.questions || []
  const totalQuestions = questions.length
  const currentQ = questions[currentIndex] || questions[0]
  const answeredCount = questions.filter(q => Boolean(answers[q.id])).length
  const unansweredCount = totalQuestions - answeredCount
  const progressPct = totalQuestions > 0 ? Math.round((answeredCount / totalQuestions) * 100) : 0

  if (!currentQ) return null

  const selectedOption = answers[currentQ.id] || ''
  const isChecked = isPracticeMode && Boolean(revealedAnswers[currentQ.id])
  const isUserCorrect = isChecked && isCorrectOption(selectedOption, currentQ.correct_answer)

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-6">
      {/* Sticky Assessment Timer Header */}
      {!isPracticeMode && (
        <div className="sticky top-[61px] z-20 -mx-4 sm:-mx-6 px-4 sm:px-6 py-3 bg-white/95 backdrop-blur border-b shadow-sm flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="text-xs bg-amber-100 text-amber-800 px-2.5 py-1 rounded-full font-bold uppercase">
              Assessment Mode
            </span>
            <span className="text-xs text-gray-500 hidden sm:inline">
              Answers & explanations shown after final submission
            </span>
          </div>
          <div
            className={`flex items-center gap-2 px-3 py-1.5 rounded-full font-mono text-sm font-bold border ${
              timeLeft < 60
                ? 'bg-red-50 text-red-600 border-red-300 animate-pulse'
                : 'bg-indigo-50 text-indigo-700 border-indigo-200'
            }`}
          >
            <span>⏱️</span>
            <span>Time Left: {formatTime(timeLeft)}</span>
          </div>
        </div>
      )}

      {/* Quiz Header & Mode Badge */}
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-gray-900">
            {retakeId || quiz.is_retake ? 'Adaptive Retake Quiz' : 'Quiz Session'}
          </h1>
          <p className="text-xs text-gray-500 mt-0.5">
            {isPracticeMode
              ? 'Select an answer and click "Check Answer" to review explanations before proceeding.'
              : 'Navigate freely between questions, review your selections, and submit when ready.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`text-xs px-3 py-1 rounded-full font-bold uppercase ${
              isPracticeMode
                ? 'bg-emerald-100 text-emerald-800'
                : 'bg-amber-100 text-amber-800'
            }`}
          >
            {isPracticeMode ? 'Practice Mode' : 'Assessment Mode'}
          </span>
          {(retakeId || quiz.is_retake) && (
            <span className="text-xs bg-indigo-100 text-indigo-700 px-3 py-1 rounded-full font-bold uppercase">
              Weak Topics Focus
            </span>
          )}
        </div>
      </div>

      {/* Question Navigator & Progress */}
      <div className="bg-white p-4 rounded-2xl border border-gray-100 shadow-sm space-y-3">
        <div className="flex flex-wrap justify-between items-center text-xs font-semibold text-gray-600 gap-2">
          <span>Question {currentIndex + 1} of {totalQuestions}</span>
          <span>{answeredCount} answered • {unansweredCount} unanswered ({progressPct}%)</span>
        </div>

        <div className="w-full bg-gray-100 h-2 rounded-full overflow-hidden">
          <div
            className="bg-indigo-600 h-2 rounded-full transition-all duration-300"
            style={{ width: `${progressPct}%` }}
          />
        </div>

        <div className="flex flex-wrap gap-2 pt-1">
          {questions.map((q, idx) => {
            const hasAns = Boolean(answers[q.id])
            const qChecked = isPracticeMode && Boolean(revealedAnswers[q.id])
            const qRight = qChecked && isCorrectOption(answers[q.id], q.correct_answer)
            const isCurrent = idx === currentIndex

            let pillStyle = 'bg-gray-100 text-gray-600 border-gray-200 hover:border-indigo-300'
            if (qChecked) {
              pillStyle = qRight
                ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                : 'bg-rose-100 text-rose-800 border-rose-300'
            } else if (hasAns) {
              pillStyle = 'bg-indigo-100 text-indigo-800 border-indigo-300'
            }

            return (
              <button
                type="button"
                key={q.id}
                onClick={() => setCurrentIndex(idx)}
                className={`w-9 h-9 rounded-xl text-xs font-bold border transition ${pillStyle} ${
                  isCurrent ? 'ring-2 ring-indigo-600 ring-offset-1' : ''
                }`}
              >
                {idx + 1}
              </button>
            )
          })}
        </div>
      </div>

      {error && (
        <div className="bg-red-50 text-red-700 p-3.5 rounded-xl border border-red-200 text-sm">
          {error}
        </div>
      )}

      {/* Active Question Card */}
      <div className="bg-white p-6 sm:p-8 rounded-2xl shadow-sm border border-gray-100">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
          <span className="text-xs text-indigo-600 uppercase font-bold tracking-wider">
            {currentQ.question_type} • {currentQ.topic}
            {currentQ.subtopic && currentQ.subtopic !== currentQ.topic ? ` (${currentQ.subtopic})` : ''}
          </span>
          <span className="text-[11px] font-semibold text-gray-400 uppercase">
            {currentQ.difficulty || config.difficulty}
          </span>
        </div>

        <h2 className="text-lg sm:text-xl font-bold text-gray-900 mb-5">
          {currentIndex + 1}. {currentQ.question}
        </h2>

        {/* Options */}
        <div className="space-y-3">
          {currentQ.options.map((opt, j) => {
            const isSelected = selectedOption === opt
            const isOptCorrect = isCorrectOption(opt, currentQ.correct_answer)

            let optionClasses =
              'flex items-center justify-between p-3.5 border rounded-xl transition-all text-sm '

            if (isChecked) {
              if (isSelected && isOptCorrect) {
                optionClasses += 'border-green-500 bg-green-50 text-green-900 font-semibold ring-1 ring-green-500 '
              } else if (isSelected && !isOptCorrect) {
                optionClasses += 'border-red-500 bg-red-50 text-red-900 font-semibold ring-1 ring-red-500 '
              } else if (!isSelected && isOptCorrect) {
                optionClasses += 'border-green-500 bg-green-50/70 text-green-900 ring-1 ring-green-400 '
              } else {
                optionClasses += 'border-gray-200 bg-gray-50 text-gray-400 opacity-65 cursor-not-allowed '
              }
            } else if (isSelected) {
              optionClasses += 'border-indigo-500 bg-indigo-50 text-indigo-900 font-semibold cursor-pointer '
            } else {
              optionClasses += 'border-gray-200 hover:bg-gray-50 hover:border-gray-300 text-gray-800 cursor-pointer '
            }

            return (
              <label
                key={j}
                onClick={() => handleSelectOption(currentQ.id, opt)}
                className={optionClasses}
              >
                <div className="flex items-center gap-3">
                  <input
                    type="radio"
                    name={currentQ.id}
                    value={opt}
                    checked={isSelected}
                    disabled={isChecked}
                    onChange={() => handleSelectOption(currentQ.id, opt)}
                    className="text-indigo-600 focus:ring-indigo-500"
                  />
                  <span>{opt}</span>
                </div>

                {isChecked && (
                  <div className="shrink-0 ml-2">
                    {isOptCorrect && <span className="text-green-700 font-bold text-xs">✓ Correct</span>}
                    {isSelected && !isOptCorrect && <span className="text-red-700 font-bold text-xs">✗ Selected</span>}
                  </div>
                )}
              </label>
            )
          })}
        </div>

        {/* Practice Mode: Submit Selection Button (shown only before checking!) */}
        {isPracticeMode && !isChecked && (
          <div className="mt-5 flex items-center justify-between gap-3">
            <p className="text-xs text-gray-500">
              {selectedOption ? 'Ready to check your selection.' : 'Select an option above to check your answer.'}
            </p>
            <button
              type="button"
              onClick={() => handleCheckPracticeAnswer(currentQ.id)}
              disabled={!selectedOption}
              className="bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold px-5 py-2.5 rounded-xl shadow-sm disabled:opacity-40 transition"
            >
              Check Answer
            </button>
          </div>
        )}

        {/* Practice Mode Immediate Concept Feedback (only after user submits selection) */}
        {isPracticeMode && isChecked && (
          <div className="mt-5 pt-4 border-t border-gray-100 space-y-3">
            {isUserCorrect ? (
              <div className="p-4 bg-green-50 border border-green-200 rounded-xl text-sm text-green-900 space-y-1.5">
                <p className="font-bold flex items-center gap-2">
                  <span>✅</span> Correct!
                </p>
                <p className="text-xs sm:text-sm text-green-800">
                  <span className="font-semibold">Why this is correct:</span> {currentQ.explanation}
                </p>
              </div>
            ) : (
              <div className="p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-900 space-y-2">
                <p className="font-bold flex items-center gap-2">
                  <span>❌</span> Incorrect
                </p>
                <p className="text-xs sm:text-sm text-red-800">
                  <span className="font-semibold">Why your selection is incorrect:</span>{' '}
                  {resolveWrongExplanation(currentQ, selectedOption)}
                </p>
                <div className="bg-white/90 p-3 rounded-lg border border-green-200 text-xs sm:text-sm text-gray-800 space-y-1">
                  <p>
                    <span className="font-bold text-green-800">Correct Answer:</span> {currentQ.correct_answer}
                  </p>
                  <p>
                    <span className="font-semibold text-gray-900">Why it is correct:</span> {currentQ.explanation}
                  </p>
                </div>
              </div>
            )}

            <div className="flex justify-end">
              <button
                type="button"
                onClick={() =>
                  nav(
                    `/learn?topic=${encodeURIComponent(currentQ.topic)}${
                      quiz.document_id || docId ? `&doc_id=${quiz.document_id || docId}` : ''
                    }`
                  )
                }
                className="text-xs font-semibold text-violet-700 hover:underline"
              >
                🎓 Deep-dive "{currentQ.topic}" in Personalized Learning Hub →
              </button>
            </div>
          </div>
        )}

        {/* Prev / Next / Submit Footer */}
        <div className="mt-6 pt-5 border-t border-gray-100 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => setCurrentIndex(i => Math.max(0, i - 1))}
            disabled={currentIndex === 0}
            className="bg-gray-100 hover:bg-gray-200 text-gray-800 text-sm font-semibold px-4 py-2.5 rounded-xl disabled:opacity-40 transition"
          >
            ← Previous
          </button>

          <div className="flex items-center gap-2.5">
            {currentIndex < totalQuestions - 1 ? (
              <button
                type="button"
                onClick={() => setCurrentIndex(i => Math.min(totalQuestions - 1, i + 1))}
                className="bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold px-5 py-2.5 rounded-xl shadow-sm transition"
              >
                Next Question →
              </button>
            ) : null}

            <button
              type="button"
              onClick={() => (isPracticeMode ? handleSubmit() : setShowConfirmSubmit(true))}
              disabled={loading}
              className="bg-gray-900 hover:bg-gray-800 text-white text-sm font-semibold px-5 py-2.5 rounded-xl shadow-sm disabled:opacity-50 transition"
            >
              {loading
                ? 'Evaluating...'
                : isPracticeMode
                ? 'Finish & View Report'
                : 'Submit Assessment'}
            </button>
          </div>
        </div>
      </div>

      {/* Assessment Mode Confirmation Modal */}
      {showConfirmSubmit && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4">
          <div className="bg-white rounded-2xl shadow-2xl border border-gray-100 max-w-md w-full p-6 space-y-4">
            <h3 className="text-lg font-extrabold text-gray-900">Confirm Final Submission</h3>
            <p className="text-sm text-gray-600">
              You have answered <span className="font-bold text-indigo-600">{answeredCount}</span> out of{' '}
              <span className="font-bold">{totalQuestions}</span> questions.
              {unansweredCount > 0 && (
                <span className="block mt-1 text-amber-700 font-medium">
                  Note: {unansweredCount} question(s) are still unanswered.
                </span>
              )}
            </p>
            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setShowConfirmSubmit(false)}
                className="bg-gray-100 hover:bg-gray-200 text-gray-800 text-sm font-semibold px-4 py-2 rounded-xl"
              >
                Review Answers
              </button>
              <button
                type="button"
                onClick={handleSubmit}
                disabled={loading}
                className="bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold px-5 py-2 rounded-xl"
              >
                Yes, Submit Now
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
