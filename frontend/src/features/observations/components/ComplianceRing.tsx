/** Prototype's accepted-vs-target ring (e.g. "1/2"). */
export default function ComplianceRing({ accepted, target }: { accepted: number; target: number }) {
  const share = Math.min(1, target ? accepted / target : 0) * 100;
  return (
    <div
      className="flex h-[52px] w-[52px] shrink-0 items-center justify-center rounded-full"
      style={{ background: `conic-gradient(var(--color-accent) 0 ${share}%, var(--color-accent-200) ${share}% 100%)` }}
      role="img"
      aria-label={`${accepted} of ${target} accepted`}
    >
      <div className="flex h-[38px] w-[38px] items-center justify-center rounded-full bg-paper text-xs tabular-nums">
        {accepted}/{target}
      </div>
    </div>
  );
}
