"""Access profiles, explicit grants, the legacy role mapping and effective-dated job roles."""
import importlib
from datetime import date, timedelta

from django.test import TestCase

from apps.accounts.capabilities import LEGACY_ROLE_ACCESS, Capability
from apps.accounts.models import CapabilityGrant, JobRole, JobRoleAssignment
from apps.accounts.services import AccessService, AccessServiceError
from apps.core.testing import client_for, make_member, make_org, make_user

migration_0004 = importlib.import_module('apps.accounts.migrations.0004_map_legacy_roles')


class LegacyRoleMappingTests(TestCase):

    def test_frozen_migration_mapping_matches_live_mapping(self):
        live = {role: (str(p), sorted(map(str, g))) for role, (p, g) in LEGACY_ROLE_ACCESS.items()}
        frozen = {role: (p, sorted(g)) for role, (p, g) in migration_0004.MAPPING.items()}
        self.assertEqual(live, frozen)

    def test_each_legacy_role_keeps_its_access(self):
        org = make_org('legacy')
        expected = {
            'org_admin': {Capability.ORG_ADMINISTER, Capability.OHS_MANAGE, Capability.REGISTERS_VIEW},
            'hse_manager': {Capability.OHS_MANAGE, Capability.RECORDS_VIEW_ALL, Capability.TEAM_VIEW},
            'supervisor': {Capability.RECORDS_VIEW_ALL, Capability.ACTIONS_RAISE, Capability.REGISTERS_VIEW},
            'auditor': {Capability.RECORDS_VIEW_ALL, Capability.REGISTERS_VIEW, Capability.REPORT},
            'employee': {Capability.REPORT},
        }
        for role, caps in expected.items():
            user = make_user(org, role, f'{role}-legacy')
            with self.subTest(role):
                self.assertTrue(caps <= user.capabilities, user.capabilities)
        self.assertNotIn(Capability.OHS_MANAGE, make_user(org, 'supervisor', 'sup2').capabilities)
        self.assertEqual(make_user(org, 'employee', 'emp2').capabilities, {Capability.REPORT})

    def test_super_admin_holds_every_capability_without_grants(self):
        root = make_user(None, 'super_admin', 'root-legacy')
        self.assertEqual(set(root.capabilities), set(Capability.values))

    def test_inactive_member_has_no_capabilities(self):
        user = make_member(make_org('inactive'), 'hse_manager', 'ina-hse')
        user.is_active = False
        user.refresh_capabilities()
        self.assertEqual(user.capabilities, frozenset())


class GrantTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('grants-m2')
        cls.admin = make_user(cls.org, 'org_admin', 'ada-admin')
        cls.member = make_member(cls.org, 'staff', 'mo-member')

    def patch(self, data, by=None, member=None):
        member = member or self.member
        return client_for(by or self.admin).patch(f'/api/v1/team/{member.id}/', data, format='json')

    def test_profile_and_extra_grants(self):
        response = self.patch({'access_profile': 'management_observer', 'extra_capabilities': ['registers.view']})
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body['access_profile'], 'management_observer')
        self.assertEqual(body['extra_capabilities'], ['registers.view'])
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, 'auditor')  # legacy column kept in step
        self.assertTrue(self.member.has_capability(Capability.DASHBOARD_VIEW))
        self.assertTrue(self.member.has_capability(Capability.REGISTERS_VIEW))

    def test_revoking_keeps_history(self):
        self.patch({'extra_capabilities': ['registers.view']})
        self.patch({'extra_capabilities': []})
        grant = CapabilityGrant.objects.get(user=self.member, capability='registers.view')
        self.assertIsNotNone(grant.revoked_at)
        self.assertEqual(grant.revoked_by, self.admin)
        self.member.refresh_capabilities()
        self.assertFalse(self.member.has_capability(Capability.REGISTERS_VIEW))
        self.patch({'extra_capabilities': ['registers.view']})
        self.assertEqual(CapabilityGrant.objects.filter(user=self.member, capability='registers.view').count(), 2)

    def test_grants_covered_by_the_profile_are_not_stored(self):
        self.patch({'access_profile': 'hse_manager', 'extra_capabilities': ['registers.view', 'org.administer']})
        self.assertEqual(AccessService.extra_capabilities(self.member), ['org.administer'])

    def test_unknown_capability_rejected(self):
        self.assertEqual(self.patch({'extra_capabilities': ['everything']}).status_code, 400)

    def test_admin_cannot_remove_own_administration(self):
        response = self.patch({'extra_capabilities': []}, member=self.admin)
        self.assertEqual(response.status_code, 400)
        self.admin.refresh_capabilities()
        self.assertTrue(self.admin.has_capability(Capability.ORG_ADMINISTER))

    def test_member_without_org_administer_cannot_grant(self):
        hse = make_member(self.org, 'hse_manager', 'hal-hse')
        self.assertEqual(self.patch({'extra_capabilities': ['org.administer']}, by=hse).status_code, 403)

    def test_invite_with_profile(self):
        response = client_for(self.admin).post('/api/v1/team/invite/', {
            'email': 'new-observer@example.test', 'first_name': 'New', 'last_name': 'Observer',
            'access_profile': 'management_observer',
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['access_profile'], 'management_observer')

    def test_me_reports_capabilities(self):
        body = client_for(self.member).get('/api/v1/auth/me/').json()
        self.assertEqual(body['access_profile'], 'staff')
        self.assertEqual(body['capabilities'], ['incidents.report'])


class JobRoleTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('jobs')
        cls.other = make_org('jobs-other')
        cls.admin = make_user(cls.org, 'org_admin', 'jo-admin')
        cls.member = make_member(cls.org, 'staff', 'tech-member')
        cls.technician = JobRole.objects.create(organization=cls.org, name='Technician', code='technician')
        cls.management = JobRole.objects.create(organization=cls.org, name='Management', code='management')
        cls.foreign = JobRole.objects.create(organization=cls.other, name='Technician', code='technician')

    def test_job_role_is_separate_from_permissions(self):
        before = self.member.capabilities
        response = client_for(self.admin).patch(
            f'/api/v1/team/{self.member.id}/', {'job_role': str(self.management.id)}, format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['job_role']['code'], 'management')
        self.member.refresh_capabilities()
        self.assertEqual(self.member.capabilities, before)

    def test_change_is_effective_dated(self):
        start = date(2026, 1, 1)
        change = date(2026, 7, 1)
        AccessService.assign_job_role(user=self.member, job_role=self.technician, effective_from=start, assigned_by=self.admin)
        AccessService.assign_job_role(user=self.member, job_role=self.management, effective_from=change, assigned_by=self.admin)
        self.assertEqual(AccessService.job_role_on(self.member, date(2026, 3, 15)), self.technician)
        self.assertEqual(AccessService.job_role_on(self.member, change - timedelta(days=1)), self.technician)
        self.assertEqual(AccessService.job_role_on(self.member, change), self.management)
        self.assertIsNone(AccessService.job_role_on(self.member, date(2025, 12, 31)))
        self.assertEqual(JobRoleAssignment.objects.filter(user=self.member).count(), 2)

    def test_cannot_backdate_before_current_assignment(self):
        AccessService.assign_job_role(user=self.member, job_role=self.technician, effective_from=date(2026, 5, 1), assigned_by=None)
        with self.assertRaises(AccessServiceError):
            AccessService.assign_job_role(user=self.member, job_role=self.management, effective_from=date(2026, 4, 1), assigned_by=None)

    def test_other_tenants_job_role_rejected(self):
        response = client_for(self.admin).patch(
            f'/api/v1/team/{self.member.id}/', {'job_role': str(self.foreign.id)}, format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(JobRoleAssignment.objects.filter(user=self.member).exists())

    def test_job_roles_listed_per_organization(self):
        codes = {r['id'] for r in client_for(self.member).get('/api/v1/job-roles/').json()}
        self.assertEqual(codes, {str(self.technician.id), str(self.management.id)})
        self.assertEqual(
            client_for(self.member).post('/api/v1/job-roles/', {'name': 'X', 'code': 'x'}, format='json').status_code, 403,
        )
