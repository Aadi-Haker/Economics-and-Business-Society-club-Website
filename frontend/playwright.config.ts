import { defineConfig, devices } from '@playwright/test';

const reactTestPort = 4176;
const staticTestPort = 4177;

const webServers = [
  {
    command: `npm run dev:react -- --port ${reactTestPort} --bypass-lock`,
    url: `http://127.0.0.1:${reactTestPort}`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
  {
    command: `npm run dev -- --port ${staticTestPort} --bypass-lock`,
    url: `http://127.0.0.1:${staticTestPort}`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
];

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: { baseURL: process.env.PLAYWRIGHT_BASE_URL || `http://127.0.0.1:${reactTestPort}`, trace: 'retain-on-failure', ...devices['Desktop Chrome'] },
  webServer: process.env.PLAYWRIGHT_BASE_URL ? webServers.slice(1) : webServers,
});
