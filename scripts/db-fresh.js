/**
 * Run docker compose for Postgres with down -v and up -d.
 * Uses paths resolved from this repo root so it works when the shell cwd
 * is wrong (e.g. UNC path under WSL causing "Defaulting to Windows directory").
 */
const path = require('path');
const { execSync } = require('child_process');

const repoRoot = path.resolve(__dirname, '..');
const infraDir = path.join(repoRoot, 'infra');
const composeFile = path.join(infraDir, 'compose.postgres.yml');
const envFile = path.join(infraDir, '.env.postgres');

const cmd = `docker compose -f "${composeFile}" --env-file "${envFile}" down -v && docker compose -f "${composeFile}" --env-file "${envFile}" up -d`;
execSync(cmd, { stdio: 'inherit', cwd: infraDir });
