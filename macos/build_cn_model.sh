#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/opt/rustup/bin:$HOME/.cargo/bin:$PATH"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$PWD/target}"
ndk="${ANDROID_NDK_HOME:-$HOME/Library/Android/sdk/ndk/28.2.13676358}"
clang="$ndk/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android29-clang"
out="$PWD/builds/cn/native/model-191000001"
feature=cn-model
flags=()
opts=()
if [[ ${1:-} == --intl ]]; then
    shift
    out="$PWD/builds/intl/model-190032019"
    feature=intl-model
    flags=(-DINTL_190032019)
    opts=(--intl)
fi
src=../tools/clash-replay
py=../.tools/mac-python/bin/python
"$py" -B cn_battle.py "${opts[@]}" tables
cargo build --offline --locked --features "$feature" --release --bin mac-check
cp "$CARGO_TARGET_DIR/release/mac-check" "$out/$feature"
if [[ ${1:-} == --mac-only ]]; then exit 0; fi
mkdir -p "$out/lib"
"$py" -B "$src/clash_sim.py" --worker-dir "$out/arm64-v8a" --abi arm64-v8a --ndk "$ndk"
cargo build --offline --locked --features "$feature" --release --lib --target aarch64-linux-android
"$clang" "${flags[@]}" -O2 -fPIC -Wall -Wextra -Werror -shared -I"$src" "$src/cn_model.c" \
    "$CARGO_TARGET_DIR/aarch64-linux-android/release/libmac_check.a" -Wl,--no-undefined \
    -Wl,--exclude-libs,ALL -Wl,-soname,libclash_sim.so -Wl,-z,max-page-size=16384 \
    -lm -ldl -llog -o "$out/lib/libclash_sim.so"
echo "$feature input model (not native): $out"
