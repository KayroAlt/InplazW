import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath, URL } from 'node:url';

export default defineConfig({
  plugins: [react(), tailwindcss()],

  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },

  test: {
    environment: 'jsdom',
    // Las pruebas no llaman al backend: no deben depender del .env de cada equipo.
    env: { VITE_API_BASE_URL: 'http://localhost:8000/api/v1' },
    setupFiles: ['./src/test/setup.ts'],
  },
});