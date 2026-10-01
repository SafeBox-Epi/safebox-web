/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: { extend: {
    colors: {
      navy: '#0b1425', ink: '#1c2939', muted: '#64748b', line: '#e4e9ef',
      brand: '#2a746c', canvas: '#f5f7f8',
    },
    fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui'] },
  } },
  plugins: [],
}
