import {cpSync, copyFileSync, mkdirSync, readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';
const root=dirname(fileURLToPath(import.meta.url));
const dist=join(root,'dist');
mkdirSync(dist,{recursive:true});
cpSync(join(root,'public'),dist,{recursive:true,force:true});
copyFileSync(join(root,'src','styles.css'),join(dist,'style.css'));
// Compile success is not enough: reject elements unsupported by the bundled React.
const sandbox={module:{exports:{}},exports:{},console};
sandbox.exports=sandbox.module.exports;
runInNewContext(readFileSync(join(dist,'vendor/react.production.min.js'),'utf8'),sandbox);
const react=sandbox.module.exports;
if (!react.Fragment && /\bReact\.Fragment\b/.test(readFileSync(join(dist,'app.js'),'utf8'))) {
  throw new Error('Compiled interface requires React.Fragment, unsupported by bundled React '+react.version);
}
console.log('Static assets copied to frontend/dist');
