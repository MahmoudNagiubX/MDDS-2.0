import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { Activity, Brain, ChevronDown, CircleHelp, ClipboardList, HeartPulse, LayoutDashboard, LogOut, Menu, Moon, Settings2, Sun, X } from 'lucide-react'
import { useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { IconButton } from './common'

const navigation = [
  { to: '/dashboard', label: 'Overview', icon: LayoutDashboard },
  { to: '/assessments/heart', label: 'Heart assessment', icon: HeartPulse },
  { to: '/assessments/diabetes', label: 'Diabetes screening', icon: Activity },
  { to: '/assessments/kidney', label: 'Kidney assessment', icon: ClipboardList },
  { to: '/assessments/brain', label: 'Brain MRI analysis', icon: Brain },
  { to: '/assistant', label: 'Medical assistant', icon: CircleHelp },
  { to: '/history', label: 'History & reports', icon: ClipboardList },
]

const routeTitles = {
  '/dashboard': 'Patient overview',
  '/assessments/heart': 'Heart assessment',
  '/assessments/diabetes': 'Diabetes screening',
  '/assessments/kidney': 'Kidney assessment',
  '/assessments/brain': 'Brain MRI analysis',
  '/assistant': 'Medical assistant',
  '/history': 'Medical history',
  '/profile': 'Profile & privacy',
  '/onboarding': 'Your workspace',
}

export function AppShell() {
  const { user, logout } = useAuth()
  const { theme, toggle } = useTheme()
  const navigate = useNavigate()
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const [userMenuOpen, setUserMenuOpen] = useState(false)
  const title = routeTitles[location.pathname] || (location.pathname.includes('/results/') ? 'Assessment result' : location.pathname.includes('/viewer') ? 'MRI viewer' : 'MDDS workspace')

  async function handleLogout() {
    try {
      await logout()
      navigate('/signin', { replace: true })
    } catch { /* keep the current authenticated view if logout failed */ }
  }

  return <div className="app-shell">
    {menuOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMenuOpen(false)} />}
    <aside className={`sidebar ${menuOpen ? 'sidebar-open' : ''}`}>
      <div className="sidebar-brand"><span className="brand-mark"><Activity size={20} /></span><span><strong>MDDS</strong><small>Clinical intelligence</small></span><IconButton className="mobile-close" label="Close navigation" onClick={() => setMenuOpen(false)}><X size={18} /></IconButton></div>
      <div className="nav-caption">WORKSPACE</div>
      <nav className="side-nav" aria-label="Main navigation">
        {navigation.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} onClick={() => setMenuOpen(false)} className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}><Icon size={18} strokeWidth={1.8} /><span>{label}</span></NavLink>)}
      </nav>
      <div className="sidebar-footnote"><div className="footnote-icon"><Activity size={15} /></div><div><strong>Research prototype</strong><p>Screening information only. Not a clinical diagnosis.</p></div></div>
      <button className="profile-nav" onClick={() => { navigate('/profile'); setMenuOpen(false) }}><span className="avatar">{(user?.username || 'P').slice(0, 1).toUpperCase()}</span><span className="profile-nav-copy"><strong>{user?.username || 'Patient'}</strong><small>Personal workspace</small></span><Settings2 size={17} /></button>
    </aside>
    <div className="shell-main">
      <header className="topbar">
        <div className="topbar-left"><IconButton label="Open navigation" className="mobile-menu" onClick={() => setMenuOpen(true)}><Menu size={20} /></IconButton><div className="breadcrumbs"><span>Workspace</span><span className="breadcrumb-separator">/</span><strong>{title}</strong></div></div>
        <div className="topbar-actions"><span className="prototype-pill"><span /> Research prototype</span><IconButton label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`} onClick={toggle}>{theme === 'light' ? <Moon size={18} /> : <Sun size={18} />}</IconButton><div className="user-menu-wrap"><button className="user-menu-button" onClick={() => setUserMenuOpen((open) => !open)} aria-expanded={userMenuOpen}><span className="avatar avatar-small">{(user?.username || 'P').slice(0, 1).toUpperCase()}</span><ChevronDown size={15} /></button>{userMenuOpen && <div className="user-menu"><button onClick={() => { setUserMenuOpen(false); navigate('/profile') }}><Settings2 size={15} /> Profile & settings</button><button onClick={handleLogout}><LogOut size={15} /> Sign out</button></div>}</div></div>
      </header>
      <main className="workspace-content"><Outlet /></main>
    </div>
  </div>
}
