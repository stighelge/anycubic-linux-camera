# SPDX-License-Identifier: MIT
# Build from a clone of this repository: makepkg -si
pkgname=anycubic-linux-camera
pkgver=1.0.0
pkgrel=1
pkgdesc='Cloud camera for Anycubic Slicer Next on Linux (unofficial add-on)'
arch=('x86_64')
url='https://github.com/stighelge/anycubic-linux-camera'
license=('MIT')
depends=('anycubicslicernext-bin' 'webkit2gtk-4.1' 'python' 'chromium')
makedepends=('gcc' 'make' 'pkgconf')
checkdepends=('nodejs')
options=('!debug')
_agora=4.24.10
source=("https://registry.npmjs.org/agora-rtc-sdk-ng/-/agora-rtc-sdk-ng-$_agora.tgz")
sha256sums=('c7034754916ea2daf112cb0074c2bf288dd83b985a40e0676b4b99d8ac18bae9')

prepare() {
  rm -rf build && mkdir build
  cp -r "$startdir"/{camera,tests,Makefile,LICENSE} build/
}

build() {
  make -C build camera.so
}

check() {
  make -C build check
}

package() {
  make -C build install DESTDIR="$pkgdir" PREFIX=/usr \
    AGORA="$srcdir/package/AgoraRTC_N-production.js"
}
