"""Cómo se escribe un número para una persona."""

from __future__ import annotations


def mm(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")
