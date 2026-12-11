import { Link } from 'react-router-dom'

export default function Home() {
  return (
    <div className="max-w-5xl mx-auto px-6 py-16 text-center">
      <h1 className="text-5xl font-bold text-indigo-600 mb-4">MindCheck AI</h1>
      <p className="text-xl text-gray-700 mb-8">
        Check whether you truly understand what you study.
      </p>
      <p className="text-gray-600 mb-12 max-w-2xl mx-auto">
        Upload your study materials and let AI generate quizzes that test your memory,
        conceptual understanding, and practical application — then get personalized feedback.
      </p>
      <div className="flex gap-4 justify-center">
        <Link to="/register" className="bg-indigo-600 text-white px-8 py-3 rounded-lg text-lg hover:bg-indigo-700">Get Started</Link>
        <Link to="/login" className="bg-gray-200 text-gray-800 px-8 py-3 rounded-lg text-lg hover:bg-gray-300">Login</Link>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-16">
        {[
          { title: "Upload Any Document", desc: "PDF, Word (.docx), PowerPoint (.pptx), TXT & pasted notes" },
          { title: "AI-Generated Quizzes", desc: "Questions at all difficulty levels & types" },
          { title: "Deep Analysis", desc: "Memory, understanding & application breakdown" }
        ].map((f, i) => (
          <div key={i} className="bg-white p-6 rounded-xl shadow">
            <h3 className="font-bold text-indigo-600 mb-2">{f.title}</h3>
            <p className="text-gray-600">{f.desc}</p>
          </div>
        ))}
      </div>
    </div>
  )
}