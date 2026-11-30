"""O docker-compose.yml do servidor: o IP fixo do túnel tem de ficar fora da faixa que o Docker sorteia (senão outro
contêiner o pega e o cloudflared não sobe) e tem de ser exatamente o único proxy confiável do app."""

import ipaddress
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
COMPOSE = Path(__file__).resolve().parents[3] / "docker-compose.yml"


@pytest.fixture(scope="module")
def compose():
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def test_ip_do_tunel_fica_fora_da_faixa_sorteada(compose):
    [faixa] = compose["networks"]["studia_net"]["ipam"]["config"]
    rede, sorteio = ipaddress.ip_network(faixa["subnet"]), ipaddress.ip_network(faixa["ip_range"])
    ip_tunel = ipaddress.ip_address(compose["services"]["cloudflared"]["networks"]["studia_net"]["ipv4_address"])
    assert ip_tunel in rede and ip_tunel not in sorteio
    assert sorteio.subnet_of(rede)


def test_so_o_tunel_e_proxy_confiavel(compose):
    ip_tunel = compose["services"]["cloudflared"]["networks"]["studia_net"]["ipv4_address"]
    for nome, servico in compose["services"].items():
        if nome.startswith("studia"):
            assert servico["environment"]["STUDIA_PROXIES_CONFIAVEIS"] == f"{ip_tunel}/32", nome
            assert "ports" not in servico, f"{nome} não pode publicar porta (passaria por cima do UFW)"
