#!/bin/bash
# 把 PyInstaller 做好的 WeStudy.app 装进 .dmg（打开后把 WeStudy 拖进“应用程序”）。
# 由 node packaging/build.mjs 在 macOS 上调用；单独运行：packaging/macos/make-dmg.sh 0.1.0
#
# 没有 Apple 开发者证书：PyInstaller 打包时已经做了本机签名（Apple 芯片上不签名的程序不能运行），
# 但没有公证，第一次要在 Finder 里右键 →“打开”。
set -euo pipefail

version="${1:?用法：make-dmg.sh <版本号>}"
root="$(cd "$(dirname "$0")/../.." && pwd)"
out="$root/packaging/out"
app="$out/dist/WeStudy.app"
dmg="$out/WeStudy-$version-$(uname -m).dmg"

if [ ! -d "$app" ]; then
  echo "没有找到 $app：先运行 node packaging/build.mjs" >&2
  exit 1
fi

stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
cp -R "$app" "$stage/"
ln -s /Applications "$stage/Applications"

rm -f "$dmg"
hdiutil create -volname "WeStudy" -srcfolder "$stage" -ov -format UDZO "$dmg"
echo "安装包：$dmg"
