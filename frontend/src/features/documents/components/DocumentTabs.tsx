import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can, hasCapability } from '@/lib/permissions';
import { cn } from '@/lib/utils';

/** Sub-navigation of the Documents module; each tab appears only for members who can open it. */
export default function DocumentTabs() {
  const { user } = useAuth();
  const { pathname, search } = useLocation();
  const register = can.viewDocumentRegister(user);
  const external = new URLSearchParams(search).get('external') === '1';
  const tabs = [
    { to: '/documents', label: 'Library', active: pathname === '/documents', show: true },
    { to: '/documents/register', label: 'Master register', active: pathname === '/documents/register' && !external, show: register },
    { to: '/documents/register?external=1', label: 'External documents', active: pathname === '/documents/register' && external, show: register },
    { to: '/documents/change-requests', label: 'Change requests', active: pathname === '/documents/change-requests', show: true },
    { to: '/documents/records', label: 'Records', active: pathname === '/documents/records', show: hasCapability(user, 'records.view_all') },
    { to: '/documents/retention', label: 'Retention schedule', active: pathname === '/documents/retention', show: register },
  ].filter((t) => t.show);
  return (
    <nav className="-mx-1 flex gap-1 overflow-x-auto pb-1" aria-label="Documents">
      {tabs.map((t) => (
        <Link key={t.to} to={t.to} aria-current={t.active ? 'page' : undefined}
              className={cn('whitespace-nowrap rounded-sm px-2.5 py-1.5 text-sm',
                t.active ? 'bg-accent-100 text-accent-800' : 'text-neutral-700 hover:bg-ink/[0.05]')}>
          {t.label}
        </Link>
      ))}
    </nav>
  );
}
