"""Invitation-only access: set-password links for invites and forgotten passwords (milestone 17)."""
import re

from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import JobRole, JobRoleAssignment, User
from apps.core.testing import client_for, make_member, make_org
from apps.training.services import EmployeeService

LINK = re.compile(r'/set-password/([^/\s]+)/([^/\s]+)')


@override_settings(FRONTEND_URL='https://ohs.example.test')
class InviteTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('invite-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-inv')
        cls.role = JobRole.objects.create(organization=cls.org, name='Technician', code='technician')
        cls.employee = EmployeeService.save(organization_id=cls.org.id, by=cls.hse,
                                            data={'name': 'Kofi Mensah Synthetic', 'job_role': cls.role})

    def invite(self, email='kofi@example.test', by=None):
        return client_for(by or self.hse).post(f'/api/v1/training/employees/{self.employee.id}/invite/',
                                               {'email': email}, format='json')

    def link(self, message):
        return LINK.search(message.body).groups()

    def test_hse_invites_employee_who_sets_password_and_signs_in(self):
        response = self.invite('Kofi@Example.test')
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body['email_sent'])
        self.assertEqual(body['employee']['login'], 'invited')
        user = User.objects.get(email='kofi@example.test')
        self.assertFalse(user.has_usable_password())
        self.assertEqual((user.access_profile, user.first_name, user.last_name), ('staff', 'Kofi', 'Mensah Synthetic'))
        self.assertTrue(JobRoleAssignment.objects.filter(user=user, job_role=self.role, effective_to=None).exists())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('invited', mail.outbox[0].subject)
        self.assertIn('https://ohs.example.test/set-password/', mail.outbox[0].body)

        uid, token = self.link(mail.outbox[0])
        anonymous = APIClient()
        self.assertEqual(anonymous.get(f'/api/v1/auth/set-password/{uid}/{token}/').json()['email'], 'kofi@example.test')
        weak = anonymous.post(f'/api/v1/auth/set-password/{uid}/{token}/', {'password': '123'}, format='json')
        self.assertEqual(weak.status_code, 400)
        ok = anonymous.post(f'/api/v1/auth/set-password/{uid}/{token}/', {'password': 'Forecourt-Safe-2027'}, format='json')
        self.assertEqual(ok.status_code, 200, ok.content)
        # The link works once.
        again = anonymous.post(f'/api/v1/auth/set-password/{uid}/{token}/', {'password': 'Another-Pass-2027'}, format='json')
        self.assertEqual(again.status_code, 400)
        login = anonymous.post('/api/v1/auth/token/', {'email': 'kofi@example.test', 'password': 'Forecourt-Safe-2027'},
                               format='json')
        self.assertEqual(login.status_code, 200, login.content)
        me = client_for(User.objects.get(email='kofi@example.test')).get('/api/v1/training/me/').json()
        self.assertEqual(me['employee']['employee_id'], 'E001')

    def test_resend_and_duplicates(self):
        self.invite()
        self.assertEqual(self.invite().status_code, 400)  # already has a login
        resend = client_for(self.hse).post(f'/api/v1/training/employees/{self.employee.id}/resend/')
        self.assertEqual(resend.status_code, 200)
        self.assertEqual(len(mail.outbox), 2)
        other = EmployeeService.save(organization_id=self.org.id, by=self.hse, data={'name': 'Esi Synthetic'})
        clash = client_for(self.hse).post(f'/api/v1/training/employees/{other.id}/invite/',
                                          {'email': 'KOFI@example.test'}, format='json')
        self.assertEqual(clash.status_code, 400)
        self.assertIn('already exists', clash.json()['detail'])

    def test_expired_or_tampered_links_are_refused(self):
        self.invite()
        uid, token = self.link(mail.outbox[0])
        self.assertEqual(APIClient().get(f'/api/v1/auth/set-password/{uid}/{token[:-2]}xx/').status_code, 400)
        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            self.assertEqual(APIClient().get(f'/api/v1/auth/set-password/{uid}/{token}/').status_code, 400)

    def test_forgot_password_reveals_nothing(self):
        anonymous = APIClient()
        unknown = anonymous.post('/api/v1/auth/forgot-password/', {'email': 'nobody@example.test'}, format='json')
        known = anonymous.post('/api/v1/auth/forgot-password/', {'email': self.hse.email}, format='json')
        self.assertEqual((unknown.status_code, known.status_code), (200, 200))
        self.assertEqual(unknown.json(), known.json())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('new password', mail.outbox[0].subject)

    def test_team_invite_sends_a_link_not_a_password(self):
        admin = make_member(self.org, 'hse_manager', 'olga-inv', extra=['org.administer'])
        response = client_for(admin).post('/api/v1/team/invite/', {
            'email': 'new-member@example.test', 'first_name': 'New', 'last_name': 'Member'}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertNotIn('temp_password', response.json())
        self.assertIn('/set-password/', response.json()['invite_link'])
        self.assertFalse(User.objects.get(email='new-member@example.test').has_usable_password())
