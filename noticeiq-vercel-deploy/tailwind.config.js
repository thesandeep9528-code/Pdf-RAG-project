/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class', // enable class-based dark mode
  content: [
    './pages/**/*.{js,ts,jsx,tsx}',
    './components/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        primary: '#0ea5e9', // cyan-500 for accents
        background: '#111827', // gray-900
        surface: '#1f2937', // gray-800
        text: '#f9fafb', // gray-50
        muted: '#9ca3af', // gray-400
      },
    },
  },
  plugins: [],
};
