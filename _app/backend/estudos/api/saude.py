"""Saúde do servidor: aberta sem login (Docker healthcheck, monitor externo). Mostra a data e o fuso que o motor está
usando, porque o "Hoje", os prazos e o gasto do mês dependem deles: um contêiner em UTC vira o dia às 21h de Recife."""

import datetime
import os

from fastapi import APIRouter

from estudos.api.respostas import Saude

router = APIRouter(tags=["saude"])


@router.get("/api/saude")
def saude() -> Saude:
    agora = datetime.datetime.now().astimezone()
    return {
        "status": "ok",
        "data_local": agora.date().isoformat(),
        "hora_local": agora.isoformat(timespec="seconds"),
        "fuso": os.environ.get("TZ") or agora.tzname() or "local",
        "offset": agora.strftime("%z"),
    }
