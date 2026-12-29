// Where the E2E suite starts the app: this checkout, or a packaged build named by SILENT_CARTOGRAPHER_TEST_EXECUTABLE.
import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';

export const packagedExecutable = process.env.SILENT_CARTOGRAPHER_TEST_EXECUTABLE || '';
const headlessArgs = process.platform === 'linux' ? ['--ozone-platform=x11', '--no-sandbox'] : [];

// Found with the real home: version managers look for their settings there.
function python() {
  if (packagedExecutable || process.env.SILENT_CARTOGRAPHER_PYTHON) return process.env.SILENT_CARTOGRAPHER_PYTHON;
  const windows = process.platform === 'win32';
  const local = path.resolve('..', '.venv', windows ? 'Scripts/python.exe' : 'bin/python');
  return existsSync(local) ? local : execFileSync(windows ? 'python' : 'python3.12', ['-c', 'import sys; print(sys.executable)'], { encoding: 'utf8' }).trim();
}
export const interpreter = python();

// The models and settings that all SG tools share must not be this computer's own.
export function isolated(folder) {
  return { HOME: folder, USERPROFILE: folder, SLASSGEAR_HOME: path.join(folder, 'slassgear'), ASSET_WORKBENCH_HOME: '', ...(interpreter && { SILENT_CARTOGRAPHER_PYTHON: interpreter }) };
}

// configDir stands in for the app-data folder. Electron on Windows ignores XDG_CONFIG_HOME and APPDATA,
// so there the profile is pinned with --user-data-dir instead (which also skips the one-time profile move).
export function launchOptions(configDir, env) {
  const profileArgs = process.platform === 'win32' ? [`--user-data-dir=${path.join(configDir, 'The Silent Cartographer')}`] : [];
  const args = [...profileArgs, ...headlessArgs];
  const fullEnv = { ...process.env, ...isolated(configDir), XDG_CONFIG_HOME: configDir, APPDATA: configDir, ...env };
  return packagedExecutable
    ? { executablePath: packagedExecutable, args, env: fullEnv }
    : { args: [path.resolve('main.cjs'), ...args], env: fullEnv };
}
