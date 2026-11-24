"""Small deterministic worker used only to exercise the research infrastructure."""
import json
from pathlib import Path

out = Path("artifacts")
out.mkdir(exist_ok=True)
x = 1.0
for _ in range(6):
    x = (x + 2 / x) / 2
(out / "metrics.json").write_text(json.dumps({"x": x}))
(out / "result.json").write_text(json.dumps({
    "summary": "Ran six Newton iterations for sqrt(2).",
    "outcome": "supports",
    "claim": "The saved approximation has a small numerical residual.",
    "limitations": ["This is a numerical check, not a formal proof."],
    "evidence": ["metrics.json"]
}))
