"""
Access to the app is by invitation only (HSP-720 Rev 01 §11; GPS). An invitation creates
the login without a usable password and emails a one-time "Set your password" link; the
same link serves "Forgot password?". Links last PASSWORD_RESET_TIMEOUT (three days) and
stop working once the password is set, because the token is bound to the password hash.
"""
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from .models import User


class InviteError(Exception):
    pass


def set_password_link(user: User) -> str:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return f"{settings.FRONTEND_URL.rstrip('/')}/set-password/{uid}/{token}"


def awaiting_first_login(user: User) -> bool:
    return not user.has_usable_password() and user.last_login is None


def send_link(user: User, invited_by: User | None = None) -> tuple[str, bool]:
    """Email the set-password link; returns (link, sent). The link is valid either way."""
    link = set_password_link(user)
    org = user.organization.name if user.organization_id else 'OHS Management'
    days = settings.PASSWORD_RESET_TIMEOUT // 86400
    if awaiting_first_login(user):
        subject = f'You are invited to {org} OHS Management'
        by = f' by {invited_by.full_name}' if invited_by else ''
        body = (f'Hello {user.first_name or user.email},\n\n'
                f'You have been invited{by} to use {org} OHS Management.\n\n'
                f'Set your password here (the link works once, for {days} days):\n{link}\n\n'
                f'Then sign in with this email address ({user.email}) and your new password.\n')
    else:
        subject = f'Set a new password for {org} OHS Management'
        body = (f'Hello {user.first_name or user.email},\n\n'
                f'Use this link to set a new password (it works once, for {days} days):\n{link}\n\n'
                'If you did not ask for this, ignore this email; your password stays as it is.\n')
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
        sent = True
    except Exception:  # noqa: BLE001 — the inviter still gets the link to pass on
        sent = False
    return link, sent


def split_name(name: str) -> tuple[str, str]:
    parts = name.split()
    return (parts[0], ' '.join(parts[1:])) if parts else ('', '')


@transaction.atomic
def create_invited_user(*, organization_id, email: str, first_name: str, last_name: str, **fields) -> User:
    """The login, without a usable password, until the member sets one from the link."""
    email = email.strip().lower()
    if not email:
        raise InviteError('Enter the email address.')
    if User.objects.filter(email__iexact=email).exists():
        raise InviteError('A user with this email already exists.')
    return User.objects.create_user(
        username=email, email=email, first_name=first_name.strip(), last_name=last_name.strip(), password=None,
        organization_id=organization_id, **fields,
    )


def user_for_link(uidb64: str, token: str) -> User | None:
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (TypeError, ValueError, OverflowError, User.DoesNotExist, DjangoValidationError):
        return None
    if not user.is_active or not default_token_generator.check_token(user, token):
        return None
    return user


def set_password_from_link(uidb64: str, token: str, password: str) -> User:
    user = user_for_link(uidb64, token)
    if user is None:
        raise InviteError('This link has expired or has already been used. Ask for a new one.')
    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        raise InviteError(' '.join(exc.messages)) from exc
    user.set_password(password)
    user.save(update_fields=['password'])
    return user


def forgot_password(email: str) -> None:
    """Send a link if an active member has this email; say nothing either way."""
    user = User.objects.filter(email__iexact=(email or '').strip(), is_active=True).first()
    if user is not None:
        send_link(user)
