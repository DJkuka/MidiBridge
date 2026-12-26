#!/usr/bin/env python3
"""Enable USB Host discovery on Android 10+ as well as the Android MIDI service."""
from pathlib import Path
import re
import sys

ROOT = Path.cwd()
BRIDGE = ROOT / "app/src/main/java/com/fm1/midibridge/Bridge.java"
MANIFEST = ROOT / "app/src/main/AndroidManifest.xml"
GRADLE = ROOT / "app/build.gradle"

def fail(message):
    print("ERROR: " + message, file=sys.stderr)
    raise SystemExit(1)

def read(path):
    if not path.is_file():
        fail("Required file not found: " + str(path))
    return path.read_text(encoding="utf-8")

bridge = read(BRIDGE)
manifest = read(MANIFEST)
gradle = read(GRADLE)

# The Android MIDI service can omit devices that are nevertheless visible to
# apps using UsbManager directly. Always enable USB Host as a second discovery
# path, not only on Fire OS / devices without MidiManager.
old_direct = """    private boolean directUsb() {
        return usb != null && (Build.VERSION.SDK_INT < 29 || midi == null);
    }"""
new_direct = """    private boolean directUsb() {
        // USB Host discovery is also needed on Android 10+ when the platform
        // MIDI service does not publish a connected class-compliant keyboard.
        return usb != null;
    }"""
if bridge.count(old_direct) != 1:
    fail("Could not find the expected directUsb() implementation.")
bridge = bridge.replace(old_direct, new_direct, 1)

# Keep the normal Android MIDI devices, then supplement them with USB Host
# devices not already represented by the system service.
pattern = re.compile(
    r'    @SuppressWarnings\("deprecation"\).*?'
    r'    private void refreshLists\(\) \{.*?'
    r'\n    \}\n\n    /\*\* The saved choice',
    re.S,
)
replacement = """    @SuppressWarnings("deprecation")  // getDevices() still lists system and non-USB MIDI devices
    private void refreshLists() {
        sources.clear();
        dests.clear();
        // Keep the virtual destination available even with only a keyboard connected.
        dests.add(new PortRef(VIRTUAL_OUTPUT_LABEL));

        if (midi != null) {
            for (MidiDeviceInfo info : midi.getDevices()) {
                if (isOwnDevice(info)) continue;
                int outs = info.getOutputPortCount();
                for (int i = 0; i < outs; i++) {
                    sources.add(new PortRef(info, i,
                            portLabel(info, MidiDeviceInfo.PortInfo.TYPE_OUTPUT, i, outs)));
                }
                int ins = info.getInputPortCount();
                for (int i = 0; i < ins; i++) {
                    dests.add(new PortRef(info, i,
                            portLabel(info, MidiDeviceInfo.PortInfo.TYPE_INPUT, i, ins)));
                }
            }
        }

        // Always inspect USB Host devices too. This is the fallback required on
        // Android 10-12 when a USB MIDI keyboard is visible to USB apps but not
        // surfaced through MidiManager.getDevices().
        if (usb != null) refreshUsbLists();
    }

    /** The saved choice"""
bridge2, n = pattern.subn(replacement, bridge, count=1)
if n != 1:
    fail("Could not replace refreshLists() safely.")
bridge = bridge2

# Replace the old USB-only list with a deduplicating implementation.
usb_pattern = re.compile(
    r'    /\*\*\n     \* No MIDI service: list the USB MIDI devices plugged in.*?'
    r'    private void refreshUsbLists\(\) \{.*?'
    r'\n    \}',
    re.S,
)
usb_replacement = """    /** True if MidiManager already exposed this same physical USB device. */
    private boolean alreadyListedUsb(List<PortRef> ports, UsbDevice device) {
        for (PortRef port : ports) {
            UsbDevice listed = port.usb;
            if (listed != null
                    && listed.getDeviceId() == device.getDeviceId()
                    && listed.getVendorId() == device.getVendorId()
                    && listed.getProductId() == device.getProductId()) return true;
        }
        return false;
    }

    /**
     * USB Host fallback/supplement. USB MIDI devices are class-compliant
     * Audio/MIDI Streaming interfaces; the bridge asks Android for permission
     * only when the user starts the route.
     */
    private void refreshUsbLists() {
        for (UsbDevice d : usb.getDeviceList().values()) {
            if (UsbMidi.midiInterface(d) == null) continue;
            String name = ((d.getManufacturerName() != null ? d.getManufacturerName() + " " : "")
                    + (d.getProductName() != null ? d.getProductName() : "USB MIDI device")).trim();
            if (UsbMidi.hasInput(d) && !alreadyListedUsb(sources, d)) {
                sources.add(new PortRef(d, 0, name));
            }
            if (UsbMidi.hasOutput(d) && !alreadyListedUsb(dests, d)) {
                dests.add(new PortRef(d, 0, name));
            }
        }
    }

    /** Connects over USB"""
bridge2, n = usb_pattern.subn(usb_replacement, bridge, count=1)
if n != 1:
    fail("Could not replace refreshUsbLists() safely.")
bridge = bridge2

# Show raw USB descriptors in the no-keyboard status, so unsupported or unusual
# USB descriptors can be diagnosed from the tablet without ADB.
old_status = '        if (sources.isEmpty()) return "No MIDI input devices found — connect a USB MIDI keyboard.";'
new_status = '        if (sources.isEmpty()) return "No MIDI input devices found.\\n" + usbDiagnostics();'
if bridge.count(old_status) != 1:
    fail("Could not find the expected no-source status line.")
bridge = bridge.replace(old_status, new_status, 1)

diag_anchor = """    /** One line for the notification. */
    public String shortStatus() {"""
diag_method = """    /** Describes USB devices/interfaces when no class-compliant MIDI source was found. */
    private String usbDiagnostics() {
        if (usb == null) return "USB Host API unavailable.";
        java.util.Collection<UsbDevice> devices = usb.getDeviceList().values();
        if (devices.isEmpty()) return "USB Host sees no attached devices.";
        StringBuilder out = new StringBuilder("USB Host devices:");
        int shown = 0;
        for (UsbDevice device : devices) {
            if (shown++ >= 6) {
                out.append("\\\\n…");
                break;
            }
            out.append("\\\\n")
                    .append(device.getProductName() != null ? device.getProductName() : "USB device")
                    .append("  VID:")
                    .append(String.format(Locale.US, "%04X", device.getVendorId()))
                    .append(" PID:")
                    .append(String.format(Locale.US, "%04X", device.getProductId()));
            for (int i = 0; i < device.getInterfaceCount(); i++) {
                android.hardware.usb.UsbInterface intf = device.getInterface(i);
                out.append("\\\\n  IF ").append(intf.getId())
                        .append(" class=").append(intf.getInterfaceClass())
                        .append(" sub=").append(intf.getInterfaceSubclass())
                        .append(" endpoints=").append(intf.getEndpointCount());
            }
        }
        return out.toString();
    }

    /** One line for the notification. */
    public String shortStatus() {"""
if bridge.count(diag_anchor) != 1:
    fail("Could not find diagnostic insertion point.")
bridge = bridge.replace(diag_anchor, diag_method, 1)

# Advertise USB Host support without filtering out devices lacking optional host hardware.
feature = '    <uses-feature android:name="android.software.midi" android:required="true" />'
feature_new = feature + '\n    <uses-feature android:name="android.hardware.usb.host" android:required="false" />'
if manifest.count(feature) != 1:
    fail("Could not find MIDI feature declaration in manifest.")
manifest = manifest.replace(feature, feature_new, 1)

# The virtual-output patch runs before this script. Do not silently delete
# the direct USB-to-virtual route while replacing the old USB discovery block.
if "private boolean connectUsbToVirtual(PortRef from)" not in bridge:
    fail("Virtual USB output connector is missing; apply the virtual-output patch first.")
if "private boolean connectUsbToVirtual(PortRef from)" not in bridge:
    fail("USB Host discovery patch would produce an incomplete bridge.")

# Bump version so Android will accept this corrected APK as an update.
if gradle.count('        versionCode 31\n        versionName "1.31"') == 1:
    gradle = gradle.replace('        versionCode 31\n        versionName "1.31"',
                            '        versionCode 32\n        versionName "1.32"', 1)
elif gradle.count('        versionCode 32\n        versionName "1.32"') != 1:
    fail("Unexpected app version; refusing to bump blindly.")

BRIDGE.write_text(bridge, encoding="utf-8")
MANIFEST.write_text(manifest, encoding="utf-8")
GRADLE.write_text(gradle, encoding="utf-8")
print("USB Host discovery is now enabled on all Android versions.")
print("MidiManager and UsbManager devices are merged without duplicate USB entries.")
print("No-source status now shows USB VID/PID and interface descriptors.")
print("App version bumped to 1.32.")
