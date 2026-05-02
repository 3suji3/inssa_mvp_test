from __future__ import annotations

from pathlib import Path
from typing import Any

import normalize_requested_data as cli_normalizer


def normalize_requested_data(input_path: str | Path, output_path: str | Path) -> dict[str, int]:
    cli_normalizer.INPUT_PATH = Path(input_path)
    cli_normalizer.OUTPUT_PATH = Path(output_path)
    cli_normalizer.main()

    import json

    data: dict[str, Any] = json.loads(Path(output_path).read_text(encoding="utf-8"))
    return {key: len(value) for key, value in data.items() if isinstance(value, list)}
