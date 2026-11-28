import { createServer } from 'node:http';
import { createReadStream } from 'node:fs';
import { stat } from 'node:fs/promises';
import { resolve, extname, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const port = Number(process.env.PORT || 4173);
const mime = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.png': 'image/png', '.ttf': 'font/ttf' };
const securityHeaders = {
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Permissions-Policy': 'camera=(), geolocation=(), microphone=(self)',
  'Content-Security-Policy': "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self' wss: ws: https: http:; media-src 'self' blob: https: http:; worker-src 'self' blob:"
};
createServer(async (req, res) => {
  let path;
  try { path = decodeURIComponent(new URL(req.url, 'http://localhost').pathname); }
  catch (_) { res.writeHead(400).end(); return; }
  const relative = path === '/' ? '/index.html' : path;
  const prefix = relative.startsWith('/fonts/') || ['/icon.svg','/icon.png','/site.webmanifest','/strings.json'].includes(relative) ? 'public' : '';
  const target = resolve(root, prefix, '.' + relative);
  if (!(target === root || target.startsWith(root + sep))) { res.writeHead(403).end(); return; }
  try {
    const meta = await stat(target);
    if (!meta.isFile()) throw new Error('Not a file');
    res.writeHead(200, { ...securityHeaders, 'Content-Type': (mime[extname(target)] || 'application/octet-stream') + '; charset=utf-8', 'Content-Length': meta.size, 'Cache-Control': 'no-store' });
    createReadStream(target).pipe(res);
  } catch (_) { res.writeHead(404).end('Not found'); }
}).listen(port, '127.0.0.1', () => console.log(`Web development server: http://127.0.0.1:${port}/`));
