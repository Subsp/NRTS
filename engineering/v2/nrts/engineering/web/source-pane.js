// The editor owns its DOM and worker. The NRTS host owns the project and all write operations.
import * as m from './monaco/editor.js'
import {words} from './source-words.js'

globalThis.MonacoEnvironment={getWorker:()=>new Worker('/monaco/worker.js',{type:'module'})}
const {editor,languages,Range,Uri}=m
const at=p=>({line:p.lineNumber-1,column:p.column-1})
const range=r=>new Range(r.start.line+1,r.start.character+1,r.end.line+1,r.end.character+1)
const uri=file=>Uri.from({scheme:'nrts',path:'/'+file})
const plain=value=>({value:'```text\n'+String(value).replaceAll('```','ʼʼʼ')+'\n```',isTrusted:false,supportHtml:false})
let host,buffer,pane,mark
const call=async(action,position,token)=>{
 const atStart=buffer,version=buffer.getVersionId()
 try{
  const value=await host.query(action,position?at(position):{})
  if(atStart===buffer&&version===buffer.getVersionId()&&!token?.isCancellationRequested)return value
 }catch(err){if(!token?.isCancellationRequested&&atStart===buffer)host.problem(err)}
}
const kinds=['Text','Method','Function','Constructor','Field','Variable','Class','Interface','Module','Property','Unit','Value','Enum','Keyword','Snippet','Color','File','Reference','Folder','EnumMember','Constant','Struct','Event','Operator','TypeParameter']
function register(id){
 languages.register({id,extensions:['.'+id]})
 languages.setLanguageConfiguration(id,{
  comments:{lineComment:'//',blockComment:['/*','*/']},
  brackets:[['{','}'],['[',']'],['(',')']],
  autoClosingPairs:[['{','}'],['[',']'],['(',')'],['"','"'],["'","'"]].map(([open,close])=>({open,close,notIn:['comment','string']})),
  indentationRules:{increaseIndentPattern:/\{\s*(?:\/\/.*)?$/,decreaseIndentPattern:/^\s*\}/}
 })
 languages.setMonarchTokensProvider(id,{
  keywords:words[id],tokenizer:{
   root:[
    [/\/\/.*$/,'comment'],[/\/\*/,'comment','@block'],
    [/"(?:[^"\\]|\\.)*"?/,'string'],[/'(?:[^'\\]|\\.)*'?/,'identifier'],
    [/\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b/,'number'],
    [/[a-zA-Z_]\w*(?=\s*::)/,'type.identifier'],
    [/[a-zA-Z_]\w*/,{cases:{'@keywords':'keyword','@default':'identifier'}}],
    [/[{}()[\]]/,'@brackets'],[/[.:,;=+*/<>!&|~?@^%-]+/,'delimiter']
   ],
   block:[[/[^*/]+/,'comment'],[/\*\//,'comment','@pop'],[/[*/]/,'comment']]
  }
 })
 languages.registerCompletionItemProvider(id,{
  triggerCharacters:['.',':'],
  async provideCompletionItems(model,p,context,token){
   const r=await call('completion',p,token),word=model.getWordUntilPosition(p)
   const fallback=new Range(p.lineNumber,word.startColumn,p.lineNumber,p.column)
   return {incomplete:!!r?.isIncomplete,suggestions:(r?.items||r||[]).map((x,index)=>({
    label:x.label,detail:x.detail,kind:languages.CompletionItemKind[kinds[x.kind-1]]??languages.CompletionItemKind.Text,
    insertText:x.textEdit?.newText??x.insertText??x.label,// Preserve the language server's order (local ports before inherited library members).
    sortText:x.sortText??String(index).padStart(7,'0'),
    insertTextRules:x.insertTextFormat===2?languages.CompletionItemInsertTextRule.InsertAsSnippet:undefined,
    range:x.textEdit?.range?range(x.textEdit.range):fallback
   }))}
  }
 })
 languages.registerHoverProvider(id,{
  async provideHover(model,p,token){
   const v=await call('hover',p,token)
   if(!v?.contents)return
   return {contents:[v.contents].flat().map(t=>plain(t.value??t)),range:v.range?range(v.range):undefined}
  }
 })
 languages.registerSignatureHelpProvider(id,{
  signatureHelpTriggerCharacters:['(',','],signatureHelpRetriggerCharacters:[','],
  async provideSignatureHelp(model,p,token){
   const r=await call('signatureHelp',p,token)
   if(!r?.signatures?.length)return
   return {value:{activeSignature:r.activeSignature||0,activeParameter:r.activeParameter||0,
    signatures:r.signatures.map(s=>({label:s.label,parameters:(s.parameters||[]).map(a=>({label:a.label}))}))},dispose(){}}
  }
 })
 const locations=async(action,p,token)=>{
  const x=await call(action,p,token)
  return (x?[x].flat():[]).filter(l=>l.file&&l.range).map(l=>({uri:uri(l.file),range:range(l.range)}))
 }
 languages.registerDefinitionProvider(id,{provideDefinition:(model,p,t)=>locations('definition',p,t)})
 languages.registerReferenceProvider(id,{provideReferences:(model,p,c,t)=>locations('references',p,t)})
 languages.registerDocumentSymbolProvider(id,{async provideDocumentSymbols(model,token){
  const map=s=>({name:s.name,detail:s.detail||'',kind:s.kind-1,tags:[],range:range(s.range),
   selectionRange:range(s.selectionRange||s.range),children:s.children?.map(map)})
  return ((await call('documentSymbol',null,token))||[]).filter(s=>s.range).map(map)
 }})
}
register('sysml')
register('kerml')
editor.defineTheme('nrts-paper',{
 base:'vs',inherit:true,
 rules:[
  {token:'keyword',foreground:'9425AC'},{token:'identifier',foreground:'18357A'},
  {token:'type.identifier',foreground:'087889'},{token:'number',foreground:'007E58'},
  {token:'comment',foreground:'488052'},{token:'string',foreground:'A42E21'},
  {token:'delimiter',foreground:'373D47'}
 ],
 colors:{
  'editor.lineHighlightBackground':'#FFF9E8','editor.lineHighlightBorder':'#00000000',
  'editorCursor.foreground':'#A66B00','editor.selectionBackground':'#FFDD77A3',
  'editor.inactiveSelectionBackground':'#FFE391AC','editorLineNumber.foreground':'#81909A',
  'editorLineNumber.activeForeground':'#202A31','editorIndentGuide.background1':'#E2E6E9',
  'editorIndentGuide.activeBackground1':'#B3BCC2','focusBorder':'#C99523',
  'editorSuggestWidget.selectedBackground':'#FFE595','editorSuggestWidget.selectedForeground':'#242A31'
 }
})
editor.registerEditorOpener({openCodeEditor(source,resource,selection){
 if(resource.scheme!=='nrts'||resource.toString()===buffer.uri.toString())return false
 host.open(resource.path.slice(1),selection?.startLineNumber||selection?.lineNumber||1)
 return true
}})
function install(api){
 host=api
 pane=editor.create(document.getElementById('code'),{
  model:null,theme:'nrts-paper',fontFamily:'"SF Mono", Menlo, Consolas, "Microsoft YaHei UI", monospace',
  fontSize:14,lineHeight:23,fontLigatures:false,automaticLayout:true,minimap:{enabled:false},
  padding:{top:7,bottom:12},lineNumbersMinChars:3,glyphMargin:false,scrollBeyondLastLine:false,
  scrollbar:{verticalScrollbarSize:10,horizontalScrollbarSize:10},renderLineHighlight:'all',
  // The standalone word highlighter races cross-file model disposal. Use syntax selection and the graph link.
  occurrencesHighlight:'off',links:false,stickyScroll:{enabled:false},unicodeHighlight:{ambiguousCharacters:false,nonBasicASCII:false},
  readOnly:true,renderValidationDecorations:'on',wordWrap:'off',folding:true,showFoldingControls:'mouseover',
  overviewRulerBorder:false,overviewRulerLanes:2,ariaLabel:'SysML 模型原文'
 })
 mark=pane.createDecorationsCollection()
 pane.onDidChangeModelContent(()=>{mark.clear();host.change(buffer.getValue())})
 pane.onDidChangeCursorPosition(e=>{mark.clear();host.cursor(at(e.position),e.source)})
 pane.addCommand(m.KeyMod.CtrlCmd|m.KeyCode.KeyS,()=>host.save())
 pane.addCommand(m.KeyMod.CtrlCmd|m.KeyCode.KeyB,()=>host.toggle('explorer'))
 pane.addCommand(m.KeyMod.CtrlCmd|m.KeyMod.Alt|m.KeyCode.KeyB,()=>host.toggle('ai'))
 pane.addCommand(m.KeyMod.Alt|m.KeyCode.KeyD,()=>host.toggle('diagram'))
 return {
  open(doc,editable){
   const prev=buffer
   buffer=editor.createModel(doc.text,/\.kerml$/i.test(doc.name)?'kerml':'sysml',uri(doc.name))
   buffer.updateOptions({tabSize:4,insertSpaces:true})
   pane.setModel(buffer);prev?.dispose()
   pane.updateOptions({readOnly:!editable,readOnlyMessage:{value:host.reason()}})
   return buffer.getValue()
  },
  reset(text){pane.pushUndoStop();pane.executeEdits('nrts',[{range:buffer.getFullModelRange(),text}]);pane.pushUndoStop()},
  focus(){pane.focus()},
  find(){pane.focus();pane.trigger('keyboard','actions.find')},
  wrap(wrap){pane.updateOptions({wordWrap:wrap?'on':'off'})},
  reveal(r,select=false){
   const z=range(r)
   pane.revealRangeInCenterIfOutsideViewport(z)
   if(select)pane.setSelection(z)
   else pane.setPosition(z.getStartPosition())
   mark.set([{range:z,options:{inlineClassName:'nrts-reveal',isWholeLine:z.isEmpty()}}])
  },
  position(){return at(pane.getPosition())},
  mark(diagnostics){
   const severity=[0,m.MarkerSeverity.Error,m.MarkerSeverity.Warning,m.MarkerSeverity.Info,m.MarkerSeverity.Hint]
   editor.setModelMarkers(buffer,'opensysml',diagnostics.filter(t=>t.range).map(t=>({
    severity:severity[t.severity]||m.MarkerSeverity.Info,message:t.message,source:'OpenSysML',
    ...range(t.range)
   })))
  },
  dispose(){pane.dispose();buffer?.dispose()}
 }
}
window.installSourceEditor=install
