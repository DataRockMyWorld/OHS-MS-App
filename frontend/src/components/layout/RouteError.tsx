import { isRouteErrorResponse, Link, useRouteError } from 'react-router-dom';

/**
 * Shown instead of React Router's developer error page. The usual cause in the
 * field is a page that has not been downloaded yet while the phone is offline.
 */
export default function RouteError() {
  const error = useRouteError();
  const chunkFailed = error instanceof Error && /dynamically imported module|Importing a module script failed/i.test(error.message);
  const offline = !navigator.onLine || chunkFailed;
  return (
    <div className="mx-auto max-w-md px-4 py-16 text-center">
      <h1 className="font-heading text-[26px] font-medium text-ink">
        {offline ? 'This page needs a connection' : 'Something went wrong'}
      </h1>
      <p className="mt-3 text-sm text-neutral-700">
        {offline
          ? 'It has not been downloaded to this phone yet. Reports you have saved are safe and send when you are back online.'
          : isRouteErrorResponse(error) ? `${error.status} ${error.statusText}` : 'Please try again.'}
      </p>
      <div className="mt-6 flex justify-center gap-4 text-sm">
        <button type="button" className="link" onClick={() => window.location.reload()}>Try again</button>
        <Link className="link" to="/potential-incidents">My PIs</Link>
      </div>
    </div>
  );
}
