import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import apiClient from '@/lib/axios';
import Button from '@/components/ui/Button';
import Input from '@/components/ui/Input';
import { apiError } from '@/features/documents/format';
import AuthShell from '../components/AuthShell';

type LinkInfo = { email: string; first_name: string; first_login: boolean };

/** /set-password/:uid/:token — from an invitation or a forgotten-password email. Public. */
export default function SetPasswordPage() {
  const { uid = '', token = '' } = useParams<{ uid: string; token: string }>();
  const navigate = useNavigate();
  const [link, setLink] = useState<LinkInfo | null>(null);
  const [invalid, setInvalid] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const url = `/auth/set-password/${uid}/${token}/`;

  useEffect(() => {
    apiClient.get<LinkInfo>(url).then((r) => setLink(r.data)).catch((e) => setInvalid(apiError(e) ?? 'This link is not valid.'));
  }, [url]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError('');
    if (password !== confirm) { setError('The two passwords differ.'); return; }
    setBusy(true);
    try {
      const r = await apiClient.post<{ email: string }>(url, { password });
      navigate(`/login?set=1&email=${encodeURIComponent(r.data.email)}`, { replace: true });
    } catch (err) {
      setError(apiError(err) ?? 'Something went wrong. Please try again.');
    } finally {
      setBusy(false);
    }
  }

  if (invalid) {
    return (
      <AuthShell title="Link not valid" intro={invalid}>
        <p className="text-sm"><Link to="/forgot-password" className="link">Ask for a new link</Link> · <Link to="/login" className="link">Sign in</Link></p>
      </AuthShell>
    );
  }
  if (!link) return <AuthShell title="Set your password"><p className="text-sm text-neutral-600">Checking the link…</p></AuthShell>;
  return (
    <AuthShell title={link.first_login ? `Welcome${link.first_name ? `, ${link.first_name}` : ''}` : 'Set a new password'}
               intro={`Choose a password for ${link.email}. You’ll sign in with this email and the new password.`}>
      <form onSubmit={submit} className="space-y-4">
        <Input id="password" type="password" label="New password" autoComplete="new-password" required
               value={password} onChange={(e) => setPassword(e.target.value)} />
        <Input id="confirm" type="password" label="Repeat the password" autoComplete="new-password" required
               value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        <p className="text-xs text-neutral-600">At least 8 characters; not only numbers, and not a common password.</p>
        {error && <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700">{error}</p>}
        <Button type="submit" className="mt-2 w-full justify-center" size="lg" loading={busy}>Set password</Button>
      </form>
    </AuthShell>
  );
}
