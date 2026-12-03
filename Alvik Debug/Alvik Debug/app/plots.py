"""Live sensor gauges drawn with Tkinter."""

from collections import deque
from math import ceil, cos, hypot, isfinite, radians, sin
from time import monotonic
import tkinter as tk


INK = "#26384a"
GRID = "#c8d2dc"
DISTANCE = "#2977ad"
AXES = (("X", "#b7393b"), ("Y", "#237653"), ("Z", "#3b58a3"))
GYRO_SECONDS = 5
TOF_FOV = 60
# Approximate centers of the carrier firmware's overlapping 8×8 column groups.
TOF_SECTORS = (-22.5, -7.5, 0, 7.5, 22.5)


def finite_number(value):
    return type(value) in (int, float) and isfinite(value)


def channels(values, count):
    values = values if isinstance(values, (tuple, list)) else ()
    return tuple(values[index] if index < len(values) and finite_number(values[index]) else None
                 for index in range(count))


class DistancePlot(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=364, height=220, background="white", highlightthickness=0)
        self.ranges = (None,) * 5
        self.names = ()
        self.status = ""
        self.bind("<Configure>", self.draw)

    def update_readings(self, values, names, status):
        self.ranges = channels(values, 5)
        self.names = names
        self.status = status
        self.draw()

    def draw(self, _event=None):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 100 or not self.names:
            return
        x, y = width / 2, height - 48
        radius = y - 18
        peak = max((value for value in self.ranges if value is not None), default=0)
        ceiling = max(250, ceil(peak / 250) * 250)
        self.create_arc(x - radius, y - radius, x + radius, y + radius,
                        start=90 - TOF_FOV / 2, extent=TOF_FOV,
                        fill="#edf6fb", outline="")
        for ratio in (0.25, 0.5, 0.75, 1):
            extent = radius * ratio
            self.create_arc(x - extent, y - extent, x + extent, y + extent,
                            start=90 - TOF_FOV / 2, extent=TOF_FOV,
                            style="arc", outline=GRID)
        for angle in (-TOF_FOV / 2, TOF_FOV / 2):
            self.create_line(x, y, x + radius * sin(radians(angle)),
                             y - radius * cos(radians(angle)), fill=GRID)
        self.create_text(12, 16, text=f"{TOF_FOV}°", anchor="w", fill=INK, font="TkDefaultFont")
        self.create_text(width - 12, 16, text=f"{ceiling} mm", anchor="e", fill=INK, font="TkDefaultFont")
        for index, (angle, name, value) in enumerate(zip(TOF_SECTORS, self.names, self.ranges)):
            if value is not None and value > 0:
                length = radius * value / ceiling
                end_x = x + length * sin(radians(angle))
                end_y = y - length * cos(radians(angle))
                self.create_line(x, y, end_x, end_y, fill=DISTANCE, width=3, tags="reading")
                self.create_oval(end_x - 3, end_y - 3, end_x + 3, end_y + 3,
                                 fill=DISTANCE, outline="")
            label = "—" if value is None else str(round(value))
            self.create_text(width * (index + 0.5) / 5, y + 23, text=f"{name}\n{label}",
                             justify="center", fill=INK, font="TkDefaultFont")
        self.create_oval(x - 3, y - 3, x + 3, y + 3, fill=INK, outline="")
        if self.status:
            self.create_text(x, y - radius / 2,
                             text=self.status, fill=INK, font="TkDefaultFont")


class AccelerationPlot(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=236, height=137, background="white", highlightthickness=0)
        self.values = (None,) * 3
        self.bind("<Configure>", self.draw)

    def update_readings(self, values):
        forward, left, vertical = channels(values, 3)
        # Rotate the Alvik's planar axes into the top-down dashboard frame.
        self.values = (None if left is None else -left, forward, vertical)
        self.draw()

    def draw(self, _event=None):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 100:
            return
        x, y = width * 0.34, height / 2 + 5
        radius = min(height / 2 - 17, width * 0.21)
        self.create_oval(x - radius, y - radius, x + radius, y + radius, outline=INK)
        self.create_line(x - radius, y, x + radius, y, fill=GRID)
        self.create_line(x, y + radius, x, y - radius, fill=GRID)
        self.create_text(x + radius + 7, y, text="+X", anchor="w", fill=INK, font="TkDefaultFont")
        self.create_text(x, y - radius - 9, text="+Y", fill=INK, font="TkDefaultFont")

        bar_x = width * 0.77
        self.create_line(bar_x, y - radius, bar_x, y + radius, fill=INK)
        self.create_text(bar_x, y - radius - 9, text="Z (g)", fill=INK, font="TkDefaultFont")
        for tick, label in ((1, "+1"), (0, "0"), (-1, "−1")):
            tick_y = y - radius * tick
            self.create_line(bar_x - 4, tick_y, bar_x + 4, tick_y, fill=INK)
            self.create_text(bar_x + 8, tick_y, text=label, anchor="w", fill=INK, font="TkDefaultFont")

        ax, ay, az = self.values
        if ax is not None and ay is not None:
            factor = radius / max(1, hypot(ax, ay))
            self.marker(x + ax * factor, y - ay * factor, "xy")
        if az is not None:
            self.marker(bar_x, y - radius * max(-1, min(az, 1)), "z")

    def marker(self, x, y, tag):
        self.create_oval(x - 5, y - 5, x + 5, y + 5, fill="#bc3838", outline="white", tags=tag)


class TouchPanel(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=285, height=135, background="white", highlightthickness=0)
        self.readings = {}
        self.bind("<Configure>", self.draw)

    def update_readings(self, readings):
        self.readings = readings
        self.draw()

    def draw(self, _event=None):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 150:
            return
        dpad_x, dpad_y = width * 0.30, height * 0.50
        radius, step = 12, 35
        for name, dx, dy in (("up", 0, -1), ("left", -1, 0), ("right", 1, 0), ("down", 0, 1)):
            x, y = dpad_x + dx * step, dpad_y + dy * step
            self.shape(name, (x + dx * radius, y + dy * radius,
                              x - dx * 9 + dy * 10, y - dy * 9 - dx * 10,
                              x - dx * 9 - dy * 10, y - dy * 9 + dx * 10), polygon=True)
        for name, x, y, symbol in (
            ("center", dpad_x, dpad_y, ""),
            ("ok", width * 0.79, height * 0.32, "✓"),
            ("cancel", width * 0.65, height * 0.70, "×"),
        ):
            outline = self.shape(name, (x - radius, y - radius, x + radius, y + radius))
            if symbol:
                self.create_text(x, y, text=symbol, fill=outline, font=("Segoe UI", 13, "bold"))

    def shape(self, name, points, polygon=False):
        key = f"touch_{name}"
        value = self.readings.get(key)
        outline = "#13723d" if value is True else INK if value is False else GRID
        fill = "#86deb0" if value is True else ""
        draw = self.create_polygon if polygon else self.create_oval
        draw(*points, fill=fill, outline=outline, width=2, tags=key)
        return outline


class GyroPlot(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=245, height=137, background="white", highlightthickness=0)
        self.samples = deque()
        self.bind("<Configure>", self.draw)

    def record(self, values):
        now = monotonic()
        self.samples.append((now, channels(values, 3)))
        while self.samples[0][0] < now - GYRO_SECONDS:
            self.samples.popleft()
        self.draw()

    def clear(self):
        self.samples.clear()
        self.draw()

    def draw(self, _event=None):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 100:
            return
        left, right, top, bottom = 38, width - 12, 27, height - 22
        center = (top + bottom) / 2
        peak = max((abs(value) for _, vector in self.samples
                    for value in vector if value is not None), default=0)
        ceiling = max(10, ceil(peak / 10) * 10)
        for y, tick in ((top, ceiling), (center, 0), (bottom, -ceiling)):
            self.create_line(left, y, right, y, fill=GRID)
            self.create_text(left - 4, y, text=tick, anchor="e", fill=INK, font="TkDefaultFont")
        self.create_text(left, bottom + 12, text=f"−{GYRO_SECONDS} s",
                         anchor="w", fill=INK, font="TkDefaultFont")
        self.create_text(right, bottom + 12, text="0 s", anchor="e", fill=INK, font="TkDefaultFont")
        last_time = self.samples[-1][0] if self.samples else 0
        for index, (axis, color) in enumerate(AXES):
            x = left + index * 36
            self.create_line(x, 12, x + 12, 12, fill=color, width=2)
            self.create_text(x + 16, 12, text=axis, anchor="w", fill=INK, font="TkDefaultFont")
            previous = None
            for time, vector in self.samples:
                value = vector[index]
                if value is None:
                    previous = None
                    continue
                x = right - (last_time - time) * (right - left) / GYRO_SECONDS
                y = center - (center - top) * value / ceiling
                if previous is not None and time - previous[0] <= 0.6:
                    self.create_line(previous[1], previous[2], x, y, fill=color, width=2)
                previous = (time, x, y)
            if previous is not None:
                _, x, y = previous
                self.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, outline="")
