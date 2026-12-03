"""Windows COM access using the Python standard library."""

import ctypes as ct
from ctypes import wintypes as w
import re
import uuid
import winreg


PORT_NAME = re.compile(r"COM[1-9][0-9]*")
NANO_USB_ID = re.compile(r"^USB\\VID_2341&PID_056B(?:&|\\)", re.IGNORECASE)
INVALID_HANDLE = ct.c_void_p(-1).value


class DeviceInfo(ct.Structure):
    _fields_ = [
        ("size", w.DWORD), ("guid", ct.c_ubyte * 16),
        ("instance", w.DWORD), ("reserved", ct.c_void_p),
    ]


class Dcb(ct.Structure):
    _fields_ = [
        ("length", w.DWORD), ("baud_rate", w.DWORD), ("flags", w.DWORD),
        ("reserved", w.WORD), ("xon_limit", w.WORD), ("xoff_limit", w.WORD),
        ("byte_size", w.BYTE), ("parity", w.BYTE), ("stop_bits", w.BYTE),
        ("xon_char", ct.c_char), ("xoff_char", ct.c_char), ("error_char", ct.c_char),
        ("eof_char", ct.c_char), ("event_char", ct.c_char), ("reserved1", w.WORD),
    ]


class Timeouts(ct.Structure):
    _fields_ = [(name, w.DWORD) for name in (
        "read_interval", "read_multiplier", "read_constant",
        "write_multiplier", "write_constant",
    )]


def bind(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.argtypes = arguments
    function.restype = result
    return function


setup = ct.WinDLL("setupapi", use_last_error=True)
get_devices = bind(setup, "SetupDiGetClassDevsW", w.HANDLE,
                   ct.c_void_p, w.LPCWSTR, w.HWND, w.DWORD)
enum_device = bind(setup, "SetupDiEnumDeviceInfo", w.BOOL,
                   w.HANDLE, w.DWORD, ct.POINTER(DeviceInfo))
open_device_key = bind(setup, "SetupDiOpenDevRegKey", w.HKEY,
                       w.HANDLE, ct.POINTER(DeviceInfo), w.DWORD, w.DWORD, w.DWORD, w.DWORD)
get_instance_id = bind(setup, "SetupDiGetDeviceInstanceIdW", w.BOOL,
                       w.HANDLE, ct.POINTER(DeviceInfo), w.LPWSTR, w.DWORD, ct.POINTER(w.DWORD))
destroy_devices = bind(setup, "SetupDiDestroyDeviceInfoList", w.BOOL, w.HANDLE)

kernel = ct.WinDLL("kernel32", use_last_error=True)
create_file = bind(kernel, "CreateFileW", w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD,
                   ct.c_void_p, w.DWORD, w.DWORD, w.HANDLE)
get_state = bind(kernel, "GetCommState", w.BOOL, w.HANDLE, ct.POINTER(Dcb))
set_state = bind(kernel, "SetCommState", w.BOOL, w.HANDLE, ct.POINTER(Dcb))
set_timeouts = bind(kernel, "SetCommTimeouts", w.BOOL, w.HANDLE, ct.POINTER(Timeouts))
purge = bind(kernel, "PurgeComm", w.BOOL, w.HANDLE, w.DWORD)
escape = bind(kernel, "EscapeCommFunction", w.BOOL, w.HANDLE, w.DWORD)
close_handle = bind(kernel, "CloseHandle", w.BOOL, w.HANDLE)
read_file = bind(kernel, "ReadFile", w.BOOL, w.HANDLE, ct.c_void_p, w.DWORD,
                 ct.POINTER(w.DWORD), ct.c_void_p)
write_file = bind(kernel, "WriteFile", w.BOOL, w.HANDLE, ct.c_void_p, w.DWORD,
                  ct.POINTER(w.DWORD), ct.c_void_p)


def list_ports():
    """Return {COM name: is Arduino Nano ESP32} for available serial ports."""
    ports = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
            for index in range(winreg.QueryInfoKey(key)[1]):
                _, name, kind = winreg.EnumValue(key, index)
                if kind == winreg.REG_SZ and PORT_NAME.fullmatch(name):
                    ports[name] = False
    except FileNotFoundError:
        pass

    # Find the USB identity from the present devices in the Windows Ports class.
    guid = (ct.c_ubyte * 16).from_buffer_copy(
        uuid.UUID("4d36e978-e325-11ce-bfc1-08002be10318").bytes_le)
    devices = get_devices(ct.byref(guid), None, None, 2)  # DIGCF_PRESENT
    if devices == INVALID_HANDLE:
        raise ct.WinError(ct.get_last_error())
    try:
        info = DeviceInfo(size=ct.sizeof(DeviceInfo))
        instance_id = ct.create_unicode_buffer(256)
        index = 0
        while enum_device(devices, index, ct.byref(info)):
            index += 1
            if not get_instance_id(devices, ct.byref(info), instance_id, len(instance_id), None):
                continue
            if not NANO_USB_ID.match(instance_id.value):
                continue
            # DICS_FLAG_GLOBAL, DIREG_DEV
            key = open_device_key(devices, ct.byref(info), 1, 0, 1, winreg.KEY_READ)
            if key == INVALID_HANDLE:
                continue
            try:
                name, kind = winreg.QueryValueEx(key, "PortName")
                if kind == winreg.REG_SZ and PORT_NAME.fullmatch(name):
                    ports[name] = True
            except FileNotFoundError:
                pass
            finally:
                winreg.CloseKey(key)
        if ct.get_last_error() != 259:  # ERROR_NO_MORE_ITEMS
            raise ct.WinError(ct.get_last_error())
    finally:
        destroy_devices(devices)
    return dict(sorted(ports.items(), key=lambda item: int(item[0][3:])))


def check(result):
    if not result:
        raise ct.WinError(ct.get_last_error())


class SerialPort:
    """A synchronous 115200 baud, 8N1 port with bounded reads and writes."""

    def __init__(self, port):
        if not PORT_NAME.fullmatch(port):
            raise ValueError(f"Invalid COM port ({port})")
        # Exclusive read/write access to the Windows COM device.
        self.handle = create_file("\\\\.\\" + port, 0xC0000000, 0, None, 3, 0, None)
        if self.handle == INVALID_HANDLE:
            raise ct.WinError(ct.get_last_error())
        try:
            config = Dcb(length=ct.sizeof(Dcb))
            check(get_state(self.handle, ct.byref(config)))
            config.baud_rate = 115200
            config.byte_size = 8
            config.parity = 0
            config.stop_bits = 0
            # Binary mode, DTR enabled, RTS enabled, hardware and software flow control off.
            config.flags = 1 | (1 << 4) | (1 << 12)
            config.xon_char, config.xoff_char = b"\x11", b"\x13"
            check(set_state(self.handle, ct.byref(config)))
            # Return queued input immediately and wait at most 75 ms for the first byte.
            limits = Timeouts(0xFFFFFFFF, 0xFFFFFFFF, 75, 0, 1000)
            check(set_timeouts(self.handle, ct.byref(limits)))
        except BaseException:
            self.close()
            raise

    def discard_input(self):
        check(purge(self.handle, 0x0008))  # PURGE_RXCLEAR

    def read(self):
        buffer = ct.create_string_buffer(4096)
        count = w.DWORD()
        check(read_file(self.handle, buffer, len(buffer), ct.byref(count), None))
        return buffer.raw[:count.value]

    def write(self, data):
        count = w.DWORD()
        check(write_file(self.handle, data, len(data), ct.byref(count), None))
        if count.value != len(data):
            raise TimeoutError("COM write timed out")

    def close(self):
        # Clear RTS before DTR to avoid a spurious reset on Espressif boards.
        escape(self.handle, 4)
        escape(self.handle, 6)
        close_handle(self.handle)
