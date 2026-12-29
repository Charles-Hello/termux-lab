#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
. "$PREFIX/etc/lab-dev.bashrc"
work="$HOME/projects/lab-environment-check"
mkdir -p "$work"
cd "$work"
printf '%s\n' '== Independent application identity =='
id
printf 'HOME=%s\nPREFIX=%s\n' "$HOME" "$PREFIX"
printf '%s\n' '== C and C++ compilation =='
cat > hello.c <<'EOF'
#include <stdio.h>
int main(void) { puts("C_BUILD_OK"); return 0; }
EOF
cat > hello.cpp <<'EOF'
#include <iostream>
int main() { std::cout << "CPP_BUILD_OK" << std::endl; }
EOF
clang hello.c -o hello-c
clang++ hello.cpp -o hello-cpp
./hello-c
./hello-cpp
printf '%s\n' '== Java 17 and 21 =='
cat > Hello.java <<'EOF'
public class Hello { public static void main(String[] args) { System.out.println("JAVA_BUILD_OK"); } }
EOF
for version in 17 21; do
    mkdir -p "java-$version"
    "$PREFIX/lib/jvm/java-$version-openjdk/bin/javac" -d "java-$version" Hello.java
    "$PREFIX/lib/jvm/java-$version-openjdk/bin/java" -cp "java-$version" Hello
done
printf '%s\n' '== Python, Node, utility tools =='
python -c 'import ssl, sqlite3, requests; print("PYTHON_REQUESTS_OK", requests.__version__)'
node -e 'console.log("NODE_OK", process.version)'
npm --version
uv --version
cmake --version | head -1
ninja --version
adb version
git --version
rg --version | head -1
printf '%s\n' '== Gradle build =='
mkdir -p gradle-smoke/src/main/java
cp Hello.java gradle-smoke/src/main/java/
printf "rootProject.name='lab-environment-smoke'\n" > gradle-smoke/settings.gradle
printf "plugins { id 'java' }\n" > gradle-smoke/build.gradle
(cd gradle-smoke && gradle --no-daemon --offline build)
java -cp gradle-smoke/build/classes/java/main Hello
printf '%s\n' '== Android APK build and signature =='
mkdir -p apk/src/io/github/local/labsmoke apk/classes apk/dex
cat > apk/src/io/github/local/labsmoke/MainActivity.java <<'EOF'
package io.github.local.labsmoke;
public class MainActivity extends android.app.Activity {}
EOF
cat > apk/AndroidManifest.xml <<'EOF'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="io.github.local.labsmoke" android:versionCode="1" android:versionName="1">
<uses-sdk android:minSdkVersion="26" android:targetSdkVersion="36"/>
<application android:label="Lab build check"><activity android:name=".MainActivity" android:exported="true"><intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter></activity></application>
</manifest>
EOF
javac -source 8 -target 8 -cp "$ANDROID_HOME/platforms/android-36/android.jar" -d apk/classes apk/src/io/github/local/labsmoke/MainActivity.java
d8 --lib "$ANDROID_HOME/platforms/android-36/android.jar" --min-api 26 --output apk/dex apk/classes/io/github/local/labsmoke/MainActivity.class
aapt2 link -I "$ANDROID_HOME/platforms/android-36/android.jar" --manifest apk/AndroidManifest.xml -o apk/resources.apk
python - <<'PY'
import zipfile
with zipfile.ZipFile('apk/resources.apk') as src, zipfile.ZipFile('apk/unsigned.apk','w',zipfile.ZIP_DEFLATED) as dst:
    for info in src.infolist(): dst.writestr(info,src.read(info.filename))
    dst.write('apk/dex/classes.dex','classes.dex')
PY
zipalign -f 4 apk/unsigned.apk apk/aligned.apk
if [ ! -f apk/test-key.p12 ]; then
    keytool -genkeypair -keystore apk/test-key.p12 -storepass lab-smoke-only -keypass lab-smoke-only -alias test -keyalg RSA -keysize 2048 -validity 2 -dname 'CN=Local build verification'
fi
apksigner sign --ks apk/test-key.p12 --ks-pass pass:lab-smoke-only --out apk/lab-build-check.apk apk/aligned.apk
apksigner verify --verbose apk/lab-build-check.apk
aapt2 dump badging apk/lab-build-check.apk | head -1
printf '\nLAB_BUILD_VERIFICATION_COMPLETE\n'
