"""Install independently downloaded Google SDK and Gradle artifacts into Lab."""
from pathlib import Path
import hashlib
import copy
import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT/'build/local/fresh-env'
STAGE = CACHE/'sdk-stage'
LAB = '/data/data/io.github.local.termux/files'
VIRTUAL = '/data/data/com.termux/files/usr'
assert not STAGE.exists()
STAGE.mkdir()
repo = ET.fromstring((CACHE/'android-repository.xml').read_bytes())
provenance = []

def extract(archive, dest, strip=0):
    dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            parts = Path(info.filename).parts[strip:]
            if not parts:
                continue
            p=dest.joinpath(*parts)
            assert p.resolve().is_relative_to(dest.resolve())
            if info.is_dir():
                p.mkdir(parents=True,exist_ok=True)
            else:
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(z.read(info))
                p.chmod((info.external_attr>>16)&0o777 or 0o644)

for package, target in [('platforms;android-36','platforms/android-36'),
                        ('platforms;android-37.0','platforms/android-37.0'),
                        ('build-tools;37.0.0','build-tools/37.0.0'),
                        ('cmdline-tools;19.0','cmdline-tools/19.0')]:
    meta=next(a for a in repo.findall('remotePackage') if a.get('path')==package)
    arch=next(a for a in meta.findall('./archives/archive') if a.findtext('host-os') in [None,'linux'])
    filename=arch.findtext('./complete/url')
    archive=CACHE/filename
    assert hashlib.sha1(archive.read_bytes()).hexdigest()==arch.findtext('./complete/checksum')
    extract(archive,STAGE/'sdk'/target,1)
    if package in ['platforms;android-37.0', 'cmdline-tools;19.0']:
        local=copy.deepcopy(meta)
        local.tag='localPackage'
        local.set('obsolete','false')
        for tag in ['archives','channelRef']:
            node=local.find(tag)
            if node is not None: local.remove(node)
        api=local.find('./type-details/api-level')
        # The Java SDK manager uses integer API levels; 37.0 has minor level zero.
        if api is not None and api.text=='37.0': api.text='37'
        metadata=ET.Element('{http://schemas.android.com/repository/android/common/02}repository',
            {'xmlns:sdk':'http://schemas.android.com/sdk/android/repo/repository2/03',
             'xmlns:generic':'http://schemas.android.com/repository/android/generic/02'})
        metadata.append(copy.deepcopy(next(x for x in repo.findall('license') if x.get('id')=='android-sdk-license')))
        metadata.append(local)
        (STAGE/'sdk'/target/'package.xml').write_text(ET.tostring(metadata,encoding='unicode'))
    provenance.append(dict(package=package,url='https://dl.google.com/android/repository/'+filename,sha256=hashlib.sha256(archive.read_bytes()).hexdigest()))

build=STAGE/'sdk/build-tools/37.0.0'
for name in ['aapt','aapt2','aidl','zipalign','apksigner','d8']:
    p=build/name
    p.write_text('#!'+VIRTUAL+'/bin/sh\nexec '+VIRTUAL+'/bin/'+name+' "$@"\n')
    p.chmod(0o755)
extract(CACHE/'gradle-9.2.1-bin.zip',STAGE/'gradle')

def root(command):
    return subprocess.check_output(['su','-M','-c',command],text=True)

print(root('mkdir -p '+LAB+'/home/Android '+LAB+'/home/.local/opt; cp -a '+str(STAGE/'sdk')+' '+LAB+'/home/Android/Sdk; cp -a '+str(STAGE/'gradle/gradle-9.2.1')+' '+LAB+'/home/.local/opt/gradle-9.2.1'),end='')
print(root('chown -R 10671:10671 '+LAB+'/home/Android '+LAB+'/home/.local/opt/gradle-9.2.1; chown 10671:10671 '+LAB+'/home/.local/opt; restorecon -DRF '+LAB+'/home/Android '+LAB+'/home/.local/opt'),end='')
(CACHE/'sdk-provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
shutil.rmtree(STAGE)
print('Fresh SDK API 36/37.0, build tools 37.0.0, command line tools and Gradle 9.2.1 installed.')
