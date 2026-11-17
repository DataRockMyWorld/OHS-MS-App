import { lazy, Suspense } from 'react';
import { createBrowserRouter, Navigate } from 'react-router-dom';
import AppShell from '@/components/layout/AppShell';
import RequireAuth from '@/components/auth/RequireAuth';
import RequireCapability from '@/components/auth/RequireCapability';
import LoginPage from '@/features/auth/pages/LoginPage';
import RouteError from '@/components/layout/RouteError';
// Reporting a PI must keep working when the connection drops mid-report, so
// these pages ship in the main bundle instead of being fetched on demand.
import PIListPage from '@/features/observations/pages/PIListPage';
import ReportPIPage from '@/features/observations/pages/ReportPIPage';
import PIDetailPage from '@/features/observations/pages/PIDetailPage';
const TeamPage = lazy(() => import('@/features/accounts/pages/TeamPage'));
const ProfilePage = lazy(() => import('@/features/accounts/pages/ProfilePage'));
const ReportsPage = lazy(() => import('@/features/reports/pages/ReportsPage'));
const HiraPage = lazy(() => import('@/features/hira/pages/HiraPage'));
const HazardPage = lazy(() => import('@/features/hira/pages/HazardPage'));
const IncidentListPage = lazy(() => import('@/features/incidents/pages/IncidentListPage'));
const ReportIncidentPage = lazy(() => import('@/features/incidents/pages/ReportIncidentPage'));
const IncidentDetailPage = lazy(() => import('@/features/incidents/pages/IncidentDetailPage'));
const StandardPage = lazy(() => import('@/features/standard/pages/StandardPage'));
const InvestigationListPage = lazy(() => import('@/features/investigations/pages/InvestigationListPage'));
const OpenInvestigationPage = lazy(() => import('@/features/investigations/pages/OpenInvestigationPage'));
const InvestigationDetailPage = lazy(() => import('@/features/investigations/pages/InvestigationDetailPage'));
const CAListPage = lazy(() => import('@/features/corrective_actions/pages/CAListPage'));
const OpenCAPage = lazy(() => import('@/features/corrective_actions/pages/OpenCAPage'));
const CADetailPage = lazy(() => import('@/features/corrective_actions/pages/CADetailPage'));
const HomePage = lazy(() => import('@/features/dashboard/pages/HomePage'));
const ObjectiveListPage = lazy(() => import('@/features/objectives/pages/ObjectiveListPage'));
const ObjectiveDetailPage = lazy(() => import('@/features/objectives/pages/ObjectiveDetailPage'));
const CreateObjectivePage = lazy(() => import('@/features/objectives/pages/CreateObjectivePage'));
const LeagueTablePage = lazy(() => import('@/features/objectives/pages/LeagueTablePage'));
const ContextPage = lazy(() => import('@/features/context/pages/ContextPage'));
const ContextEntryPage = lazy(() => import('@/features/context/pages/EntryPage'));
const ContextRisksPage = lazy(() => import('@/features/context/pages/RisksPage'));
const ContextImportPage = lazy(() => import('@/features/context/pages/ImportPage'));
const AuditListPage = lazy(() => import('@/features/audits/pages/AuditListPage'));
const CreateAuditPage = lazy(() => import('@/features/audits/pages/CreateAuditPage'));
const AuditDetailPage = lazy(() => import('@/features/audits/pages/AuditDetailPage'));
const AnonymousReportPage = lazy(() => import('@/pages/AnonymousReportPage'));
const LegalPage = lazy(() => import('@/features/legal/pages/LegalPage'));
const LegalRequirementPage = lazy(() => import('@/features/legal/pages/RequirementPage'));
const LegalRecordPage = lazy(() => import('@/features/legal/pages/RecordPage'));
const HazardIssueListPage = lazy(() => import('@/features/observations/pages/IssueListPage'));
const HazardIssueDetailPage = lazy(() => import('@/features/observations/pages/IssueDetailPage'));
const LeaguePage = lazy(() => import('@/features/observations/pages/LeaguePage'));
const PITargetsPage = lazy(() => import('@/features/observations/pages/PITargetsPage'));
const DocumentLibraryPage = lazy(() => import('@/features/documents/pages/LibraryPage'));
const DocumentRegisterPage = lazy(() => import('@/features/documents/pages/RegisterPage'));
const NewDocumentPage = lazy(() => import('@/features/documents/pages/NewDocumentPage'));
const DocumentDetailPage = lazy(() => import('@/features/documents/pages/DocumentDetailPage'));
const ChangeRequestsPage = lazy(() => import('@/features/documents/pages/ChangeRequestsPage'));
const RecordsPage = lazy(() => import('@/features/documents/pages/RecordsPage'));
const RetentionPage = lazy(() => import('@/features/documents/pages/RetentionPage'));
const MonthlyReportsPage = lazy(() => import('@/features/monthly_reports/pages/MonthlyReportsPage'));
const MonthlyReportPage = lazy(() => import('@/features/monthly_reports/pages/MonthlyReportPage'));
const TrainingMatrixPage = lazy(() => import('@/features/training/pages/MatrixPage'));
const TrainingWorkerPage = lazy(() => import('@/features/training/pages/WorkerPage'));
const TrainingSessionsPage = lazy(() => import('@/features/training/pages/SessionsPage'));
const TrainingSessionPage = lazy(() => import('@/features/training/pages/SessionPage'));
const TrainingRequirementsPage = lazy(() => import('@/features/training/pages/RequirementsPage'));

export const router = createBrowserRouter([
  // ── Public routes ────────────────────────────────────────────────────────
  {
    path: '/login',
    element: <LoginPage />,
  },
  {
    path: '/report/:orgSlug',
    element: <Suspense fallback={null}><AnonymousReportPage /></Suspense>,
  },

  // ── Protected routes ─────────────────────────────────────────────────────
  {
    path: '/',
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    errorElement: <RouteError />,
    children: [
      {
        index: true,
        element: <Navigate to="/dashboard" replace />,
      },
      {
        path: 'dashboard',
        element: <HomePage />,
      },
      {
        path: 'potential-incidents',
        element: <PIListPage />,
      },
      {
        path: 'potential-incidents/new',
        element: <RequireCapability capability="incidents.report"><ReportPIPage /></RequireCapability>,
      },
      {
        path: 'potential-incidents/:id',
        element: <PIDetailPage />,
      },
      {
        path: 'issues',
        element: <RequireCapability capability="records.view_all"><HazardIssueListPage /></RequireCapability>,
      },
      {
        path: 'issues/:id',
        element: <RequireCapability capability="records.view_all"><HazardIssueDetailPage /></RequireCapability>,
      },
      {
        path: 'pi-league',
        element: <LeaguePage />,
      },
      {
        path: 'pi-targets',
        element: <RequireCapability capability="ohs.manage"><PITargetsPage /></RequireCapability>,
      },
      {
        path: 'incidents',
        element: <IncidentListPage />,
      },
      {
        path: 'incidents/new',
        element: <RequireCapability capability="incidents.report"><ReportIncidentPage /></RequireCapability>,
      },
      {
        path: 'incidents/:id',
        element: <IncidentDetailPage />,
      },
      {
        path: 'investigations',
        element: <InvestigationListPage />,
      },
      {
        path: 'investigations/new',
        element: <RequireCapability capability="investigations.contribute"><OpenInvestigationPage /></RequireCapability>,
      },
      {
        path: 'investigations/:id',
        element: <InvestigationDetailPage />,
      },
      {
        path: 'corrective-actions',
        element: <CAListPage />,
      },
      {
        path: 'corrective-actions/new',
        element: <RequireCapability capability="actions.raise"><OpenCAPage /></RequireCapability>,
      },
      {
        path: 'corrective-actions/:id',
        element: <CADetailPage />,
      },
      {
        path: 'context',
        element: <RequireCapability capability="registers.view"><ContextPage /></RequireCapability>,
      },
      ...(['issues', 'parties', 'risks'] as const).flatMap((register) => [
        {
          path: `context/${register}/new`,
          element: <RequireCapability capability="ohs.manage"><ContextEntryPage key={`${register}-new`} register={register} /></RequireCapability>,
        },
        {
          path: `context/${register}/:id`,
          element: <RequireCapability capability="registers.view"><ContextEntryPage key={register} register={register} /></RequireCapability>,
        },
      ]),
      {
        path: 'context/risks',
        element: <RequireCapability capability="registers.view"><ContextRisksPage /></RequireCapability>,
      },
      {
        path: 'context/import',
        element: <RequireCapability capability="ohs.manage"><ContextImportPage /></RequireCapability>,
      },
      {
        path: 'objectives',
        element: <RequireCapability capability="registers.view"><ObjectiveListPage /></RequireCapability>,
      },
      {
        path: 'objectives/new',
        element: <RequireCapability capability="ohs.manage"><CreateObjectivePage /></RequireCapability>,
      },
      {
        path: 'objectives/league-table',
        element: <LeagueTablePage />,
      },
      {
        path: 'objectives/:id',
        element: <RequireCapability capability="registers.view"><ObjectiveDetailPage /></RequireCapability>,
      },
      {
        path: 'standard',
        element: <StandardPage />,
      },
      {
        path: 'standard/:clauseId',
        element: <StandardPage />,
      },
      {
        path: 'team',
        element: <RequireCapability capability="team.view"><TeamPage /></RequireCapability>,
      },
      {
        path: 'profile',
        element: <ProfilePage />,
      },
      {
        path: 'reports',
        element: <RequireCapability capability="reports.view"><ReportsPage /></RequireCapability>,
      },
      {
        path: 'hira',
        element: <RequireCapability capability="registers.view"><HiraPage /></RequireCapability>,
      },
      {
        path: 'hira/hazards/new',
        element: <RequireCapability capability="ohs.manage"><HazardPage key="new" /></RequireCapability>,
      },
      {
        path: 'hira/hazards/:id',
        element: <RequireCapability capability="registers.view"><HazardPage key="existing" /></RequireCapability>,
      },
      // Old HIRA links
      { path: 'risk-assessments/*', element: <Navigate to="/hira" replace /> },
      {
        path: 'audits',
        element: <RequireCapability capability="registers.view"><AuditListPage /></RequireCapability>,
      },
      {
        path: 'audits/new',
        element: <RequireCapability capability="ohs.manage"><CreateAuditPage /></RequireCapability>,
      },
      {
        path: 'audits/:id',
        element: <RequireCapability capability="registers.view"><AuditDetailPage /></RequireCapability>,
      },
      {
        path: 'legal',
        element: <RequireCapability capability="registers.view"><LegalPage /></RequireCapability>,
      },
      {
        path: 'legal/new',
        element: <RequireCapability capability="ohs.manage"><LegalRequirementPage /></RequireCapability>,
      },
      {
        path: 'legal/sources/new',
        element: <RequireCapability capability="ohs.manage"><LegalRecordPage key="sources-new" table="sources" /></RequireCapability>,
      },
      {
        path: 'legal/sources/:id',
        element: <RequireCapability capability="registers.view"><LegalRecordPage key="sources" table="sources" /></RequireCapability>,
      },
      {
        path: 'legal/renewals/new',
        element: <RequireCapability capability="ohs.manage"><LegalRecordPage key="renewals-new" table="renewals" /></RequireCapability>,
      },
      {
        path: 'legal/renewals/:id',
        element: <RequireCapability capability="registers.view"><LegalRecordPage key="renewals" table="renewals" /></RequireCapability>,
      },
      {
        path: 'legal/decisions/new',
        element: <RequireCapability capability="ohs.manage"><LegalRecordPage key="decisions-new" table="decisions" /></RequireCapability>,
      },
      {
        path: 'legal/decisions/:id',
        element: <RequireCapability capability="registers.view"><LegalRecordPage key="decisions" table="decisions" /></RequireCapability>,
      },
      {
        path: 'legal/:id',
        element: <RequireCapability capability="registers.view"><LegalRequirementPage /></RequireCapability>,
      },
      {
        path: 'training',
        element: <TrainingMatrixPage />,
      },
      {
        path: 'training/me',
        element: <TrainingWorkerPage />,
      },
      {
        path: 'training/workers/:userId',
        element: <RequireCapability capability={['team.view', 'training.maintain']}><TrainingWorkerPage /></RequireCapability>,
      },
      {
        path: 'training/sessions',
        element: <RequireCapability capability={['team.view', 'training.maintain']}><TrainingSessionsPage /></RequireCapability>,
      },
      {
        path: 'training/sessions/:id',
        element: <RequireCapability capability={['team.view', 'training.maintain']}><TrainingSessionPage /></RequireCapability>,
      },
      {
        path: 'training/requirements',
        element: <RequireCapability capability={['team.view', 'training.maintain']}><TrainingRequirementsPage /></RequireCapability>,
      },
      {
        path: 'monthly-reports',
        element: <RequireCapability capability="reports.view"><MonthlyReportsPage /></RequireCapability>,
      },
      {
        path: 'monthly-reports/:month',
        element: <RequireCapability capability="reports.view"><MonthlyReportPage /></RequireCapability>,
      },
      {
        path: 'documents',
        element: <DocumentLibraryPage />,
      },
      {
        path: 'documents/register',
        element: <RequireCapability capability={['registers.view', 'documents.maintain']}><DocumentRegisterPage /></RequireCapability>,
      },
      {
        path: 'documents/new',
        element: <RequireCapability capability="documents.maintain"><NewDocumentPage /></RequireCapability>,
      },
      {
        path: 'documents/change-requests',
        element: <ChangeRequestsPage />,
      },
      {
        path: 'documents/records',
        element: <RequireCapability capability="records.view_all"><RecordsPage /></RequireCapability>,
      },
      {
        path: 'documents/retention',
        element: <RequireCapability capability={['registers.view', 'documents.maintain']}><RetentionPage /></RequireCapability>,
      },
      {
        path: 'documents/:id',
        element: <DocumentDetailPage />,
      },
    ],
  },

  // ── Catch-all 404 ─────────────────────────────────────────────────────────
  {
    path: '*',
    element: <Navigate to="/dashboard" replace />,
  },
]);
