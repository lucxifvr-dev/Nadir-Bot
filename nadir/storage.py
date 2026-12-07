# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Almacenamiento JSON simple con escritura atómica."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class JsonStore:
    def __init__(self, filename: str, default: Any):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.path = DATA_DIR / filename
        self.data = self._load(default)

    def _load(self, default: Any) -> Any:
        if not self.path.exists():
            return default
        try:
            with self.path.open(encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            backup = self.path.with_suffix(".corrupt.json")
            self.path.replace(backup)
            print(f"[storage] {self.path.name} estaba dañado; copia en {backup.name}")
            return default

    def save(self) -> None:
        fd, tmp = tempfile.mkstemp(dir=DATA_DIR, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)
