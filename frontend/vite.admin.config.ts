import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  define: { 'process.env.NODE_ENV': JSON.stringify('production') },
  build: {
    outDir: 'dist/admin',
    emptyOutDir: false,
    lib: {
      entry: 'src/admin-analytics.tsx',
      name: 'CCRCAdminAnalytics',
      formats: ['iife'],
      fileName: () => 'admin-analytics.js',
      cssFileName: 'admin-analytics',
    },
  },
});


