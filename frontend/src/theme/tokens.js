/**
 * GPS OHS design tokens — the single source for colours, type, radii, shadows
 * and gradients. tailwind.config.js turns these into utilities *and* emits
 * them as CSS variables (--color-*, --gradient-*, …) on :root.
 *
 * Source: reference/gps-design/. The shared "Classical" stylesheet
 * (_ds/…/styles.css) ships a GOLD accent (#b68235); the GPS prototype
 * overrides it inline with a BLUE accent ramp. The effective prototype values
 * are the blue ones below — do not reintroduce the gold.
 *
 * The prototype writes the blue ramp and gradient stops in oklch(). They are
 * stored here as the exact sRGB hex equivalents (CSS Color 4 conversion) so
 * that Tailwind opacity modifiers work and older field devices render them.
 * CSS gradients interpolate in sRGB by default, so the rendered result is the
 * same as the prototype's oklch stops.
 */

/** Neutral ground, ink and warm grey ramp (Classical stylesheet, unchanged). */
export const neutral = {
  100: '#f8f4f4',
  200: '#eae7e7',
  300: '#d7d3d3',
  400: '#bab6b6',
  500: '#9b9797',
  600: '#7d7979',
  700: '#605d5d',
  800: '#444141',
  900: '#2d2b2b',
};

/** Blue accent ramp — the prototype's inline :root override. */
export const accent = {
  DEFAULT: '#2a75ba', // oklch(0.55 0.13 250)
  100: '#e8f6fe', //     oklch(0.965 0.018 235)
  200: '#cceafc', //     oklch(0.92 0.04 235)
  300: '#a4d5f7', //     oklch(0.85 0.07 240)
  400: '#66abe5', //     oklch(0.72 0.11 245)
  500: '#3a84ca', //     oklch(0.6 0.13 250)
  600: '#1e65aa', //     oklch(0.5 0.13 252)
  700: '#154d8c', //     oklch(0.42 0.12 255)
  800: '#12366a', //     oklch(0.34 0.1 258)
  900: '#0a224a', //     oklch(0.26 0.08 260)
};

export const color = {
  canvas: '#f3f2f2', //  --color-bg: page ground
  surface: '#eae9e9', // --color-surface
  ink: '#201f1d', //     --color-text
  paper: '#ffffff', //   panels and cards sit on white in the prototype
  divider: 'rgba(32, 31, 29, 0.16)', // color-mix(in srgb, #201f1d 16%, transparent)
};

export const gradient = {
  // Desktop sidebar: linear-gradient(165deg, oklch(.97 .025 210) 0%, oklch(.9 .055 228) 45%, oklch(.8 .09 248) 100%)
  sidebar: 'linear-gradient(165deg, #e3fafe 0%, #b9e6fb 45%, #8fc3f5 100%)',
  // Soft halo behind the logo at the top of the sidebar
  sidebarHalo: 'radial-gradient(120% 90% at 30% 20%, #fafeff 0%, #e7f9fe 55%, transparent 100%)',
  // Page header: linear-gradient(90deg, oklch(.985 .01 230), var(--color-bg))
  header: `linear-gradient(90deg, #f4fcff, ${color.canvas})`,
  // Primary mobile call to action ("Report") tile
  cta: 'linear-gradient(135deg, #c7f0fb, #7fbef3)',
  // Mobile ground behind content
  mobileCanvas: `linear-gradient(180deg, ${color.canvas}, #d6ecf9)`,
};

export const font = {
  heading: ['"Cormorant Garamond"', 'Georgia', '"Times New Roman"', 'serif'],
  body: ['Lora', 'Georgia', '"Times New Roman"', 'serif'],
  mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Monaco', 'Consolas', 'monospace'],
};

export const radius = {
  sm: '2px',
  md: '4px',
  lg: '7px',
};

// Elevation is a whisper: ink-tinted, derived from neutral-900 (#2d2b2b).
export const shadow = {
  sm: '0 1px 2px rgba(45, 43, 43, 0.14)',
  md: '0 3px 10px rgba(45, 43, 43, 0.16)',
  lg: '0 12px 32px rgba(45, 43, 43, 0.22)',
};

/**
 * Bridge for screens built before the GPS remodel. They use Tailwind's
 * slate/gray/stone/zinc greys and a `primary` teal; these maps re-point those
 * class names at the GPS neutrals and blue accent so existing pages pick up the
 * new theme without a rewrite. New code should use `neutral-*`, `accent-*`
 * and the semantic colours (`canvas`, `surface`, `ink`, `paper`, `divider`).
 */
export const legacyGrey = {
  50: color.canvas, // legacy pages paint their wrapper bg-slate-50 / bg-stone-50
  100: neutral[200],
  200: neutral[300],
  300: neutral[400],
  400: neutral[500],
  500: neutral[600],
  600: neutral[700],
  700: neutral[800],
  800: neutral[900],
  900: color.ink,
  950: '#161514',
};

export const legacyPrimary = {
  50: accent[100],
  100: accent[200],
  200: accent[300],
  300: accent[400],
  400: accent[500],
  500: accent.DEFAULT,
  600: accent[600],
  700: accent[700],
  800: accent[800],
  900: accent[900],
  950: '#06162f',
  DEFAULT: accent[700],
};

/** CSS custom properties emitted on :root, named as in the prototype. */
export function cssVariables() {
  const vars = {
    '--color-bg': color.canvas,
    '--color-surface': color.surface,
    '--color-text': color.ink,
    '--color-paper': color.paper,
    '--color-divider': color.divider,
    '--color-accent': accent.DEFAULT,
    '--font-heading': font.heading.join(', '),
    '--font-body': font.body.join(', '),
    '--radius-sm': radius.sm,
    '--radius-md': radius.md,
    '--radius-lg': radius.lg,
    '--shadow-sm': shadow.sm,
    '--shadow-md': shadow.md,
    '--shadow-lg': shadow.lg,
    '--gradient-sidebar': gradient.sidebar,
    '--gradient-sidebar-halo': gradient.sidebarHalo,
    '--gradient-header': gradient.header,
    '--gradient-cta': gradient.cta,
    '--gradient-mobile-canvas': gradient.mobileCanvas,
  };
  for (const [step, value] of Object.entries(neutral)) vars[`--color-neutral-${step}`] = value;
  for (const [step, value] of Object.entries(accent)) {
    if (step !== 'DEFAULT') vars[`--color-accent-${step}`] = value;
  }
  return vars;
}
