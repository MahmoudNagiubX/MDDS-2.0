import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import {
  Bean,
  Brain,
  ChevronDown,
  Droplet,
  HeartPulse,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  Settings2,
  UserRound,
  X,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { BrandLogo, IconButton, ThemeToggleButton } from './common'
import { NeuralPulseAtmosphere, useHeartbeatMotionState } from './HeartbeatVisual'

const NAV_GROUPS = [
  {
    label: 'Workspace',
    items: [{ to: '/dashboard', label: 'Overview', icon: LayoutDashboard, end: true }],
  },
  {
    label: 'Assessments',
    items: [
      { to: '/assessments/heart', label: 'Heart', icon: HeartPulse },
      { to: '/assessments/brain', label: 'Brain MRI', icon: Brain },
      { to: '/assessments/diabetes', label: 'Diabetes', icon: Droplet },
      { to: '/assessments/kidney', label: 'Kidney', icon: Bean },
    ],
  },
  {
    label: 'Intelligence',
    items: [{ to: '/assistant', label: 'Medical Assistant', icon: MessageSquareText }],
  },
  {
    label: 'Records',
    items: [{ to: '/history', label: 'History & Reports', icon: History }],
  },
  {
    label: 'Account',
    items: [{ to: '/profile', label: 'Profile & Settings', icon: UserRound }],
  },
]

const ROUTE_TITLES = {
  '/dashboard': 'Overview',
  '/assessments/heart': 'Cardiovascular assessment',
  '/assessments/brain': 'Brain MRI analysis',
  '/assessments/diabetes': 'Diabetes screening',
  '/assessments/kidney': 'Kidney assessment',
  '/assistant': 'Medical Assistant',
  '/history': 'History & Reports',
  '/profile': 'Profile & Settings',
  '/onboarding': 'Workspace setup',
}

function userInitials(username) {
  if (!username || typeof username !== 'string') return 'P'
  const parts = username.trim().split(/[\s._-]+/).filter(Boolean)
  if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase()
  return username.trim().slice(0, 1).toUpperCase() || 'P'
}

export function AppShell() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [userMenuOpen, setUserMenuOpen] = useState(false)

  const sidebarRef = useRef(null)
  const mobileTriggerRef = useRef(null)
  const mobileCloseRef = useRef(null)
  const userMenuWrapRef = useRef(null)
  const userMenuButtonRef = useRef(null)
  const normalizedPath = location.pathname.replace(/\/+$/, '') || '/'
  const showWorkspaceNeural =
    normalizedPath !== '/assistant' &&
    normalizedPath !== '/assessments/brain' &&
    !normalizedPath.startsWith('/assessments/brain/')
  const { pointerX, pointerY, reducedMotion, ref: shellMotionRef } = useHeartbeatMotionState(
    undefined,
    showWorkspaceNeural,
  )

  const title =
    ROUTE_TITLES[location.pathname] ||
    (location.pathname.includes('/results/')
      ? 'Assessment result'
      : location.pathname.includes('/viewer')
        ? 'MRI viewer'
        : 'MDDS workspace')

  const displayName = user?.username || 'Patient'
  const initials = userInitials(user?.username)

  const closeMobileMenu = useCallback((restoreFocus = false) => {
    setMenuOpen(false)
    if (restoreFocus) {
      window.requestAnimationFrame(() => mobileTriggerRef.current?.focus())
    }
  }, [])

  // Close transient menus on route change without stealing focus from destination content
  useEffect(() => {
    setMenuOpen(false)
    setUserMenuOpen(false)
  }, [location.pathname])

  // Mobile drawer keyboard & focus management (Escape closes + returns focus, Tab stays inside drawer)
  useEffect(() => {
    if (!menuOpen) return undefined
    const focusTimer = window.requestAnimationFrame(() => {
      mobileCloseRef.current?.focus()
    })

    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        closeMobileMenu(true)
        return
      }
      if (event.key === 'Tab' && sidebarRef.current) {
        const focusable = Array.from(
          sidebarRef.current.querySelectorAll('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'),
        ).filter((el) => el.offsetParent !== null)
        if (!focusable.length) return
        const first = focusable[0]
        const last = focusable[focusable.length - 1]
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault()
          last.focus()
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault()
          first.focus()
        }
      }
    }

    document.addEventListener('keydown', onKeyDown)
    return () => {
      window.cancelAnimationFrame(focusTimer)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [menuOpen, closeMobileMenu])

  // Account dropdown close on Escape or outside click
  useEffect(() => {
    if (!userMenuOpen) return undefined
    const onPointerDown = (event) => {
      if (userMenuWrapRef.current && !userMenuWrapRef.current.contains(event.target)) {
        setUserMenuOpen(false)
      }
    }
    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        setUserMenuOpen(false)
        userMenuButtonRef.current?.focus()
      }
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [userMenuOpen])

  async function handleLogout() {
    setUserMenuOpen(false)
    setMenuOpen(false)
    try {
      await logout()
      navigate('/signin', { replace: true })
    } catch {
      /* keep the current authenticated view if logout failed */
    }
  }

  return (
    <div className={`app-shell ${collapsed ? 'is-collapsed' : ''}`}>
      <a href="#workspace-main" className="skip-link">
        Skip to content
      </a>

      {menuOpen && (
        <button
          type="button"
          className="mobile-scrim"
          aria-label="Close navigation"
          onClick={() => closeMobileMenu(true)}
        />
      )}

      <aside
        id="workspace-sidebar"
        ref={sidebarRef}
        className={`sidebar ${menuOpen ? 'sidebar-open' : ''}`}
        role={menuOpen ? 'dialog' : undefined}
        aria-modal={menuOpen ? 'true' : undefined}
        aria-label="Workspace navigation"
      >
        <div className="sidebar-brand">
          <BrandLogo to="/dashboard" compact={collapsed && !menuOpen} label="MDDS 2.0 overview" />
          <IconButton
            className="sidebar-collapse-btn"
            label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!collapsed}
            onClick={() => setCollapsed((prev) => !prev)}
          >
            {collapsed ? <PanelLeftOpen size={18} aria-hidden="true" /> : <PanelLeftClose size={18} aria-hidden="true" />}
          </IconButton>
          <IconButton
            ref={mobileCloseRef}
            className="mobile-close"
            label="Close navigation"
            onClick={() => closeMobileMenu(true)}
          >
            <X size={18} aria-hidden="true" />
          </IconButton>
        </div>

        <nav className="side-nav" aria-label="Main navigation">
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="nav-group">
              <div className="nav-caption">{group.label}</div>
              <ul className="nav-group-list">
                {group.items.map(({ to, label, icon: Icon, end }) => (
                  <li key={to}>
                    <NavLink
                      to={to}
                      end={end}
                      onClick={() => setMenuOpen(false)}
                      title={collapsed && !menuOpen ? label : undefined}
                      aria-label={collapsed && !menuOpen ? label : undefined}
                      className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}
                    >
                      <Icon size={19} strokeWidth={1.85} aria-hidden="true" />
                      <span className="nav-text">{label}</span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <button
            type="button"
            className="nav-link nav-signout"
            onClick={handleLogout}
            title={collapsed && !menuOpen ? 'Sign out' : undefined}
            aria-label={collapsed && !menuOpen ? 'Sign out' : undefined}
          >
            <LogOut size={19} strokeWidth={1.85} aria-hidden="true" />
            <span className="nav-text">Sign out</span>
          </button>
        </div>
      </aside>

      <div className="shell-main" ref={shellMotionRef}>
        {showWorkspaceNeural && (
          <NeuralPulseAtmosphere pointerX={pointerX} pointerY={pointerY} reducedMotion={reducedMotion} variant="workspace" />
        )}
        <header className="topbar">
          <div className="topbar-left">
            <IconButton
              ref={mobileTriggerRef}
              label="Open navigation"
              className="mobile-menu"
              aria-expanded={menuOpen}
              aria-controls="workspace-sidebar"
              onClick={() => setMenuOpen(true)}
            >
              <Menu size={20} aria-hidden="true" />
            </IconButton>
            <div className="breadcrumbs">
              <span>Workspace</span>
              <span className="breadcrumb-separator" aria-hidden="true">/</span>
              <strong>{title}</strong>
            </div>
          </div>

          <div className="topbar-actions">
            <ThemeToggleButton />
            <div className="user-menu-wrap" ref={userMenuWrapRef}>
              <button
                ref={userMenuButtonRef}
                type="button"
                className="user-menu-button"
                aria-label={`Account menu for ${displayName}`}
                aria-haspopup="menu"
                aria-expanded={userMenuOpen}
                onClick={() => setUserMenuOpen((open) => !open)}
              >
                <span className="avatar avatar-small" aria-hidden="true">
                  {initials}
                </span>
                <ChevronDown size={15} aria-hidden="true" />
              </button>
              {userMenuOpen && (
                <div className="user-menu" role="menu" aria-label="Account options">
                  <div className="user-menu-identity">
                    <strong>{displayName}</strong>
                    {user?.email && <small>{user.email}</small>}
                  </div>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setUserMenuOpen(false)
                      navigate('/profile')
                    }}
                  >
                    <Settings2 size={16} aria-hidden="true" /> Profile &amp; settings
                  </button>
                  <button type="button" role="menuitem" onClick={handleLogout}>
                    <LogOut size={16} aria-hidden="true" /> Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main id="workspace-main" className="workspace-content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
