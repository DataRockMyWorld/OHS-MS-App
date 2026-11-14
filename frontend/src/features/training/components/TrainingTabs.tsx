import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can } from '@/lib/permissions';
import { cn } from '@/lib/utils';

export default function TrainingTabs() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const matrix = can.viewTrainingMatrix(user);
  const tabs = [
    { to: '/training', label: 'Training matrix', show: matrix },
    { to: '/training/me', label: 'My training', show: true },
    { to: '/training/sessions', label: 'Plan & tracker', show: matrix },
    { to: '/training/requirements', label: 'Requirements', show: matrix },
  ].filter((t) => t.show);
  return (
    <nav className="-mx-1 flex gap-1 overflow-x-auto pb-1" aria-label="Training">
      {tabs.map((t) => {
        const active = t.to === '/training' ? pathname === '/training' : pathname.startsWith(t.to);
        return (
          <Link key={t.to} to={t.to} aria-current={active ? 'page' : undefined}
                className={cn('whitespace-nowrap rounded-sm px-2.5 py-1.5 text-sm',
                  active ? 'bg-accent-100 text-accent-800' : 'text-neutral-700 hover:bg-ink/[0.05]')}>
            {t.label}
          </Link>
        );
      })}
    </nav>
  );
}
