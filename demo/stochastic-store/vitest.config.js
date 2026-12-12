import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { playwright } from '@vitest/browser-playwright';

// Three projects in one run: unit and api in Node (as before), component in a
// real browser (Chromium only: V8 coverage in the browser needs it).
export default defineConfig({
  test: {
    projects: [
      { test: { name: 'unit', environment: 'node', include: ['tests/unit/**/*.test.js'] } },
      { test: { name: 'api', environment: 'node', include: ['tests/api/**/*.test.js'] } },
      {
        plugins: [react()],
        test: {
          name: 'component',
          include: ['tests/component/**/*.test.jsx'],
          browser: {
            enabled: true,
            provider: playwright(),
            headless: true,
            instances: [{ browser: 'chromium' }],
          },
        },
      },
    ],
    coverage: {
      provider: 'v8',
      include: ['src/**/*.js', 'client/src/**/*.{js,jsx}'],
      exclude: ['src/server.js', 'client/src/main.jsx'],
      reporter: ['text', 'html', 'json-summary'],
      thresholds: {
        // Server: unchanged. Client: set just under the first measured run
        // (61.8 / 59.8 / 49.7 / 51.7, 12 December 2026); raise as tests are added.
        // The e2e suite covers the pages and routing that component tests don't.
        'src/**/*.js': { lines: 95, functions: 95, branches: 90, statements: 95 },
        'client/src/**/*.{js,jsx}': { lines: 60, functions: 48, branches: 50, statements: 58 },
      },
    },
  },
});
