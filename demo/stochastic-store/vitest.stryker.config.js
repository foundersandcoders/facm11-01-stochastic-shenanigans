import { defineConfig } from 'vitest/config';

// Stryker mutates the server code (src/), so it only needs the Node projects;
// browser mode works with the runner but is much slower.
export default defineConfig({
  test: {
    include: ['tests/unit/**/*.test.js', 'tests/api/**/*.test.js'],
  },
});
