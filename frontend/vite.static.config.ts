import { defineConfig, loadEnv } from 'vite';

export default defineConfig(({ mode }) => {
  const apiTarget = loadEnv(mode, process.cwd(), '').VITE_API_URL || 'http://127.0.0.1:8000';
  return {
    plugins: [{
      name: 'static-root-base-path',
      transformIndexHtml(html) {
        return html.replace('<head>', '<head>\n    <base href="/">');
      },
    }],
    server: {
      proxy: {
        '/api': apiTarget,
        '/media': apiTarget,
        '/admin': apiTarget,
      },
    },
  };
});