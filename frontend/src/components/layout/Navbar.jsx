import { useState, useRef, useEffect } from 'react'
import { Link, useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'

export default function Navbar() {
  const { user, logout } = useAuth()
  const nav = useNavigate()
  const location = useLocation()
  const [dropdownOpen, setDropdownOpen] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const dropdownRef = useRef(null)

  useEffect(() => {
    function handleClickOutside(event) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setDropdownOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  useEffect(() => {
    setDropdownOpen(false)
    setMobileOpen(false)
  }, [location.pathname])

  const handleLogout = () => {
    setDropdownOpen(false)
    setMobileOpen(false)
    logout()
    nav('/')
  }

  const getInitials = (name = '') => {
    if (!name) return 'U'
    const parts = name.trim().split(/\s+/)
    if (parts.length === 1) return parts[0].charAt(0).toUpperCase()
    return (parts[0].charAt(0) + parts[parts.length - 1].charAt(0)).toUpperCase()
  }

  const isActive = (path) =>
    path === '/learn'
      ? location.pathname.startsWith('/learn')
      : location.pathname === path

  const navLinkClass = (path) =>
    `px-3 py-1.5 rounded-lg text-sm font-medium transition whitespace-nowrap ${
      isActive(path)
        ? 'bg-indigo-50 text-indigo-600 font-semibold'
        : 'text-gray-600 hover:text-indigo-600 hover:bg-gray-50'
    }`

  return (
    <nav className="bg-white border-b border-gray-100 shadow-sm px-4 sm:px-6 py-3 sticky top-0 z-30">
      <div className="max-w-6xl mx-auto flex justify-between items-center gap-4">
        <Link to={user ? '/dashboard' : '/'} className="flex items-center gap-2.5 shrink-0">
          <span className="w-9 h-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center font-black text-lg shadow-sm">
            M
          </span>
          <span className="text-xl font-bold bg-gradient-to-r from-indigo-600 to-violet-600 bg-clip-text text-transparent">
            MindCheck AI
          </span>
        </Link>

        <div className="flex items-center gap-3 sm:gap-4">
          {user ? (
            <>
              <div className="hidden lg:flex items-center gap-1">
                <Link to="/dashboard" className={navLinkClass('/dashboard')}>
                  Dashboard
                </Link>
                <Link to="/upload" className={navLinkClass('/upload')}>
                  Upload
                </Link>
                <Link to="/learn" className={navLinkClass('/learn')}>
                  Learning Hub
                </Link>
                <Link to="/history" className={navLinkClass('/history')}>
                  History
                </Link>
                <Link to="/analytics" className={navLinkClass('/analytics')}>
                  Analytics
                </Link>
              </div>

              {/* Mobile Navigation Toggle */}
              <button
                type="button"
                onClick={() => setMobileOpen(prev => !prev)}
                className="lg:hidden p-2 rounded-lg text-gray-600 hover:bg-gray-100 transition"
                aria-label="Toggle navigation menu"
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M4 6h16M4 12h16M4 18h16" />
                </svg>
              </button>

              <div className="relative" ref={dropdownRef}>
                <button
                  onClick={() => setDropdownOpen(prev => !prev)}
                  className="flex items-center gap-2.5 p-1.5 pl-3 rounded-full border border-gray-200 hover:border-indigo-300 hover:shadow-sm transition focus:outline-none bg-white"
                  aria-label="User menu"
                >
                  <span className="text-sm font-semibold text-gray-800 hidden sm:inline max-w-[130px] truncate">
                    {user.name}
                  </span>

                  {user.picture ? (
                    <img
                      src={user.picture}
                      alt={user.name}
                      className="w-8 h-8 rounded-full object-cover border border-indigo-200"
                      referrerPolicy="no-referrer"
                    />
                  ) : (
                    <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-indigo-600 to-violet-600 text-white font-bold flex items-center justify-center text-xs shadow-sm">
                      {getInitials(user.name)}
                    </div>
                  )}

                  <svg
                    className={`w-4 h-4 text-gray-500 transition-transform ${dropdownOpen ? 'rotate-180' : ''}`}
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 9l-7 7-7-7" />
                  </svg>
                </button>

                {dropdownOpen && (
                  <div className="absolute right-0 mt-2 w-56 bg-white rounded-2xl shadow-xl border border-gray-100 py-2 z-50">
                    <div className="px-4 py-2.5 border-b border-gray-100">
                      <p className="text-sm font-bold text-gray-900 truncate">{user.name}</p>
                      <p className="text-xs text-gray-500 truncate mt-0.5">{user.email}</p>
                    </div>

                    <div className="py-1">
                      <Link to="/dashboard" onClick={() => setDropdownOpen(false)} className="px-4 py-2.5 text-sm text-gray-700 hover:bg-indigo-50 hover:text-indigo-600 flex items-center gap-3 transition">
                        <span>🏠</span> Dashboard
                      </Link>
                      <Link to="/learn" onClick={() => setDropdownOpen(false)} className="px-4 py-2.5 text-sm text-gray-700 hover:bg-indigo-50 hover:text-indigo-600 flex items-center gap-3 transition">
                        <span>🎓</span> Personalized Learning
                      </Link>
                      <Link to="/analytics" onClick={() => setDropdownOpen(false)} className="px-4 py-2.5 text-sm text-gray-700 hover:bg-indigo-50 hover:text-indigo-600 flex items-center gap-3 transition">
                        <span>📊</span> Analytics
                      </Link>
                      <Link to="/history" onClick={() => setDropdownOpen(false)} className="px-4 py-2.5 text-sm text-gray-700 hover:bg-indigo-50 hover:text-indigo-600 flex items-center gap-3 transition">
                        <span>🕒</span> History
                      </Link>
                      <Link to="/upload" onClick={() => setDropdownOpen(false)} className="px-4 py-2.5 text-sm text-gray-700 hover:bg-indigo-50 hover:text-indigo-600 flex items-center gap-3 transition">
                        <span>⬆️</span> Upload Material
                      </Link>
                    </div>

                    <div className="pt-1 border-t border-gray-100">
                      <button
                        onClick={handleLogout}
                        className="w-full text-left px-4 py-2.5 text-sm text-red-600 hover:bg-red-50 flex items-center gap-3 transition font-medium"
                      >
                        <span>🚪</span> Logout
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="flex items-center gap-3">
              <Link
                to="/login"
                className="text-sm font-semibold text-gray-700 hover:text-indigo-600 px-3 py-1.5 transition"
              >
                Login
              </Link>
              <Link
                to="/register"
                className="text-sm font-semibold bg-indigo-600 text-white px-4 py-2 rounded-xl shadow-sm hover:bg-indigo-700 transition"
              >
                Get Started
              </Link>
            </div>
          )}
        </div>
      </div>

      {/* Responsive Mobile Links */}
      {user && mobileOpen && (
        <div className="lg:hidden mt-3 pt-3 border-t border-gray-100 flex flex-wrap gap-2">
          <Link to="/dashboard" className={navLinkClass('/dashboard')}>Dashboard</Link>
          <Link to="/upload" className={navLinkClass('/upload')}>Upload</Link>
          <Link to="/learn" className={navLinkClass('/learn')}>Learning Hub</Link>
          <Link to="/history" className={navLinkClass('/history')}>History</Link>
          <Link to="/analytics" className={navLinkClass('/analytics')}>Analytics</Link>
        </div>
      )}
    </nav>
  )
}
