#!/usr/bin/env python3
"""Interactive playback viewer for Android accelerometer CSV recordings.

CSV columns: timestamp_ns,x,y,z (timestamps in nanoseconds, axes in m/s^2).

Usage:
    python3 accelerometer_viewer.py suspension_20261108_213512.csv
    python3 accelerometer_viewer.py recording.csv --window 20 --speed 2

Requires: numpy, pandas, matplotlib, and a desktop GUI backend (e.g. Tk).
"""

import argparse
from pathlib import Path
import time

import matplotlib
matplotlib.use("QtAgg")
import matplotlib.pyplot as plt
from matplotlib.widgets import Button, Slider
import numpy as np
import pandas as pd


class AccelerometerViewer:
    def __init__(self, path: Path, window: float = 10, speed: float = 1):
        data = pd.read_csv(
            path,
            usecols=["timestamp_ns", "x", "y", "z"],
            dtype={"timestamp_ns": "int64", "x": "float32",
                   "y": "float32", "z": "float32"},
        ).dropna()
        if len(data) < 2:
            raise ValueError("CSV must contain at least two valid samples")

        stamps = data["timestamp_ns"].to_numpy()
        xyz = data[["x", "y", "z"]].to_numpy()
        order = np.argsort(stamps, kind="stable")
        stamps = stamps[order]
        self.xyz = xyz[order]
        self.t = (stamps - stamps[0]).astype(np.float64) / 1_000_000_000.0
        self.duration = float(self.t[-1])
        if self.duration <= 0:
            raise ValueError("All samples have the same timestamp")

        self.window = max(0.1, float(window))
        self.speed = float(speed)
        self.position = 0.0
        self.playing = False
        self.start_wall = 0.0
        self.start_position = 0.0
        self._updating_slider = False

        self.fig, self.ax = plt.subplots(figsize=(13, 7))
        self.fig.subplots_adjust(left=0.09, right=0.96, top=0.88, bottom=0.30)
        self.fig.canvas.manager.set_window_title("Suspension Logger — CSV Viewer")
        self.fig.suptitle(f"Accelerometer recording — {path.name}", fontsize=14)
        self.ax.set_xlabel("Time since first sample (s)")
        self.ax.set_ylabel("Acceleration (m/s²)")
        self.ax.grid(True, alpha=0.30)

        colors = ("tab:red", "tab:green", "tab:blue")
        self.lines = [
            self.ax.plot([], [], label=name, color=color, linewidth=1.2)[0]
            for name, color in zip(("X", "Y", "Z"), colors)
        ]
        self.cursor_line = self.ax.axvline(0, color="black", linestyle="--",
                                           linewidth=1.4, label="Playback position")
        self.ax.legend(loc="upper right", ncol=4)

        # Fixed initial Y scale; using the toolbar, you can zoom in on small vibrations.
        lo = float(np.min(self.xyz))
        hi = float(np.max(self.xyz))
        margin = max((hi - lo) * 0.08, 0.3)
        self.ax.set_ylim(lo - margin, hi + margin)

        self.status = self.fig.text(0.09, 0.245, "", fontsize=10)
        self.values = self.fig.text(0.09, 0.218, "", fontsize=10)

        # Scrub to any time in the recording.
        seek_ax = self.fig.add_axes([0.16, 0.165, 0.75, 0.025])
        self.seek = Slider(seek_ax, "Time", 0.0, self.duration,
                           valinit=0.0, valfmt="%.2f s")
        self.seek.on_changed(self._seek)

        # Change the amount of data shown in the moving window.
        maximum_window = max(2.0, min(self.duration, 120.0))
        win_ax = self.fig.add_axes([0.16, 0.115, 0.75, 0.022])
        self.window_slider = Slider(win_ax, "Window", 1.0, maximum_window,
                                    valinit=min(max(1.0, self.window), maximum_window),
                                    valfmt="%.1f s")
        self.window = float(self.window_slider.val)
        self.window_slider.on_changed(self._set_window)

        self.back_button = Button(self.fig.add_axes([0.13, 0.037, 0.11, 0.047]), "<< 5 s")
        self.play_button = Button(self.fig.add_axes([0.27, 0.037, 0.13, 0.047]), "Play")
        self.stop_button = Button(self.fig.add_axes([0.43, 0.037, 0.12, 0.047]), "Stop / reset")
        self.next_button = Button(self.fig.add_axes([0.58, 0.037, 0.11, 0.047]), "5 s >>")
        self.fit_button = Button(self.fig.add_axes([0.72, 0.037, 0.14, 0.047]), "Fit Y (visible)")

        self.back_button.on_clicked(lambda event: self._jump(-5))
        self.next_button.on_clicked(lambda event: self._jump(5))
        self.play_button.on_clicked(self._toggle_play)
        self.stop_button.on_clicked(self._stop)
        self.fit_button.on_clicked(self._fit_visible_y)
        self.fig.canvas.mpl_connect("key_press_event", self._key_pressed)

        self.timer = self.fig.canvas.new_timer(interval=50)  # 20 GUI updates per second
        self.timer.add_callback(self._tick)
        self._refresh()

        print(f"Loaded {len(self.t):,} samples over {self.duration:.2f} s")
        print("Controls: Play/Pause, Stop, +/- 5 s, time slider, window slider")
        print("Keyboard: Space=play/pause, Left/Right=jump 5 s, Home=reset")

    def _pause(self):
        self.playing = False
        self.timer.stop()
        self.play_button.label.set_text("Play")

    def _toggle_play(self, event=None):
        if self.playing:
            self._pause()
        else:
            if self.position >= self.duration:
                self.position = 0.0
            self.start_position = self.position
            self.start_wall = time.perf_counter()
            self.playing = True
            self.play_button.label.set_text("Pause")
            self.timer.start()
        self._refresh()

    def _stop(self, event=None):
        self._pause()
        self.position = 0.0
        self._refresh()

    def _jump(self, amount):
        self._pause()
        self.position = float(np.clip(self.position + amount, 0.0, self.duration))
        self._refresh()

    def _seek(self, value):
        if self._updating_slider:
            return
        self._pause()
        self.position = float(value)
        self._refresh()

    def _set_window(self, value):
        self.window = float(value)
        self._refresh()

    def _tick(self):
        if not self.playing:
            return
        elapsed = (time.perf_counter() - self.start_wall) * self.speed
        self.position = min(self.start_position + elapsed, self.duration)
        if self.position >= self.duration:
            self._pause()
        self._refresh()

    def _visible_slice(self):
        width = min(self.window, self.duration)
        left = float(np.clip(self.position - width / 2,
                             0.0, max(0.0, self.duration - width)))
        right = left + width
        start = max(0, int(np.searchsorted(self.t, left, side="left")) - 1)
        end = min(len(self.t), int(np.searchsorted(self.t, right, side="right")) + 1)
        return left, right, start, end

    def _fit_visible_y(self, event=None):
        _, _, start, end = self._visible_slice()
        visible = self.xyz[start:end]
        if len(visible):
            lo, hi = float(visible.min()), float(visible.max())
            margin = max((hi - lo) * 0.1, 0.15)
            self.ax.set_ylim(lo - margin, hi + margin)
            self.fig.canvas.draw_idle()

    def _refresh(self):
        left, right, start, end = self._visible_slice()
        for k, line in enumerate(self.lines):
            line.set_data(self.t[start:end], self.xyz[start:end, k])
        self.ax.set_xlim(left, right)
        self.cursor_line.set_xdata([self.position, self.position])
        i = max(0, int(np.searchsorted(self.t, self.position, side="right")) - 1)
        x, y, z = self.xyz[i]
        self.status.set_text(
            f"{'PLAYING' if self.playing else 'PAUSED'}   "
            f"{self.position:.2f} / {self.duration:.2f} s   "
            f"Playback: {self.speed:g}x   Samples: {len(self.t):,}"
        )
        self.values.set_text(f"Current sample: X={x:+.3f}   Y={y:+.3f}   Z={z:+.3f} m/s²")
        self._updating_slider = True
        try:
            self.seek.set_val(self.position)
        finally:
            self._updating_slider = False
        self.fig.canvas.draw_idle()

    def _key_pressed(self, event):
        if event.key == " ":
            self._toggle_play()
        elif event.key == "left":
            self._jump(-5)
        elif event.key == "right":
            self._jump(5)
        elif event.key == "home":
            self._stop()

    def show(self):
        plt.show()


def main():
    parser = argparse.ArgumentParser(description="Play back Android accelerometer CSV data")
    parser.add_argument("csv", type=Path, help="CSV with timestamp_ns,x,y,z columns")
    parser.add_argument("--window", type=float, default=10.0,
                        help="Visible time window in seconds (default: 10)")
    parser.add_argument("--speed", type=float, default=1.0,
                        help="Playback speed multiplier (default: 1)")
    args = parser.parse_args()
    if args.window <= 0 or args.speed <= 0:
        parser.error("--window and --speed must be positive")
    try:
        viewer = AccelerometerViewer(args.csv, args.window, args.speed)
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        parser.error(str(exc))
    viewer.show()


if __name__ == "__main__":
    main()
