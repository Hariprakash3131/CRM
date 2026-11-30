import { Navigate, Route, Routes } from 'react-router-dom'
import useAuth from './auth/useAuth.js'
import { PORTAL_HOME } from './auth/permissions.js'
import AppLayout from './components/layout/AppLayout.jsx'
import PortalLayout from './components/layout/PortalLayout.jsx'
import PublicLayout from './components/layout/PublicLayout.jsx'
import RequirePermission from './components/guards/RequirePermission.jsx'
import RequirePortal from './components/guards/RequirePortal.jsx'
import Spinner from './components/ui/Spinner.jsx'
import AppHomePage from './pages/app/AppHomePage.jsx'
import AuditLogPage from './pages/AuditLogPage.jsx'
import HomePage from './pages/HomePage.jsx'
import NotFoundPage from './pages/NotFoundPage.jsx'
import NotificationsPage from './pages/NotificationsPage.jsx'
import OtpLoginPage from './pages/auth/OtpLoginPage.jsx'
import StaffLoginPage from './pages/auth/StaffLoginPage.jsx'
import PortalHomePage from './pages/portal/PortalHomePage.jsx'
import CompanySettingsPage from './pages/settings/CompanySettingsPage.jsx'
import IntegrationsPage from './pages/settings/IntegrationsPage.jsx'
import RolesPage from './pages/settings/RolesPage.jsx'
import SubscriptionPage from './pages/settings/SubscriptionPage.jsx'
import TemplatesPage from './pages/settings/TemplatesPage.jsx'
import UsersPage from './pages/settings/UsersPage.jsx'

function RootRedirect() {
  const { user, loading } = useAuth()
  if (loading) return <div className="p-6"><Spinner /></div>
  return <Navigate to={user ? PORTAL_HOME[user.user_type] || '/login' : '/login'} replace />
}

// Route table (docs/04_FRONTEND_COLLECTION.md). Each staff route declares the permission it
// needs; the guard only hides pages, the API checks every request.
export default function App() {
  return (
    <Routes>
      <Route path="/" element={<RootRedirect />} />
      <Route path="/status" element={<HomePage />} />

      <Route element={<PublicLayout />}>
        <Route path="/login" element={<StaffLoginPage />} />
        <Route path="/client/login" element={<OtpLoginPage portal="client" />} />
        <Route path="/portal/login" element={<OtpLoginPage portal="candidate" />} />
      </Route>

      <Route path="/app" element={<RequirePortal portal="staff"><AppLayout /></RequirePortal>}>
        <Route index element={<AppHomePage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route element={<RequirePermission anyOf="settings.read" />}>
          <Route path="settings/users" element={<UsersPage />} />
          <Route path="settings/company" element={<CompanySettingsPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="settings.update" />}>
          <Route path="settings/roles" element={<RolesPage />} />
          <Route path="settings/integrations" element={<IntegrationsPage />} />
          <Route path="settings/subscription" element={<SubscriptionPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="messages.read" />}>
          <Route path="settings/templates" element={<TemplatesPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="audit.read" />}>
          <Route path="audit" element={<AuditLogPage />} />
        </Route>
      </Route>

      <Route path="/client" element={<RequirePortal portal="client"><PortalLayout notificationsLink="/client/notifications" /></RequirePortal>}>
        <Route index element={<PortalHomePage portal="client" />} />
        <Route path="notifications" element={<NotificationsPage />} />
      </Route>

      <Route path="/portal" element={<RequirePortal portal="candidate"><PortalLayout notificationsLink="/portal/notifications" /></RequirePortal>}>
        <Route index element={<PortalHomePage portal="candidate" />} />
        <Route path="notifications" element={<NotificationsPage />} />
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}
