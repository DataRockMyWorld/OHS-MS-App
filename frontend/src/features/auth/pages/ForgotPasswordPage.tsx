import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import apiClient from '@/lib/axios';
import Button from '@/components/ui/Button';
import Input from '@/components/ui/Input';
import { apiError } from '@/features/documents/format';
import AuthShell from '../components/AuthShell';

/** /forgot-password — emails a link to set a new password. The answer is the same whether or not the email has an account. */
export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [done, setDone] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const r = await apiClient.post<{ detail: string }>('/auth/forgot-password/', { email: email.trim() });
      setDone(r.data.detail);
    } catch (err) {
      setError(apiError(err) ?? 'Something went wrong. Please try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Forgot password" intro={done || 'Enter the email you sign in with. We’ll send a link to set a new password.'}>
      {!done && (
        <form onSubmit={submit} className="space-y-4">
          <Input id="email" type="email" label="Email address" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          {error && <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700">{error}</p>}
          <Button type="submit" className="mt-2 w-full justify-center" size="lg" loading={busy}>Send link</Button>
        </form>
      )}
      <p className="mt-5 text-center text-sm"><Link to="/login" className="link">Back to sign in</Link></p>
    </AuthShell>
  );
}
