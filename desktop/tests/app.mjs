// Where the E2E suite starts the app: this checkout, or a packaged build named by SILENT_CARTOGRAPHER_TEST_EXECUTABLE.
import path from 'node:path';

export const packagedExecutable = process.env.SILENT_CARTOGRAPHER_TEST_EXECUTABLE || '';
const headlessArgs = process.platform === 'linux' ? ['--ozone-platform=x11', '--no-sandbox'] : [];

// configDir stands in for the app-data folder. Electron on Windows ignores XDG_CONFIG_HOME and APPDATA,
// so there the profile is pinned with --user-data-dir instead (which also skips the one-time profile move).
export function launchOptions(configDir, env) {
  const profileArgs = process.platform === 'win32' ? [`--user-data-dir=${path.join(configDir, 'The Silent Cartographer')}`] : [];
  const args = [...profileArgs, ...headlessArgs];
  const fullEnv = { ...process.env, XDG_CONFIG_HOME: configDir, APPDATA: configDir, ...env };
  return packagedExecutable
    ? { executablePath: packagedExecutable, args, env: fullEnv }
    : { args: [path.resolve('main.cjs'), ...args], env: fullEnv };
}
