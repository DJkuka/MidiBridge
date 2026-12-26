#!/usr/bin/env python3
"""Patch Roland A-Series USB MIDI and add clipboard diagnostics."""
from pathlib import Path
import re, sys

ROOT = Path.cwd()
USB = ROOT / "app/src/main/java/com/fm1/midibridge/UsbMidi.java"
BRIDGE = ROOT / "app/src/main/java/com/fm1/midibridge/Bridge.java"
MAIN = ROOT / "app/src/main/java/com/fm1/midibridge/MainActivity.java"
GRADLE = ROOT / "app/build.gradle"

def fail(message):
    print("ERROR: " + message, file=sys.stderr)
    raise SystemExit(1)

def read(path):
    if not path.is_file():
        fail("Missing file: " + str(path))
    return path.read_text(encoding="utf-8")

usb, bridge, main, gradle = map(read, (USB, BRIDGE, MAIN, GRADLE))

# Android classes used by the vendor-specific endpoint and diagnostics code.
if "import android.hardware.usb.UsbRequest;" not in usb:
    usb = usb.replace("import android.hardware.usb.UsbManager;",
                      "import android.hardware.usb.UsbManager;" + chr(10) + "import android.hardware.usb.UsbRequest;", 1)
if "import android.hardware.usb.UsbConstants;" not in bridge:
    bridge = bridge.replace("import android.hardware.usb.UsbDevice;",
                            "import android.hardware.usb.UsbConstants;" + chr(10) + "import android.hardware.usb.UsbDevice;", 1)
if "private boolean connectUsbToVirtual(PortRef from)" not in bridge:
    fail("Apply virtual MIDI output patch first.")
if "private String usbDiagnostics()" not in bridge:
    fail("Apply USB Host discovery patch first.")
if "Copy diagnostics" in main:
    fail("Clipboard UI already patched.")

# Roland A-Series 0582:0156 is a known vendor-specific USB-MIDI interface.
old = "    private static final int AUDIO_CLASS = 1, MIDI_STREAMING = 3;"
new = old + """
    private static final int ROLAND_VENDOR_ID = 0x0582;
    private static final int ROLAND_A_SERIES_PRODUCT_ID = 0x0156;
    private static final int USB_CLASS_VENDOR_SPEC = 0xFF;"""
if usb.count(old) != 1: fail("UsbMidi constants anchor not found.")
usb = usb.replace(old, new, 1)

old = """    /** The device's MIDI-streaming interface, or null if it isn't a USB MIDI device. */
    static UsbInterface midiInterface(UsbDevice d) {
        for (int i = 0; i < d.getInterfaceCount(); i++) {
            UsbInterface f = d.getInterface(i);
            if (f.getInterfaceClass() == AUDIO_CLASS && f.getInterfaceSubclass() == MIDI_STREAMING) return f;
        }
        return null;
    }"""
new = """    static boolean isRolandASeries(UsbDevice d) {
        return d.getVendorId() == ROLAND_VENDOR_ID
                && d.getProductId() == ROLAND_A_SERIES_PRODUCT_ID;
    }

    private static boolean hasInterruptEndpoint(UsbInterface intf) {
        for (int i = 0; i < intf.getEndpointCount(); i++)
            if (intf.getEndpoint(i).getType() == UsbConstants.USB_ENDPOINT_XFER_INT) return true;
        return false;
    }

    /** Supports standard USB-MIDI and the vendor-specific Roland A-Series interface. */
    static UsbInterface midiInterface(UsbDevice d) {
        UsbInterface fallback = null;
        UsbInterface rolandInterruptAlt = null;
        for (int i = 0; i < d.getInterfaceCount(); i++) {
            UsbInterface f = d.getInterface(i);
            boolean standard = f.getInterfaceClass() == AUDIO_CLASS
                    && f.getInterfaceSubclass() == MIDI_STREAMING;
            boolean roland = isRolandASeries(d)
                    && f.getInterfaceClass() == USB_CLASS_VENDOR_SPEC
                    && f.getInterfaceSubclass() == MIDI_STREAMING;
            if (!standard && !roland) continue;

            boolean usable = false;
            for (int e = 0; e < f.getEndpointCount(); e++) {
                int type = f.getEndpoint(e).getType();
                if (type == UsbConstants.USB_ENDPOINT_XFER_BULK
                        || type == UsbConstants.USB_ENDPOINT_XFER_INT) usable = true;
            }
            if (!usable) continue;
            if (fallback == null || (fallback.getAlternateSetting() != 0
                    && f.getAlternateSetting() == 0)) fallback = f;
            if (roland && f.getAlternateSetting() > 0 && hasInterruptEndpoint(f))
                rolandInterruptAlt = f;
        }
        return rolandInterruptAlt != null ? rolandInterruptAlt : fallback;
    }"""
if usb.count(old) != 1: fail("UsbMidi interface detector anchor not found.")
usb = usb.replace(old, new, 1)

old = """        if (!c.claimInterface(f, true)) {
            c.close();
            throw new IOException("Couldn't claim " + d.getProductName() + "'s MIDI interface");
        }
        return new UsbMidi(c, f, in, out);"""
new = """        if (!c.claimInterface(f, true)) {
            c.close();
            throw new IOException("Couldn't claim " + d.getProductName() + "'s MIDI interface");
        }
        if (f.getAlternateSetting() != 0 && !c.setInterface(f)) {
            c.releaseInterface(f);
            c.close();
            throw new IOException("Couldn't activate USB alternate setting "
                    + f.getAlternateSetting() + " for " + d.getProductName());
        }
        return new UsbMidi(c, f, in, out);"""
if usb.count(old) != 1: fail("USB claim block not found.")
usb = usb.replace(old, new, 1)

# Use cable 0 for Keyboard and cable 1 for the external MIDI port.
old = """            if (UsbMidi.hasInput(d) && !alreadyListedUsb(sources, d)) {
                sources.add(new PortRef(d, 0, name));
            }
            if (UsbMidi.hasOutput(d) && !alreadyListedUsb(dests, d)) {
                dests.add(new PortRef(d, 0, name));
            }"""
new = """            if (UsbMidi.isRolandASeries(d)) {
                if (UsbMidi.hasInput(d) && !alreadyListedUsb(sources, d)) {
                    sources.add(new PortRef(d, 0, name + " — Keyboard"));
                    sources.add(new PortRef(d, 1, name + " — MIDI"));
                }
                if (UsbMidi.hasOutput(d) && !alreadyListedUsb(dests, d)) {
                    dests.add(new PortRef(d, 0, name + " — Keyboard"));
                    dests.add(new PortRef(d, 1, name + " — MIDI"));
                }
            } else {
                if (UsbMidi.hasInput(d) && !alreadyListedUsb(sources, d))
                    sources.add(new PortRef(d, 0, name));
                if (UsbMidi.hasOutput(d) && !alreadyListedUsb(dests, d))
                    dests.add(new PortRef(d, 0, name));
            }"""
if bridge.count(old) != 1: fail("USB device-list insertion anchor not found.")
bridge = bridge.replace(old, new, 1)

# Make USB diagnostics useful and copyable. append(char) guarantees real line breaks.
pattern = re.compile(
    r'    /\*\* Describes USB devices/interfaces when no class-compliant MIDI source was found\. \*/\n'
    r'    private String usbDiagnostics\(\) \{.*?\n    \}\n\n'
    r'    /\*\* One line for the notification\. \*/', re.S)
replacement = r"""    private static String usbTransferType(int type) {
        switch (type) {
            case UsbConstants.USB_ENDPOINT_XFER_CONTROL: return "CONTROL";
            case UsbConstants.USB_ENDPOINT_XFER_ISOC: return "ISOCHRONOUS";
            case UsbConstants.USB_ENDPOINT_XFER_BULK: return "BULK";
            case UsbConstants.USB_ENDPOINT_XFER_INT: return "INTERRUPT";
            default: return "UNKNOWN(" + type + ")";
        }
    }

    /** Full USB/MIDI inventory for troubleshooting and clipboard export. */
    public String usbDiagnostics() {
        if (usb == null) return "USB Host API unavailable.";
        java.util.Collection<UsbDevice> devices = usb.getDeviceList().values();
        if (devices.isEmpty()) return "USB Host sees no attached devices.";
        StringBuilder out = new StringBuilder("USB Host devices:");
        int shown = 0;
        for (UsbDevice device : devices) {
            if (shown++ >= 8) {
                out.append('\n').append("… more devices omitted");
                break;
            }
            out.append('\n')
                    .append(device.getProductName() != null ? device.getProductName() : "USB device")
                    .append(" VID:").append(String.format(Locale.US, "%04X", device.getVendorId()))
                    .append(" PID:").append(String.format(Locale.US, "%04X", device.getProductId()))
                    .append(" deviceClass=").append(device.getDeviceClass())
                    .append(" deviceSubClass=").append(device.getDeviceSubclass());
            java.util.Set<String> seen = new java.util.LinkedHashSet<>();
            for (int i = 0; i < device.getInterfaceCount(); i++) {
                android.hardware.usb.UsbInterface intf = device.getInterface(i);
                String key = intf.getId() + ":" + intf.getAlternateSetting()
                        + ":" + intf.getInterfaceClass() + ":" + intf.getInterfaceSubclass()
                        + ":" + intf.getInterfaceProtocol() + ":" + intf.getEndpointCount();
                if (!seen.add(key)) continue;
                out.append('\n').append("  IF[index=").append(i)
                        .append("] id=").append(intf.getId())
                        .append(" alt=").append(intf.getAlternateSetting())
                        .append(" class=").append(intf.getInterfaceClass())
                        .append(" sub=").append(intf.getInterfaceSubclass())
                        .append(" proto=").append(intf.getInterfaceProtocol())
                        .append(" endpoints=").append(intf.getEndpointCount());
                for (int e = 0; e < intf.getEndpointCount(); e++) {
                    android.hardware.usb.UsbEndpoint ep = intf.getEndpoint(e);
                    out.append('\n').append("    EP[").append(e).append("] addr=0x")
                            .append(String.format(Locale.US, "%02X", ep.getAddress()))
                            .append(" dir=").append(ep.getDirection() == UsbConstants.USB_DIR_IN ? "IN" : "OUT")
                            .append(" type=").append(usbTransferType(ep.getType()))
                            .append(" maxPacket=").append(ep.getMaxPacketSize())
                            .append(" interval=").append(ep.getInterval());
                }
            }
            if (UsbMidi.isRolandASeries(device)) {
                out.append('\n').append("  Roland A-Series profile: cable 0=Keyboard; cable 1=MIDI.");
            }
        }
        out.append('\n').append("MIDI sources:");
        if (sources.isEmpty()) out.append('\n').append("  (none)");
        for (PortRef source : sources) out.append('\n').append("  ").append(source.label);
        out.append('\n').append("MIDI destinations:");
        if (dests.isEmpty()) out.append('\n').append("  (none)");
        for (PortRef destination : dests) out.append('\n').append("  ").append(destination.label);
        return out.toString();
    }

    public String diagnostics() {
        StringBuilder out = new StringBuilder("MIDI Bridge diagnostics");
        out.append('\n').append("State: ").append(on ? "ON" : "OFF")
                .append('\n').append("Status: ").append(status())
                .append('\n').append("FROM: ").append(from() != null ? from().label : "(none)")
                .append('\n').append("TO: ").append(to() != null ? to().label : "(none)")
                .append('\n').append("Messages forwarded: ").append(msgCount)
                .append('\n').append("Last MIDI message: ").append(lastText)
                .append('\n').append('\n').append(usbDiagnostics());
        return out.toString();
    }

    /** One line for the notification. */"""
bridge, n = pattern.subn(lambda _m: replacement, bridge, count=1)
if n != 1: fail("Could not replace USB diagnostics method.")

# Clipboard imports.
for imp in ("import android.content.ClipData;", "import android.content.ClipboardManager;", "import android.widget.Toast;"):
    if imp not in main:
        main = main.replace("import android.content.Intent;", "import android.content.Intent;\n" + imp, 1)

old = """        status.setLineSpacing(0, 1.15f);
        info.addView(status);
        info.addView(label("NOTE"));"""
new = """        status.setLineSpacing(0, 1.15f);
        status.setOnLongClickListener(v -> {
            copyText("MIDI Bridge status", bridge.status());
            return true;
        });
        info.addView(status);

        Button copyDiagnostics = new Button(this);
        copyDiagnostics.setText("Copy diagnostics");
        copyDiagnostics.setAllCaps(false);
        copyDiagnostics.setTextSize(17);
        LinearLayout.LayoutParams copyParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(52));
        copyParams.topMargin = dp(8);
        copyDiagnostics.setLayoutParams(copyParams);
        copyDiagnostics.setOnClickListener(v -> copyText(
                "MIDI Bridge diagnostics", bridge.diagnostics()));
        info.addView(copyDiagnostics);

        info.addView(label("NOTE"));"""
if main.count(old) != 1: fail("Status UI anchor not found.")
main = main.replace(old, new, 1)

old = """        lastMsg.setTypeface(Typeface.MONOSPACE);
        lastMsg.setLineSpacing(0, 1.15f);
        info.addView(lastMsg);"""
new = """        lastMsg.setTypeface(Typeface.MONOSPACE);
        lastMsg.setLineSpacing(0, 1.15f);
        lastMsg.setOnLongClickListener(v -> {
            copyText("Last MIDI message", bridge.lastText());
            return true;
        });
        info.addView(lastMsg);"""
if main.count(old) != 1: fail("Last message UI anchor not found.")
main = main.replace(old, new, 1)

anchor = "    private static final int ACCENT = Color.rgb(80, 200, 255);"
helper = """    private void copyText(String label, String value) {
        ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        if (clipboard != null) {
            clipboard.setPrimaryClip(ClipData.newPlainText(label, value != null ? value : ""));
            Toast.makeText(this, "Copied to clipboard", Toast.LENGTH_SHORT).show();
        } else {
            Toast.makeText(this, "Clipboard is unavailable", Toast.LENGTH_SHORT).show();
        }
    }

    private static final int ACCENT = Color.rgb(80, 200, 255);"""
if main.count(anchor) != 1: fail("Clipboard helper anchor not found.")
main = main.replace(anchor, helper, 1)

# Version bump and post-patch invariants.
old_version = '        versionCode 32\n        versionName "1.32"'
new_version = '        versionCode 33\n        versionName "1.33"'
if gradle.count(old_version) != 1: fail("Expected upstream app version 1.32.")
gradle = gradle.replace(old_version, new_version, 1)
if "isRolandASeries" not in usb or "USB_CLASS_VENDOR_SPEC" not in usb:
    fail("Roland USB interface matcher validation failed.")
if "copyDiagnostics.setOnClickListener" not in main or "public String diagnostics()" not in bridge:
    fail("Clipboard diagnostics validation failed.")

USB.write_text(usb, encoding="utf-8")
BRIDGE.write_text(bridge, encoding="utf-8")
MAIN.write_text(main, encoding="utf-8")
GRADLE.write_text(gradle, encoding="utf-8")
print("Roland A-Series 0582:0156 supported; cable 0=Keyboard, cable 1=MIDI.")
print("Alternate-setting selection and interrupt transfers enabled.")
print("USB diagnostics now show real line breaks, alternate settings and endpoints.")
print("Copy diagnostics button and long-press copy actions added.")
print("App version bumped to 1.33.")
