"""Grupos seguidos da mesma cena: candidatos a juntar. Só informa; não muda os grupos."""
import numpy as np

from relicario.calculo.tentativas import CONFIG, distancia_m

L = CONFIG["limiares"]  # os mesmos limites com que o agrupamento reconhece um retorno e outro celular


def mesma_cena(a: list[dict], b: list[dict]) -> bool:
    """a e b: medidas das fotos de dois grupos, com a antes de b. Pouco tempo entre eles, alguma foto
    parecida entre um e outro e nenhuma prova de que estão longe."""
    horas_a, horas_b = ([m["hora"] for m in g if m["hora"]] for g in (a, b))
    if not horas_a or not horas_b or (min(horas_b) - max(horas_a)).total_seconds() > L["retorno_min"] * 60:
        return False
    if any(x["gps"] and y["gps"] and distancia_m(x["gps"], y["gps"]) > L["gps_longe_m"] for x in a for y in b):
        return False
    semelhanca = sum(np.stack([m[v] for m in a]) @ np.stack([m[v] for m in b]).T for v in ("cls", "patch")) / 2
    return bool(semelhanca.max() >= L["cruzado_semelhanca"])
