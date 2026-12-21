import { defineConfig } from '@playwright/test';

const baseURL = process.env.E2E_URL || 'http://127.0.0.1:4271';
const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : 'python';
export default defineConfig({
  testDir: './e2e',
  timeout: 45000,
  workers: 1,
  reporter: [['list'], ['json', {outputFile: 'test-results/results.json'}]],
  use: {
    baseURL, channel: process.platform === 'win32' ? 'msedge' : undefined,
    viewport: { width: 1440, height: 1024 },
    screenshot: 'only-on-failure', trace: 'retain-on-failure',
  },
  webServer: process.env.E2E_URL ? undefined : [
    { command: python+' -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8431 --no-access-log',
      cwd: '..', url: 'http://127.0.0.1:8431/api/ready', timeout: 90000 },
    { command: 'npm run preview -- --mode e2e --host 127.0.0.1 --port 4271 --strictPort', url: baseURL },
  ],
});
