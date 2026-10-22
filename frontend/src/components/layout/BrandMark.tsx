import { cn } from '@/lib/utils';
import gpsLogo from '@/assets/gps-logo.jpg';

/**
 * GPS Ghana Limited logo as framed in the prototype sidebar: cropped to the
 * mark, multiplied into the blue gradient so its white ground disappears.
 * GPS is the only tenant in the first release; per-tenant branding should come
 * from Organization.logo when a second organization is onboarded.
 */
export default function BrandMark({ className }: { className?: string }) {
  return (
    <img
      src={gpsLogo}
      alt="GPS Ghana Limited"
      width={112}
      height={60}
      className={cn('block mix-blend-multiply contrast-[1.05]', className)}
    />
  );
}
