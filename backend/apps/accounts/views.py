from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework import status
from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core.models import Department
from apps.core.permissions import HasCapability
from .capabilities import Capability, LEGACY_ROLE_ACCESS
from .models import JobRole, User, Notification
from .invites import InviteError, create_invited_user, forgot_password, send_link, set_password_from_link, user_for_link
from .services import AccessService, AccessServiceError
from .serializers import (
    JobRoleSerializer,
    UserMeSerializer,
    UserMinimalSerializer,
    UserDetailSerializer,
    UserInviteSerializer,
    UserUpdateSerializer,
    DepartmentSerializer,
    NotificationSerializer,
)


# ── Current-user views ────────────────────────────────────────────────────────

class MeView(APIView):
    """Return or update the currently authenticated user's profile."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserMeSerializer(request.user, context={'request': request})
        return Response(serializer.data)

    def patch(self, request):
        user = request.user
        allowed_fields = {'first_name', 'last_name', 'job_title', 'phone', 'department'}
        data = {k: v for k, v in request.data.items() if k in allowed_fields}
        serializer = UserUpdateSerializer(user, data=data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserMeSerializer(user, context={'request': request}).data)


class ChangePasswordView(APIView):
    """Allow the authenticated user to change their own password."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        current_password = request.data.get('current_password', '')
        new_password = request.data.get('new_password', '')

        if not request.user.check_password(current_password):
            return Response(
                {'current_password': ['Incorrect password.']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(new_password) < 8:
            return Response(
                {'new_password': ['Password must be at least 8 characters.']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        request.user.set_password(new_password)
        request.user.save(update_fields=['password'])
        return Response({'detail': 'Password changed successfully.'})


class SetPasswordView(APIView):
    """
    GET  /auth/set-password/<uid>/<token>/   is the link still valid?
    POST /auth/set-password/<uid>/<token>/   {password}: set it (invitation or forgotten password)
    """
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password_link'

    def get_throttles(self):
        # Only setting a password is limited: the link check runs on every page load and reveals nothing.
        return super().get_throttles() if self.request.method == 'POST' else []

    def get(self, request, uidb64, token):
        user = user_for_link(uidb64, token)
        if user is None:
            return Response({'detail': 'This link has expired or has already been used. Ask for a new one.'},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response({'email': user.email, 'first_name': user.first_name, 'first_login': user.last_login is None})

    def post(self, request, uidb64, token):
        try:
            user = set_password_from_link(uidb64, token, str(request.data.get('password', '')))
        except InviteError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'detail': 'Password set. Sign in with your email and new password.', 'email': user.email})


class ForgotPasswordView(APIView):
    """POST /auth/forgot-password/ {email}: always the same answer, so it never reveals who has an account."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password_link'

    def post(self, request):
        forgot_password(str(request.data.get('email', '')))
        return Response({'detail': 'If that email has an account, a link to set a new password is on its way.'})


# ── Org user management ───────────────────────────────────────────────────────

class OrgUsersView(ListAPIView):
    """List all active users in the requesting user's organization."""
    permission_classes = [IsAuthenticated]
    serializer_class = UserMinimalSerializer
    pagination_class = None  # Return plain array — picker needs all users at once

    def get_queryset(self):
        user = self.request.user
        if not user.organization_id:
            return User.objects.none()
        return User.objects.filter(
            organization_id=user.organization_id,
            is_active=True,
        ).order_by('first_name', 'last_name')


ACCESS_KEYS = ('access_profile', 'extra_capabilities', 'job_role', 'job_role_effective_from')


def apply_access_changes(member: User, data: dict, changed_by: User, *, legacy_role: str | None = None):
    """
    Apply access-profile, grant and job-role changes from validated team data.
    A legacy ``role`` (older clients) is mapped onto the equivalent profile and grants.
    """
    if 'access_profile' in data or 'extra_capabilities' in data:
        profile = data.get('access_profile', member.access_profile)
        extras = data.get('extra_capabilities', AccessService.extra_capabilities(member))
        if (
            member.pk == changed_by.pk
            and changed_by.has_capability(Capability.ORG_ADMINISTER)
            and Capability.ORG_ADMINISTER not in extras
            and member.role != 'super_admin'
        ):
            raise ValidationError({'extra_capabilities': ['You cannot remove your own administration permission.']})
        AccessService.set_access(user=member, profile=profile, extra_capabilities=extras, changed_by=changed_by)
    elif legacy_role is not None:
        profile, grants = LEGACY_ROLE_ACCESS[legacy_role]
        AccessService.set_access(user=member, profile=profile, extra_capabilities=grants, changed_by=changed_by)
        if member.role != legacy_role:
            member.role = legacy_role
            member.save(update_fields=['role'])
    if 'job_role' in data:
        AccessService.assign_job_role(
            user=member, job_role=data['job_role'],
            effective_from=data.get('job_role_effective_from'), assigned_by=changed_by,
        )


class TeamMembersView(ListAPIView):
    """Full user list for the team management page (active + inactive)."""
    permission_classes = [HasCapability.of(Capability.TEAM_VIEW)]
    serializer_class = UserDetailSerializer
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        if not user.organization_id:
            return User.objects.none()
        qs = User.objects.filter(organization_id=user.organization_id)
        if not user.is_org_admin_or_above():
            qs = qs.filter(is_active=True)
        return qs.select_related('department').order_by('first_name', 'last_name')


class UserInviteView(APIView):
    """Invite (create) a new user in the same organization. ORG_ADMIN+ only."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not request.user.is_org_admin_or_above():
            raise PermissionDenied('Only organization admins can invite members.')

        serializer = UserInviteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        org_id = request.user.organization_id

        if User.objects.filter(email=data['email']).exists():
            return Response(
                {'email': ['A user with this email already exists.']},
                status=status.HTTP_400_BAD_REQUEST,
            )

        dept = None
        if data.get('department'):
            try:
                dept = Department.objects.get(id=data['department'], organization_id=org_id)
            except Department.DoesNotExist:
                pass

        access = {k: data[k] for k in ACCESS_KEYS if k in data}
        try:
            new_user = create_invited_user(
                organization_id=org_id, email=data['email'], first_name=data['first_name'],
                last_name=data['last_name'], role=data['role'], job_title=data.get('job_title', ''),
                phone=data.get('phone', ''), department=dept,
            )
            apply_access_changes(new_user, access, request.user)
        except (AccessServiceError, InviteError) as exc:
            raise ValidationError({'detail': str(exc)})
        new_user.refresh_capabilities()
        link, sent = send_link(new_user, invited_by=request.user)

        return Response(
            {**UserDetailSerializer(new_user).data, 'invite_link': link, 'email_sent': sent},
            status=status.HTTP_201_CREATED,
        )


class UserDetailView(APIView):
    """Retrieve (team.view) or update (org.administer) a single team member."""
    permission_classes = [HasCapability.of(Capability.TEAM_VIEW)]

    def _get_user(self, request, pk):
        return get_object_or_404(
            User,
            pk=pk,
            organization_id=request.user.organization_id,
        )

    def get(self, request, pk):
        member = self._get_user(request, pk)
        return Response(UserDetailSerializer(member).data)

    def patch(self, request, pk):
        if not request.user.is_org_admin_or_above():
            raise PermissionDenied('Only organization admins can edit members.')
        member = self._get_user(request, pk)
        serializer = UserUpdateSerializer(
            member, data=request.data, partial=True, context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        access = {k: serializer.validated_data.pop(k) for k in ACCESS_KEYS if k in serializer.validated_data}
        legacy_role = serializer.validated_data.pop('role', None)
        with transaction.atomic():
            serializer.save()
            try:
                apply_access_changes(member, access, request.user, legacy_role=legacy_role)
            except AccessServiceError as exc:
                raise ValidationError({'detail': str(exc)})
        member.refresh_from_db()
        return Response(UserDetailSerializer(member).data)


class UserDeactivateView(APIView):
    """Toggle a team member's active status. ORG_ADMIN+ only."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not request.user.is_org_admin_or_above():
            raise PermissionDenied('Only organization admins can deactivate members.')
        if str(request.user.pk) == str(pk):
            return Response(
                {'detail': 'You cannot deactivate your own account.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        member = get_object_or_404(
            User, pk=pk, organization_id=request.user.organization_id
        )
        member.is_active = not member.is_active
        member.save(update_fields=['is_active'])
        return Response(UserDetailSerializer(member).data)


# ── Departments ───────────────────────────────────────────────────────────────

class DepartmentListView(ListAPIView):
    """List departments for the authenticated user's organization."""
    permission_classes = [IsAuthenticated]
    serializer_class = DepartmentSerializer
    pagination_class = None

    def get_queryset(self):
        if not self.request.user.organization_id:
            return Department.objects.none()
        return Department.objects.filter(
            organization_id=self.request.user.organization_id,
            is_active=True,
        ).order_by('name')


# ── Job roles ─────────────────────────────────────────────────────────────────

class JobRoleListView(ListAPIView):
    """List the organization's job roles; org.administer may add one."""
    permission_classes = [IsAuthenticated]
    serializer_class = JobRoleSerializer
    pagination_class = None

    def get_queryset(self):
        return JobRole.objects.filter(organization_id=self.request.user.organization_id)

    def post(self, request):
        if not request.user.has_capability(Capability.ORG_ADMINISTER):
            raise PermissionDenied('Only organization admins can add job roles.')
        serializer = JobRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if JobRole.objects.filter(
            organization_id=request.user.organization_id, code=serializer.validated_data['code'],
        ).exists():
            return Response({'code': ['A job role with this code already exists.']}, status=status.HTTP_400_BAD_REQUEST)
        job_role = serializer.save(organization_id=request.user.organization_id)
        return Response(JobRoleSerializer(job_role).data, status=status.HTTP_201_CREATED)


# ── Notifications ─────────────────────────────────────────────────────────────

class NotificationListView(ListAPIView):
    """Return the 30 most recent notifications for the current user."""
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer
    pagination_class = None

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)[:30]


class NotificationUnreadCountView(APIView):
    """Return the count of unread notifications."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        count = Notification.objects.filter(user=request.user, is_read=False).count()
        return Response({'count': count})


class NotificationMarkReadView(APIView):
    """Mark a single notification as read."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        notif = get_object_or_404(Notification, pk=pk, user=request.user)
        notif.is_read = True
        notif.save(update_fields=['is_read'])
        return Response(NotificationSerializer(notif).data)


class NotificationMarkAllReadView(APIView):
    """Mark all notifications for the current user as read."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({'detail': 'All notifications marked as read.'})
