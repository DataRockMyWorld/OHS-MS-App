import { Link } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { useOutbox } from '../outbox';

/**
 * Keeps the PI outbox syncing on every page and shows how many reports are
 * still on this device.
 */
export default function OutboxIndicator() {
  const { user } = useAuth();
  const entries = useOutbox(user?.id);
  if (entries.length === 0) return null;
  const failed = entries.some((e) => e.state === 'failed');
  return (
    <Link
      to="/potential-incidents"
      className={`whitespace-nowrap rounded-sm border px-2 py-1 text-xs ${failed ? 'border-red-600 text-red-700' : 'border-dashed border-accent-500 text-accent-800'}`}
    >
      {failed ? 'Report not sent' : `${entries.length} waiting to send`}
    </Link>
  );
}
