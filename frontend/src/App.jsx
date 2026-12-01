import { Navigate, Route, Routes } from 'react-router-dom'
import useAuth from './auth/useAuth.js'
import { PORTAL_HOME } from './auth/permissions.js'
import AppLayout from './components/layout/AppLayout.jsx'
import PortalLayout from './components/layout/PortalLayout.jsx'
import PublicLayout from './components/layout/PublicLayout.jsx'
import TestLayout from './components/layout/TestLayout.jsx'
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
import ApplyPage from './pages/careers/ApplyPage.jsx'
import HandoverQueuePage from './pages/chat/HandoverQueuePage.jsx'
import DashboardPage from './pages/reports/DashboardPage.jsx'
import LiveFunnelPage from './pages/reports/LiveFunnelPage.jsx'
import ReportPage from './pages/reports/ReportPage.jsx'
import ReportsIndexPage from './pages/reports/ReportsIndexPage.jsx'
import ClientCandidatesPage from './pages/client/ClientCandidatesPage.jsx'
import ClientHomePage from './pages/client/ClientHomePage.jsx'
import ClientJobRequestsPage from './pages/client/ClientJobRequestsPage.jsx'
import ClientOffersPage from './pages/client/ClientOffersPage.jsx'
import HRInterviewPage from './pages/hiring/HRInterviewPage.jsx'
import JoiningsPage from './pages/hiring/JoiningsPage.jsx'
import OfferEditorPage from './pages/hiring/OfferEditorPage.jsx'
import OfferListPage from './pages/hiring/OfferListPage.jsx'
import OnboardingPage from './pages/hiring/OnboardingPage.jsx'
import MyOffersPage from './pages/portal/MyOffersPage.jsx'
import OfferAcceptPage from './pages/portal/OfferAcceptPage.jsx'
import OnboardingUploadPage from './pages/portal/OnboardingUploadPage.jsx'
import AssessmentDetailPage from './pages/round2/AssessmentDetailPage.jsx'
import AssessmentLibraryPage from './pages/round2/AssessmentLibraryPage.jsx'
import MyRound2Page from './pages/round2/MyRound2Page.jsx'
import Round2HomePage from './pages/round2/Round2HomePage.jsx'
import Round2Layout from './pages/round2/Round2Layout.jsx'
import Round2ListPage from './pages/round2/Round2ListPage.jsx'
import Round2ReportPage from './pages/round2/Round2ReportPage.jsx'
import Round2TaskPage from './pages/round2/Round2TaskPage.jsx'
import AvailabilityPage from './pages/interviews/AvailabilityPage.jsx'
import InterviewCalendarPage from './pages/interviews/InterviewCalendarPage.jsx'
import ScorecardPage from './pages/interviews/ScorecardPage.jsx'
import AIInterviewPage from './pages/portal/AIInterviewPage.jsx'
import MyInterviewsPage from './pages/portal/MyInterviewsPage.jsx'
import SlotPickerPage from './pages/portal/SlotPickerPage.jsx'
import AttemptListPage from './pages/aptitude/AttemptListPage.jsx'
import AttemptReportPage from './pages/aptitude/AttemptReportPage.jsx'
import QuestionBankPage from './pages/aptitude/QuestionBankPage.jsx'
import TestBuilderPage from './pages/aptitude/TestBuilderPage.jsx'
import TestListPage from './pages/aptitude/TestListPage.jsx'
import TestPrecheckPage from './pages/tests/TestPrecheckPage.jsx'
import TestRunPage from './pages/tests/TestRunPage.jsx'
import CandidateListPage from './pages/candidates/CandidateListPage.jsx'
import CandidateProfilePage from './pages/candidates/CandidateProfilePage.jsx'
import ComparePage from './pages/candidates/ComparePage.jsx'
import CvFlagsPage from './pages/candidates/CvFlagsPage.jsx'
import ShortlistBoardPage from './pages/candidates/ShortlistBoardPage.jsx'
import TalentPoolPage from './pages/candidates/TalentPoolPage.jsx'
import CareerPage from './pages/careers/CareerPage.jsx'
import PublicJobPage from './pages/careers/PublicJobPage.jsx'
import BulkUploadPage from './pages/jobs/BulkUploadPage.jsx'
import JobApprovalsPage from './pages/jobs/JobApprovalsPage.jsx'
import JobDetailPage from './pages/jobs/JobDetailPage.jsx'
import JobFormPage from './pages/jobs/JobFormPage.jsx'
import JobListPage from './pages/jobs/JobListPage.jsx'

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
        <Route path="/careers/:company" element={<CareerPage />} />
        <Route path="/careers/:company/jobs/:slug" element={<PublicJobPage />} />
        <Route path="/careers/:company/jobs/:slug/apply" element={<ApplyPage />} />
      </Route>

      {/* candidate test link: the invite token is the credential (no login) */}
      <Route path="/portal/tests/:token" element={<TestLayout />}>
        <Route index element={<TestPrecheckPage />} />
        <Route path="run" element={<TestRunPage />} />
      </Route>

      <Route path="/app" element={<RequirePortal portal="staff"><AppLayout /></RequirePortal>}>
        <Route index element={<AppHomePage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route element={<RequirePermission anyOf="jobs.read" />}>
          <Route path="jobs" element={<JobListPage />} />
          <Route path="jobs/:id" element={<JobDetailPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="jobs.create" />}>
          <Route path="jobs/new" element={<JobFormPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="jobs.update" />}>
          <Route path="jobs/:id/edit" element={<JobFormPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="jobs.approve" />}>
          <Route path="jobs/approvals" element={<JobApprovalsPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="candidates.create" />}>
          <Route path="jobs/:id/bulk-upload" element={<BulkUploadPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="candidates.read" />}>
          <Route path="candidates" element={<CandidateListPage />} />
          <Route path="candidates/compare" element={<ComparePage />} />
          <Route path="candidates/:id" element={<CandidateProfilePage />} />
          <Route path="talent-pool" element={<TalentPoolPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="candidates.update" />}>
          <Route path="jobs/:id/board" element={<ShortlistBoardPage />} />
          <Route path="chat/handovers" element={<HandoverQueuePage />} />
        </Route>
        <Route element={<RequirePermission anyOf="screening.override" />}>
          <Route path="cv-flags" element={<CvFlagsPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="aptitude.read" />}>
          <Route path="aptitude/questions" element={<QuestionBankPage />} />
          <Route path="aptitude/tests" element={<TestListPage />} />
          <Route path="aptitude/tests/:id" element={<TestBuilderPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="aptitude.create" />}>
          <Route path="aptitude/tests/new" element={<TestBuilderPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="proctoring.read" />}>
          <Route path="aptitude/attempts" element={<AttemptListPage />} />
          <Route path="aptitude/attempts/:id" element={<AttemptReportPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="proctoring.review" />}>
          <Route path="proctoring/review" element={<AttemptListPage queue />} />
        </Route>
        <Route element={<RequirePermission anyOf="interviews.read" />}>
          <Route path="interviews" element={<InterviewCalendarPage />} />
          <Route path="interviews/:id/scorecard" element={<ScorecardPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="interviews.update" />}>
          <Route path="interviews/availability" element={<AvailabilityPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="aptitude.read" />}>
          <Route path="assessments" element={<AssessmentLibraryPage />} />
          <Route path="assessments/:id" element={<AssessmentDetailPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="interviews.read" />}>
          <Route path="round2" element={<Round2ListPage />} />
          <Route path="round2/:id/report" element={<Round2ReportPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="interviews.approve" />}>
          <Route path="hr-interview/:applicationId" element={<HRInterviewPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="offers.read" />}>
          <Route path="offers" element={<OfferListPage />} />
          <Route path="offers/:id" element={<OfferEditorPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="offers.create" />}>
          <Route path="offers/new" element={<OfferEditorPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="onboarding.read" />}>
          <Route path="onboarding" element={<JoiningsPage />} />
          <Route path="onboarding/:applicationId" element={<OnboardingPage />} />
        </Route>
        <Route element={<RequirePermission anyOf="reports.read" />}>
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="dashboard/me" element={<DashboardPage mine />} />
          <Route path="dashboard/funnel" element={<LiveFunnelPage />} />
          <Route path="reports" element={<ReportsIndexPage />} />
          <Route path="reports/:name" element={<ReportPage />} />
        </Route>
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
        <Route index element={<ClientHomePage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="candidates" element={<ClientCandidatesPage />} />
        <Route path="offers" element={<ClientOffersPage />} />
        <Route path="job-requests" element={<ClientJobRequestsPage />} />
      </Route>

      <Route path="/portal" element={<RequirePortal portal="candidate"><PortalLayout notificationsLink="/portal/notifications" /></RequirePortal>}>
        <Route index element={<PortalHomePage portal="candidate" />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="interviews" element={<MyInterviewsPage />} />
        <Route path="interviews/:id/slots" element={<SlotPickerPage />} />
        <Route path="ai-interview/:id" element={<AIInterviewPage />} />
        <Route path="round2" element={<MyRound2Page />} />
        <Route path="offers" element={<MyOffersPage />} />
        <Route path="offers/:id" element={<OfferAcceptPage />} />
        <Route path="onboarding" element={<OnboardingUploadPage />} />
        <Route path="round2/:id" element={<Round2Layout />}>
          <Route index element={<Round2HomePage />} />
          <Route path="code/:task" element={<Round2TaskPage />} />
          <Route path="debug/:task" element={<Round2TaskPage />} />
          <Route path="problem/:task" element={<Round2TaskPage />} />
          <Route path="project/:task" element={<Round2TaskPage />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}
