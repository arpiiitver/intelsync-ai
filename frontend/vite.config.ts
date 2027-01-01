import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    // The browser sees one origin, so the session cookie works and no CORS rules are needed.
    proxy: { '/api': process.env.API_URL ?? 'http://127.0.0.1:8000' },
  },
});
