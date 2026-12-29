#!/data/data/com.termux/files/usr/bin/sh
set -eu
cd "$(dirname "$0")/../.."
export PATH=/data/data/com.termux/files/usr/bin:$PATH
export JAVA_HOME=/data/data/com.termux/files/usr/lib/jvm/java-21-openjdk
export LD_LIBRARY_PATH=/data/data/com.termux/files/usr/lib
sign_dir=/data/data/com.termux/files/home/.local/share/termux-lab-signing
umask 077
mkdir -p "$sign_dir" dist
if [ ! -f "$sign_dir/lab.p12" ]; then
  python -c 'import secrets,sys;open(sys.argv[1],"x").write(secrets.token_urlsafe(32))' "$sign_dir/password"
  "$JAVA_HOME/bin/keytool" -genkeypair -keystore "$sign_dir/lab.p12" \
    -storepass:file "$sign_dir/password" -keypass:file "$sign_dir/password" \
    -alias termux-lab -keyalg RSA -keysize 3072 -validity 10000 -dname 'CN=Termux Lab Local'
fi
apk=app/build/outputs/apk/debug/termux-app_apt-android-7-debug_universal.apk
python - "$apk" <<'PY'
import subprocess,sys,re
text=subprocess.check_output(['aapt2','dump','badging',sys.argv[1]],text=True)
match=re.search(r"^package: name='([^']+)'",text,re.M)
assert match and match[1]=='io.github.local.termux', 'Refusing to sign an unexpected package'
assert "native-code: 'arm64-v8a'" in text
print(match[0])
PY
apksigner sign --ks "$sign_dir/lab.p12" --ks-pass "file:$sign_dir/password" \
  --ks-key-alias termux-lab --out dist/termux-lab-0.118.0-lab.1-arm64.apk "$apk"
apksigner verify --verbose dist/termux-lab-0.118.0-lab.1-arm64.apk
sha256sum dist/termux-lab-0.118.0-lab.1-arm64.apk > dist/termux-lab-0.118.0-lab.1-arm64.apk.sha256
