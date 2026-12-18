"""Adaptadores de fuentes de empleo externas."""

from src.job_sources.adapters.adzuna import AdzunaAdapter
from src.job_sources.adapters.getonboard import GetOnBoardAdapter
from src.job_sources.adapters.greenhouse import GreenhouseAdapter
from src.job_sources.adapters.himalayas import HimalayasAdapter
from src.job_sources.adapters.jooble import JoobleAdapter
from src.job_sources.adapters.lever import LeverAdapter
from src.job_sources.adapters.remoteok import RemoteOkAdapter
from src.job_sources.adapters.remotive import RemotiveAdapter

__all__ = [
    "AdzunaAdapter",
    "GetOnBoardAdapter",
    "GreenhouseAdapter",
    "HimalayasAdapter",
    "JoobleAdapter",
    "LeverAdapter",
    "RemoteOkAdapter",
    "RemotiveAdapter",
]
