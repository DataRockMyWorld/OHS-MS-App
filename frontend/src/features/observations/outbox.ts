/**
 * Offline outbox for potential-incident reports.
 *
 * A report is saved on the device (IndexedDB, with its photos) the moment the
 * reporter presses Send, then delivered when there is a connection. The server
 * treats `client_submission_id` / `client_upload_id` as idempotency keys, so a
 * retry after a dropped connection never creates a second report or photo.
 * A report shows "Submitted" only after the server has confirmed it.
 *
 * Entries belong to the member who created them and are only ever sent with
 * that member's session.
 */
import { useEffect, useSyncExternalStore } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { observationsApi } from './api/observationsApi';
import type { PISubmission } from './types';

export interface OutboxPhoto {
  client_upload_id: string;
  name: string;
  type: string;
  blob: Blob;
  uploaded: boolean;
  error?: string;
}

export type OutboxState = 'pending' | 'sending' | 'failed';

export interface OutboxEntry {
  client_submission_id: string;
  user_id: string;
  payload: PISubmission;
  photos: OutboxPhoto[];
  state: OutboxState;
  /** Set once the server has confirmed the report. */
  server_id?: string;
  server_reference?: string;
  /** Why it is stuck: a validation message, or "waiting for connection". */
  error?: string;
  created_at: string;
}

const DB_NAME = 'gps-ohs';
const STORE = 'pi-outbox';

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      req.result.createObjectStore(STORE, { keyPath: 'client_submission_id' });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function tx<T>(mode: IDBTransactionMode, run: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const request = run(db.transaction(STORE, mode).objectStore(STORE));
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

// ── Store with subscribers (for useSyncExternalStore) ──────────────────────────

let snapshot: OutboxEntry[] = [];
const listeners = new Set<() => void>();

async function refresh() {
  try {
    snapshot = await tx('readonly', (s) => s.getAll() as IDBRequest<OutboxEntry[]>);
  } catch {
    snapshot = [];
  }
  listeners.forEach((l) => l());
}

async function put(entry: OutboxEntry) {
  await tx('readwrite', (s) => s.put(entry));
  await refresh();
}

export async function discard(clientSubmissionId: string) {
  await tx('readwrite', (s) => s.delete(clientSubmissionId));
  await refresh();
}

/** RFC 4122 v4; crypto.randomUUID is unavailable on plain-HTTP origins. */
export function newId(): string {
  if (typeof crypto.randomUUID === 'function' && window.isSecureContext) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

/**
 * Downscale large photos before they are stored and sent (poor connections).
 * Falls back to the original file if the browser cannot decode it (e.g. HEIC).
 */
export async function shrinkPhoto(file: File, maxSide = 1600, quality = 0.8): Promise<{ blob: Blob; name: string; type: string }> {
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
    if (scale === 1 && file.size < 600_000) return { blob: file, name: file.name, type: file.type };
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext('2d')!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((r) => canvas.toBlob(r, 'image/jpeg', quality));
    if (!blob) return { blob: file, name: file.name, type: file.type };
    return { blob, name: file.name.replace(/\.[^.]+$/, '') + '.jpg', type: 'image/jpeg' };
  } catch {
    return { blob: file, name: file.name, type: file.type };
  }
}

export async function enqueue(userId: string, payload: PISubmission, photos: { blob: Blob; name: string; type: string }[]) {
  await put({
    client_submission_id: payload.client_submission_id,
    user_id: userId,
    payload,
    photos: photos.map((p) => ({ ...p, client_upload_id: newId(), uploaded: false })),
    state: 'pending',
    created_at: new Date().toISOString(),
  });
  void syncOutbox(userId);
}

function describe(error: unknown): { offline: boolean; message: string } {
  if (isAxiosError(error)) {
    if (!error.response) return { offline: true, message: 'Waiting for a connection' };
    if (error.response.status === 401) return { offline: true, message: 'Sign in again to send' };
    if (error.response.status >= 500 || error.response.status === 429) {
      return { offline: true, message: 'Server busy, will retry' };
    }
    const data = error.response.data as Record<string, unknown> | undefined;
    const text = data ? Object.values(data).flat().filter((v) => typeof v === 'string').join(' ') : '';
    return { offline: false, message: text || 'The server refused this report' };
  }
  return { offline: true, message: 'Waiting for a connection' };
}

let syncing = false;

/** Send every pending entry of this member. Safe to call often. */
export async function syncOutbox(userId: string) {
  if (syncing || !userId) return;
  syncing = true;
  try {
    await refresh();
    for (const entry of snapshot.filter((e) => e.user_id === userId && e.state !== 'failed')) {
      let current: OutboxEntry = { ...entry, state: 'sending' };
      await put(current);
      try {
        if (!current.server_id) {
          const created = await observationsApi.submit(current.payload);
          current = { ...current, server_id: created.id, server_reference: created.reference_number };
          await put(current);
        }
        for (const [i, photo] of current.photos.entries()) {
          if (photo.uploaded) continue;
          try {
            await observationsApi.uploadPhoto(current.server_id!, photo.blob, photo.name, photo.client_upload_id);
            current.photos[i] = { ...photo, uploaded: true, error: undefined };
          } catch (error) {
            const { offline, message } = describe(error);
            current.photos[i] = { ...photo, error: message };
            if (offline) throw error;
          }
          await put(current);
        }
        const failedPhoto = current.photos.find((p) => !p.uploaded);
        if (failedPhoto) {
          await put({ ...current, state: 'failed', error: `A photo was refused: ${failedPhoto.error}` });
        } else {
          await discard(current.client_submission_id);
          window.dispatchEvent(new CustomEvent('pi-outbox:delivered', { detail: current.server_id }));
        }
      } catch (error) {
        const { offline, message } = describe(error);
        await put({ ...current, state: offline ? 'pending' : 'failed', error: message });
        if (offline) break; // no point trying the rest right now
      }
    }
  } finally {
    syncing = false;
  }
}

/** Retry a failed entry, optionally dropping the photos the server refused. */
export async function retry(entry: OutboxEntry, dropRefusedPhotos = false) {
  const photos = dropRefusedPhotos ? entry.photos.filter((p) => p.uploaded || !p.error) : entry.photos;
  await put({ ...entry, photos: photos.map((p) => ({ ...p, error: undefined })), state: 'pending', error: undefined });
  void syncOutbox(entry.user_id);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** This member's unsent reports; keeps syncing while the app is open. */
export function useOutbox(userId: string | undefined): OutboxEntry[] {
  const all = useSyncExternalStore(subscribe, () => snapshot);
  const qc = useQueryClient();
  useEffect(() => {
    if (!userId) return;
    void syncOutbox(userId);
    const onOnline = () => void syncOutbox(userId);
    const onDelivered = () => {
      void qc.invalidateQueries({ queryKey: ['potential-incidents'] });
      void qc.invalidateQueries({ queryKey: ['pi-league'] });
    };
    window.addEventListener('pi-outbox:delivered', onDelivered);
    window.addEventListener('online', onOnline);
    const timer = window.setInterval(() => {
      if (snapshot.some((e) => e.user_id === userId && e.state === 'pending')) void syncOutbox(userId);
    }, 30_000);
    return () => {
      window.removeEventListener('pi-outbox:delivered', onDelivered);
      window.removeEventListener('online', onOnline);
      window.clearInterval(timer);
    };
  }, [userId, qc]);
  return all.filter((e) => e.user_id === userId);
}

void refresh();
