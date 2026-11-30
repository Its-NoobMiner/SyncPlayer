import os
from pathlib import Path
import re
import sys

HOST = 'web.sync.sculkmc.ir'
ROOT = '/var/www/syncplayer-web/current'


def patch(text):
    # Only change the policy in the dedicated SyncPlayer vhost.
    if re.findall(r'^\s*server_name\s+([^;]+);', text, re.M) != [HOST] or f'root {ROOT};' not in text:
        raise ValueError('Expected a dedicated SyncPlayer web vhost')
    lines = text.splitlines(keepends=True)
    matches = [index for index, line in enumerate(lines) if 'add_header Content-Security-Policy "' in line]
    if len(matches) != 1:
        raise ValueError('Expected one SyncPlayer web Content-Security-Policy')
    index = matches[0]
    if "script-src 'self' 'wasm-unsafe-eval';" not in lines[index]:
        if "script-src 'self';" not in lines[index]:
            raise ValueError('Unexpected script policy')
        lines[index] = lines[index].replace("script-src 'self';", "script-src 'self' 'wasm-unsafe-eval';", 1)
    text = ''.join(lines)
    if not re.search(r'^\s*location\s+(?:\^~\s+)?/downloads/\s*\{', text, re.M):
        roots = list(re.finditer(r'^([ \t]*)location[ \t]+/[ \t]*\{', text, re.M))
        if len(roots) != 1:
            raise ValueError('Expected one root location in the SyncPlayer web vhost')
        position = roots[0].start()
        downloads = roots[0][1] + 'location ^~ /downloads/ { try_files $uri =404; }\n'
        text = text[:position] + downloads + text[position:]
    if 'location = /api/updates/v1 {' not in text:
        roots = list(re.finditer(r'^([ \t]*)location[ \t]+/[ \t]*\{', text, re.M))
        if len(roots) != 1:
            raise ValueError('Expected one root location in the SyncPlayer web vhost')
        position = roots[0].start()
        indent = roots[0][1]
        routes = (
            'location = /api/updates/v1 { proxy_pass http://127.0.0.1:8770; }',
            'location = /admin/updates { return 308 /admin/updates/; }',
            'location ^~ /admin/updates/ { client_max_body_size 24k; proxy_pass http://127.0.0.1:8770; }',
        )
        text = text[:position] + ''.join(indent + route + '\n' for route in routes) + text[position:]
    return text


if __name__ == '__main__':
    if len(sys.argv) == 1:
        files = re.split(r'^# configuration file (.*):\n', sys.stdin.read(), flags=re.M)
        candidates = [Path(name).resolve() for name, text in zip(files[1::2], files[2::2])
                      if f'server_name {HOST};' in text and f'root {ROOT};' in text]
        if len(candidates) != 1:
            raise SystemExit('Expected one enabled SyncPlayer web vhost')
        patch(candidates[0].read_text())
        print(candidates[0])
    else:
        path = Path(sys.argv[1])
        temp = path.with_name(f'.{path.name}.syncplayer-{os.getpid()}')
        temp.write_text(patch(path.read_text()))
        temp.chmod(path.stat().st_mode & 0o777)
        os.replace(temp, path)
