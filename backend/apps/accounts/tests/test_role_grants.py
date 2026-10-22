"""Organization admins manage their own team but cannot mint platform-wide super admins."""
from django.test import TestCase

from apps.accounts.models import User
from apps.core.testing import client_for, make_org, make_user


class RoleGrantTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('grants')
        cls.org_admin = make_user(cls.org, 'org_admin', 'olga-grant')
        cls.member = make_user(cls.org, 'employee', 'emil-grant')

    def invite(self, client, role):
        return client.post('/api/v1/team/invite/', {
            'email': f'new-{role}@example.test', 'first_name': 'New', 'last_name': 'Member', 'role': role,
        }, format='json')

    def test_org_admin_cannot_invite_super_admin(self):
        response = self.invite(client_for(self.org_admin), 'super_admin')
        self.assertEqual(response.status_code, 400)
        self.assertIn('role', response.json())
        self.assertFalse(User.objects.filter(email='new-super_admin@example.test').exists())

    def test_org_admin_cannot_promote_member_to_super_admin(self):
        response = client_for(self.org_admin).patch(
            f'/api/v1/team/{self.member.id}/', {'role': 'super_admin'}, format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, 'employee')

    def test_org_admin_can_still_assign_organization_roles(self):
        self.assertEqual(self.invite(client_for(self.org_admin), 'hse_manager').status_code, 201)
        response = client_for(self.org_admin).patch(
            f'/api/v1/team/{self.member.id}/', {'role': 'supervisor'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, 'supervisor')

    def test_non_admin_cannot_change_roles(self):
        response = client_for(self.member).patch(
            f'/api/v1/team/{self.member.id}/', {'role': 'org_admin'}, format='json',
        )
        self.assertEqual(response.status_code, 403)
