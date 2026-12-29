"""Install a fresh official Termux userland in Lab, using isolated PRoot bindings.

The original environment supplies only package names/version inventories, never
installed binaries or libraries. Bootstrap and runner packages are downloaded
from upstream and verified before installation. Subsequent packages use apt.
"""
from pathlib import Path
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT/'build/local/fresh-env'
STAGE = CACHE/'stage'
LAB = '/data/data/io.github.local.termux/files'
VIRTUAL = '/data/data/com.termux/files'
UID = 10671

def privileged(command):
    return subprocess.check_output(['su','-M','-c',command],text=True)

def write(relative, text, mode=0o700):
    p = STAGE/relative
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    p.chmod(mode)

index = {}
for block in (CACHE/'Packages').read_text().split('\n\n'):
    fields = dict(line.split(': ',1) for line in block.splitlines() if ': ' in line and not line.startswith(' '))
    if fields.get('Package'):
        index[fields['Package']] = fields
assert not STAGE.exists(), 'Stage already exists; inspect before resuming'
STAGE.mkdir(mode=0o700)
prefix = STAGE/'dev/usr'
prefix.mkdir(parents=True)
release = json.loads((CACHE/'bootstrap-release.json').read_text())
asset = next(a for a in release['assets'] if a['name']=='bootstrap-aarch64.zip')
archive = CACHE/asset['name']
assert 'sha256:'+hashlib.sha256(archive.read_bytes()).hexdigest() == asset['digest']
with zipfile.ZipFile(archive) as z:
    for info in z.infolist():
        if info.filename == 'SYMLINKS.txt':
            continue
        dest = prefix/info.filename
        assert dest.resolve().is_relative_to(prefix.resolve())
        if info.is_dir():
            dest.mkdir(parents=True,exist_ok=True)
        else:
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(z.read(info))
            dest.chmod((info.external_attr>>16)&0o777 or 0o600)
    for line in z.read('SYMLINKS.txt').decode().splitlines():
        target, name = line.split('←')
        dest = prefix/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.symlink_to(target)

runner = STAGE/'dev/runner'
for name in ['proot','libtalloc','libandroid-shmem']:
    pkg = index[name]
    archive = CACHE/Path(pkg['Filename']).name
    if not archive.exists():
        archive.write_bytes(urllib.request.urlopen('https://packages.termux.dev/apt/termux-main/'+pkg['Filename'],timeout=60).read())
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == pkg['SHA256']
    unpack = CACHE/('unpack-'+name)
    subprocess.run(['dpkg-deb','-x',str(archive),str(unpack)],check=True)
    shutil.copytree(unpack/'data/data/com.termux/files/usr',runner,symlinks=True,dirs_exist_ok=True)
    shutil.rmtree(unpack)
    print('Verified fresh runner package:',name,pkg['Version'],flush=True)

for name in ['dev/tmp','dev/var/log','dev/cache/apt/archives/partial','home/projects']:
    (STAGE/name).mkdir(parents=True,exist_ok=True)
write('usr/bin/lab-dev',f'''#!/system/bin/sh
# All com.termux paths below are virtual PRoot destinations inside Lab.
lab_base='{LAB}'
lab_dev="$lab_base/dev"
export PROOT_TMP_DIR="$lab_dev/tmp"
export PROOT_LOADER="$lab_dev/runner/libexec/proot/loader"
export PROOT_LOADER_32="$lab_dev/runner/libexec/proot/loader32"
export PROOT_NO_SECCOMP=1
unset LD_PRELOAD PYTHONHOME PYTHONPATH GIT_EXEC_PATH GIT_TEMPLATE_DIR GIT_CONFIG_NOSYSTEM GIT_ATTR_NOSYSTEM npm_config_prefix
export LD_LIBRARY_PATH="$lab_dev/runner/lib"
cd "$lab_base/home/projects" || exit 1
if [ "$#" -eq 0 ]; then
    set -- '{VIRTUAL}/usr/bin/bash' --noprofile --rcfile '{VIRTUAL}/usr/etc/lab-dev.bashrc' -i
fi
exec "$lab_dev/runner/bin/proot" \
  -b "$lab_base/..:/data/data/com.termux" \
  -b "$lab_dev/usr:{VIRTUAL}/usr" \
  -b "$lab_base/home:{VIRTUAL}/home" \
  -b "$lab_dev/cache:/data/data/com.termux/cache" \
  -b "$lab_dev/usr:/usr" -b "$lab_dev/usr/bin:/bin" \
  -b "$lab_dev/usr/lib:/lib" \
  -b "$lab_dev/usr/tmp:/tmp" \
  -w "$lab_base/home/projects" \
  '{VIRTUAL}/usr/bin/env' -i \
  HOME="$lab_base/home" PREFIX='{VIRTUAL}/usr' \
  SHELL='{VIRTUAL}/usr/bin/bash' \
  PATH="$lab_base/home/bin:$lab_base/home/.local/bin:{VIRTUAL}/usr/bin:/system/bin:/system/xbin" \
  TERM="${{TERM:-xterm-256color}}" LANG=en_US.UTF-8 \
  TMPDIR='{VIRTUAL}/usr/tmp' LD_LIBRARY_PATH='{VIRTUAL}/usr/lib' \
  SSL_CERT_FILE='{VIRTUAL}/usr/etc/tls/cert.pem' \
  OPENSSL_CONF='{VIRTUAL}/usr/etc/tls/openssl.cnf' \
  LAB_DEV_ENV=1 COLORTERM=truecolor \
  "$@"
''')
write('dev/usr/etc/lab-dev.bashrc',f'''# Fresh development userland; keep original app files private.
PS1='Lab-dev:\\w $ '
export PS1
export JAVA_HOME='{VIRTUAL}/usr/lib/jvm/java-21-openjdk'
export ANDROID_HOME="$HOME/Android/Sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export PATH="$JAVA_HOME/bin:$HOME/bin:$HOME/.local/bin:$HOME/.npm-global/bin:{VIRTUAL}/usr/bin:$ANDROID_HOME/cmdline-tools/19.0/bin:/system/bin:/system/xbin"
''')
names = [line.split('\t')[0] for line in (CACHE/'packages.tsv').read_text().splitlines()]
assert all(n in index for n in names)
names += ['cmake','ninja','gradle']
write('dev/install-packages.sh', '''#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
export DPKG_COLORS=never
apt-get -o APT::Update::Error-Mode=any update
apt-get -y -o Dpkg::Options::=--force-confold full-upgrade
apt-get -y -o Dpkg::Options::=--force-confold install '''+' '.join(shlex.quote(n) for n in sorted(set(names)))+'''
apt-get clean
printf '\\nLAB_PACKAGES_COMPLETE\\n'
''')
write('dev/source-inventory.json',json.dumps(dict(package_names=names,bootstrap=asset,source='fresh upstream downloads, no migrated environment'),indent=2),0o600)
assert privileged('test ! -e '+LAB+'/dev && echo fresh').strip()=='fresh'
print(privileged('cp -a '+shlex.quote(str(STAGE))+'/. '+LAB+'/'),end='')
print(privileged('chown -R 10671:10671 '+LAB+'/dev '+LAB+'/usr/bin/lab-dev'),end='')
print(privileged('chown 10671:10671 '+' '.join(LAB+s for s in ['', '/usr', '/usr/bin', '/home', '/home/projects'])),end='')
print(privileged('restorecon -DRF '+LAB+'/dev '+LAB+'/usr/bin/lab-dev'),end='')
shutil.rmtree(STAGE)
print('Fresh bootstrap installed in Lab. Existing user sessions are untouched.')
