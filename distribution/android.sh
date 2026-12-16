#!/usr/bin/env bash
# Build the two alternatives against the same sources. Never installs them.
set -euo pipefail
[[ $# == 3 ]] || { echo "usage: bash distribution/android.sh OUT ADRENOTOOLS LOADER" >&2; exit 2; }
mkdir -- "$1"
out=$(realpath "$1")
src=$(realpath "$2")
loader=$(realpath "$3")
ndk="${ANDROID_NDK_HOME:?Select a Linux NDK}/toolchains/llvm/prebuilt/linux-x86_64/bin"
cd "$(dirname "$0")/.."
cxx=("$ndk/aarch64-linux-android33-clang++" -std=c++17 -O3 -static-libstdc++ -I. -s)
"${cxx[@]}" vulkan/main.cpp -ldl -llog -o "$out/zsr"
"${cxx[@]}" -DZSR_ADRENOTOOLS -I"$src/include" vulkan/main.cpp "$loader/libadrenotools.a" \
    "$loader/lib/linkernsbypass/liblinkernsbypass.a" -ldl -llog -o "$out/zsr-turnip"
for tool in zsr zsr-turnip;do "$ndk/llvm-readelf" -h "$out/$tool" | grep 'AArch64';done
mkdir "$out/loader"
for hook in libmain_hook.so libhook_impl.so;do
    "$ndk/llvm-strip" --strip-unneeded -o "$out/loader/$hook" "$loader/src/hook/$hook"
done
cp "$src/LICENSE" "$out/loader/LICENSE-adrenotools"
cp "$src/lib/linkernsbypass/LICENSE" "$out/loader/LICENSE-linkernsbypass"
