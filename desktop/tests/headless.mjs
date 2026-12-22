// Runs the Electron Playwright E2E suite headlessly inside Xvfb on Linux.
import { spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';

const cli = createRequire(import.meta.url).resolve('@playwright/test/cli');
const args = [cli, 'test', ...process.argv.slice(2)];
const env = { ...process.env };
delete env.WAYLAND_DISPLAY;

let result;
if (process.platform === 'linux' && !process.env.SILENT_CARTOGRAPHER_TEST_XVFB) {
  if (spawnSync('xvfb-run', ['--help'], { stdio: 'ignore' }).error) {
    console.error('Install xvfb-run (xorg-x11-server-Xvfb) to run headless desktop tests.');
    process.exit(2);
  }
  result = spawnSync('xvfb-run', ['-a', '-s', '-screen 0 1920x1080x24', process.execPath, ...args], {
    stdio: 'inherit',
    env: { ...env, SILENT_CARTOGRAPHER_TEST_XVFB: '1' },
  });
} else {
  result = spawnSync(process.execPath, args, { stdio: 'inherit', env });
}
process.exit(result.status ?? 1);
