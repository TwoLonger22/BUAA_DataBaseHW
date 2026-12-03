import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
const backend = process.env.SEICHI_API_TARGET || 'http://127.0.0.1:8000';
export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('/node_modules/zrender/')) return 'chart-renderer';
        },
      },
    },
  },
  server: { port: 5173, strictPort: true, proxy: { '/api': backend, '/media': backend } },
});
