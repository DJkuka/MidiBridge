# Universal MIDI Bridge — virtual keyboard output patch

This patch adapts the MIT-licensed project [`pfkellogg/android-usb-midi-bridge`](https://github.com/pfkellogg/android-usb-midi-bridge) for the use case:

**USB MIDI keyboard → Android virtual MIDI output → another app (for example, Prestigie Pianos).**

The upstream app already had a virtual MIDI device, but it exposed only an *input* port (other apps could send MIDI into the bridge). This patch adds an *output* port and publishes the USB keyboard's incoming MIDI stream to apps that open that virtual port.

## What changes

- Adds a virtual output port named **MIDI Bridge / from USB keyboard**.
- Adds a **MIDI Bridge — virtual output (to apps)** destination in the app's TO selector.
- Makes the virtual output the default TO route when no preferred physical synth/interface is found.
- Allows the bridge to run with only a USB MIDI keyboard connected; a second physical MIDI device is no longer required.
- Sends the keyboard stream to the virtual output unchanged: MIDI channels, velocity, note on/off, sustain, CC, program change, pitch bend, aftertouch, SysEx and real-time bytes are preserved.
- Keeps the upstream physical TO route intact. When a physical destination is selected, the original upstream transformation for that destination remains; the virtual app output still receives the unmodified source stream.
- Sends All Notes Off / sustain-off to virtual clients when the bridge is stopped or the panic action is used.
- Adds a GitHub Actions workflow to build the OSS debug APK.

## Apply to the upstream source

Use a fork of the upstream repository so the patched sources and build workflow belong to you. First create a GitHub fork of [`pfkellogg/android-usb-midi-bridge`](https://github.com/pfkellogg/android-usb-midi-bridge), then clone that fork:

```bash
git clone https://github.com/YOUR_GITHUB_NAME/android-usb-midi-bridge.git
cd android-usb-midi-bridge
```

Extract the contents of this overlay's `UniversalMidiBridge-Overlay` folder into the repository root, merging the `tools` folder, then run:

```bash
python3 tools/apply-universal-midi-output.py
```

Alternatively, with this overlay folder available locally, run its helper and pass your fork URL:

```bash
bash /path/to/UniversalMidiBridge-Overlay/prepare-source.sh \
  "$PWD/android-usb-midi-bridge" \
  "https://github.com/YOUR_GITHUB_NAME/android-usb-midi-bridge.git"
```

The patcher checks that the expected upstream source blocks are present before writing anything. It stops if the upstream code has changed enough that the patch cannot be applied safely.

## Build

The patch creates this workflow:

`.github/workflows/build-universal-midi-bridge.yml`

Commit and push the modified source to your GitHub fork:

```bash
git add .
git commit -m "Add virtual MIDI output for USB keyboard"
git push
```

Then open **Actions → Build MIDI Bridge with virtual MIDI output → Run workflow**. The build uploads an artifact named `midi-bridge-virtual-output-android` containing the APK.

For a local build, use the upstream Gradle wrapper and Android SDK 34:

```bash
chmod +x ./gradlew
./gradlew :app:assembleOssDebug
```

The upstream OSS app uses `minSdk 29`, so it supports Android 10 and newer, including Android 12 on Lenovo TB128FU.

## Test on the tablet

1. Install the patched APK and connect the USB MIDI keyboard to the Lenovo tablet.
2. Open MIDI Bridge. In **FROM**, select the physical USB keyboard. In **TO**, select **MIDI Bridge — virtual output (to apps)**. With no preferred physical synth connected, this is selected automatically.
3. Start the bridge. Its status should show `keyboard → MIDI Bridge — virtual output (to apps)`.
4. Open Prestigie Pianos and look for the MIDI device **MIDI Bridge**, output port **from USB keyboard**. Select it as the MIDI input and play.

The bridge must be ON while the keyboard is being used through its virtual output. Close other apps that may already have the physical keyboard port open before starting the bridge.

## Compatibility caveat

The virtual endpoint is implemented using Android's `MidiDeviceService` API (available since Android 6). The receiving app must enumerate and open Android MIDI devices/virtual MIDI ports. If Prestigie Pianos uses only its own USB Host interface and does not accept Android virtual MIDI devices, it may still not list this bridge. That cannot be confirmed without testing the patched APK with Prestigie Pianos on the tablet.

The upstream project already contains a direct USB MIDI Host implementation for older Fire OS/no-system-MIDI cases. This patch keeps that path working, but on Android 12 it uses the platform MIDI service, which is also the most relevant first test because the tablet already works with another MIDI application.

## Source and license

This is a modification patch for the upstream MIT-licensed project. Keep the upstream `LICENSE` file when building or redistributing the modified application. No code from Prestigie Pianos is included.
