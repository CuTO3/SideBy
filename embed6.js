const r=require('resedit'),fs=require('fs')
const pe=r.NtExecutable.from(fs.readFileSync('node_modules/electron/dist/electron.exe')),res=r.NtExecutableResource.from(pe)
let ico=r.Data.IconFile.from(fs.readFileSync('offline/resources/app/icon.ico'))
r.Resource.IconGroupEntry.replaceIconsForResource(res.entries,1,1033,ico.icons.map(x=>x.data))
const v=r.Resource.VersionInfo.fromEntries(res.entries)[0]
v.setStringValues({lang:1033,codepage:1200},{CompanyName:'CuCl',FileDescription:'CuCl Live Studio',InternalName:'CuClStudio',OriginalFilename:'CuClStudio.exe',ProductName:'CuCl Live Studio'})
v.setFileVersion(0,6,1,0);v.setProductVersion(0,6,1,0);v.outputToResourceEntries(res.entries)
res.outputResource(pe);fs.writeFileSync('offline/CuClStudio.exe',Buffer.from(pe.generate()))
console.log('icon sizes',ico.icons.map(x=>x.width))

