#!/usr/bin/env python3
"""Reads a Flower Care plant sensor (also sold as Xiaomi Mi Flora, model HHCCJCY01) over Bluetooth and saves the
readings to data/sensors.json, where PlantBot feels them.

This runs separately from PlantBot, in its own virtual environment, because Bluetooth needs one extra library
(bleak). PlantBot itself stays standard-library only and just reads the file.

    sensors/.venv/bin/python sensors/flowercare.py --scan      find your sensor and its address
    sensors/.venv/bin/python sensors/flowercare.py --once      read it once and show the readings
    sensors/.venv/bin/python sensors/flowercare.py             keep reading every SENSOR_EVERY_MINUTES (60)
    sensors/.venv/bin/python sensors/flowercare.py --pretend   save made-up readings, to try it without a sensor
    sensors/.venv/bin/python sensors/flowercare.py --calibrate dry    record "dry enough to water" in their own pot
    sensors/.venv/bin/python sensors/flowercare.py --calibrate wet    record "just watered" (half an hour after)
    sensors/.venv/bin/python sensors/flowercare.py --calibrate reset  forget the calibration

Settings (optional, in .env): FLOWERCARE_ADDRESS (from --scan; without it the first Flower Care found is used),
SENSOR_EVERY_MINUTES (default 60, once an hour; 240 is every four hours; more often drains the coin battery
faster and tells PlantBot nothing new, because soil changes slowly).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plantagent.config import load_env  # noqa: E402  (standard library only)
from plantagent.senses import reset_calibration, save_calibration  # noqa: E402

# The sensor's Bluetooth "characteristics": write MODE first (newer firmware needs it), then read DATA and FIRMWARE.
MODE = "00001a00-0000-1000-8000-00805f9b34fb"
DATA = "00001a01-0000-1000-8000-00805f9b34fb"
FIRMWARE = "00001a02-0000-1000-8000-00805f9b34fb"
NAMES = ("flower care", "flower mate")


def parse_data(raw: bytes) -> dict:
    """The sensor's 16-byte reading: temperature (0.1 °C), light (lux), moisture (%), conductivity (µS/cm)."""
    raw = bytes(raw)
    if len(raw) < 10 or raw[:4] == b"\xaa\xbb\xcc\xdd":
        raise ValueError("the sensor sent a placeholder instead of a reading")
    reading = {
        "temperature_c": struct.unpack_from("<h", raw, 0)[0] / 10,
        "light_lux": struct.unpack_from("<I", raw, 3)[0],
        "moisture": raw[7],
        "conductivity": struct.unpack_from("<H", raw, 8)[0],
    }
    if not (0 <= reading["moisture"] <= 100 and -20 <= reading["temperature_c"] <= 60):
        raise ValueError(f"the reading looks wrong: {reading}")
    return reading


def parse_firmware(raw: bytes):
    """(battery %, firmware version) from the sensor's info."""
    raw = bytes(raw)
    battery = raw[0] if raw else None
    version = raw[2:].split(b"\x00")[0].decode("ascii", "replace") if len(raw) > 2 else ""
    return battery, version


def save(reading: dict, data_dir: Path) -> Path:
    """Writes the reading where PlantBot can feel it. Written to a temporary file first, so they never reads half a file."""
    data_dir.mkdir(parents=True, exist_ok=True)
    now = time.time()
    record = {"t": datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M"), "ts": now, "source": "Flower Care", **reading}
    path = data_dir / "sensors.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(record), encoding="utf-8")
    os.replace(tmp, path)
    return path


async def scan(seconds: float = 15.0) -> list:
    from bleak import BleakScanner
    print(f"Looking for Bluetooth sensors for {seconds:.0f} seconds...")
    found = await BleakScanner.discover(timeout=seconds)
    return [d for d in found if (d.name or "").strip().lower() in NAMES]


async def read_once(address: str = "") -> dict:
    from bleak import BleakClient, BleakScanner
    if address:
        device = await BleakScanner.find_device_by_address(address, timeout=20.0)
    else:
        device = await BleakScanner.find_device_by_filter(lambda d, ad: (d.name or "").strip().lower() in NAMES,
                                                          timeout=20.0)
    if device is None:
        raise RuntimeError("couldn't find the sensor. Is it within a few metres, with its battery in?")
    async with BleakClient(device, timeout=30.0) as client:
        await client.write_gatt_char(MODE, bytes([0xA0, 0x1F]), response=True)
        reading = parse_data(await client.read_gatt_char(DATA))
        battery, version = parse_firmware(await client.read_gatt_char(FIRMWARE))
    return {**reading, "battery": battery, "firmware": version, "address": device.address}


def pretend() -> dict:
    return {"temperature_c": round(random.uniform(17, 22), 1), "light_lux": random.randint(300, 3000),
            "moisture": random.randint(15, 55), "conductivity": random.randint(250, 900), "battery": 95,
            "firmware": "pretend", "address": "pretend"}


def show(reading: dict) -> str:
    return (f"Moisture {reading['moisture']}%, light {reading['light_lux']:,} lux, "
            f"temperature {reading['temperature_c']} °C, soil salts {reading['conductivity']} µS/cm, "
            f"battery {reading.get('battery')}%")


def main() -> int:
    load_env()
    parser = argparse.ArgumentParser(description="Read a Flower Care plant sensor for PlantBot.")
    parser.add_argument("--scan", action="store_true", help="find nearby Flower Care sensors")
    parser.add_argument("--once", action="store_true", help="read once, save it, and stop")
    parser.add_argument("--pretend", action="store_true", help="save made-up readings instead (no sensor needed)")
    parser.add_argument("--calibrate", choices=("dry", "wet", "reset"),
                        help="record a calibration point in their own pot: dry (time to water) or wet (just watered)")
    args = parser.parse_args()
    data_dir = Path(os.environ.get("DATA_DIR", str(ROOT / "data")))
    address = os.environ.get("FLOWERCARE_ADDRESS", "").strip()
    every = max(5, int(os.environ.get("SENSOR_EVERY_MINUTES", "60") or 60))

    if args.scan:
        found = asyncio.run(scan())
        if not found:
            print("No Flower Care sensor found. Pull out the battery tab, keep it within a few metres, and try again.")
            return 1
        for d in found:
            print(f"Found {d.name} at address {d.address}")
        print("To always use this one, add a line to your .env file:  FLOWERCARE_ADDRESS=" + found[0].address)
        return 0

    if args.calibrate == "reset":
        reset_calibration(data_dir)
        print("Calibration forgotten. the plant's moisture words are back to typical settings.")
        return 0
    if args.calibrate:
        try:
            reading = pretend() if args.pretend else asyncio.run(read_once(address))
        except Exception as e:
            print(f"Couldn't read the sensor: {e}")
            print("If the sensor service is reading it right now, wait a minute and try again.")
            return 1
        save(reading, data_dir)
        print(show(reading))
        try:
            print(save_calibration(data_dir, args.calibrate, reading["moisture"]))
        except ValueError as e:
            print(f"Not saved: {e}")
            return 1
        return 0

    while True:
        try:
            reading = pretend() if args.pretend else asyncio.run(read_once(address))
            path = save(reading, data_dir)
            print(f"{datetime.now():%H:%M} {show(reading)}  (saved to {path})", flush=True)
        except Exception as e:  # keep going: one failed read shouldn't stop the next
            print(f"{datetime.now():%H:%M} Couldn't read the sensor: {e}", flush=True)
            if args.once:
                return 1
        if args.once:
            return 0
        time.sleep(every * 60)


if __name__ == "__main__":
    sys.exit(main())
