"""Run the movie continuity scenario in the shared native-window test harness."""
from pathlib import Path
import runpy
import sys

if __name__ == "__main__":
    sys.argv = [sys.argv[0], "--continuity"]
    runpy.run_path(str(Path(__file__).with_name("smoke_room_features.py")),run_name="__main__")
