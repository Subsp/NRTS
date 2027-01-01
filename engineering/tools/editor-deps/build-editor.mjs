// Maintainer build only. Ship offline files to the loopback host. No runtime npm/CDN.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {buildSync,version} from 'esbuild'
import {fileURLToPath} from 'node:url'
import {join,resolve} from 'node:path'
process.chdir(fileURLToPath(new URL('.',import.meta.url)))
const deps=resolve('node_modules')
const out=resolve('../../v2/nrts/engineering/web/monaco')
mkdirSync(out,{recursive:true})
const read=f=>readFileSync(join(deps,f),'utf8')
for(const [name,v] of Object.entries(JSON.parse(readFileSync('package.json')).dependencies)){
 if(JSON.parse(read(name+'/package.json')).version!==v)throw Error('Unexpected version for '+name)
}
if(version!=='0.25.12')throw Error('esbuild 0.25.12 required')
for(const [name,entry] of [['editor','editor/edcore.main'],['split','base/browser/ui/splitview/splitview'],['worker','editor/editor.worker']]){
 buildSync({
  entryPoints:[join(deps,'monaco-editor/esm/vs',entry+'.js')],target:'es2022',bundle:true,minify:true,
  format:'esm',legalComments:'none',banner:{js:'/*! Monaco Editor 0.55.1 (c) Microsoft Corporation. MIT. See NOTICES.txt. */'},
  assetNames:'[name]',loader:{'.ttf':'file'},outfile:join(out,name+'.js'),logLevel:'info'
 })
}
const notices=['monaco-editor/LICENSE','monaco-editor/ThirdPartyNotices.txt','dompurify/LICENSE','marked/LICENSE.md']
writeFileSync(join(out,'NOTICES.txt'),notices.map(f=>f+'\n\n'+read(f)).join('\n\n'))
