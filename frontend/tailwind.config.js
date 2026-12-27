/** Agorem design tokens: two surfaces in rhythm (cream and warm-black ink), two fonts. See DESIGN.md. */
/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        cream: '#F4EEE0', // the base surface
        sand: '#EAE2D0',  // a slightly deeper warm cream, for small accent chips only (icon/avatar tiles), never a section surface
        ink: '#1C1813',   // warm black: ink (type, marks, hairlines) and the dark surface (cream type on it), the dark half of the cream/ink rhythm; never pure black
        // Muted, warm semantic shades derived from the ink (never raw red/green/yellow).
        success: '#5A6B4E',
        warning: '#9A6A3A',
        error: '#7A3B30',
        muted: '#8A8275',
      },
      fontFamily: {
        serif: ['"Cormorant Garamond"', 'Georgia', 'serif'],
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
      borderRadius: {
        md: '6px',
        '2xl': '16px',
      },
      transitionTimingFunction: {
        calm: 'cubic-bezier(0.25, 0.46, 0.45, 0.94)',
      },
      boxShadow: {
        soft: '0 1px 2px rgba(28, 24, 19, 0.04), 0 14px 36px -20px rgba(28, 24, 19, 0.22)',
      },
      keyframes: {
        'pulse-soft': {
          '0%, 100%': { opacity: '0.2' },
          '50%': { opacity: '0.55' },
        },
      },
      animation: {
        'pulse-soft': 'pulse-soft 6s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};
