"""Alvik diagnostics loaded into the MicroPython interpreter in RAM."""

import _thread
import json
import sys
from time import sleep_ms, ticks_diff, ticks_ms

import arduino_alvik
from arduino_alvik import ArduinoAlvik


SENSORS = (
    ("battery_percent", "get_battery_charge", ()),
    ("charging", "is_battery_charging", ()),
    ("distance_mm", "get_distance", ("mm",)),
    ("distance_top_mm", "get_distance_top", ("mm",)),
    ("distance_bottom_mm", "get_distance_bottom", ("mm",)),
    ("line", "get_line_sensors", ()),
    ("color_raw_rgb", "get_color_raw", ()),
    ("color_rgb", "get_color", ("rgb",)),
    ("color_hsv", "get_color", ("hsv",)),
    ("color_label", "get_color_label", ()),
    ("accelerometer_xyz", "get_accelerations", ()),
    ("gyroscope_xyz", "get_gyros", ()),
    ("orientation_rpy", "get_orientation", ()),
    ("touch_ok", "get_touch_ok", ()),
    ("touch_cancel", "get_touch_cancel", ()),
    ("touch_center", "get_touch_center", ()),
    ("touch_up", "get_touch_up", ()),
    ("touch_down", "get_touch_down", ()),
    ("touch_left", "get_touch_left", ()),
    ("touch_right", "get_touch_right", ()),
    ("lifted", "get_lifted", ()),
    ("shake", "get_shake", ()),
    ("tilt", "get_tilt", ()),
    ("wheel_position_deg", "get_wheels_position", ("deg",)),
    ("wheel_speed_rpm", "get_wheels_speed", ("rpm",)),
    ("drive_speed", "get_drive_speed", ("cm/s", "deg/s")),
    ("pose", "get_pose", ("cm", "deg")),
    ("servo_positions", "get_servo_positions", ()),
)


def sensor_snapshot(robot):
    readings = {}
    unavailable = []
    errors = {}
    for key, name, args in SENSORS:
        getter = getattr(robot, name, None)
        if getter is None:
            unavailable.append(key)
            continue
        try:
            readings[key] = getter(*args)
        except Exception as error:
            errors[key] = str(error) or type(error).__name__
    return readings, unavailable, errors


external_sensor = None
external_error = None
WHEEL_LEASE_MS = 1200
WHEEL_LIMIT_SECONDS = 10


class WheelRun:
    def __init__(self, device):
        self.device = device
        self.lock = _thread.allocate_lock()
        self.watching = False
        self.state = "wheel_stopped"

    def set_targets(self, left, right, max_seconds):
        """None updates an existing run. A new run can use 0 (unlimited) or 10."""
        if max_seconds is not None and (type(max_seconds) is not int
                                        or max_seconds not in (0, WHEEL_LIMIT_SECONDS)):
            raise ValueError("Wheel run limit must be 0 or 10 seconds.")
        if not all(type(speed) is int and -100 <= speed <= 100 for speed in (left, right)):
            raise ValueError("Wheel targets must be integers from -100 to 100 percent.")

        with self.lock:
            now = ticks_ms()
            if self.state == "wheel_running":
                self._check(now)
            elif (left or right) and max_seconds is not None:
                self._start(now, max_seconds)
            if self.state == "wheel_running":
                if left or right:
                    try:
                        self.device.set_wheels_speed(left, right, "%")
                    except BaseException:
                        self._halt("wheel_failed")
                        raise
                    self.renewed = now
                else:
                    self._halt("wheel_stopped")
            return {"wheel": self.state}

    def _start(self, now, max_seconds):
        if not self.device.is_on():
            raise RuntimeError("The Alvik is switched off.")
        if self.device.get_touch_cancel():
            self.state = "cancelled"
            return
        if not self.watching:
            # Start the watchdog before energizing a motor. It waits on this lock.
            _thread.start_new_thread(self._watch, ())
            self.watching = True
        self.started = self.renewed = now
        self.duration = max_seconds * 1000
        self.state = "wheel_running"

    def _watch(self):
        while True:
            with self.lock:
                if self.state == "wheel_running":
                    try:
                        self._check(ticks_ms())
                    except Exception:
                        self._halt("wheel_failed")
                if self.state != "wheel_running":
                    self.watching = False
                    return
            sleep_ms(25)

    def _check(self, now):
        if not self.device.is_on():
            self._halt("wheel_stopped")
        elif self.device.get_touch_cancel():
            self._halt("cancelled")
        elif self.duration and ticks_diff(now, self.started) >= self.duration:
            self._halt("wheel_timed_out")
        elif ticks_diff(now, self.renewed) >= WHEEL_LEASE_MS:
            self._halt("wheel_link_timeout")

    def _halt(self, reason):
        # Called with the lock held so a new test cannot race the zero-speed write.
        try:
            self.device.set_wheels_speed(0, 0)
        except Exception:
            reason = "wheel_failed"
        self.state = reason

    def status(self, renew=False):
        with self.lock:
            if renew and self.state == "wheel_running":
                now = ticks_ms()
                self._check(now)
                if self.state == "wheel_running":
                    self.renewed = now
            return self.state

    def stop(self):
        with self.lock:
            if self.state == "wheel_running":
                self._halt("wheel_stopped")
            return {"wheel": self.state}


def start_robot():
    device = ArduinoAlvik()
    if not device.is_on():
        raise RuntimeError("Switch the Alvik on before requesting sensor readings.")
    try:
        device.begin()
        sleep_ms(500)
        return device
    except BaseException:
        device.stop()
        raise


def capabilities(device):
    return {
        "wheel": hasattr(device, "set_wheels_speed") and hasattr(device, "get_touch_cancel"),
        "servo_A": hasattr(device, "servo_A") and hasattr(device.servo_A, "set_position"),
        "servo_B": hasattr(device, "servo_B") and hasattr(device.servo_B, "set_position"),
        "external": hasattr(device, "i2c"),
        "led_left": hasattr(getattr(device, "left_led", None), "set_color"),
        "led_right": hasattr(getattr(device, "right_led", None), "set_color"),
    }


def ready_report(device):
    getter = getattr(device, "get_fw_version", None)
    return {
        "micropython": sys.implementation.version,
        "alvik_library": getattr(arduino_alvik, "__version__", None),
        "carrier_firmware": getter() if getter else None,
        "capabilities": capabilities(device),
    }


def telemetry(device, renew_wheels=False):
    if not device.is_on():
        raise RuntimeError("The Alvik is switched off.")
    global external_sensor, external_error
    status = wheel_run.status(renew_wheels)
    readings, unavailable, errors = sensor_snapshot(device)
    if external_sensor is not None:
        try:
            distance = external_sensor.range
            readings["external_mm"] = distance if 0 < distance <= 2000 else None
        except Exception as error:
            external_error = str(error) or type(error).__name__
            external_sensor = None
    if external_error:
        errors["external_mm"] = external_error
    return {"readings": readings, "unavailable": unavailable, "errors": errors, "wheel": status}


def configure_external(device, enabled):
    global external_sensor, external_error
    external_sensor = None
    external_error = None
    if not enabled:
        return {"external": False}
    try:
        bus = device.i2c
        if 0x29 not in bus.scan():
            return {"external": False, "reason": "external_missing"}
        if bus.readfrom_mem(0x29, 0xC0, 3) != b"\xee\xaa\x10":
            return {"external": False, "reason": "external_unknown"}
        external_sensor = VL53L0X(bus, io_timeout_ms=500)
    except Exception as error:
        return {"external": False, "reason": "external_error", "detail": str(error)}
    return {"external": True}


def test_servo(device, name, target):
    if not device.is_on():
        raise RuntimeError("The Alvik is switched off.")
    if name not in ("servo_A", "servo_B"):
        raise ValueError("Unknown servo.")
    servo = getattr(device, name)
    if target is None:
        try:
            for angle in (80, 90, 100):
                servo.set_position(angle)
                sleep_ms(250)
        finally:
            servo.set_position(90)
    elif type(target) is int and 0 <= target <= 180:
        servo.set_position(target)
    else:
        raise ValueError("Servo target must be an integer from 0 to 180 degrees.")
    return {"test": name}


def set_led(device, side, channels):
    if not device.is_on():
        raise RuntimeError("The Alvik is switched off.")
    if side not in ("left", "right"):
        raise ValueError("Invalid LED side.")
    if len(channels) != 3 or not all(type(value) is int and value in (0, 1) for value in channels):
        raise ValueError("RGB channels must each be 0 or 1.")
    red, green, blue = channels
    getattr(device, side + "_led").set_color(bool(red), bool(green), bool(blue))
    return {"led": "led_applied"}


def stop_robot():
    wheel_run.stop()
    robot.stop()
    return {"closed": True}


def emit(value):
    print("\nALVIK_DEBUG " + json.dumps(value))


robot = start_robot()
try:
    wheel_run = WheelRun(robot)
    emit(ready_report(robot))
except BaseException:
    robot.stop()
    raise
