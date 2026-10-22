import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ExclamationCircleIcon } from '@heroicons/react/20/solid';
import { useAuth } from '@/contexts/AuthContext';
import Button from '@/components/ui/Button';
import Input from '@/components/ui/Input';
import BrandMark from '@/components/layout/BrandMark';

const schema = z.object({
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
});

type FormValues = z.infer<typeof schema>;

export default function LoginPage() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const [serverError, setServerError] = useState('');

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  async function onSubmit(data: FormValues) {
    setServerError('');
    try {
      await login(data.email, data.password);
      navigate('/incidents', { replace: true });
    } catch (err: unknown) {
      const status = (err as { response?: { status: number } })?.response?.status;
      if (status === 401) {
        setServerError('Invalid email or password. Please try again.');
      } else {
        setServerError('Something went wrong. Please try again.');
      }
    }
  }

  return (
    <div className="flex min-h-screen bg-canvas">
      {/* ── Brand panel (desktop) — the prototype sidebar's gradient ─────── */}
      <div className="hidden w-[420px] shrink-0 flex-col border-r border-accent-300 bg-gps-sidebar lg:flex">
        <div className="flex justify-center bg-gps-sidebar-halo px-10 pb-10 pt-16">
          <BrandMark className="h-[120px] w-[224px]" />
        </div>
        <div className="mt-auto px-10 pb-12 text-accent-900">
          <p className="font-heading text-[30px] font-medium leading-[1.1]">GPS OHS Management</p>
          <p className="mt-3 text-sm leading-relaxed">
            Report observations, follow up actions and keep HSE records in one place.
          </p>
        </div>
      </div>

      {/* ── Form ─────────────────────────────────────────────────────────── */}
      <div className="flex flex-1 items-center justify-center bg-gps-mobile px-6 py-12 lg:bg-none">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex justify-center lg:hidden">
            <BrandMark className="h-[60px] w-[112px]" />
          </div>

          <div className="mb-8">
            <h1 className="text-[30px] font-medium">Sign in</h1>
            <p className="mt-1.5 text-sm text-neutral-700">
              Use the account your HSE team set up for you.
            </p>
          </div>

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <Input
              id="email"
              type="email"
              label="Email address"
              placeholder="you@company.com"
              autoComplete="email"
              required
              error={errors.email?.message}
              {...register('email')}
            />

            <Input
              id="password"
              type="password"
              label="Password"
              placeholder="••••••••"
              autoComplete="current-password"
              required
              error={errors.password?.message}
              {...register('password')}
            />

            {serverError && (
              <div role="alert" className="flex items-start gap-2.5 px-3 py-2.5 rounded-md bg-red-50 border border-red-200">
                <ExclamationCircleIcon className="w-4 h-4 text-red-500 shrink-0 mt-0.5" />
                <p className="text-sm text-red-700">{serverError}</p>
              </div>
            )}

            <Button
              type="submit"
              className="w-full justify-center mt-2"
              size="lg"
              loading={isSubmitting}
            >
              Sign in
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
}
