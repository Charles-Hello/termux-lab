"""Install only the independently signed Lab app and verify original APK preservation."""
from pathlib import Path
import hashlib, json, re, subprocess

root = Path(__file__).resolve().parents[2]
apk = root / 'dist/termux-lab-0.118.0-lab.1-arm64.apk'
package = 'io.github.local.termux'

def privileged(command):
    return subprocess.check_output(['su', '-c', command], text=True).strip()

def original():
    path = privileged('pm path com.termux')
    assert path.startswith('package:'), 'Original Termux must remain installed'
    dump = privileged('dumpsys package com.termux')
    fields = re.findall(r'^\s*(?:versionCode=|versionName=|lastUpdateTime=).*$', dump, re.M)
    # Android install paths contain no shell metacharacters here; validate before invoking su.
    source = path.splitlines()[0].removeprefix('package:')
    assert re.fullmatch(r'/data/app/[A-Za-z0-9_/~+=.\-]+', source)
    digest = privileged('sha256sum ' + source).split()[0]
    return dict(path=path, fields=fields, sha256=digest)

metadata = subprocess.check_output(['aapt2','dump','badging',str(apk)], text=True)
assert re.search(r"^package: name='io.github.local.termux' ", metadata, re.M)
subprocess.run(['apksigner','verify',str(apk)], check=True)
probe = subprocess.run(['su', '-c', 'pm path ' + package], text=True, capture_output=True)
assert probe.returncode in (0, 1) and not probe.stdout.strip(), 'Lab already installed; refusing an implicit replacement'
before = original()
staged = '/data/local/tmp/termux-lab-independent.apk'
privileged('cp ' + str(apk) + ' ' + staged)
privileged('chmod 644 ' + staged)
result = privileged('pm install ' + staged)
assert 'Success' in result, result
after = original()
assert before == after, 'Original APK metadata changed unexpectedly'
uids = privileged('pm list packages -U').splitlines()
old_uid = next(line for line in uids if line.startswith('package:com.termux '))
new_uid = next(line for line in uids if line.startswith('package:' + package + ' '))
assert old_uid.split('uid:')[-1] != new_uid.split('uid:')[-1], 'UID isolation failed'
report = dict(result=result, original_unchanged=True, original=after, old_uid=old_uid,
              new_uid=new_uid, apk_sha256=hashlib.sha256(apk.read_bytes()).hexdigest())
(root/'build/local/install-verification.json').write_text(json.dumps(report,indent=2))
privileged('rm ' + staged)
print(result)
print(old_uid)
print(new_uid)
print('Original Termux APK hash, install path, version and lastUpdateTime are unchanged.')
