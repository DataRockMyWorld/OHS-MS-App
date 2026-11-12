import { useEffect, useState } from 'react';
import { documentsApi } from '../api/documentsApi';
import { openBlob, secondary } from '../format';

/**
 * Shows a revision's controlled PDF. The file is fetched with the member's
 * session (access is checked per request) and shown from memory.
 */
export default function PdfPreview({ revisionId, filename, height = 560 }: {
  revisionId: string; filename: string; height?: number;
}) {
  const [blob, setBlob] = useState<Blob | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let objectUrl: string | null = null;
    let live = true;
    setBlob(null);
    setUrl(null);
    setFailed(false);
    documentsApi.file(revisionId).then((data) => {
      if (!live) return;
      objectUrl = URL.createObjectURL(data);
      setBlob(data);
      setUrl(objectUrl);
    }).catch(() => live && setFailed(true));
    return () => {
      live = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [revisionId]);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <button type="button" className={secondary} disabled={!blob} onClick={() => blob && openBlob(blob, filename)}>
          Open PDF
        </button>
        <button type="button" className={secondary} disabled={!blob} onClick={() => blob && openBlob(blob, filename, true)}>
          Download
        </button>
      </div>
      <p className="text-xs text-neutral-600">
        Printed or downloaded copies are uncontrolled. Check the revision against this register before use.
      </p>
      {failed ? (
        <p className="rounded border border-divider px-3 py-6 text-center text-sm text-neutral-600">
          The file couldn’t be loaded. Check your connection and try again.
        </p>
      ) : url ? (
        <iframe title={filename} src={url} className="hidden w-full rounded border border-divider sm:block"
                style={{ height }} />
      ) : (
        <p className="rounded border border-divider px-3 py-6 text-center text-sm text-neutral-600">Loading PDF…</p>
      )}
    </div>
  );
}
