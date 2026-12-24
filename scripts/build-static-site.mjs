import { cp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const projectRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const outputDirectory = resolve(projectRoot, 'frontend', 'dist', 'site');

await rm(outputDirectory, { recursive: true, force: true });
await mkdir(outputDirectory, { recursive: true });

for (const entry of ['css', 'js', 'assets']) {
  await cp(resolve(projectRoot, entry), resolve(outputDirectory, entry), { recursive: true });
}

const html = await readFile(resolve(projectRoot, 'index.html'), 'utf8');
await writeFile(
  resolve(outputDirectory, 'index.html'),
  html
    .replace(/(href|src)=(["'])(css|js|assets)\//g, '$1=$2/$3/')
    .replace(/url\((["']?)assets\//g, 'url($1/assets/'),
);

const appScript = await readFile(resolve(projectRoot, 'js', 'app.js'), 'utf8');
await writeFile(
  resolve(outputDirectory, 'js', 'app.js'),
  appScript.replace(/(["'`])assets\//g, '$1/assets/'),
);