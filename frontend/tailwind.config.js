/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['"Plus Jakarta Sans"', 'system-ui', 'sans-serif'] },
      colors: {
        brand: { 50: '#fff4ed', 100: '#ffe6d4', 200: '#ffc9a8', 300: '#ffa371', 400: '#ff7338', 500: '#fe5011', 600: '#ef3607', 700: '#c62508', 800: '#9d1f0f', 900: '#7e1d10' },
        ink: { 900: '#1c1917', 700: '#44403c', 500: '#78716c', 300: '#d6d3d1', 100: '#f5f5f4', 50: '#fafaf9' },
      },
      boxShadow: { card: '0 1px 2px rgba(28,25,23,.04), 0 4px 16px rgba(28,25,23,.06)' },
    },
  },
  plugins: [],
}
