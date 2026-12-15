#!/bin/zsh
# Build a clearly separated control, never a CN engine or a native bundle.
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/opt/rustup/bin:$HOME/.cargo/bin:$PATH"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$PWD/target}"
ndk="${ANDROID_NDK_HOME:-$HOME/Library/Android/sdk/ndk/28.2.13676358}"
clang="$ndk/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android29-clang"
out="$PWD/builds/cn/native/control"
src=../tools/clash-replay
mkdir -p "$out/lib"
../.tools/mac-python/bin/python -B "$src/clash_sim.py" --worker-dir "$PWD/builds/cn/native/arm64-v8a" --abi arm64-v8a --ndk "$ndk"
cargo build --offline --locked --release --lib --target aarch64-linux-android
"$clang" -O2 -fPIC -Wall -Wextra -Werror -shared -I"$src" "$src/tests/score_control.c" \
    "$CARGO_TARGET_DIR/aarch64-linux-android/release/libmac_check.a" -Wl,--no-undefined \
    -Wl,--exclude-libs,ALL -Wl,-soname,libclash_sim.so -Wl,-z,max-page-size=16384 \
    -lm -ldl -llog -o "$out/lib/libclash_sim.so"
echo "CoC-AI control only: $out"
