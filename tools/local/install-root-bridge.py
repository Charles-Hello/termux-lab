"""Install the app-UID native su relay without changing KernelSU grants or the APK."""
from pathlib import Path
import os
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
LAB = '/data/data/io.github.local.termux/files'
UID = 10671
LAUNCH = LAB + '/usr/bin/lab-dev'

def root(command, data=None):
    return subprocess.run(['su', '-M', '-c', command], input=data, text=True,
                          capture_output=True, check=True).stdout

def write(path, content):
    root('cat > ' + shlex.quote(path + '.new'), content)
    root('chmod 700 ' + shlex.quote(path + '.new'))
    root(f'chown {UID}:{UID} ' + shlex.quote(path + '.new'))
    root('restorecon -D ' + shlex.quote(path + '.new'))
    root('mv ' + shlex.quote(path + '.new') + ' ' + shlex.quote(path))

env = dict(os.environ, LD_LIBRARY_PATH='/data/data/com.termux/files/usr/lib')
out = ROOT / 'build/local/lab-root-bridge'
subprocess.run(['/data/data/com.termux/files/usr/bin/clang', '-O2', '-Wall',
                '-Wextra', '-Werror', str(ROOT / 'tools/local/lab-root-bridge.c'),
                '-o', str(out)], env=env, check=True)
target = LAB + '/dev/runner/bin/lab-root-bridge'
root('cp ' + shlex.quote(str(out)) + ' ' + target + '.new')
root('chmod 700 ' + target + '.new')
root(f'chown {UID}:{UID} ' + target + '.new')
root('restorecon -D ' + target + '.new')
root('mv ' + target + '.new ' + target)

# Home entry also works for sessions whose PRoot process is already running.
wrapper = '#!/system/bin/sh\nexec "' + target + '" --client "$@"\n'
write(LAB + '/home/bin/su', wrapper)

# Divert only Lab's independent package file so apt upgrades preserve the fix.
divert = '/data/data/com.termux/files/usr/bin/dpkg-divert'
virtual_su = '/data/data/com.termux/files/usr/bin/su'
command = f'{LAUNCH} {divert} --local --rename --add --divert {virtual_su}.lab-package {virtual_su}'
already = root('test -e ' + LAB + '/dev/usr/bin/su.lab-package && echo yes || true').strip()
if not already:
    print(subprocess.run(['su', '-M', '-g', str(UID), '-G', '3003', '-G', '9997',
                         str(UID), '-c', command], text=True, capture_output=True,
                         check=True).stdout, end='')
write(LAB + '/dev/usr/bin/su', wrapper)

launcher = root('cat ' + LAUNCH)
backup = LAB + '/dev/backups/lab-dev-before-root-bridge'
root('test -e ' + backup + ' || cp -p ' + LAUNCH + ' ' + backup)
if '# Native su relay' not in launcher:
    anchor = 'export LD_LIBRARY_PATH="$lab_dev/runner/lib"'
    assert launcher.count(anchor) == 1
    launcher = launcher.replace(anchor, '''# Native su relay starts before PRoot, with the actual app's UID and SELinux domain.
"$lab_dev/runner/bin/lab-root-bridge" --ensure || echo 'Lab root helper could not start; normal developer tools remain available.' >&2
''' + anchor)
    anchor = '  -b "$lab_dev/usr:/usr"'
    assert launcher.count(anchor) == 1
    launcher = launcher.replace(anchor, '  -b "$lab_base/home/bin/su:/system/bin/su" \\\n' + anchor)
    write(LAUNCH, launcher)
root('restorecon -DRF ' + LAB + '/dev/usr/var/lib/dpkg')
print('Root relay installed. Open one new Lab session to start its native listener.')
