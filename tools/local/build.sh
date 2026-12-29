#!/data/data/com.termux/files/usr/bin/sh
set -eu
cd "$(dirname "$0")/../.."
export PATH=/data/data/com.termux/files/usr/bin:/system/bin:$PATH
export JAVA_HOME=/data/data/com.termux/files/usr/lib/jvm/java-21-openjdk
export LD_LIBRARY_PATH=/data/data/com.termux/files/usr/lib
python tools/local/bootstrap.py
sh tools/local/native.sh > build/local/native.log
python tools/local/maven_bridge.py > build/local/bridge.log 2>&1 &
bridge_pid=$!
trap 'kill "$bridge_pid" 2>/dev/null || true' EXIT
sh build/local/gradle-9.2.1/bin/gradle :app:assembleDebug :terminal-emulator:testDebugUnitTest \
  --no-daemon --max-workers=2 -Dorg.gradle.native=false -Dorg.gradle.vfs.watch=false \
  -I tools/local/repos.init.gradle \
  -Pandroid.aapt2FromMavenOverride=/data/data/com.termux/files/usr/bin/aapt2
