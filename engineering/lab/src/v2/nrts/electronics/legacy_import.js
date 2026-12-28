// Legacy document-only import. Do not extract any user libraries.
const spec=__CLI__.args;
const source=await eda.sys_FileSystem.readFileFromFileSystem(spec.input);
if(!source||source.size!==spec.size) throw Error('LOCAL_READ_FAILED');
const file=new File([source],'Controller.epro',{type:'application/zip'});
const value=await eda.sys_FileManager.importProjectByProjectFile(file,'JLCEDA Pro',
 {importOption:'ImportDocument',schematicObjectStyle:'custom',associateFootprint:false,associate3DModel:false},
 {operation:'Offline Client Local Path',folderPath:spec.folder,fileFormat:'eprj3'});
if(!value||!value.uuid)throw Error('LOCAL_IMPORT_FAILED');
return {uid:value.uuid,size:source.size};
