"""Independently check the toy worker's saved value, not its claimed residual."""
import json
import math
import sys
from pathlib import Path

d = json.loads((Path(sys.argv[1]) / "metrics.json").read_text())
x = d["x"]
if not isinstance(x, (float, int)) or not math.isfinite(x) or x <= 0 or abs(x*x - 2) > 1e-12:
    raise SystemExit("Numerical residual check failed")
print(json.dumps({"check": "positive finite x; abs(x*x-2) <= 1e-12", "passed": True}))
