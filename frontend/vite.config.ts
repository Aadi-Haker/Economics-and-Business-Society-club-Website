import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath } from 'node:url';

export default defineConfig(({ mode }) => {
  const apiTarget = loadEnv(mode, process.cwd(), '').VITE_API_URL || 'http://127.0.0.1:8000';
  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: [{ find: '/assets/group.jpeg', replacement: fileURLToPath(new URL('../assets/group.jpeg', import.meta.url)) }],
    },
    server: {
      proxy: {
        '/api': apiTarget,
        '/media': apiTarget,
        '/assets': apiTarget,
        '/admin': apiTarget,
      },
    },
    build: { sourcemap: false, target: 'es2022', assetsDir: 'build-assets' },
  };
});
