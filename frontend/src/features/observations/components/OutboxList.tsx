import { useEffect, useState } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import { discard, retry, useOutbox, type OutboxEntry } from '../outbox';

function entryStatus(entry: OutboxEntry): string {
  if (entry.state === 'sending') return entry.server_id ? 'Sending photos…' : 'Sending…';
  if (entry.state === 'failed') return entry.error ?? 'Not sent';
  const failedPhoto = entry.photos.findIndex((p) => p.error);
  if (failedPhoto >= 0) return `Photo ${failedPhoto + 1} failed · retry is automatic`;
  return entry.error === 'Sign in again to send' ? entry.error : 'Saved on this phone · will send when connected';
}

function useOnline() {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener('online', up);
    window.addEventListener('offline', down);
    return () => {
      window.removeEventListener('online', up);
      window.removeEventListener('offline', down);
    };
  }, []);
  return online;
}

/** Reports saved on this device that the server has not confirmed yet. */
export default function OutboxList() {
  const { user } = useAuth();
  const entries = useOutbox(user?.id);
  const online = useOnline();
  const [confirming, setConfirming] = useState<string | null>(null);

  if (entries.length === 0) {
    return online ? null : (
      <p className="rounded border border-dashed border-accent-500 bg-accent-100 px-3 py-2.5 text-xs text-ink">
        Offline. New reports are saved on this phone and send when you're connected.
      </p>
    );
  }

  return (
    <div className="space-y-2">
      {!online && (
        <p className="rounded border border-dashed border-accent-500 bg-accent-100 px-3 py-2.5 text-xs text-ink">
          Offline. {entries.length} report{entries.length !== 1 ? 's are' : ' is'} saved on this phone and will
          send when you're connected.
        </p>
      )}
      {entries.map((e) => (
        <div key={e.client_submission_id} className="rounded-md border border-dashed border-accent-400 bg-paper px-3.5 py-3 text-sm">
          <div className="font-semibold text-ink">{e.payload.title}</div>
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className={e.state === 'failed' ? 'text-red-700' : 'text-accent-800'}>{entryStatus(e)}</span>
            <span className="text-neutral-600">{new Date(e.created_at).toLocaleDateString()}</span>
          </div>
          {e.state === 'failed' && (
            <div className="mt-2 flex flex-wrap gap-3 text-xs">
              <button type="button" className="link" onClick={() => void retry(e)}>Try again</button>
              {e.photos.some((p) => p.error) && (
                <button type="button" className="link" onClick={() => void retry(e, true)}>Send without that photo</button>
              )}
              {confirming === e.client_submission_id ? (
                <span>
                  {e.server_id ? 'The report itself was received; only unsent photos are removed. ' : 'Delete this report? '}
                  <button type="button" className="link text-red-700" onClick={() => void discard(e.client_submission_id)}>Yes, remove</button>{' '}
                  <button type="button" className="link" onClick={() => setConfirming(null)}>Keep</button>
                </span>
              ) : (
                <button type="button" className="link text-red-700" onClick={() => setConfirming(e.client_submission_id)}>
                  Remove from this phone
                </button>
              )}
            </div>
          )}
        </div>
      ))}
      <p className="text-[11px] text-neutral-600">A report shows “Submitted” only after the server confirms it.</p>
    </div>
  );
}
