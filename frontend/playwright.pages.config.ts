import { defineConfig } from '@playwright/test';

const baseURL = 'http://127.0.0.1:4272/experiment-reliability/';
export default defineConfig({
  testDir: './pages-tests',
  outputDir: './test-results/pages',
  workers: 1,
  reporter: 'list',
  webServer: {command:'npm run preview:pages', url:baseURL},
  use: {baseURL, channel:process.platform === 'win32' ? 'msedge' : undefined},
  projects: [
    {name:'desktop', use:{viewport:{width:1440,height:900}}},
    {name:'mobile', use:{viewport:{width:390,height:844}}},
  ],
});
