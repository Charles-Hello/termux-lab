#!/data/data/com.termux/files/usr/bin/sh
set -eu
cd "$(dirname "$0")/../.."
export PATH=/data/data/com.termux/files/usr/bin:$PATH
export LD_LIBRARY_PATH=/data/data/com.termux/files/usr/lib
tool_prefix=/data/data/com.termux/files/usr
mkdir -p build/local/native terminal-emulator/src/main/jniLibs/arm64-v8a termux-shared/src/main/jniLibs/arm64-v8a
clang --target=aarch64-linux-android26 -std=c11 -D_GNU_SOURCE -O2 -fPIC -Wall -Wextra -Werror \
  -I"$tool_prefix/include" -c terminal-emulator/src/main/jni/termux.c -o build/local/native/termux.o
ld.lld -shared -z now -z relro -z max-page-size=16384 -soname libtermux.so \
  -o terminal-emulator/src/main/jniLibs/arm64-v8a/libtermux.so build/local/native/termux.o \
  "$tool_prefix/lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a" -L/system/lib64 -lc
clang++ --target=aarch64-linux-android26 -std=c++17 -O2 -fPIC -I"$tool_prefix/include" \
  -c termux-shared/src/main/cpp/local-socket.cpp -o build/local/native/local-socket.o
ld.lld -shared -z now -z relro -z max-page-size=16384 -soname liblocal-socket.so \
  -o termux-shared/src/main/jniLibs/arm64-v8a/liblocal-socket.so build/local/native/local-socket.o \
  "$tool_prefix/lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a" \
  "$tool_prefix/lib/libc++_shared.so" -L/system/lib64 -llog -lc -lm -ldl
cp "$tool_prefix/lib/libc++_shared.so" termux-shared/src/main/jniLibs/arm64-v8a/
llvm-readelf -d terminal-emulator/src/main/jniLibs/arm64-v8a/libtermux.so termux-shared/src/main/jniLibs/arm64-v8a/liblocal-socket.so
