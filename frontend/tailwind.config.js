import {
  accent, color, cssVariables, font, legacyGrey, legacyPrimary, neutral, radius, shadow,
} from './src/theme/tokens.js';

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        // GPS design tokens (see src/theme/tokens.js)
        accent,
        neutral,
        canvas: color.canvas,
        surface: color.surface,
        ink: color.ink,
        paper: color.paper,
        divider: color.divider,
        // Legacy class names re-pointed at the GPS palette
        primary: legacyPrimary,
        slate: legacyGrey,
        gray: legacyGrey,
        stone: legacyGrey,
        zinc: legacyGrey,
      },
      fontFamily: {
        sans: font.body,
        heading: font.heading,
        mono: font.mono,
      },
      fontSize: {
        '2xs': ['0.625rem', { lineHeight: '0.875rem' }],
      },
      borderRadius: {
        sm: radius.sm,
        DEFAULT: radius.md,
        md: radius.md,
        lg: radius.md,
        xl: radius.md,
        '2xl': radius.md,
        '3xl': radius.lg,
      },
      boxShadow: {
        xs: shadow.sm,
        sm: shadow.sm,
        DEFAULT: shadow.sm,
        md: shadow.md,
        lg: shadow.lg,
        card: 'none',
      },
      backgroundImage: {
        'gps-sidebar': 'var(--gradient-sidebar)',
        'gps-sidebar-halo': 'var(--gradient-sidebar-halo)',
        'gps-header': 'var(--gradient-header)',
        'gps-cta': 'var(--gradient-cta)',
        'gps-mobile': 'var(--gradient-mobile-canvas)',
      },
      animation: {
        shimmer: 'shimmer 1.8s ease-in-out infinite',
        'gps-in': 'gps-in 0.3s ease',
      },
      keyframes: {
        shimmer: {
          '0%':   { backgroundPosition: '-400px 0' },
          '100%': { backgroundPosition: '400px 0' },
        },
        'gps-in': {
          from: { opacity: '0', transform: 'translateY(6px)' },
          to:   { opacity: '1', transform: 'none' },
        },
      },
    },
  },
  plugins: [
    ({ addBase }) => addBase({ ':root': cssVariables() }),
  ],
};
