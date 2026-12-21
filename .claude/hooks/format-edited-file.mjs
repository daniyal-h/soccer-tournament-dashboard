// PostToolUse hook: formats the single file changed by an Edit, Write or MultiEdit call.
//   backend/**/*.py -> Ruff (backend venv), using backend/pyproject.toml
//   frontend/**     -> Prettier (frontend/node_modules), using frontend/.prettierrc and .prettierignore
//   anything else   -> skipped
// Formatting only: no lint fixes. CI remains the authoritative formatting gate.
//
// Exit 0: formatted, skipped, or formatter unavailable (warning shown to the user and Claude).
// Exit 2: the formatter ran and failed (stderr is shown to the user and Claude).
//
// Test-only overrides, for checking the hook in isolation. Do not set them in normal sessions.
// Each replaces the formatter executable; neither can turn formatting off, and while one is set
// every run prints a warning saying so.
//   FORMAT_HOOK_RUFF=<path>      Ruff executable to run instead of the backend venv's ruff
//   FORMAT_HOOK_PRETTIER=<path>  prettier.cjs to run with Node instead of frontend/node_modules
// Point one at a missing path to test the "formatter unavailable" warning.

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.env.CLAUDE_PROJECT_DIR || process.cwd());
const input = JSON.parse(readFileSync(0, 'utf8') || '{}');
const filePath = input.tool_input?.file_path;
if (!filePath) process.exit(0);

const abs = path.resolve(root, filePath);
const rel = path.relative(root, abs).split(path.sep).join('/');
if (rel.startsWith('../') || path.isAbsolute(rel)) process.exit(0);

// Never touch files covered by the permission deny rules.
const name = path.basename(rel);
if (
  name === '.env' ||
  name.startsWith('.env.') ||
  /(^|\/)secrets\//.test(rel) ||
  /\.(pem|key)$/.test(name)
) {
  process.exit(0);
}

let job;
if (rel.startsWith('backend/') && rel.endsWith('.py')) {
  const venvRuff = [
    'backend/venv/Scripts/ruff.exe',
    'backend/venv/bin/ruff',
    'backend/.venv/Scripts/ruff.exe',
    'backend/.venv/bin/ruff',
    'backend/wsl-venv/bin/ruff',
  ]
    .map((p) => path.join(root, p))
    .find((p) => existsSync(p));
  const override = process.env.FORMAT_HOOK_RUFF;
  job = {
    label: 'Ruff',
    overrideVar: override ? 'FORMAT_HOOK_RUFF' : null,
    exe: override || venvRuff,
    args: ['format', '--force-exclude', abs],
    cwd: path.join(root, 'backend'),
  };
} else if (rel.startsWith('frontend/')) {
  const local = path.join(root, 'frontend/node_modules/prettier/bin/prettier.cjs');
  const override = process.env.FORMAT_HOOK_PRETTIER;
  const script = override || (existsSync(local) ? local : undefined);
  job = {
    label: 'Prettier',
    overrideVar: override ? 'FORMAT_HOOK_PRETTIER' : null,
    exe: script && process.execPath,
    script,
    args: [script, '--write', '--ignore-unknown', '--no-color', abs],
    cwd: path.join(root, 'frontend'),
  };
  if (script && !existsSync(script)) job.exe = undefined;
} else {
  process.exit(0);
}

const warnings = [];
if (job.overrideVar) warnings.push(`${job.overrideVar} test override is set for this run.`);

function warn(lines) {
  const msg = `Formatting hook: ${lines.join(' ')}`;
  process.stdout.write(
    JSON.stringify({
      systemMessage: msg,
      hookSpecificOutput: { hookEventName: 'PostToolUse', additionalContext: msg },
    }),
  );
  process.exit(0);
}

const unavailable = `${job.label} is unavailable, so ${rel} was NOT formatted. Format it manually or rely on CI; do not report formatting as verified.`;
if (!job.exe) warn([...warnings, unavailable]);

const result = spawnSync(job.exe, job.args, { cwd: job.cwd, encoding: 'utf8', timeout: 25000 });

if (result.error) {
  if (result.error.code === 'ETIMEDOUT') {
    process.stderr.write(`Formatting hook: ${job.label} timed out on ${rel}.\n`);
    process.exit(2);
  }
  warn([...warnings, `${unavailable} (${result.error.code})`]);
}

if (result.status !== 0) {
  const detail = (result.stderr || result.stdout || '').trim().split('\n').slice(0, 10).join('\n');
  process.stderr.write(
    `Formatting hook: ${job.label} failed on ${rel} (exit ${result.status}). The file was left as written.\n${detail}\n`,
  );
  process.exit(2);
}

if (warnings.length) warn([...warnings, `${job.label} formatted ${rel}.`]);
process.exit(0);
