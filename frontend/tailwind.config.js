/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: { extend: {
    colors: {
      navy: '#142431', ink: '#202d35', muted: '#53636b', line: '#dce4e3',
      brand: '#176c63', canvas: '#f4f6f4',
    },
    fontFamily: { sans: ['DM Sans', 'ui-sans-serif', 'system-ui'] },
  } },
  plugins: [],
}
