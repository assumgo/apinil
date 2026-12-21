"""Geração de comandos ZPL (Zebra) e EPL2 (Elgin) a partir do modelo interno."""

from __future__ import annotations

MM = 25.4

ROTACAO_ZPL = {"0": "N", "90": "R", "180": "I", "270": "B"}


def _dots(mm, dpi) -> int:
    return int(round((float(mm or 0) / MM) * int(dpi or 203)))


def _texto_zpl(valor) -> str:
    return str(valor or "").replace("^", " ").replace("~", " ").replace("\n", " ")


def _texto_epl(valor) -> str:
    return str(valor or "").replace('"', "'").replace("\n", " ")


def _int(valor, padrao=0) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return padrao


def aplicar_valores(campos: list[dict], valores: dict) -> list[dict]:
    """Substitui o conteúdo dos campos marcados com tag pelos valores da fonte de dados."""
    resolvidos = []
    for c in campos:
        novo = dict(c)
        tag = str(novo.get("tag") or "").strip()
        if tag and tag in valores:
            novo["conteudo"] = valores[tag]
        resolvidos.append(novo)
    return resolvidos


def para_codigo(modelo: dict, campos: list[dict], linguagem: str) -> str:
    return para_epl(modelo, campos) if linguagem == "epl" else para_zpl(modelo, campos)


def para_zpl(modelo: dict, campos: list[dict]) -> str:
    dpi = _int(modelo.get("dpi"), 203)
    linhas = [
        "^XA",
        f"^PW{_dots(modelo.get('largura_mm'), dpi)}",
        f"^LL{_dots(modelo.get('altura_mm'), dpi)}",
        "^CI0",
    ]
    for c in campos:
        x = _dots(c.get("x_mm"), dpi)
        y = _dots(c.get("y_mm"), dpi)
        tipo = c.get("tipo")
        if tipo == "texto":
            altura = max(6, _int(c.get("tamanho"), 30))
            largura = max(1, int(altura * 0.6))
            rot = ROTACAO_ZPL.get(str(c.get("rotacao") or "0"), "N")
            linhas.append(f"^FO{x},{y}^A0{rot},{altura},{largura}^FD{_texto_zpl(c.get('conteudo'))}^FS")
        elif tipo == "barcode":
            altura = max(10, _int(c.get("tamanho"), 80))
            sub = (c.get("subtipo") or "code128").lower()
            dados = _texto_zpl(c.get("conteudo"))
            if sub == "ean13":
                linhas.append(f"^FO{x},{y}^BY2^BEN,{altura},Y,N^FD{dados}^FS")
            elif sub == "code39":
                linhas.append(f"^FO{x},{y}^BY2^B3N,N,{altura},Y,N^FD{dados}^FS")
            else:
                linhas.append(f"^FO{x},{y}^BY2^BCN,{altura},Y,N,N^FD{dados}^FS")
        elif tipo == "qr":
            mag = max(1, _int(c.get("tamanho"), 4))
            linhas.append(f"^FO{x},{y}^BQN,2,{mag}^FDQA,{_texto_zpl(c.get('conteudo'))}^FS")
        elif tipo in ("linha", "retangulo"):
            largura = max(1, _dots(c.get("largura_mm"), dpi))
            espessura = max(1, _int(c.get("tamanho"), 2))
            altura = espessura if tipo == "linha" else max(espessura, _dots(c.get("altura_mm"), dpi))
            linhas.append(f"^FO{x},{y}^GB{largura},{altura},{espessura}^FS")
    linhas.append("^XZ")
    return "\n".join(linhas)


def para_epl(modelo: dict, campos: list[dict]) -> str:
    dpi = _int(modelo.get("dpi"), 203)
    linhas = [
        "N",
        f"q{_dots(modelo.get('largura_mm'), dpi)}",
        f"Q{_dots(modelo.get('altura_mm'), dpi)},0",
        "S2",
        "D7",
    ]
    for c in campos:
        x = _dots(c.get("x_mm"), dpi)
        y = _dots(c.get("y_mm"), dpi)
        tipo = c.get("tipo")
        if tipo == "texto":
            altura = max(6, _int(c.get("tamanho"), 30))
            largura = max(1, int(altura * 0.6))
            linhas.append(f'A{x},{y},0,1,{largura},{altura},N,"{_texto_epl(c.get("conteudo"))}"')
        elif tipo == "barcode":
            altura = max(10, _int(c.get("tamanho"), 80))
            sub = (c.get("subtipo") or "code128").lower()
            dados = _texto_epl(c.get("conteudo"))
            if sub == "ean13":
                linhas.append(f'B{x},{y},0,E30,2,4,{altura},N,"{dados}"')
            elif sub == "code39":
                linhas.append(f'B{x},{y},0,3,2,4,{altura},N,"{dados}"')
            else:
                linhas.append(f'B{x},{y},0,1,2,4,{altura},N,"{dados}"')
        elif tipo == "qr":
            mag = max(1, _int(c.get("tamanho"), 4))
            linhas.append(f'b{x},{y},Q,m{mag},s7,"{_texto_epl(c.get("conteudo"))}"')
        elif tipo == "linha":
            largura = max(1, _dots(c.get("largura_mm"), dpi))
            espessura = max(1, _int(c.get("tamanho"), 2))
            linhas.append(f"LO{x},{y},{largura},{espessura}")
        elif tipo == "retangulo":
            largura = max(1, _dots(c.get("largura_mm"), dpi))
            altura = max(1, _dots(c.get("altura_mm"), dpi))
            espessura = max(1, _int(c.get("tamanho"), 2))
            linhas.append(f"X{x},{y},{espessura},{altura},{largura}")
    linhas.append("P1")
    return "\n".join(linhas)
