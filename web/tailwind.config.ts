import type { Config } from 'tailwindcss'

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#0B0D14',
        amber: '#FFB547',
        signal: '#FF4D5E',
        electric: '#4DA3FF',
        healthy: '#3DDC97',
      },
    },
  },
  plugins: [],
} satisfies Config
