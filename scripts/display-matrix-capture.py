"""Run the finite display matrix and preserve serial evidence. Requires pyserial."""
import argparse
import json
from pathlib import Path
import re
import time

import serial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="/dev/ttyACM0")
    parser.add_argument("--output", default="firmware/build/display-matrix")
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    pause_file = output / "pause.request"
    summary = {"started": [], "draw_completed": [], "matrix_done": False,
               "visual_result": "pending", "error": None}
    device = serial.Serial(port=None, baudrate=115200, timeout=0.25)
    device.dtr = False
    device.rts = False
    device.port = args.port
    sent_start = False
    deadline = time.monotonic() + 360
    last_data = time.monotonic()
    buffer = b""
    try:
        device.open()
        device.reset_input_buffer()
        device.setDTR(False)
        device.setRTS(True)
        time.sleep(0.15)
        device.setRTS(False)
        with (output / "serial-matrix.log").open("wb") as log:
            while time.monotonic() < deadline:
                if pause_file.exists():
                    device.write(b"p\n")
                    device.flush()
                    pause_file.unlink()
                data = device.read(device.in_waiting or 1)
                if data:
                    log.write(data)
                    log.flush()
                    last_data = time.monotonic()
                    buffer += data
                    while b"\n" in buffer:
                        raw, buffer = buffer.split(b"\n", 1)
                        line = raw.decode("utf-8", errors="replace").rstrip("\r")
                        print(line, flush=True)
                        if "[MATRIX] READY." in line:
                            if sent_start:
                                raise RuntimeError("Unexpected return to idle; matrix interrupted by reset")
                            device.write(b"a\n")
                            device.flush()
                            sent_start = True
                        match = re.search(r"\[MATRIX\] START (T\d+)", line)
                        if match:
                            summary["started"].append(match.group(1))
                        match = re.search(r"\[MATRIX\] DRAW_DONE (T\d+)", line)
                        if match:
                            summary["draw_completed"].append(match.group(1))
                        if "[MATRIX] BEGIN FAILED" in line:
                            raise RuntimeError("Display bus initialization failed")
                        if "[MATRIX] MATRIX_DONE." in line:
                            summary["matrix_done"] = True
                            return 0
                if time.monotonic() - last_data > 45:
                    raise RuntimeError("No serial progress for 45 seconds")
            raise RuntimeError("Matrix exceeded 360-second capture limit")
    except (serial.SerialException, OSError, RuntimeError) as error:
        summary["error"] = str(error)
        print("CAPTURE ERROR:", error, flush=True)
        return 1
    finally:
        if device.is_open:
            device.close()
        (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        print("Summary:", json.dumps(summary), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
