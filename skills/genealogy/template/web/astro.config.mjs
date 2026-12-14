import { defineConfig } from 'astro/config';

export default defineConfig({
  trailingSlash: 'always',
  build: { format: 'directory' },
  cacheDir: './.astro/cache',
  vite: { cacheDir: './.astro/vite' },
});
