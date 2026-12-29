"""Compatibility entry point for the current clean package builder."""
import runpy
from pathlib import Path
runpy.run_path(str(Path(__file__).with_name('package_home.py')),run_name='__main__')
