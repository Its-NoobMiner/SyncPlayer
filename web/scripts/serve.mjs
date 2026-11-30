import {createServer} from 'node:http';
import {createReadStream} from 'node:fs';
import {stat} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=resolve(fileURLToPath(new URL('..',import.meta.url))), production=process.env.PRODUCTION==='1',base=production?resolve(root,'dist'):root;
const types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.webmanifest':'application/manifest+json','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.ttf':'font/ttf','.mp4':'video/mp4','.vtt':'text/vtt','.wasm':'application/wasm'};
export const headers={'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Permissions-Policy':'camera=(), geolocation=(), microphone=(self)','Content-Security-Policy':"default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self' ws: wss: http: https:; media-src 'self' blob: http: https:; worker-src 'self' blob:"};
createServer(async(req,res)=>{
  try{const url=new URL(req.url,'http://localhost'),path=decodeURIComponent(url.pathname),relative=path==='/'?'/index.html':path;
    if(!/^\/(index\.html|src\/|vendor\/|fonts\/|licenses\/|icon\.|download-mascot\.png|lobby-player\.jpg|downloads\/|site\.webmanifest|strings\.json|qa\/[^/]+\.(mp4|vtt|avi))/.test(relative)){res.writeHead(404).end();return;}
    const publicFile=/^\/(fonts|licenses)\//.test(relative)||/^\/(icon\.|strings\.json|site\.webmanifest|download-mascot\.png|lobby-player\.jpg)/.test(relative),ffmpeg=/^\/vendor\/ffmpeg\/(api|core)\/([^/]+)$/.exec(relative),target=!production&&relative.startsWith('/downloads/')?resolve(root,'dist','.'+relative):!production&&ffmpeg?resolve(base,'node_modules','@ffmpeg',ffmpeg[1]==='api'?'ffmpeg':'core','dist','esm',ffmpeg[2]):resolve(base,!production&&publicFile?'public':'','.'+relative);
    if(!target.startsWith(base+sep)){res.writeHead(403).end();return;}
    const file=await stat(target);if(!file.isFile())throw Error();res.writeHead(200,{...headers,'Content-Type':types[extname(target)]||'application/octet-stream','Content-Length':file.size,'Cache-Control':'no-store'});if(req.method==='HEAD')res.end();else createReadStream(target).pipe(res);
  }catch{res.writeHead(404).end('Not found');}
}).listen(Number(process.env.PORT||4173),'127.0.0.1',()=>console.log('Sync Player: http://127.0.0.1:'+(process.env.PORT||4173)));
