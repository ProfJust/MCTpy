"""Alvik Debug desktop app for Windows."""

from queue import Empty, Queue
from threading import Event, Thread
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

from board_connection import SERVO_CHANNELS, WHEEL_LIMIT_SECONDS, run_session
from plots import AccelerationPlot, DistancePlot, GyroPlot, TouchPanel, finite_number
from ui_text import COLORS_DE, DISTANCE_SECTORS, GROUPS, TEXT
from windows_serial import PORT_NAME, list_ports


MISSING = "—"
LANGUAGES = ("English", "Deutsch")
UPDATER_URL = "https://alvikupdate.arduino.cc/"
SIDES = ("left", "right")


class Dashboard:
    def __init__(self, root):
        self.root = root
        self.lang = 0
        self.phase = "disconnected"
        self.port = ""
        self.info = {}
        self.snapshot = {}
        self.notice = ("", "")
        self.pending = None
        self.closing = False
        self.updater_after_disconnect = False
        self.messages = Queue()
        self.labels = []
        self.sensor_fields = {}
        self.wheel_active = False
        self.wheels_enabled = tk.BooleanVar(root, False)
        self.wheel_limited = tk.BooleanVar(root, True)
        self.wheel_targets = tuple(tk.IntVar(root, 0) for _ in SIDES)
        self.wheel_sent = (0, 0)
        self.wheel_stop_requested = False
        self.led_channels = {}
        self.led_controls = {}
        self.servos_enabled = tk.BooleanVar(root, False)
        self.external = tk.BooleanVar(root, False)
        self.servo_targets = {name: tk.DoubleVar(root, 90) for name in SERVO_CHANNELS}
        self.servo_controls = {}

        root.title("Alvik Debug")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", self.stop_wheel)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        self.build()
        self.translate()
        self.refresh_ports()
        root.after(50, self.receive)

    def t(self, key):
        return TEXT[key][self.lang]

    def caption(self, widget, key):
        names = TEXT[key] if isinstance(key, str) else key
        self.labels.append((widget, names))
        return widget

    def build(self):
        top = ttk.Frame(self.root, padding=(12, 12, 12, 4))
        top.grid(sticky="ew")
        top.columnconfigure(4, weight=1)
        self.caption(ttk.Label(top), "port").grid(row=0, column=0, sticky="w")
        self.port_box = ttk.Combobox(top, width=15)
        self.port_box.grid(row=0, column=1, padx=6, sticky="w")
        self.refresh_button = self.caption(ttk.Button(top, command=self.refresh_ports), "refresh")
        self.refresh_button.grid(row=0, column=2, sticky="w")
        self.connection = ttk.Button(top, command=self.connect)
        self.connection.grid(row=0, column=3, padx=6, sticky="w")
        self.caption(ttk.Label(top), "language").grid(row=0, column=5, padx=6, sticky="e")
        self.language = ttk.Combobox(top, values=LANGUAGES, state="readonly", width=10)
        self.language.current(self.lang)
        self.language.grid(row=0, column=6, sticky="e")
        self.language.bind("<<ComboboxSelected>>", self.translate)
        notes = ttk.Frame(top)
        notes.grid(row=1, column=0, columnspan=7, sticky="ew", pady=(4, 0))
        self.caption(ttk.Label(notes), "open_hint").pack(side="left", padx=(0, 12))
        self.caption(ttk.Label(notes), "connect_hint").pack(side="right")

        self.tabs = ttk.Notebook(self.root)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=12, pady=(4, 0))
        self.dashboard = ttk.Frame(self.tabs, padding=8)
        self.accessories = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.dashboard)
        self.tabs.add(self.accessories)
        self.build_dashboard()
        self.build_accessories()

        footer = ttk.Frame(self.root, padding=(12, 4, 12, 10))
        footer.grid(row=2, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        self.status = ttk.Label(footer)
        self.status.grid(row=0, column=0, sticky="w")
        self.versions = ttk.Label(footer)
        self.versions.grid(row=0, column=1, sticky="e", padx=8)
        self.updater = self.caption(ttk.Button(footer, command=self.open_updater), "firmware_updater")
        self.updater.grid(row=0, column=2, sticky="e")
        ttk.Separator(footer).grid(row=1, column=0, columnspan=3, sticky="ew", pady=4)
        self.feedback = ttk.Label(footer, wraplength=550)
        self.feedback.grid(row=2, column=0, columnspan=2, sticky="w")
        self.details = self.caption(ttk.Button(footer, command=self.show_details), "details")
        self.details.grid(row=2, column=2, sticky="e", padx=(8, 0))

    def build_dashboard(self):
        body = self.dashboard
        for index in range(3):
            body.columnconfigure(index, weight=1)
        sensors, motion, controls = columns = [ttk.Frame(body) for _ in range(3)]
        for index, column in enumerate(columns):
            column.grid(row=0, column=index, padx=(0, 8) if index < 2 else 0, sticky="new")

        battery, distance, line, color, imu, wheels, _ = GROUPS
        battery_panel = self.sensor_group(sensors, battery)
        self.battery_bar = ttk.Progressbar(battery_panel, maximum=100, mode="determinate")
        self.battery_bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 0))

        distance_panel = self.sensor_group(sensors, distance, first_row=1)
        self.distance_plot = DistancePlot(distance_panel)
        self.distance_plot.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        self.sensor_group(sensors, color)

        imu_panel = self.sensor_group(motion, imu)
        charts = ttk.Frame(imu_panel)
        charts.grid(row=len(imu[1]), column=0, columnspan=2, sticky="ew", pady=(6, 0))
        charts.columnconfigure((0, 1), weight=1)
        self.caption(ttk.Label(charts), "accel_gauge").grid(row=0, column=0, sticky="w")
        self.caption(ttk.Label(charts), "gyro_history").grid(row=0, column=1, sticky="w")
        self.acceleration_plot = AccelerationPlot(charts)
        self.acceleration_plot.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        self.gyro_plot = GyroPlot(charts)
        self.gyro_plot.grid(row=1, column=1, sticky="nsew")
        self.sensor_group(motion, line)
        self.build_leds(motion)

        wheel_panel = self.sensor_group(controls, wheels)
        self.build_wheels(wheel_panel, start=len(wheels[1]))
        touch = self.panel(controls, "touch")
        self.touch_panel = TouchPanel(touch)
        self.touch_panel.pack(fill="x")

    def build_accessories(self):
        self.accessories.columnconfigure((0, 1), weight=1, uniform="accessories")
        servo_column = ttk.Frame(self.accessories)
        servo_column.grid(row=0, column=0, sticky="new", padx=(0, 8))
        self.build_servos(servo_column)
        grove_column = ttk.Frame(self.accessories)
        grove_column.grid(row=0, column=1, sticky="new")
        grove_panel = self.sensor_group(grove_column, GROUPS[-1])
        external = ttk.Checkbutton(grove_panel, variable=self.external, command=self.set_external)
        self.external_switch = self.caption(external, "external_toggle")
        self.external_switch.grid(row=1, column=0, columnspan=2, sticky="w", pady=(5, 0))

    def panel(self, parent, heading):
        panel = self.caption(ttk.LabelFrame(parent, padding=8), heading)
        panel.pack(fill="x", pady=(0, 7))
        return panel

    def sensor_group(self, parent, group, first_row=0):
        heading, fields = group
        panel = self.panel(parent, heading)
        panel.columnconfigure(1, weight=1)
        for index, (key, en, de) in enumerate(fields, first_row):
            self.caption(ttk.Label(panel), (en, de)).grid(row=index, column=0, sticky="w")
            value = ttk.Label(panel, text=MISSING, width=23)
            value.grid(row=index, column=1, padx=(10, 0), sticky="w")
            self.sensor_fields[key] = value
        return panel

    def slider(self, parent, variable, limit, unit):
        frame = ttk.Frame(parent)
        value = ttk.Label(frame, width=5, text=f"{round(variable.get())}{unit}", anchor="e")
        scale = ttk.Scale(frame, from_=0, to=limit, variable=variable, length=105,
                          command=lambda amount: value.configure(text=f"{round(float(amount))}{unit}"))
        value.pack(side="right")
        scale.pack(side="left", fill="x", expand=True)
        return frame, scale

    def build_wheels(self, panel, start):
        ttk.Separator(panel).grid(row=start, columnspan=2, sticky="ew", pady=6)
        self.caption(ttk.Label(panel), "wheel_hint").grid(row=start + 1, columnspan=2, sticky="w")
        row = ttk.Frame(panel)
        row.grid(row=start + 2, columnspan=2, sticky="ew", pady=(4, 2))
        arm = ttk.Checkbutton(row, variable=self.wheels_enabled, command=self.toggle_wheels)
        self.wheel_arm = self.caption(arm, "wheel_arm")
        self.wheel_arm.pack(side="left", padx=(0, 8))
        limit = ttk.Checkbutton(row, variable=self.wheel_limited)
        self.wheel_limit = self.caption(limit, "wheel_limit")
        self.wheel_limit.pack(side="left")

        sliders = ttk.Frame(panel)
        sliders.grid(row=start + 3, columnspan=2, sticky="ew", pady=4)
        sliders.columnconfigure((0, 2), weight=1, uniform="wheels")
        sliders.rowconfigure((1, 2, 3), weight=1)
        self.wheel_scales = []
        self.wheel_readouts = []
        for column, side, target in zip((0, 2), SIDES, self.wheel_targets):
            self.caption(ttk.Label(sliders), f"{side}_wheel").grid(row=0, column=column)
            scale = tk.Scale(sliders, from_=100, to=-100, resolution=1, orient="vertical",
                             length=130, showvalue=False, width=12, highlightthickness=0,
                             variable=target, command=self.sync_wheels)
            scale.grid(row=1, column=column, rowspan=3)
            self.wheel_scales.append(scale)
            readout = ttk.Label(sliders, text="0%")
            readout.grid(row=4, column=column)
            self.wheel_readouts.append(readout)
        self.caption(ttk.Label(sliders), "forward").grid(row=1, column=1, sticky="s")
        ttk.Label(sliders, text="0").grid(row=2, column=1)
        self.caption(ttk.Label(sliders), "reverse").grid(row=3, column=1, sticky="n")
        stop = ttk.Button(sliders, width=8, command=self.stop_wheel)
        self.wheel_stop = self.caption(stop, "stop_wheel")
        self.wheel_stop.grid(row=4, column=1)

    def build_leds(self, parent):
        panel = self.panel(parent, "leds")
        for row, side in enumerate(SIDES):
            self.caption(ttk.Label(panel), f"{side}_led").grid(row=row, column=0, sticky="w", padx=(0, 10))
            channels = tuple(tk.BooleanVar(self.root, False) for _ in range(3))
            self.led_channels[side] = channels
            switches = []
            for column, (color, channel) in enumerate(zip(("red", "green", "blue"), channels), 1):
                button = ttk.Checkbutton(panel, variable=channel, command=lambda name=side: self.set_led(name))
                switches.append(self.caption(button, color))
                button.grid(row=row, column=column, sticky="w", padx=(0, 8))
            self.led_controls[side] = switches

    def build_servos(self, parent):
        panel = self.panel(parent, "servos")
        panel.columnconfigure(1, weight=1)
        arm = ttk.Checkbutton(panel, variable=self.servos_enabled, command=self.render)
        self.servo_arm = self.caption(arm, "servo_arm")
        self.servo_arm.grid(row=0, column=0, columnspan=3, sticky="w")
        self.caption(ttk.Label(panel), "servo_range").grid(row=0, column=3, sticky="e")
        for row, (name, target) in enumerate(self.servo_targets.items(), 1):
            self.caption(ttk.Label(panel), name).grid(row=row, column=0, sticky="w")
            slider, scale = self.slider(panel, target, 180, "°")
            slider.grid(row=row, column=1, sticky="ew", padx=(8, 4), pady=3)
            apply = self.caption(ttk.Button(panel, width=9,
                command=lambda channel=name, var=target: self.test_servo(channel, round(var.get()))), "apply")
            apply.grid(row=row, column=2, padx=3)
            sweep = self.caption(ttk.Button(panel, width=10,
                command=lambda channel=name: self.test_servo(channel, None)), "sweep")
            sweep.grid(row=row, column=3)
            self.servo_controls[name] = (scale, apply, sweep)
        caption = ("Commanded A / B (°)", "Sollwinkel A / B (°)")
        self.caption(ttk.Label(panel), caption).grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.sensor_fields["servo_positions"] = ttk.Label(panel)
        self.sensor_fields["servo_positions"].grid(row=3, column=2, columnspan=2, sticky="w", pady=(4, 0))

    def translate(self, _event=None):
        automatic = self.port_box.get() in ("", self.t("auto"))
        self.lang = self.language.current()
        for widget, names in self.labels:
            widget.configure(text=names[self.lang])
        self.tabs.tab(self.dashboard, text=self.t("dashboard"))
        self.tabs.tab(self.accessories, text=self.t("accessories"))
        self.port_box.configure(values=(self.t("auto"), *self.port_box["values"][1:]))
        if automatic:
            self.port_box.set(self.t("auto"))
        self.render_sensors()
        self.render()
        self.root.update_idletasks()
        self.root.minsize(self.root.winfo_reqwidth(), self.root.winfo_reqheight())

    def refresh_ports(self):
        try:
            ports = list_ports()
        except OSError as error:
            self.notice = ("port_error", str(error))
            self.render()
            return None
        self.port_box.configure(values=(self.t("auto"), *ports))
        if self.notice[0] in ("port_error", "port_missing", "port_multiple"):
            self.notice = ("", "")
            self.render()
        return ports

    def connect(self):
        if self.phase != "disconnected":
            self.disconnect()
            return
        selection = self.port_box.get().strip()
        if selection in ("", self.t("auto")):
            ports = self.refresh_ports()
            if ports is None:
                return
            matches = [port for port, is_nano in ports.items() if is_nano]
            if len(matches) != 1:
                self.notice = ("port_multiple" if matches else "port_missing", "")
                self.render()
                return
            selection = matches[0]
        self.port = selection.upper()
        if not PORT_NAME.fullmatch(self.port):
            self.notice = ("port_invalid", "")
            self.render()
            return
        self.phase = "connecting"
        self.notice = ("", "")
        self.requests = Queue()
        self.stop = Event()
        Thread(target=run_session, args=(self.port, self.requests, self.messages, self.stop)).start()
        self.render()

    def disconnect(self):
        self.phase = "disconnecting"
        self.notice = ("", "")
        self.stop.set()
        self.render()

    def close(self):
        if self.phase == "disconnected":
            self.root.destroy()
        else:
            self.closing = True
            self.disconnect()

    def request(self, action, value):
        if self.phase != "connected" or self.pending or (self.wheel_active and action != "wheels"):
            return
        self.requests.put((action, value))
        self.pending = action
        self.notice = ("working" if action == "servo" else "", "")
        self.render()

    def test_servo(self, name, target):
        if self.servos_enabled.get():
            self.request("servo", (name, target))

    def sync_wheels(self, _value=None):
        targets = (0, 0) if self.wheel_stop_requested else tuple(target.get() for target in self.wheel_targets)
        for readout, target in zip(self.wheel_readouts, targets):
            readout.configure(text=f"{target:+d}%" if target else "0%")
        if self.phase != "connected" or self.pending or targets == self.wheel_sent:
            return
        if any(targets) and not self.wheels_enabled.get():
            return
        # Send only the latest pair after the previous write has been acknowledged.
        limit = None
        if any(targets) and not self.wheel_active:
            limit = WHEEL_LIMIT_SECONDS if self.wheel_limited.get() else 0
        self.wheel_sent = targets
        self.request("wheels", (*targets, limit))

    def center_wheels(self):
        for target in self.wheel_targets:
            target.set(0)

    def toggle_wheels(self):
        if self.wheels_enabled.get():
            self.render()
        else:
            self.stop_wheel()

    def stop_wheel(self, _event=None):
        self.wheel_stop_requested = self.wheel_active or self.pending == "wheels"
        self.center_wheels()
        self.sync_wheels()
        self.render()

    def set_external(self):
        self.request("external", self.external.get())

    def set_led(self, side):
        rgb = tuple(int(channel.get()) for channel in self.led_channels[side])
        self.request("led", (side, rgb))

    def open_updater(self):
        if self.phase == "disconnected":
            self.launch_updater()
            return

        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.transient(self.root)
        dialog.title(self.t("firmware_updater"))
        dialog.resizable(False, False)
        panel = ttk.Frame(dialog, padding=12)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=self.t("updater_confirmation"), wraplength=310).pack(fill="x")
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x", pady=(12, 0))

        def proceed():
            dialog.destroy()
            if self.phase == "disconnected":
                self.launch_updater()
            else:
                self.updater_after_disconnect = True
                if self.phase != "disconnecting":
                    self.disconnect()

        ttk.Button(buttons, text=self.t("updater_proceed"), command=proceed).pack(side="right")
        cancel = ttk.Button(buttons, text=self.t("cancel"), command=dialog.destroy)
        cancel.pack(side="right", padx=(0, 6))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.update_idletasks()
        x = self.updater.winfo_rootx() + self.updater.winfo_width() - dialog.winfo_reqwidth()
        y = self.updater.winfo_rooty() - dialog.winfo_reqheight() - 32
        dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
        dialog.deiconify()
        dialog.wait_visibility()
        dialog.grab_set()
        cancel.focus_set()

    def launch_updater(self):
        try:
            if webbrowser.open_new_tab(UPDATER_URL):
                return
        except (OSError, webbrowser.Error):
            pass
        self.notice = ("updater_error", UPDATER_URL)
        self.render()

    def receive(self):
        while True:
            try:
                kind, value = self.messages.get_nowait()
            except Empty:
                break
            if kind == "closed":
                if self.closing:
                    self.root.destroy()
                    return
                self.phase = "disconnected"
                self.info = {}
                self.snapshot = {}
                self.pending = None
                self.wheel_active = False
                self.wheel_sent = (0, 0)
                self.wheel_stop_requested = False
                self.wheel_limited.set(True)
                self.wheels_enabled.set(False)
                self.center_wheels()
                self.sync_wheels()
                self.servos_enabled.set(False)
                self.external.set(False)
                for channels in self.led_channels.values():
                    for channel in channels:
                        channel.set(False)
                self.gyro_plot.clear()
                self.render_sensors()
                if self.updater_after_disconnect:
                    self.updater_after_disconnect = False
                    self.launch_updater()
            elif self.stop.is_set():
                continue
            elif kind == "ready":
                self.phase = "connected"
                self.info = value
            elif kind == "sample":
                self.snapshot = value
                self.gyro_plot.record(value["readings"].get("gyroscope_xyz"))
                if self.external.get() and not self.pending and "external_mm" in value["errors"]:
                    self.external.set(False)
                    if not self.wheel_active:
                        self.notice = ("external_error", value["errors"]["external_mm"])
                self.render_sensors()
            elif kind == "servo":
                self.pending = None
                test = value["test"]
                self.notice = (test if test == "test_unavailable" else "done", "")
            elif kind == "led":
                self.pending = None
                self.notice = (value, "")
            elif kind in ("wheel", "wheel_ended"):
                if kind == "wheel":
                    self.pending = None
                self.wheel_active = value == "wheel_running"
                if not self.wheel_active:
                    self.wheel_sent = (0, 0)
                    disarm = kind == "wheel_ended" or value != "wheel_stopped"
                    if disarm:
                        self.wheels_enabled.set(False)
                    if disarm or self.wheel_stop_requested:
                        self.center_wheels()
                    self.wheel_stop_requested = False
                self.notice = (value, "")
                self.sync_wheels()
            elif kind == "external":
                self.pending = None
                self.external.set(value["external"])
                reason = "external_ready" if value["external"] else "external_off"
                self.notice = (value.get("reason", reason), value.get("detail", ""))
                if not value["external"]:
                    self.snapshot.get("readings", {}).pop("external_mm", None)
                    self.snapshot.get("errors", {}).pop("external_mm", None)
                    self.render_sensors()
            elif kind == "error":
                self.phase = "disconnecting"
                self.notice = value
            self.render()
        self.root.after(50, self.receive)

    def render(self):
        idle = self.phase == "disconnected"
        connected = self.phase == "connected"
        status = self.t(self.phase)
        self.status.configure(text=f"{status} · {self.port}" if connected else status)
        self.connection.configure(text=self.t("connect" if idle else "disconnect"),
                                  state="disabled" if self.phase == "disconnecting" else "normal")
        self.updater.configure(state="disabled" if self.phase == "disconnecting" else "normal")
        for widget in (self.port_box, self.refresh_button):
            widget.configure(state="normal" if idle else "disabled")
        notice, detail = self.notice
        if self.wheel_active and connected:
            notice = "wheel_running"
        self.feedback.configure(text=self.t(notice) if notice else "")
        self.details.configure(state="normal" if detail or self.snapshot.get("errors") else "disabled")
        version = self.info.get("micropython") or ()
        self.versions.configure(text=self.t("version_line").format(
            mp=".".join(map(str, version[:3])) or MISSING,
            api=self.info.get("alvik_library") or MISSING,
            carrier=self.info.get("carrier_firmware") or MISSING,
        ))
        controls = connected and not self.pending
        capabilities = self.info.get("capabilities", {})
        wheels = connected and self.pending in (None, "wheels") and capabilities.get("wheel")
        armed = self.wheels_enabled.get()
        wheel_busy = self.wheel_active or self.pending == "wheels"
        self.wheel_arm.configure(state="normal" if wheels and (armed or not wheel_busy) else "disabled")
        self.wheel_limit.configure(state="normal" if wheels and armed and not wheel_busy else "disabled")
        self.wheel_stop.configure(state="normal" if wheels and wheel_busy else "disabled")
        slider_state = "normal" if wheels and armed and not self.wheel_stop_requested else "disabled"
        for scale in self.wheel_scales:
            if scale["state"] != slider_state:
                scale.configure(state=slider_state)
        accessories_ready = controls and not wheel_busy
        for side, switches in self.led_controls.items():
            state = "normal" if accessories_ready and capabilities.get(f"led_{side}") else "disabled"
            for switch in switches:
                switch.configure(state=state)
        servos = accessories_ready and any(capabilities.get(name) for name in self.servo_controls)
        self.servo_arm.configure(state="normal" if servos else "disabled")
        for name, widgets in self.servo_controls.items():
            state = "normal" if servos and self.servos_enabled.get() and capabilities.get(name) else "disabled"
            for widget in widgets:
                widget.configure(state=state)
        self.external_switch.configure(
            state="normal" if accessories_ready and capabilities.get("external") else "disabled")

    def show_details(self):
        detail = self.notice[1]
        errors = self.snapshot.get("errors", {})
        if not detail:
            errors_text = [f"{key} — {error}" for key, error in errors.items()]
            detail = "\n".join(errors_text)
        if detail:
            messagebox.showinfo(self.t("details"), detail, parent=self.root)

    def render_sensors(self):
        readings = self.snapshot.get("readings", {})
        unavailable = self.snapshot.get("unavailable", ())
        errors = self.snapshot.get("errors", {})
        for key, label in self.sensor_fields.items():
            base, _, position = key.partition(".")
            value = readings.get(base)
            if position:
                index = int(position)
                value = value[index] if isinstance(value, (tuple, list)) and index < len(value) else None
            if base in errors:
                display = self.t("read_error")
            elif base in unavailable:
                display = self.t("unavailable")
            else:
                display = self.format_value(base, value)
            label.configure(text=display)

        battery = readings.get("battery_percent")
        self.battery_bar.configure(value=max(0, min(battery, 100)) if finite_number(battery) else 0)
        distance_status = ""
        if "distance_mm" in errors:
            distance_status = self.t("read_error")
        elif "distance_mm" in unavailable:
            distance_status = self.t("unavailable")
        self.distance_plot.update_readings(readings.get("distance_mm"), DISTANCE_SECTORS[self.lang],
                                           distance_status)
        self.acceleration_plot.update_readings(readings.get("accelerometer_xyz"))
        self.touch_panel.update_readings(readings)

    def format_value(self, key, value):
        if value is None or value == "":
            return MISSING
        if isinstance(value, bool):
            return self.t("on" if value else "off")
        if isinstance(value, (list, tuple)):
            return " / ".join(self.format_value(key, item) for item in value)
        if isinstance(value, float):
            number = f"{value:.3f}".rstrip("0").rstrip(".")
            return number.replace(".", ",") if self.lang == 1 else number
        if key == "color_label" and isinstance(value, str):
            return COLORS_DE.get(value, value.capitalize()) if self.lang else value.capitalize()
        return str(value)


if __name__ == "__main__":
    root = tk.Tk()
    Dashboard(root)
    root.mainloop()
