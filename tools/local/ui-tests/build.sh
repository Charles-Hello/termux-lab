#!/data/data/com.termux/files/usr/bin/sh
set -eu
cd "$(dirname "$0")/../../.."
export PATH=/data/data/com.termux/files/usr/bin:$PATH
export JAVA_HOME=/data/data/com.termux/files/usr/lib/jvm/java-21-openjdk
export LD_LIBRARY_PATH=/data/data/com.termux/files/usr/lib
out=build/local/ui-tests
mkdir -p "$out/classes" "$out/dex"
api=build/local/sdk/platforms/android-36/android.jar
"$JAVA_HOME/bin/javac" -source 8 -target 8 -cp "$api" -d "$out/classes" tools/local/ui-tests/*.java
"$JAVA_HOME/bin/jar" cf "$out/tests.jar" -C "$out/classes" .
d8 --lib "$api" --min-api 26 --output "$out/dex" "$out/tests.jar"
aapt2 link -o "$out/resources.apk" -I "$api" --manifest tools/local/ui-tests/AndroidManifest.xml
python - <<'PY'
import zipfile,pathlib
p=pathlib.Path('build/local/ui-tests')
with zipfile.ZipFile(p/'resources.apk') as src,zipfile.ZipFile(p/'unsigned.apk','w',zipfile.ZIP_DEFLATED) as dst:
 for f in src.infolist():dst.writestr(f,src.read(f.filename))
 for f in (p/'dex').glob('*.dex'):dst.write(f,f.name)
PY
sign_dir=/data/data/com.termux/files/home/.local/share/termux-lab-signing
apksigner sign --ks "$sign_dir/lab.p12" --ks-pass "file:$sign_dir/password" \
  --ks-key-alias termux-lab --out "$out/tests.apk" "$out/unsigned.apk"
