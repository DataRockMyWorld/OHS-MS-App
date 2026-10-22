import { useAuth } from '@/contexts/AuthContext';
import { hasCapability, type Capability } from '@/lib/permissions';
import UnauthorizedPage from '@/pages/UnauthorizedPage';

interface RequireCapabilityProps {
  capability: Capability;
  children: React.ReactNode;
}

/**
 * Renders children if the current user holds the capability; otherwise shows
 * the 403 page. Wrap route elements with this to gate entire pages. Mirrors
 * the backend permission on the page's endpoints.
 */
export default function RequireCapability({ capability, children }: RequireCapabilityProps) {
  const { user } = useAuth();

  if (!hasCapability(user, capability)) {
    return <UnauthorizedPage />;
  }

  return <>{children}</>;
}
