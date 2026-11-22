"""Níveis de risco e modo de operação da plataforma."""

from __future__ import annotations

from enum import Enum


class RiskLevel(str, Enum):
    """R0 explicação, R1 texto não executado, R2 leitura autorizada, R3 mudança aprovada, R4 bloqueado."""

    R0 = "R0"
    R1 = "R1"
    R2 = "R2"
    R3 = "R3"
    R4 = "R4"

    @property
    def rank(self) -> int:
        return _RANK[self]


class OperatingMode(str, Enum):
    """SAFE_SIMULATION é o padrão e só permite R0 e R1."""

    SAFE_SIMULATION = "SAFE_SIMULATION"
    LAB_AUTHORIZED = "LAB_AUTHORIZED"


_RANK = {
    RiskLevel.R0: 0,
    RiskLevel.R1: 1,
    RiskLevel.R2: 2,
    RiskLevel.R3: 3,
    RiskLevel.R4: 4,
}

SAFE_SIMULATION_CEILING = RiskLevel.R1
