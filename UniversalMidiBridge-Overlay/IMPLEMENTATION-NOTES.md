# Implementation notes

The virtual device in the upstream manifest described one `<input-port>` and the service implemented only `onGetInputPortReceivers()`. That direction allowed apps to send MIDI into a physical output selected by the bridge, but provided no output port for an app to receive the USB keyboard stream.

This patch:

1. Adds `<output-port name="from USB keyboard" />` to the device descriptor.
2. Implements `BridgeMidiService.sendFromKeyboard(...)`, broadcasting to the active output-port receivers returned by `MidiDeviceService.getOutputPortReceivers()`.
3. Calls this sender from the USB keyboard `Forwarder` before the upstream optional physical-output transformation, so app clients receive the original MIDI bytes.
4. Adds a synthetic virtual destination to the TO list and a source-only connection path. This permits keyboard → virtual MIDI output without requiring a physical TO synth/interface.
5. Retains the existing input-port implementation for apps that send MIDI into the bridge's physical TO port.

The output port is an Android MIDI virtual device; it is not a second physical USB endpoint and does not request USB permission from the receiving app. USB access to the physical keyboard is obtained by the bridge itself using the existing upstream connection path.
