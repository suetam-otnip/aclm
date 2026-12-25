#!/usr/bin/env python3
"""Align Android accelerometer CSVs by a shared calibration movement.
Usage: python3 synchronize.py --interval 3.5 7 a.csv b.csv c.csv
Requires numpy, pandas and scipy. Optional --plot uses matplotlib.
Each clock is corrected by a constant offset. No drift correction.
"""
import argparse
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy import signal
from scipy.interpolate import CubicSpline


def read(path):
    frame = pd.read_csv(path, dtype={"timestamp_ns": "int64"})
    stamps = frame["timestamp_ns"].to_numpy()
    xyz = frame[["x", "y", "z"]].to_numpy(dtype=float)
    if len(stamps) < 10 or stamps.min() < 0 or not np.isfinite(xyz).all():
        raise ValueError(f"{path}: invalid or insufficient samples")
    t = (stamps - stamps[0]) / 1e9
    dt = np.diff(t)
    if dt.min() <= 0:
        raise ValueError(f"{path}: timestamps must strictly increase")
    if dt.max() > 3 * np.median(dt):
        raise ValueError(f"{path}: gap of {dt.max()*1000:.2f} ms exceeds three sample periods")
    return t, xyz


def calibration(t, xyz, grid):
    mag = np.linalg.norm(xyz, axis=1)
    x = np.interp(grid, t, mag)
    x -= x.mean()
    scale = np.linalg.norm(x)
    if scale < 1e-8:
        raise ValueError("No motion in calibration window")
    return x / scale


def offset(ref, other, hz, limit):
    # Positive lag means add time to 'other' to align it to ref.
    corr = signal.correlate(ref, other, method="fft")
    lags = signal.correlation_lags(len(ref), len(other))
    allowed = np.flatnonzero(abs(lags) <= int(limit * hz))
    k = allowed[np.argmax(corr[allowed])]
    if k in (allowed[0], allowed[-1]):
        raise ValueError("Peak at search boundary. Check --interval and --max-lag")
    left, peak, right = corr[k-1:k+2]
    curvature = left - 2*peak + right
    frac = 0.5*(left-right)/curvature if curvature < 0 else 0
    rivals = allowed[abs(lags[allowed]-lags[k]) > 0.05*hz]
    ambiguous = len(rivals) > 0 and corr[rivals].max() >= 0.95 * peak
    return (lags[k]+frac)/hz, peak, ambiguous


def resample(t, xyz, target, rate):
    # Regularize at the observed mean rate, then apply a symmetric
    # low-pass FIR before reducing rate. Preserve DC and all three axes.
    native = (len(t)-1)/t[-1]
    if native > rate:
        uniform = np.linspace(0, t[-1], len(t))
        values = CubicSpline(t, xyz)(uniform)
        taps, beta = signal.kaiserord(70, 0.15*rate/native)
        kernel = signal.firwin(taps | 1, 0.925*rate/2, fs=native,
                               window=("kaiser", beta))
        pad = len(kernel)//2
        padded = np.pad(values, ((pad,pad),(0,0)), mode="reflect")
        xyz = signal.fftconvolve(padded, kernel[:,None], mode="valid", axes=0)
        t = uniform
    return CubicSpline(t, xyz)(np.clip(target, 0, t[-1]))


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--interval", nargs=2, type=float, required=True,
                   metavar=("START","END"), help="Calibration seconds relative to each first sample")
    p.add_argument("files", nargs="+", type=Path, help="First CSV is the reference")
    p.add_argument("--rate", type=float, default=200, help="Output Hz (default 200)")
    p.add_argument("--max-lag", type=float, help="Maximum shift in seconds (default half window)")
    p.add_argument("--plot", action="store_true", help="Show calibration alignment before export")
    p.add_argument("--force", action="store_true", help="Allow weak or ambiguous matches")
    p.add_argument("--overwrite", action="store_true", help="Replace existing _synched outputs")
    args = p.parse_args()
    paths = args.files
    outputs = [f.with_name(f.stem + "_synched.csv") for f in paths]
    inputs = {f.resolve() for f in paths}
    if len(inputs) != len(paths) or len(inputs) < 2:
        p.error("Supply at least two distinct files")
    for out in outputs:
        if out.resolve() in inputs or out.is_symlink():
            p.error(f"Unsafe output path: {out}")
        if out.exists() and not args.overwrite:
            p.error(f"{out} exists. Use --overwrite to replace it")
    a,b = args.interval
    if not (0 <= a < b and np.isfinite(b) and 0 < args.rate <= 10000):
        p.error("Invalid interval or output rate")
    data = [read(f) for f in paths]
    if any(b > t[-1] for t,_ in data):
        p.error("Calibration interval exceeds a recording's duration")
    hz = 1000  # Temporary correlation grid, no claim of 1 ms accuracy.
    limit = args.max_lag if args.max_lag is not None else (b-a)/2
    if not 0.002 <= limit < b-a or b-a < 0.1:
        p.error("Use a window >= 0.1 s and a positive lag limit smaller than the window")
    grid = np.arange(a,b,1/hz)
    traces = [calibration(t,v,grid) for t,v in data]
    shifts = [0.0]
    print(f"{paths[0]}  reference")
    weak = False
    for path, trace in zip(paths[1:], traces[1:]):
        shift, score, ambiguous = offset(traces[0],trace,hz,limit)
        shifts.append(shift)
        print(f"{path}  correction {1000*shift:+.3f} ms  correlation {score:.3f}")
        if score < 0.5 or ambiguous:
            print(f"Warning: {path} has a weak or ambiguous match", file=sys.stderr)
            weak = True
    if args.plot:
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(2,1,sharex=True,figsize=(11,6))
        for path, x, shift in zip(paths,traces,shifts):
            axes[0].plot(grid,x,label=path.name)
            axes[1].plot(grid+shift,x)
        axes[0].legend()
        for ax, title in zip(axes, ["Before", "After"]):
            ax.set_title(title)
            ax.set_ylabel("Normalized magnitude variation")
            ax.grid(alpha=0.25)
            ax.set_xlim(a,b)
        axes[1].set_xlabel("Time (s)")
        fig.tight_layout()
        plt.show()
    if weak and not args.force:
        p.error("Check the shared event with --plot or change --interval. No files written")
    start = max(shifts)
    end = min(t[-1]+s for (t,_),s in zip(data,shifts))
    n = int(np.floor((end-start)*args.rate))+1
    if n < 2:
        p.error("Insufficient common duration")
    ns = np.rint(np.arange(n)*1e9/args.rate).astype(np.int64)
    target = start + ns/1e9
    print(f"{n} samples each at {args.rate:g} Hz, {ns[-1]/1e9:.4f} s")
    for out,(t,v),s in zip(outputs,data,shifts):
        result = pd.DataFrame(resample(t,v,target-s,args.rate),columns=["x","y","z"])
        result.insert(0,"timestamp_ns",ns)
        result.to_csv(out,index=False,float_format="%.9f",mode="w" if args.overwrite else "x")
        print(out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, ImportError) as exc:
        sys.exit(f"Error: {exc}")
