import {cpSync, copyFileSync, mkdirSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';
const root=dirname(fileURLToPath(import.meta.url));
const dist=join(root,'dist');
mkdirSync(dist,{recursive:true});
cpSync(join(root,'public'),dist,{recursive:true,force:true});
copyFileSync(join(root,'src','styles.css'),join(dist,'style.css'));
console.log('Static assets copied to frontend/dist');
