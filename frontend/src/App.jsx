import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import Navbar from './components/layout/Navbar'
import Home from './pages/Home'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'
import UploadPage from './pages/UploadPage'
import QuizPage from './pages/QuizPage'
import ResultPage from './pages/ResultPage'
import DashboardPage from './pages/DashboardPage'
import ProtectedRoute from './components/layout/ProtectedRoute'
import HistoryPage from './pages/HistoryPage'
import HomeDashboard from './pages/HomeDashboard'
import PersonalizedLearningPage from './pages/PersonalizedLearningPage'

export default function App() {
  const { user } = useAuth()

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900">
      <Navbar />
      <Routes>
        <Route path="/" element={user ? <Navigate to="/dashboard" /> : <Home />} />
        <Route path="/dashboard" element={<ProtectedRoute><HomeDashboard /></ProtectedRoute>} />
        <Route path="/home" element={<ProtectedRoute><HomeDashboard /></ProtectedRoute>} />
        <Route path="/analytics" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
        <Route path="/learn" element={<ProtectedRoute><PersonalizedLearningPage /></ProtectedRoute>} />
        <Route path="/learn/:topic" element={<ProtectedRoute><PersonalizedLearningPage /></ProtectedRoute>} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/upload" element={<ProtectedRoute><UploadPage /></ProtectedRoute>} />
        <Route path="/quiz" element={<ProtectedRoute><QuizPage /></ProtectedRoute>} />
        <Route path="/result" element={<ProtectedRoute><ResultPage /></ProtectedRoute>} />
        <Route path="/result/:resultId" element={<ProtectedRoute><ResultPage /></ProtectedRoute>} />
        <Route path="/history" element={<ProtectedRoute><HistoryPage /></ProtectedRoute>} />
        <Route path="*" element={<Navigate to="/" />} />
      </Routes>
    </div>
  )
}
