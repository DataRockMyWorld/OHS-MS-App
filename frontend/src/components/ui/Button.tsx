import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { cn } from '@/lib/utils';

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline';
type ButtonSize = 'xs' | 'sm' | 'md' | 'lg';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  iconLeft?: ReactNode;
  iconRight?: ReactNode;
}

// GPS design system: actions are outlined, never filled (Classical .btn).
const variants: Record<ButtonVariant, string> = {
  primary:
    'bg-transparent text-accent border border-accent hover:bg-accent/[0.12] active:bg-accent/[0.22]',
  secondary:
    'bg-paper text-ink border border-divider hover:bg-ink/[0.07] active:bg-ink/[0.14]',
  outline:
    'bg-transparent text-accent-700 border border-accent-300 hover:bg-accent/10 hover:border-accent-400',
  ghost:
    'bg-transparent text-accent border border-transparent hover:bg-accent/10 active:bg-accent/[0.18]',
  danger:
    'bg-transparent text-red-700 border border-red-600 hover:bg-red-600/10 active:bg-red-600/20',
};

const sizes: Record<ButtonSize, string> = {
  xs: 'h-7 px-2.5 text-xs gap-1.5',
  sm: 'h-8 px-3 text-[13px] gap-1.5',
  md: 'h-9 px-4 text-sm gap-1.5',
  lg: 'h-11 px-5 text-[15px] gap-2',
};

const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      variant = 'primary',
      size = 'md',
      loading = false,
      disabled,
      iconLeft,
      iconRight,
      className,
      children,
      ...props
    },
    ref,
  ) => (
    <button
      ref={ref}
      disabled={disabled || loading}
      className={cn(
        'inline-flex items-center justify-center rounded-md whitespace-nowrap',
        'font-heading font-semibold leading-tight',
        'transition-colors duration-150',
        'disabled:opacity-[0.45] disabled:cursor-not-allowed disabled:pointer-events-none',
        'select-none',
        variants[variant],
        sizes[size],
        className,
      )}
      {...props}
    >
      {loading ? (
        <svg
          className="shrink-0 animate-spin"
          style={{ width: size === 'xs' ? 12 : 14, height: size === 'xs' ? 12 : 14 }}
          fill="none"
          viewBox="0 0 24 24"
        >
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
        </svg>
      ) : (
        iconLeft && <span className="shrink-0">{iconLeft}</span>
      )}
      {children}
      {!loading && iconRight && <span className="shrink-0">{iconRight}</span>}
    </button>
  ),
);

Button.displayName = 'Button';
export default Button;
