import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router'
import { AuthProvider, useAuth } from './context/AuthContext'
import { ThemeProvider } from './context/ThemeContext'
import { AppShell } from './components/AppShell'
import { LoadingState } from './components/common'
import { DemoNotice } from './components/DemoNotice'
import { LandingPage, OnboardingPage, SignInPage, SignUpPage } from './pages/PublicPages'

const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const AssessmentPages = lazy(() => import('./pages/AssessmentPages'))
const BrainPages = lazy(() => import('./pages/BrainPages'))
const AssistantPage = lazy(() => import('./pages/AssistantPage'))
const HistoryPage = lazy(() => import('./pages/HistoryPage'))
const ProfilePage = lazy(() => import('./pages/ProfilePage'))

function Protected({ children }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <LoadingState label="Restoring your secure session…" />
  if (!user) return <Navigate to="/signin" replace state={{ from: location.pathname }} />
  return children
}

function RouteTree() {
  const { user, onboardingPending } = useAuth()
  return <Suspense fallback={<LoadingState />}><Routes>
    <Route path="/" element={<LandingPage />} />
    <Route path="/signin" element={user ? <Navigate to="/dashboard" replace /> : <SignInPage />} />
    <Route path="/signup" element={user ? <Navigate to={onboardingPending ? '/onboarding' : '/dashboard'} replace /> : <SignUpPage />} />
    <Route path="/onboarding" element={<Protected><OnboardingPage /></Protected>} />
    <Route element={<Protected><AppShell /></Protected>}>
      <Route path="/dashboard" element={<DashboardPage />} />
      <Route path="/assessments/heart" element={<AssessmentPages module="cardiovascular" />} />
      <Route path="/assessments/diabetes" element={<AssessmentPages module="diabetes" />} />
      <Route path="/assessments/kidney" element={<AssessmentPages module="kidney" />} />
      <Route path="/results/:assessmentId" element={<AssessmentPages result />} />
      <Route path="/assessments/brain" element={<BrainPages />} />
      <Route path="/assessments/brain/:assessmentId/viewer" element={<BrainPages viewer />} />
      <Route path="/assistant" element={<AssistantPage />} />
      <Route path="/history" element={<HistoryPage />} />
      <Route path="/profile" element={<ProfilePage />} />
    </Route>
    <Route path="*" element={<Navigate to={user ? '/dashboard' : '/'} replace />} />
  </Routes></Suspense>
}

export default function App() {
  const basename = import.meta.env.BASE_URL.replace(/\/$/, '') || '/'
  return <ThemeProvider><AuthProvider><BrowserRouter basename={basename}><RouteTree /><DemoNotice /></BrowserRouter></AuthProvider></ThemeProvider>
}
