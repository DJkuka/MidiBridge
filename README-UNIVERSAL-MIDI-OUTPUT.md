# MIDI Bridge — Roland A-Series → Android apps

A focused Android MIDI bridge for using a **Roland A-Series USB MIDI keyboard** with Android music applications that can receive MIDI from an Android virtual MIDI device. The working setup has been tested with **Prestigie Piano**.

The signal path is:

**Roland A-Series keyboard → MIDI Bridge → Android virtual MIDI output → Prestigie Piano**

This repository is an adaptation of the MIT-licensed [pfkellogg/android-usb-midi-bridge](https://github.com/pfkellogg/android-usb-midi-bridge).

## What this build is for

This build adds the USB-host handling needed for the Roland A-Series keyboard tested with this project (USB ID **0582:0156**) and forwards its keyboard MIDI stream to an Android virtual MIDI output. It is intended for the specific Roland A-Series + Android virtual-MIDI workflow, not as a claim of compatibility with every USB MIDI keyboard.

The Roland device exposes two logical ports:

- **Roland A-Series Keyboard — Keyboard** — the keyboard performance stream. Select this as the bridge's **FROM** source when playing the keys.
- **Roland A-Series Keyboard — MIDI** — the separate external MIDI port. This is not the keyboard keybed stream; do not select it as FROM for ordinary keyboard playing.

The bridge's **TO** destination for music apps is:

- **MIDI Bridge — virtual output (to apps)**

## Main features

- Recognizes the tested Roland A-Series USB device (VID:PID **0582:0156**) even though its USB interface is vendor-specific.
- Exposes separate Roland **Keyboard** and **MIDI** logical ports.
- Adds an Android virtual MIDI output named **MIDI Bridge — virtual output (to apps)**.
- Forwards incoming keyboard MIDI messages to Android apps through that virtual output.
- Keeps the incoming MIDI stream intact rather than converting notes into audio.
- Includes copyable diagnostics for checking the selected source/destination, USB interfaces/endpoints, and forwarded-message counter.
- Can run without a second physical MIDI device connected.

## Setup

1. Install the MIDI Bridge APK and connect the Roland A-Series keyboard to the Android device using USB host/OTG.
2. Open MIDI Bridge.
3. In **FROM**, select **Roland A-Series Keyboard — Keyboard**.
4. In **TO**, select **MIDI Bridge — virtual output (to apps)**.
5. Turn the bridge **ON**.
6. Open **Prestigie Piano** and select the MIDI Bridge virtual output as its MIDI input, if the app asks you to choose an input device.
7. Play the keyboard. The MIDI Bridge forwarded-message counter should increase.

**Important:** choose the Roland port ending in **Keyboard**, not the one ending in **MIDI**. The latter is a different logical port.

## Compatibility

- **Tested hardware:** Roland A-Series USB keyboard, USB ID 0582:0156.
- **Tested Android device:** Lenovo TB128FU / Xiaoxin Pad 2022, Android 12.
- **Tested receiving app:** Prestigie Piano.
- **Android MIDI output:** uses Android's virtual MIDI device service. The receiving app must support Android MIDI devices/virtual MIDI ports. Apps that only communicate with USB devices directly and do not enumerate Android MIDI devices may not see the bridge.
- Other Roland models and other USB MIDI keyboards are not confirmed by this test. Compatibility may depend on their USB descriptors and MIDI protocol.

## Build

The GitHub Actions workflow builds the OSS debug APK from the upstream project and applies the patches maintained in this repository.

Latest verified build:
- Workflow run: [Build #10](https://github.com/DJkuka/MidiBridge/actions/runs/51979717471)
- Commit: `ea626b44fe213b73c0481f4f2b8e2001402165eb`
- Artifact: `midi-bridge-usb-host-android` (available from the workflow run's **Artifacts** section; GitHub artifact retention is 14 days).

For a local build, use the upstream Gradle wrapper and Android SDK 34:

```bash
chmod +x ./gradlew
./gradlew --no-daemon :app:assembleOssDebug
```

## Source and license

This repository contains patches and build configuration for the upstream [android-usb-midi-bridge](https://github.com/pfkellogg/android-usb-midi-bridge) project. Retain the upstream MIT license and notices when redistributing a build. No code from Prestigie Piano is included.
