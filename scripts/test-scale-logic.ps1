# Offline host checks only. No Arduino build, serial connection or download.
param([string]$NdkBin = "$env:LOCALAPPDATA\Android\Sdk\ndk\28.2.13676358\toolchains\llvm\prebuilt\windows-x86_64\bin")
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    if (!(Test-Path outputs)) { New-Item -ItemType Directory outputs | Out-Null }
    & "$NdkBin/clang++.exe" --target=x86_64-linux-android24 -std=c++17 -Wall -Wextra -fsyntax-only tests/firmware/test_scale_logic.cpp
    if ($LASTEXITCODE) { throw 'Portable syntax check failed' }
    # Use the cached 32-bit NDK headers. Only strcmp, strncmp and strlen are supplied by Node.
    $inc="$ndkBin/../sysroot/usr/include"
    & "$ndkBin/clang++.exe" --target=wasm32 -D_LIBCPP_HAS_NO_THREADS -D__ANDROID__ -D__ANDROID_API__=24 -D__i386__ -isystem "$inc/c++/v1" -isystem "$inc/i686-linux-android" -isystem "$inc" -std=c++17 -DSCALE_PORTABLE_TEST -O2 -fno-exceptions -fno-rtti -nostdlib "-Wl,--allow-undefined,--no-entry,--export=scale_test" tests/firmware/test_scale_logic.cpp -o outputs/scale-check.wasm
    if ($LASTEXITCODE) { throw 'Portable test compilation failed' }
    @'
const fs = require('fs');
const moduleUnderTest = new WebAssembly.Module(fs.readFileSync('outputs/scale-check.wasm'));
function bytes() { return new Uint8Array(instance.exports.memory.buffer); }
function strlen(a) {
    const end = bytes().indexOf(0, a);
    if (end < 0) throw Error('Unterminated input');
    return end - a;
}
function cmp(a, b, n = strlen(a) + 1) {
    const v = bytes();
    for (let i = 0; i < n; i++) {
        const d = v[a+i] - v[b+i];
        if (d || !v[a+i]) return d;
    }
    return 0;
}
const instance = new WebAssembly.Instance(moduleUnderTest, {env:{strcmp:cmp, strncmp:cmp, strlen}});
const line = instance.exports.scale_test();
console.log('Failure line (0 means pass)', line);
process.exitCode = Number(line !== 0);
'@ | node
    if ($LASTEXITCODE) { throw 'Portable assertions failed' }
} finally {
    Pop-Location
}
