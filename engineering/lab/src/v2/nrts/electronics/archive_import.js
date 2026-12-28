// For large archives only. Read the disposable, explicit local copy in the session's own folder.
const spec=__CLI__.args;
const source=await eda.sys_FileSystem.readFileFromFileSystem(spec.input);
if(!source||source.size!==spec.size)throw Error('LOCAL_READ_FAILED');
const result=await eda.sys_FileManager.importProjectByProjectFile(source,'JLCEDA Pro',{},
 {operation:'Offline Client Local Path',folderPath:spec.folder,fileFormat:'eprj3'});
if(!result||!result.uuid)throw Error('LOCAL_IMPORT_FAILED');
return {uid:result.uuid,size:source.size};
