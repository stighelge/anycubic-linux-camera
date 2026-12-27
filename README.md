# Cloud camera for Anycubic Slicer Next on Linux

Anycubic Slicer Next turns off the cloud camera in the Workbench on Linux. This small add-on shows it in the slicer's normal camera panel.

Unofficial. Not affiliated with Anycubic.

## Status

| | |
|---|---|
| Slicer | 2.0.0.7 (`anycubicslicernext-bin` from the AUR) |
| Distro | Arch-based, x86_64 |
| Printers | Kobra S1 and Kobra 3, connected through the cloud |
| Video service | Agora only. Printers that stream through AWS keep the slicer's own message |

LAN mode is left as it is.

## Install on Arch

First install the slicer from the AUR, for example:

```sh
yay -S anycubicslicernext-bin
```

Then build and install the add-on:

```sh
git clone https://github.com/stighelge/anycubic-linux-camera.git
cd anycubic-linux-camera
makepkg -si
```

Start **Anycubic Slicer Next (camera)** from your app menu, open **Workbench**, choose a printer and press play in the camera panel.

The normal Anycubic Slicer Next entry still starts the slicer without the add-on. Close one before you start the other, since they share the same profile.

To remove it:

```sh
sudo pacman -R anycubic-linux-camera
```

## How it works

1. `camera.so` is preloaded into the slicer and adds a script to the local Workbench page only. No Anycubic files are changed.
2. When you press play, the script gets a camera session through the slicer's own login and passes it to a helper on `127.0.0.1`.
3. The helper starts a hidden Chromium, which receives the video with the Agora Web SDK.
4. The picture goes back to the camera panel as MJPEG, up to 1280 pixels wide.

Why Chromium? I got no picture from Agora inside WebKitGTK, even with a build that has WebRTC enabled.

Chromium only runs while you are watching. If the picture freezes for six seconds, the add-on reconnects, up to three times in a row. The helper stops together with the slicer.

### Privacy

- The helper listens on a random port on `127.0.0.1`, behind a random address that changes every time you start the slicer.
- Session details and video are never written to the log. The browser uses a temporary profile that is deleted when you stop watching.

## Troubleshooting

The helper writes short events to `~/.cache/acnext-camera/events.log`: `starting`, `playing`, `stale`, `stopped` and so on. This log is safe to share. Be careful with the slicer's own logs, which may contain account details.

A slicer update can move the parts this add-on looks for. The slicer should then start as usual, with the camera still turned off.

## Development

```sh
make check
make check-browser AGORA=path/to/AgoraRTC_N-production.js
```

`check` needs Node.js. `check-browser` runs the whole video path in a real headless Chromium with a drawn test picture. Neither uses a printer or an Anycubic account.

Only packaged for Arch so far. Pull requests for other distros and reports from other printers are welcome.

## Credits

- [gira0/anycubic-slicer-next](https://github.com/gira0/anycubic-slicer-next) published the idea of receiving the stream in a browser first, and offers an AppImage that opens the camera in a separate window.
- [anycubicslicernext-bin](https://aur.archlinux.org/packages/anycubicslicernext-bin) packages the slicer for Arch and fixes the blank Workbench and login pages.

Built with help from AI coding tools. Licensed under MIT. The Agora Web SDK is downloaded from npm when you build and has its own MIT license.
