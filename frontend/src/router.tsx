import { createBrowserRouter, Navigate } from 'react-router-dom';
import AppShell from '@/components/layout/AppShell';
import RequireAuth from '@/components/auth/RequireAuth';
import RequireCapability from '@/components/auth/RequireCapability';
import LoginPage from '@/features/auth/pages/LoginPage';
import TeamPage from '@/features/accounts/pages/TeamPage';
import ProfilePage from '@/features/accounts/pages/ProfilePage';
import ReportsPage from '@/features/reports/pages/ReportsPage';
import RiskAssessmentListPage from '@/features/risk_assessments/pages/RiskAssessmentListPage';
import CreateRiskAssessmentPage from '@/features/risk_assessments/pages/CreateRiskAssessmentPage';
import RiskAssessmentDetailPage from '@/features/risk_assessments/pages/RiskAssessmentDetailPage';
import IncidentListPage from '@/features/incidents/pages/IncidentListPage';
import ReportIncidentPage from '@/features/incidents/pages/ReportIncidentPage';
import IncidentDetailPage from '@/features/incidents/pages/IncidentDetailPage';
import StandardPage from '@/features/standard/pages/StandardPage';
import InvestigationListPage from '@/features/investigations/pages/InvestigationListPage';
import OpenInvestigationPage from '@/features/investigations/pages/OpenInvestigationPage';
import InvestigationDetailPage from '@/features/investigations/pages/InvestigationDetailPage';
import CAListPage from '@/features/corrective_actions/pages/CAListPage';
import OpenCAPage from '@/features/corrective_actions/pages/OpenCAPage';
import CADetailPage from '@/features/corrective_actions/pages/CADetailPage';
import HomePage from '@/features/dashboard/pages/HomePage';
import ObjectiveListPage from '@/features/objectives/pages/ObjectiveListPage';
import ObjectiveDetailPage from '@/features/objectives/pages/ObjectiveDetailPage';
import CreateObjectivePage from '@/features/objectives/pages/CreateObjectivePage';
import LeagueTablePage from '@/features/objectives/pages/LeagueTablePage';
import ContextRegisterPage from '@/features/context/pages/ContextRegisterPage';
import CreateIssuePage from '@/features/context/pages/CreateIssuePage';
import IssueDetailPage from '@/features/context/pages/IssueDetailPage';
import CreateInterestedPartyPage from '@/features/context/pages/CreateInterestedPartyPage';
import InterestedPartyDetailPage from '@/features/context/pages/InterestedPartyDetailPage';
import CreateRiskOpportunityPage from '@/features/context/pages/CreateRiskOpportunityPage';
import RiskOpportunityDetailPage from '@/features/context/pages/RiskOpportunityDetailPage';
import AuditListPage from '@/features/audits/pages/AuditListPage';
import CreateAuditPage from '@/features/audits/pages/CreateAuditPage';
import AuditDetailPage from '@/features/audits/pages/AuditDetailPage';
import AnonymousReportPage from '@/pages/AnonymousReportPage';
import LegalRegisterPage from '@/features/legal/pages/LegalRegisterPage';
import CreateLegalRequirementPage from '@/features/legal/pages/CreateLegalRequirementPage';
import LegalRequirementDetailPage from '@/features/legal/pages/LegalRequirementDetailPage';

export const router = createBrowserRouter([
  // ── Public routes ────────────────────────────────────────────────────────
  {
    path: '/login',
    element: <LoginPage />,
  },
  {
    path: '/report/:orgSlug',
    element: <AnonymousReportPage />,
  },

  // ── Protected routes ─────────────────────────────────────────────────────
  {
    path: '/',
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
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
        element: <RequireCapability capability="registers.view"><ContextRegisterPage /></RequireCapability>,
      },
      {
        path: 'context/issues/new',
        element: <RequireCapability capability="ohs.manage"><CreateIssuePage /></RequireCapability>,
      },
      {
        path: 'context/issues/:id',
        element: <RequireCapability capability="registers.view"><IssueDetailPage /></RequireCapability>,
      },
      {
        path: 'context/interested-parties/new',
        element: <RequireCapability capability="ohs.manage"><CreateInterestedPartyPage /></RequireCapability>,
      },
      {
        path: 'context/interested-parties/:id',
        element: <RequireCapability capability="registers.view"><InterestedPartyDetailPage /></RequireCapability>,
      },
      {
        path: 'context/risks-and-opportunities/new',
        element: <RequireCapability capability="ohs.manage"><CreateRiskOpportunityPage /></RequireCapability>,
      },
      {
        path: 'context/risks-and-opportunities/:id',
        element: <RequireCapability capability="registers.view"><RiskOpportunityDetailPage /></RequireCapability>,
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
        path: 'risk-assessments',
        element: <RequireCapability capability="registers.view"><RiskAssessmentListPage /></RequireCapability>,
      },
      {
        path: 'risk-assessments/new',
        element: <RequireCapability capability="ohs.manage"><CreateRiskAssessmentPage /></RequireCapability>,
      },
      {
        path: 'risk-assessments/:id',
        element: <RequireCapability capability="registers.view"><RiskAssessmentDetailPage /></RequireCapability>,
      },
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
        element: <RequireCapability capability="registers.view"><LegalRegisterPage /></RequireCapability>,
      },
      {
        path: 'legal/new',
        element: <RequireCapability capability="ohs.manage"><CreateLegalRequirementPage /></RequireCapability>,
      },
      {
        path: 'legal/:id',
        element: <RequireCapability capability="registers.view"><LegalRequirementDetailPage /></RequireCapability>,
      },
    ],
  },

  // ── Catch-all 404 ─────────────────────────────────────────────────────────
  {
    path: '*',
    element: <Navigate to="/dashboard" replace />,
  },
]);
