import { useAuth } from '@/contexts/AuthContext';
import { hasCapability, type Capability } from '@/lib/permissions';
import UnauthorizedPage from '@/pages/UnauthorizedPage';

interface RequireCapabilityProps {
  /** One capability, or a list of which any one is enough. */
  capability: Capability | Capability[];
  children: React.ReactNode;
}

/**
 * Renders children if the current user holds the capability; otherwise shows
 * the 403 page. Wrap route elements with this to gate entire pages. Mirrors
 * the backend permission on the page's endpoints.
 */
export default function RequireCapability({ capability, children }: RequireCapabilityProps) {
  const { user } = useAuth();

  const options = Array.isArray(capability) ? capability : [capability];
  if (!options.some((c) => hasCapability(user, c))) {
    return <UnauthorizedPage />;
  }

  return <>{children}</>;
}
