#!/bin/sh
set -eu
python -m pip install -r requirements-cafe-demo.txt pytest
python -m pytest -q test_fb.py test_adaptive_rate_evidence.py test_core_risk.py
