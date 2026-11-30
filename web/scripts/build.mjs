import {readFile,readdir,cp,mkdir,rm,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {resolve,join} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=resolve(fileURLToPath(new URL('..',import.meta.url))),out=join(root,'dist');
const version=JSON.parse(await readFile(join(root,'package.json'),'utf8')).version;
const files=(await readdir(join(root,'src'))).sort();
const input=await Promise.all([...files.map(f=>'src/'+f),'index.html','public/strings.json','public/download-mascot.png','public/lobby-player.jpg','package-lock.json'].map(f=>readFile(join(root,f))));
const revision=createHash('sha256').update(Buffer.concat(input)).digest('hex').slice(0,12);
await rm(out,{recursive:true,force:true});await mkdir(out,{recursive:true});
await cp(join(root,'public'),out,{recursive:true});await cp(join(root,'vendor'),join(out,'vendor'),{recursive:true});await cp(join(root,'src'),join(out,'src'),{recursive:true});
for(const [pkg,dir] of [['ffmpeg','api'],['core','core']]){
  const base=join(root,'node_modules','@ffmpeg',pkg),target=join(out,'vendor','ffmpeg',dir);
  await cp(join(base,'dist','esm'),target,{recursive:true,filter:p=>!p.endsWith('.ts')});
}
for(const name of files.filter(f=>f.endsWith('.js'))){const p=join(out,'src',name),s=await readFile(p,'utf8');await writeFile(p,s.replace(/(from\s+['"])(\.\/[^'"]+\.js)(['"])/g,(_,a,b,c)=>`${a}${b}?v=${revision}${c}`));}
const html=(await readFile(join(root,'index.html'),'utf8')).replace(/(href|src)="(\/src\/[^"?]+|\/lobby-player\.jpg)"/g,(_,a,b)=>`${a}="${b}?v=${revision}"`);
await writeFile(join(out,'index.html'),html.replace('name="syncplayer-version" content="development"',`name="syncplayer-version" content="${version}"`).replaceAll('__SYNCPLAYER_WEB_VERSION__',version));
await writeFile(join(out,'version.json'),JSON.stringify({version,revision},null,2));console.log('Built',out,revision);
