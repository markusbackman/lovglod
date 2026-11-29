// Liten utvecklingsserver: statiska filer + POST /shot?name=x som sparar
// en skärmbild (data-URL i kroppen) i shots/. Inga beroenden.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.dirname(fileURLToPath(import.meta.url));
const port = Number(process.env.PORT || 8770);
const types = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg',
  '.ttf': 'font/ttf', '.json': 'application/json' };

http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x');
  if (req.method === 'POST' && url.pathname === '/shot') {
    const name = (url.searchParams.get('name') || 'shot').replace(/[^a-z0-9_-]/gi, '');
    const chunks = [];
    req.on('data', c => chunks.push(c));
    req.on('end', () => {
      const data = Buffer.concat(chunks).toString();
      const m = /^data:image\/(png|jpeg);base64,(.*)$/s.exec(data);
      if (!m) { res.writeHead(400); res.end('bad'); return; }
      fs.mkdirSync(path.join(root, 'shots'), { recursive: true });
      const file = path.join(root, 'shots', name + (m[1] === 'png' ? '.png' : '.jpg'));
      fs.writeFileSync(file, Buffer.from(m[2], 'base64'));
      res.writeHead(200); res.end(file);
    });
    return;
  }
  let p = decodeURIComponent(url.pathname);
  if (p.endsWith('/')) p += 'index.html';
  const file = path.join(root, path.normalize(p));
  if (!file.startsWith(root)) { res.writeHead(403); res.end(); return; }
  fs.readFile(file, (err, buf) => {
    if (err) { res.writeHead(404); res.end('not found'); return; }
    res.writeHead(200, { 'Content-Type': types[path.extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-store' });
    res.end(buf);
  });
}).listen(port, () => console.log('Visionite Arena: http://localhost:' + port));
