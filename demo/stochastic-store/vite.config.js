import { defineConfig } from 'vite';

// The storefront UI lives in client/. In dev, Vite serves it with HMR and
// proxies /api to the Express server. `vite build` emits dist/, which Express
// serves in production.
export default defineConfig({
  root: 'client',
  build: { outDir: '../dist', emptyOutDir: true, target: 'es2022' },
  server: {
    port: 5173,
    proxy: { '/api': `http://localhost:${process.env.PORT ?? 3000}` },
  },
});
