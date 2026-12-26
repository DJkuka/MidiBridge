#!/usr/bin/env python3
"""Apply the Universal MIDI Output patch to pfkellogg/android-usb-midi-bridge.

Run from the root of a clean checkout of the upstream repository:
    python3 tools/apply-universal-midi-output.py

The script is deliberately strict: it stops rather than partially modifying a
source tree it does not recognize.
"""
from pathlib import Path
import re
import sys

ROOT = Path.cwd()
BRIDGE = ROOT / "app/src/main/java/com/fm1/midibridge/Bridge.java"
SERVICE = ROOT / "app/src/main/java/com/fm1/midibridge/BridgeMidiService.java"
DEVICE_XML = ROOT / "app/src/main/res/xml/midi_bridge_device.xml"
MAIN_ACTIVITY = ROOT / "app/src/main/java/com/fm1/midibridge/MainActivity.java"
APP_GRADLE = ROOT / "app/build.gradle"
WORKFLOW = ROOT / ".github/workflows/build-universal-midi-bridge.yml"


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def read(path: Path) -> str:
    if not path.is_file():
        fail(f"Required upstream file not found: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        fail(f"Expected exactly one occurrence of {label}, found {count}. No files have been written yet.")
    return source.replace(old, new, 1)


def regex_replace_once(source: str, pattern: str, replacement: str, label: str) -> str:
    updated, count = re.subn(pattern, lambda _match: replacement, source, count=1, flags=re.S)
    if count != 1:
        fail(f"Expected exactly one regex match for {label}, found {count}. No files have been written yet.")
    return updated


bridge = read(BRIDGE)
service = read(SERVICE)
xml = read(DEVICE_XML)
main = read(MAIN_ACTIVITY)
gradle = read(APP_GRADLE)

if "Bridge.get(BridgeMidiService.this).sendFromApp(msg, offset, count);" not in service:
    fail("BridgeMidiService.java is not the expected upstream implementation.")
if '<device manufacturer="Android USB MIDI Bridge" product="MIDI Bridge">' not in xml or '<input-port name="to synth" />' not in xml:
    fail("midi_bridge_device.xml is not the expected upstream descriptor.")

# 1) Mark a synthetic destination that represents the output port of our own
#    virtual MIDI device. It is inserted before physical destinations so it is
#    the safe default when no synth/interface is connected.
bridge = replace_once(
    bridge,
    '    private static final String[] TO_HINTS = {"arturia", "minifuse", "audiofuse", "fm-1", "fm1", "m-vave", "cuvave", "jieli", "composite"};',
    '    private static final String[] TO_HINTS = {"arturia", "minifuse", "audiofuse", "fm-1", "fm1", "m-vave", "cuvave", "jieli", "composite"};\n'
    '    /** Virtual MIDI output visible to other Android apps. */\n'
    '    public static final String VIRTUAL_OUTPUT_LABEL = "MIDI Bridge — virtual output (to apps)";',
    "virtual output label",
)

bridge = replace_once(
    bridge,
    '        final int port;\n        final String label;\n\n'
    '        PortRef(MidiDeviceInfo info, int port, String label) {\n'
    '            this.info = info;\n'
    '            this.usb = usbDevice(info);\n'
    '            this.port = port;\n'
    '            this.label = label;\n'
    '        }\n\n'
    '        PortRef(UsbDevice usb, int port, String label) {\n'
    '            this.info = null;\n'
    '            this.usb = usb;\n'
    '            this.port = port;\n'
    '            this.label = label;\n'
    '        }\n\n'
    '        /** True when both ports are on the same physical device. */\n'
    '        boolean sameDevice(PortRef o) {\n'
    '            if (info != null && o.info != null) return info.getId() == o.info.getId();\n'
    '            return usb != null && o.usb != null && usb.getDeviceName().equals(o.usb.getDeviceName());\n'
    '        }',
    '        final int port;\n        final String label;\n        final boolean virtual;\n\n'
    '        PortRef(MidiDeviceInfo info, int port, String label) {\n'
    '            this.info = info;\n'
    '            this.usb = usbDevice(info);\n'
    '            this.port = port;\n'
    '            this.label = label;\n'
    '            this.virtual = false;\n'
    '        }\n\n'
    '        PortRef(UsbDevice usb, int port, String label) {\n'
    '            this.info = null;\n'
    '            this.usb = usb;\n'
    '            this.port = port;\n'
    '            this.label = label;\n'
    '            this.virtual = false;\n'
    '        }\n\n'
    '        PortRef(String label) {\n'
    '            this.info = null;\n'
    '            this.usb = null;\n'
    '            this.port = 0;\n'
    '            this.label = label;\n'
    '            this.virtual = true;\n'
    '        }\n\n'
    '        /** True when both ports refer to the same physical or virtual device. */\n'
    '        boolean sameDevice(PortRef o) {\n'
    '            if (virtual || o.virtual) return virtual && o.virtual;\n'
    '            if (info != null && o.info != null) return info.getId() == o.info.getId();\n'
    '            return usb != null && o.usb != null && usb.getDeviceName().equals(o.usb.getDeviceName());\n'
    '        }',
    "PortRef constructors and virtual flag",
)

bridge = replace_once(
    bridge,
    '        PortRef from = from();\n'
    '        if (from == null) return dests;\n'
    '        List<PortRef> out = new ArrayList<>();\n'
    '        for (PortRef r : dests) if (!r.sameDevice(from)) out.add(r);\n'
    '        return out;',
    '        PortRef from = from();\n'
    '        if (from == null) return dests;\n'
    '        List<PortRef> out = new ArrayList<>();\n'
    '        for (PortRef r : dests) if (r.virtual || !r.sameDevice(from)) out.add(r);\n'
    '        return out;',
    "destination filtering",
)

bridge = replace_once(
    bridge,
    '        sources.clear();\n'
    '        dests.clear();\n'
    '        if (midi == null) {',
    '        sources.clear();\n'
    '        dests.clear();\n'
    '        // Keep a virtual destination available even when no external synth is connected.\n'
    '        dests.add(new PortRef(VIRTUAL_OUTPUT_LABEL));\n'
    '        if (midi == null) {',
    "virtual destination list entry",
)

# Status must treat a keyboard-only virtual route as an active connection.
bridge = regex_replace_once(
    bridge,
    r'    public String status\(\) \{.*?\n    \}\n\n    /\*\* One line for the notification\. \*/\n    public String shortStatus\(\) \{.*?\n    \}',
    '''    public String status() {
        if (!hasMidi()) return "This device has no MIDI support.";
        if (fromIsSilent()) return SILENT_FROM;
        if (fromPort != null) return "Forwarding\\n" + connectedFrom + "\\n→ " + connectedTo;
        if (error != null) return error;
        if (sources.isEmpty()) return "No MIDI input devices found — connect a USB MIDI keyboard.";
        if (!on) return "Stopped. Start the bridge to send MIDI to apps through the virtual output.";
        if (connecting) return "Connecting…";
        if (from() == null) return "Connect a USB MIDI keyboard, then choose it as FROM.";
        return "Waiting for the MIDI keyboard connection…";
    }

    /** One line for the notification. */
    public String shortStatus() {
        if (fromPort != null) return connectedFrom + " → " + connectedTo;
        if (error != null) return error;
        return connecting ? "Connecting…" : "Waiting for keyboard…";
    }''',
    "Bridge.status()/shortStatus",
)

# The virtual route can work with only a USB keyboard; a physical TO device is optional.
bridge = regex_replace_once(
    bridge,
    r'    private void tryConnect\(\) \{.*?\n    \}\n\n    /\*\* Sends bytes down the keyboard\'s path, as if played on it\.',
    '''    private void tryConnect() {
        if (!on || connecting || fromPort != null || !hasMidi()) return;
        PortRef from = from();
        PortRef to = to();
        error = null;
        if (from == null || fromIsSilent()) return;
        boolean virtualTarget = to == null || to.virtual;
        if (!virtualTarget && from.sameDevice(to)) {
            error = "Pick different devices for From and To.";
            return;
        }
        connecting = true;
        if (directUsb()) {
            if (virtualTarget && connectUsbToVirtual(from)) return;
            if (!virtualTarget && connectUsb(from, to)) return;
        }
        if (midi == null || from.info == null) {
            failConnect("Couldn't open " + from.label + " through Android MIDI.");
            return;
        }
        midi.openDevice(from.info, fDev -> {
            if (fDev == null) {
                failConnect("Couldn't open " + from.label);
                return;
            }
            fromDev = fDev;
            if (virtualTarget) {
                finishVirtualConnect(from, fDev);
                return;
            }
            if (to.info == null) {
                failConnect("Couldn't open destination " + to.label);
                return;
            }
            midi.openDevice(to.info, tDev -> {
                if (tDev == null) {
                    failConnect("Couldn't open " + to.label);
                    return;
                }
                finishConnect(from, to, tDev);
            }, ui);
        }, ui);
    }

    /** Opens only the keyboard source; incoming bytes are published on our virtual MIDI output. */
    private void finishVirtualConnect(PortRef from, MidiDevice fDev) {
        portOpener().post(() -> {
            MidiOutputPort out = fDev.openOutputPort(from.port);
            ui.post(() -> virtualPortOpened(from, fDev, out));
        });
    }

    private void virtualPortOpened(PortRef from, MidiDevice fDev, MidiOutputPort out) {
        if (fDev != fromDev) {
            closeQuietly(out);
            connecting = false;
            tryConnect();
            changed();
            return;
        }
        fromPort = out;
        toPort = null;
        connecting = false;
        if (out == null) {
            disconnect(false);
            error = "Couldn't open " + from.label + " (another app may be using it).";
            changed();
            return;
        }
        connectedFrom = from.label;
        connectedTo = VIRTUAL_OUTPUT_LABEL;
        out.connect(new Forwarder());
        if (!on) disconnect(true);
        changed();
    }

    /** Sends bytes down the keyboard's path, as if played on it.''',
    "Bridge.tryConnect",
)

# Direct USB mode also supports keyboard -> virtual output (used by older Fire OS builds).
insert_anchor = '    /** Connects over USB if both ends are USB devices. False = not both USB: use the MIDI service. */\n'
usb_virtual_method = '''    /** Connects a USB-only keyboard directly and publishes its MIDI stream to apps. */
    private boolean connectUsbToVirtual(PortRef from) {
        UsbDevice fd = from.usb;
        if (fd == null) return false;
        if (!usb.hasPermission(fd)) {
            connecting = false;
            error = "Allow MIDI Bridge to use " + fd.getProductName() + " in the USB permission dialog.";
            if (!fd.getDeviceName().equals(askedPermissionFor)) {
                askedPermissionFor = fd.getDeviceName();
                usb.requestPermission(fd, PendingIntent.getBroadcast(ctx, 0,
                        new Intent(ACTION_USB_PERMISSION).setPackage(ctx.getPackageName()),
                        Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0));
            }
            changed();
            return true;
        }
        portOpener().post(() -> {
            UsbMidi f = null;
            String err = null;
            try {
                f = UsbMidi.open(usb, fd);
            } catch (IOException e) {
                err = e.getMessage();
            }
            UsbMidi ff = f;
            String ee = err;
            ui.post(() -> usbVirtualOpened(from, ff, ee));
        });
        return true;
    }

    private void usbVirtualOpened(PortRef from, UsbMidi f, String err) {
        connecting = false;
        if (err == null && on) {
            try {
                f.startReading(from.port, new Forwarder());
            } catch (IOException e) {
                err = e.getMessage();
            }
        }
        if (err != null || !on) {
            closeQuietly(f);
            error = err;
            changed();
            return;
        }
        usbFrom = f;
        fromPort = f;
        toPort = null;
        connectedFrom = from.label;
        connectedTo = VIRTUAL_OUTPUT_LABEL;
        error = null;
        changed();
    }

'''
bridge = replace_once(bridge, insert_anchor, usb_virtual_method + insert_anchor, "USB virtual-source connector insertion")

# Forward to virtual apps byte-for-byte before the existing legacy physical-TO
# transform (which is intentionally retained for the author's FM-1 use case).
bridge = regex_replace_once(
    bridge,
    r'    private class Forwarder extends MidiReceiver \{.*?\n    \}\n\n    static String describe',
    '''    private class Forwarder extends MidiReceiver {
        private final byte[] buf = new byte[1024];

        @Override
        public void onSend(byte[] msg, int offset, int count, long timestamp) throws IOException {
            if (count <= 0) return;

            // The virtual output is transparent: preserve channel numbers, velocity,
            // SysEx, pitch bend, controller data, and real-time messages exactly.
            BridgeMidiService.sendFromKeyboard(msg, offset, count, timestamp);

            // Keep the upstream app's existing physical-output behaviour for the
            // optional TO synth/interface (including its channel-1 FM-1 mapping).
            MidiReceiver out = toPort;
            if (out != null) {
                int n = 0;
                for (int i = offset; i < offset + count && n < buf.length; i++) {
                    int b = msg[i] & 0xFF;
                    if (b >= 0xF8) continue;
                    buf[n++] = (b >= 0x80 && b < 0xF0) ? (byte) (b & 0xF0) : msg[i];
                }
                if (n > 0) out.send(buf, 0, n);
            }

            keysTracker.feed(msg, offset, count);
            msgCount++;
            int shown = Math.min(count, buf.length);
            byte[] display = java.util.Arrays.copyOfRange(msg, offset, offset + shown);
            lastText = describe(display, shown);
            if (count >= 3) {
                int first = msg[offset] & 0xF0;
                if (first == 0x90 && (msg[offset + 2] & 0x7F) > 0) {
                    int note = msg[offset + 1] & 0x7F;
                    lastNote = String.format(Locale.US, "%s   %.1f Hz", noteName(note), noteHz(note));
                    lastNoteNum = note;
                    noteOnCount++;
                }
            }
        }
    }

    static String describe''',
    "Bridge.Forwarder",
)

# Stop/panic must also release notes on the virtual output, even with no physical TO.
bridge = replace_once(
    bridge,
    '    public void allNotesOff() {\n'
    '        MidiReceiver out = toPort;\n'
    '        if (out == null) return;\n'
    '        byte[] b = new byte[6];\n'
    '        try {\n'
    '            for (int ch = 0; ch < 16; ch++) {\n'
    '                b[0] = (byte) (0xB0 | ch); b[1] = 64; b[2] = 0;\n'
    '                b[3] = (byte) (0xB0 | ch); b[4] = 123; b[5] = 0;\n'
    '                out.send(b, 0, b.length);\n'
    '            }\n'
    '        } catch (IOException ignored) {\n'
    '        }\n'
    '        clearSounding();\n'
    '    }',
    '    public void allNotesOff() {\n'
    '        MidiReceiver out = toPort;\n'
    '        byte[] b = new byte[6];\n'
    '        for (int ch = 0; ch < 16; ch++) {\n'
    '            b[0] = (byte) (0xB0 | ch); b[1] = 64; b[2] = 0;\n'
    '            b[3] = (byte) (0xB0 | ch); b[4] = 123; b[5] = 0;\n'
    '            BridgeMidiService.sendFromKeyboard(b, 0, b.length, 0);\n'
    '            if (out != null) {\n'
    '                try { out.send(b, 0, b.length); } catch (IOException ignored) { }\n'
    '            }\n'
    '        }\n'
    '        clearSounding();\n'
    '    }',
    "all-notes-off routing",
)

# Replace service with bidirectional virtual MIDI device: app -> existing physical
# TO path, and USB keyboard -> virtual OUT port consumed by other apps.
service_new = '''package com.fm1.midibridge;

import android.media.midi.MidiDeviceService;
import android.media.midi.MidiReceiver;

import java.io.IOException;

/**
 * Publishes two ports as a virtual Android MIDI device named "MIDI Bridge":
 * - input port: other apps can send data into the existing physical TO route;
 * - output port: USB keyboard data is broadcast to apps such as Prestigie Pianos.
 */
public class BridgeMidiService extends MidiDeviceService {

    private static volatile BridgeMidiService instance;

    @Override
    public void onCreate() {
        super.onCreate();
        instance = this;
    }

    @Override
    public void onDestroy() {
        if (instance == this) instance = null;
        super.onDestroy();
    }

    @Override
    public MidiReceiver[] onGetInputPortReceivers() {
        return new MidiReceiver[]{new MidiReceiver() {
            @Override
            public void onSend(byte[] msg, int offset, int count, long timestamp) throws IOException {
                Bridge.get(BridgeMidiService.this).sendFromApp(msg, offset, count);
            }
        }};
    }

    /** Send the keyboard's original MIDI byte stream to every connected app receiver. */
    public static void sendFromKeyboard(byte[] msg, int offset, int count, long timestamp) {
        BridgeMidiService service = instance;
        if (service == null) return;
        MidiReceiver[] receivers = service.getOutputPortReceivers();
        if (receivers == null) return; // no client has opened the virtual output yet
        for (MidiReceiver receiver : receivers) {
            if (receiver == null) continue;
            try {
                receiver.send(msg, offset, count, timestamp);
            } catch (IOException ignored) {
                // A disconnected client must not interrupt delivery to other apps.
            }
        }
    }
}
'''

xml_new = '''<?xml version="1.0" encoding="utf-8"?>
<!--
  Bidirectional virtual device:
  input-port  = other apps -> the bridge's physical TO device;
  output-port = the bridge's USB keyboard -> other apps (e.g. Prestigie Pianos).
-->
<devices>
    <device manufacturer="Android USB MIDI Bridge" product="MIDI Bridge">
        <input-port name="to synth" />
        <output-port name="from USB keyboard" />
    </device>
</devices>
'''

# Small clarity changes in the UI.
main = replace_once(
    main,
    'String title = isFrom ? "FROM — the keyboard you play" : "TO — the FM-1 (or MIDI interface)";',
    'String title = isFrom ? "FROM — the keyboard you play" : "TO — synth, MIDI interface, or virtual output to apps";',
    "TO picker title",
)

# Bump OSS build version. Preserve the existing flavor setup.
gradle = replace_once(gradle, '        versionCode 30\n        versionName "1.30"',
                      '        versionCode 31\n        versionName "1.31"', "app version")

# The build workflow is copied into the upstream checkout by this patch.
workflow = '''name: Build MIDI Bridge with virtual MIDI output

on:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - name: Check out source
        uses: actions/checkout@v4

      - name: Set up Java 17
        uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: '17'

      - name: Set up Android SDK
        uses: android-actions/setup-android@v3

      - name: Install Android 34 SDK
        run: sdkmanager "platforms;android-34" "build-tools;34.0.0"

      - name: Build OSS debug APK
        run: |
          chmod +x ./gradlew
          ./gradlew --no-daemon :app:assembleOssDebug

      - name: Upload APK
        uses: actions/upload-artifact@v4
        with:
          name: midi-bridge-virtual-output-android
          path: app/build/outputs/apk/oss/debug/*.apk
          if-no-files-found: error
'''

# Write only after every source transformation has passed validation.
BRIDGE.write_text(bridge, encoding="utf-8")
SERVICE.write_text(service_new, encoding="utf-8")
DEVICE_XML.write_text(xml_new, encoding="utf-8")
MAIN_ACTIVITY.write_text(main, encoding="utf-8")
APP_GRADLE.write_text(gradle, encoding="utf-8")
WORKFLOW.parent.mkdir(parents=True, exist_ok=True)
WORKFLOW.write_text(workflow, encoding="utf-8")

print("Universal MIDI Output patch applied successfully.")
print("Virtual output: MIDI Bridge / from USB keyboard")
print("Default TO route: virtual output when no preferred physical synth is found")
print("GitHub Actions workflow: .github/workflows/build-universal-midi-bridge.yml")
print("Build command: ./gradlew :app:assembleOssDebug")
