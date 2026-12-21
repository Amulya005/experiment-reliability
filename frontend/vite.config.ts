import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => ({
  base: mode === 'pages' ? '/experiment-reliability/' : '/',
  publicDir: mode === 'pages' ? false : 'public',
  build: { outDir: mode === 'pages' ? 'dist-pages' : 'dist' },
  plugins: [react(), mode === 'pages' && {
    name: 'simulated-reports',
    generateBundle() {
      for (const id of ['healthy', 'allocation', 'exposure', 'missing', 'multi', 'rare']) {
        this.emitFile({
          type: 'asset', fileName: `reports/${id}.json`,
          source: readFileSync(`pages-data/${id}.json`),
        });
      }
    },
  }],
  preview: mode === 'pages' ? {} : { proxy: { '/api': mode === 'e2e' ? 'http://127.0.0.1:8431' : 'http://127.0.0.1:8000' } },
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: false,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
}));