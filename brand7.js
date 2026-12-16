const r=require('resedit'),fs=require('fs')
const pe=r.NtExecutable.from(fs.readFileSync('node_modules/electron/dist/electron.exe')),res=r.NtExecutableResource.from(pe)
let ico=r.Data.IconFile.from(fs.readFileSync('Sideby/resources/app/icon.ico'))
r.Resource.IconGroupEntry.replaceIconsForResource(res.entries,1,1033,ico.icons.map(x=>x.data))
const v=r.Resource.VersionInfo.fromEntries(res.entries)[0]
v.setStringValues({lang:1033,codepage:1200},{CompanyName:'Sideby',FileDescription:'Sideby 比邻',InternalName:'Sideby',OriginalFilename:'Sideby.exe',ProductName:'Sideby 比邻'})
v.setFileVersion(0,7,0,0);v.setProductVersion(0,7,0,0);v.outputToResourceEntries(res.entries)
res.outputResource(pe);fs.writeFileSync('Sideby/Sideby.exe',Buffer.from(pe.generate()))
console.log('icon sizes',ico.icons.map(x=>x.width))


