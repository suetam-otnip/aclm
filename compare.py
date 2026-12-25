import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.widgets import Slider, RadioButtons, Button


def visualize_csvs(files, max_shift=2.0):
    recordings = []

    for file in files:
        df = pd.read_csv(file)

        timestamps = df["timestamp_ns"].to_numpy(dtype=np.int64)
        t = (timestamps - timestamps[0]) / 1e9

        x = df["x"].to_numpy()
        y = df["y"].to_numpy()
        z = df["z"].to_numpy()

        recordings.append({
            "name": Path(file).name,
            "t": t,
            "x": x,
            "y": y,
            "z": z,
            "magnitude": np.sqrt(x**2 + y**2 + z**2),
        })

    n = len(recordings)
    offsets = np.zeros(n)

    fig, ax = plt.subplots(figsize=(14, 8))
    bottom = 0.16 + 0.045 * (n - 1)
    fig.subplots_adjust(left=0.16, bottom=bottom)

    lines = []
    sliders = []
    markers = []
    selected_axis = "magnitude"

    for recording in recordings:
        line, = ax.plot(
            recording["t"],
            recording[selected_axis],
            label=recording["name"],
            linewidth=1,
            alpha=0.8,
        )
        lines.append(line)

    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Acceleration (m/s²)")
    ax.set_title("Accelerometer comparison")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # Update plotted timestamps and acceleration axis.
    def update():
        for i, recording in enumerate(recordings):
            lines[i].set_data(
                recording["t"] + offsets[i],
                recording[selected_axis],
            )

        fig.canvas.draw_idle()

    def change_offset(value, i):
        offsets[i] = value / 1000
        update()

    # First recording is the reference.
    for i in range(1, n):
        slider_ax = fig.add_axes([
            0.25,
            0.09 + 0.045 * (i - 1),
            0.60,
            0.025,
        ])

        slider = Slider(
            slider_ax,
            f"File {i + 1} (ms)",
            -max_shift * 1000,
            max_shift * 1000,
            valinit=0,
            valstep=0.5,
        )

        slider.on_changed(
            lambda value, i=i: change_offset(value, i)
        )

        sliders.append(slider)

    # Select acceleration component.
    radio_ax = fig.add_axes([0.015, 0.65, 0.12, 0.19])

    radio = RadioButtons(
        radio_ax,
        ["x", "y", "z", "magnitude"],
        active=3,
    )

    def change_axis(label):
        nonlocal selected_axis
        selected_axis = label
        update()
        ax.relim()
        ax.autoscale_view(scalex=False, scaley=True)
        fig.canvas.draw_idle()

    radio.on_clicked(change_axis)

    # Reset all offsets.
    reset_ax = fig.add_axes([0.03, 0.025, 0.12, 0.04])
    reset_button = Button(reset_ax, "Reset")

    def reset(event):
        for slider in sliders:
            slider.reset()

    reset_button.on_clicked(reset)

    # Print current offsets.
    print_ax = fig.add_axes([0.17, 0.025, 0.15, 0.04])
    print_button = Button(print_ax, "Print offsets")

    def print_offsets(event):
        print("\nTime corrections:")

        for recording, offset in zip(recordings, offsets):
            print(
                f"{recording['name']}: "
                f"{offset * 1000:+.3f} ms"
            )

    print_button.on_clicked(print_offsets)

    # Measure time differences using two mouse clicks.
    measurement = ax.text(
        0.02, 0.98, "",
        transform=ax.transAxes,
        verticalalignment="top",
    )

    clicks = []

    def on_click(event):
        if event.inaxes != ax or event.button != 1:
            return

        if event.xdata is None:
            return

        # Do not interfere with zoom or pan.
        toolbar = getattr(fig.canvas, "toolbar", None)

        if toolbar is not None and toolbar.mode:
            return

        if len(clicks) == 2:
            clicks.clear()

            for marker in markers:
                marker.remove()

            markers.clear()
            measurement.set_text("")

        clicks.append(event.xdata)

        markers.append(
            ax.axvline(
                event.xdata,
                color="gray",
                linestyle="--",
            )
        )

        if len(clicks) == 2:
            dt = clicks[1] - clicks[0]

            measurement.set_text(
                f"Δt = {dt * 1000:+.3f} ms"
            )

            print(f"Δt = {dt * 1000:+.3f} ms")

        fig.canvas.draw_idle()

    fig.canvas.mpl_connect("button_press_event", on_click)

    plt.show()

    return offsets


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument("files", nargs="+", type=Path)

    parser.add_argument(
        "--max-shift",
        type=float,
        default=2.0,
        help="Maximum manual time shift in seconds",
    )

    args = parser.parse_args()

    visualize_csvs(args.files, args.max_shift)
