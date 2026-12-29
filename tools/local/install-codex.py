"""Provision the isolated Lab app from this device's working Codex installation.

Credentials are staged privately outside the repository and never printed.
Only the Lab package is mutated; original files are read-only inputs.
"""
from pathlib import Path
import hashlib
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import tomllib

SOURCE = Path('/data/data/com.termux/files')
TARGET = Path('/data/data/io.github.local.termux/files')
STAGE = SOURCE / 'home/.local/share/termux-lab-provision'
ROOT = Path(__file__).resolve().parents[2]
READELF = str(SOURCE / 'usr/bin/llvm-readelf')
PACKAGE = SOURCE / 'home/.npm-global/lib/node_modules/@mmmbuto/codex-cli-termux/bin'
UID = 10671
copied = set()

def root(command):
    return subprocess.check_output(['su', '-M', '-c', command], text=True).strip()

def relocate_elf(path):
    """Replace only DT_RPATH/DT_RUNPATH string entries, preserving ELF layout."""
    data = bytearray(path.read_bytes())
    if data[:4] != b'\x7fELF':
        return
    assert data[4:6] == b'\x02\x01', path
    phoff = struct.unpack_from('<Q', data, 32)[0]
    entsize, count = struct.unpack_from('<HH', data, 54)
    loads, dynamic = [], None
    for i in range(count):
        typ, flags, off, va, pa, size, memsz, align = struct.unpack_from('<IIQQQQQQ', data, phoff+i*entsize)
        if typ == 1:
            loads.append((va, off, size))
        if typ == 2:
            dynamic = (off, size)
    if not dynamic:
        return
    strings, paths = None, []
    for off in range(dynamic[0], sum(dynamic), 16):
        tag, value = struct.unpack_from('<QQ', data, off)
        if tag == 0:
            break
        if tag == 5:
            strings = value
        if tag in (15, 29):
            paths.append(value)
    if not paths:
        return
    str_offset = next(off+strings-va for va, off, size in loads if va <= strings < va+size)
    relative = os.path.relpath(STAGE/'usr/lib', path.parent)
    replacement = ('$ORIGIN' if relative == '.' else '$ORIGIN/'+relative).encode()
    for offset in paths:
        start = str_offset+offset
        end = data.index(0, start)
        old = bytes(data[start:end])
        if b'/data/data/com.termux/' not in old:
            continue
        assert len(replacement) <= len(old), path
        data[start:end] = replacement+b'\0'*(len(old)-len(replacement))
    path.write_bytes(data)

def copy_file(source, relative):
    dest = STAGE/relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)
    return dest

def install_elf(source, relative):
    key = str(relative)
    if key in copied:
        return
    copied.add(key)
    dest = copy_file(source, relative)
    if dest.read_bytes()[:4] != b'\x7fELF':
        return
    info = subprocess.check_output([READELF, '-d', str(source)], text=True)
    relocate_elf(dest)
    for name in re.findall(r'NEEDED.*?\[(.*?)\]', info):
        lib = SOURCE/'usr/lib'/name
        if lib.is_file():
            install_elf(lib, Path('usr/lib')/name)

def write(relative, text, mode=0o600):
    dest = STAGE/relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)
    dest.chmod(mode)

def tree(source, relative, ignore=None, symlinks=False):
    shutil.copytree(source, STAGE/relative, symlinks=symlinks, ignore=ignore, dirs_exist_ok=True)

assert root('pm list packages -U io.github.local.termux').endswith('uid:'+str(UID))
if STAGE.exists():
    shutil.rmtree(STAGE)
STAGE.mkdir(mode=0o700, parents=True)
original_auth = hashlib.sha256((SOURCE/'home/.codex/auth.json').read_bytes()).hexdigest()
original_config = hashlib.sha256((SOURCE/'home/.codex/config.toml').read_bytes()).hexdigest()
for name in ['codex.bin', 'codex-code-mode-host', 'libc++_shared.so']:
    copy_file(PACKAGE/name, Path('usr/libexec/codex/bin')/name)
for name in ['codex-package.json', 'package.json', 'LICENSE', 'NOTICE']:
    copy_file(PACKAGE.parent/name, Path('usr/libexec/codex')/name)

for name in ['bash', 'git', 'rg', 'node', 'python3.12', 'curl', 'find', 'patch', 'tar', 'gzip', 'unzip', 'sed', 'awk', 'coreutils']:
    install_elf(SOURCE/'usr/bin'/name, Path('usr/bin')/name)
# Bash's global login profile is a fixed C string. User login profiles remain active.
bash = STAGE/'usr/bin/bash'
data = bash.read_bytes()
old = str(SOURCE/'usr/etc/profile').encode()+b'\0'
assert data.count(old) == 1
bash.write_bytes(data.replace(old, b'/dev/null'+b'\0'*(len(old)-9)))
for name in ['env', 'timeout', 'realpath', 'readlink', 'dirname', 'basename', 'head', 'tail', 'wc', 'sort', 'uniq', 'tee', 'sha256sum', 'date']:
    (STAGE/'usr/bin'/name).symlink_to('coreutils')
for name in ['python', 'python3']:
    (STAGE/'usr/bin'/name).symlink_to('python3.12')
copy_file(SOURCE/'usr/etc/tls/cert.pem', 'usr/etc/tls/cert.pem')
copy_file(SOURCE/'usr/etc/tls/openssl.cnf', 'usr/etc/tls/openssl.cnf')
tree(SOURCE/'usr/share/terminfo', 'usr/share/terminfo')
tree(SOURCE/'usr/share/git-core', 'usr/share/git-core')
tree(SOURCE/'usr/libexec/git-core', 'usr/libexec/git-core', symlinks=True)
tree(SOURCE/'usr/lib/node_modules/npm', 'usr/lib/node_modules/npm')
tree(SOURCE/'usr/lib/python3.12', 'usr/lib/python3.12', shutil.ignore_patterns('site-packages', '__pycache__', 'test', 'tests'))
for folder in ['usr/libexec/git-core', 'usr/lib/python3.12/lib-dynload']:
    for p in (STAGE/folder).rglob('*'):
        if p.is_file() and not p.is_symlink():
            relative = p.relative_to(STAGE)
            install_elf(SOURCE/relative, relative)

copy_file(SOURCE/'home/.local/bin/agentdock', 'home/.local/bin/agentdock')
tree(SOURCE/'home/.agentdock/skills', 'home/.agentdock/skills')
tree(SOURCE/'home/.codex/skills', 'home/.codex/skills')
tree(SOURCE/'home/.codex/plugins/cache', 'home/.codex/plugins/cache')
copy_file(SOURCE/'home/.codex/auth.json', 'home/.codex/auth.json').chmod(0o600)
config = (SOURCE/'home/.codex/config.toml').read_text().replace(str(SOURCE), str(TARGET))
# The original preload library embeds its package's paths; Lab uses native shebangs.
config = '\n'.join(line for line in config.splitlines() if not line.startswith('LD_PRELOAD ='))+'\n'
config = config.replace(',"LD_PRELOAD":"LD_PRELOAD"', '')
tomllib.loads(config)
write('home/.codex/config.toml', config)

prefix = str(TARGET/'usr')
lab_home = str(TARGET/'home')
env = f'''# Paths for the independent Lab runtime.
export PREFIX='{prefix}'
export PATH='{lab_home}/bin:{lab_home}/.local/bin:{prefix}/bin:/system/bin:/system/xbin'
export SHELL='{prefix}/bin/bash'
export LD_LIBRARY_PATH='{prefix}/lib'
export TMPDIR='{prefix}/tmp'
export SSL_CERT_FILE='{prefix}/etc/tls/cert.pem'
export SSL_CERT_DIR='{prefix}/etc/tls'
export OPENSSL_CONF='{prefix}/etc/tls/openssl.cnf'
export CURL_CA_BUNDLE="$SSL_CERT_FILE"
export NODE_EXTRA_CA_CERTS="$SSL_CERT_FILE"
export GIT_SSL_CAINFO="$SSL_CERT_FILE"
export GIT_CONFIG_NOSYSTEM=1
export GIT_ATTR_NOSYSTEM=1
export GIT_EXEC_PATH='{prefix}/libexec/git-core'
export GIT_TEMPLATE_DIR='{prefix}/share/git-core/templates'
export TERMINFO='{prefix}/share/terminfo'
export PYTHONHOME='{prefix}'
export npm_config_prefix='{prefix}'
unset LD_PRELOAD
'''
write('usr/etc/codex-lab-env', env)
write('home/.labrc', f'. {prefix}/etc/codex-lab-env\n')
write('home/.bashrc', f'. {prefix}/etc/codex-lab-env\nPS1=\'Lab:${{PWD##*/}} $ \'\n')
write('home/.bash_profile', '. "$HOME/.bashrc"\n')
write('usr/bin/codex', f'''#!/system/bin/sh
. '{prefix}/etc/codex-lab-env'
export CODEX_SELF_EXE='{prefix}/libexec/codex/bin/codex.bin'
# The fork's daemon assumes the original Termux sandbox; use its supported local mode.
exec "$CODEX_SELF_EXE" --no-daemon "$@"
''', 0o700)
write('usr/bin/codex-full', f'''#!/system/bin/sh
exec '{prefix}/bin/codex' --sandbox danger-full-access --ask-for-approval never --cd '{lab_home}/projects' "$@"
''', 0o700)
write('usr/bin/codex-exec', f'#!/system/bin/sh\nexec "{prefix}/bin/codex" exec "$@"\n', 0o700)
for name in ['npm', 'npx']:
    write('usr/bin/'+name, f'#!/system/bin/sh\n. "{prefix}/etc/codex-lab-env"\nexec "{prefix}/bin/node" "{prefix}/lib/node_modules/npm/bin/{name}-cli.js" "$@"\n', 0o700)
for relative in ['usr/tmp', 'home/projects', 'home/bin']:
    (STAGE/relative).mkdir(parents=True, exist_ok=True)

# Relocate text scripts and copied skill/plugin paths; never touch auth payloads.
rewritten = 0
for p in STAGE.rglob('*'):
    if not p.is_file() or p.is_symlink() or p.name == 'auth.json' or p.stat().st_size > 2_000_000:
        continue
    try:
        text = p.read_text()
    except (UnicodeError, OSError):
        continue
    if str(SOURCE) in text:
        p.write_text(text.replace(str(SOURCE), str(TARGET)))
        rewritten += 1
for d in [STAGE/'home/.codex', STAGE/'home/.agentdock']:
    d.chmod(0o700)
root('cp -a '+shlex.quote(str(STAGE))+'/. '+shlex.quote(str(TARGET))+'/')
root('chown -R '+str(UID)+':'+str(UID)+' '+shlex.quote(str(TARGET)))
root('restorecon -DRF '+shlex.quote(str(TARGET)))
assert hashlib.sha256((SOURCE/'home/.codex/auth.json').read_bytes()).hexdigest() == original_auth
assert hashlib.sha256((SOURCE/'home/.codex/config.toml').read_bytes()).hexdigest() == original_config
report = dict(package='io.github.local.termux', codex_version='0.163.0', copied_elf_count=len(copied),
              relocated_text_files=rewritten, original_config_unchanged=True, original_auth_unchanged=True,
              configuration_copied=['model', 'reasoning', 'auth', 'mcp', 'skills', 'plugin cache'],
              default_directory=lab_home+'/projects')
(ROOT/'build/local/codex-install.json').write_text(json.dumps(report, indent=2)+'\n')
shutil.rmtree(STAGE)
print(json.dumps(report, indent=2))
