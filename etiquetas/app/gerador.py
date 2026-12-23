"""Geração de comandos ZPL (Zebra) e EPL2 (Elgin) a partir do modelo interno."""

from __future__ import annotations

import base64
import re

MM = 25.4

ROTACAO_ZPL = {"0": "N", "90": "R", "180": "I", "270": "B"}

# Fontes internas do EPL2 (nome, largura e altura base em dots a 203 dpi).
FONTES_EPL = (("1", 8, 12), ("2", 10, 16), ("3", 12, 20), ("4", 14, 24), ("5", 32, 48))


def _fonte_epl(tamanho) -> tuple[str, int]:
    """Escolhe a fonte EPL2 e o multiplicador que mais se aproxima da altura (dots)."""
    alvo = max(6, _int(tamanho, 30))
    fonte = FONTES_EPL[0]
    for candidata in FONTES_EPL:
        if candidata[2] <= alvo:
            fonte = candidata
    mult = max(1, min(9, int(round(alvo / fonte[2]))))
    return fonte[0], mult


def _dots(mm, dpi) -> int:
    return int(round((float(mm or 0) / MM) * int(dpi or 203)))


def _texto_zpl(valor) -> str:
    return str(valor or "").replace("^", " ").replace("~", " ").replace("\n", " ")


def _texto_epl(valor) -> str:
    return str(valor or "").replace('"', "'").replace("\n", " ")


def _qr_matriz(conteudo):
    """Matriz de módulos do QR (ou None se a biblioteca não estiver disponível)."""
    try:
        import qrcode
    except ImportError:
        return None
    codigo = qrcode.QRCode(border=2)
    codigo.add_data(str(conteudo or ""))
    codigo.make(fit=True)
    return codigo.get_matrix()


def _modulo_qr(campo: dict, dpi: int, modulos: int) -> int:
    """Tamanho do módulo (dots) para o QR caber no tamanho (mm) definido no designer."""
    alvo = _dots(campo.get("altura_mm") or campo.get("largura_mm"), dpi)
    if alvo > 0 and modulos > 0:
        return max(1, min(10, int(round(alvo / modulos))))
    return max(1, min(10, _int(campo.get("tamanho"), 4)))


def _qr_epl(x: int, y: int, campo: dict, dpi: int) -> str:
    """QR desenhado como gráfico (GW).

    O comando nativo de QR do EPL2 só existe em modelos japoneses, então o QR é
    enviado como bitmap via GW — funciona em qualquer impressora EPL2.
    """
    conteudo = campo.get("conteudo")
    matriz = _qr_matriz(conteudo)
    if matriz is None:  # sem a biblioteca, tenta o comando nativo
        return f'b{x},{y},Qm2s{max(1, _int(campo.get("tamanho"), 4))},"{_texto_epl(conteudo)}"'

    n = len(matriz)
    mod = _modulo_qr(campo, dpi, n)
    dados = bytearray()
    largura_bytes = 0
    for linha in matriz:
        bits: list[int] = []
        for valor in linha:
            bits.extend([1 if valor else 0] * mod)
        while len(bits) % 8:
            bits.append(0)
        largura_bytes = len(bits) // 8
        linha_bytes = bytearray()
        for i in range(0, len(bits), 8):
            byte = 0
            for bit in bits[i:i + 8]:
                byte = (byte << 1) | bit
            linha_bytes.append(byte)
        for _ in range(mod):
            dados.extend(linha_bytes)
    altura = n * mod
    # Bytes 0-255 como caracteres latin-1: o envio usa latin-1 para preservá-los.
    binario = "".join(chr(b) for b in dados)
    return f"GW{x},{y},{largura_bytes},{altura},{binario}"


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


# Código de impressora importado (pode conter bytes NUL nos gráficos), guardado
# em base64 para caber numa coluna de texto do PostgreSQL.

def codificar_artefato(texto: str) -> str:
    return "b64:" + base64.b64encode(texto.encode("latin-1", "replace")).decode("ascii")


def artefato_bytes(guardado: str) -> bytes:
    if not guardado:
        return b""
    if guardado.startswith("b64:"):
        return base64.b64decode(guardado[4:])
    return guardado.encode("latin-1", "replace")


def decodificar_artefato(guardado: str) -> str:
    return artefato_bytes(guardado).decode("latin-1", "replace")


# --------------------------- margem superior ---------------------------

def _ajustar_campo(linha: str, indice: int, delta: int) -> str:
    """Soma delta no campo numérico indicado, sem tocar no texto entre aspas."""
    aspas = linha.find('"')
    corte = aspas if aspas >= 0 else len(linha)
    prefixo = linha[:corte]
    sufixo = linha[corte:]
    campos = prefixo.split(",")
    if indice < len(campos):
        try:
            campos[indice] = str(int(float(campos[indice])) + delta)
        except ValueError:
            return linha
    return ",".join(campos) + sufixo


def deslocar_epl(codigo: str, dy: int) -> str:
    """Desloca todas as coordenadas Y do EPL2 por dy dots (preserva o binário do GW)."""
    if not dy:
        return codigo
    saida = []
    em_gw = False
    i = 0
    total = len(codigo)
    while i < total:
        inicio = i
        fim = codigo.find("\n", i)
        if fim < 0:
            fim = total
        linha = codigo[inicio:fim]
        i = fim + 1
        up = linha.upper()
        if up.startswith("GW"):
            partes = linha.split(",", 4)
            if len(partes) == 5:
                try:
                    partes[1] = str(int(float(partes[1])) + dy)
                except ValueError:
                    pass
                linha = ",".join(partes)
        elif up.startswith("LO"):
            linha = _ajustar_campo(linha, 1, dy)
        elif up.startswith("X"):
            linha = _ajustar_campo(_ajustar_campo(linha, 1, dy), 4, dy)
        elif up.startswith("A") or (up.startswith("B") and not up.startswith("b")):
            linha = _ajustar_campo(linha, 1, dy)
        saida.append(linha)
    return "\n".join(saida)


def deslocar_zpl(codigo: str, dy: int) -> str:
    """Desloca as coordenadas Y do ZPL (^FO x,y) por dy dots."""
    if not dy:
        return codigo

    def troca(m):
        return f"^FO{m.group(1)},{int(m.group(2)) + dy}"

    return re.sub(r"\^FO(-?\d+),(-?\d+)", troca, codigo)


def uma_etiqueta(codigo: str, linguagem: str) -> str:
    """Garante UMA etiqueta por arquivo: no EPL, troca o comando 'Pn' (n cópias) por 'P1'.
    O BarTender grava a quantidade salva na etiqueta (ex.: P30), o que multiplicava a
    impressão a cada envio."""
    if linguagem != "epl":
        return codigo
    return re.sub(r"(?m)^[ \t]*P\d+[ \t]*\r?$", "P1", codigo)


def aplicar_margem(codigo: str, linguagem: str, margem_mm: float, dpi: int) -> str:
    """Aplica a margem superior (mm). Em etiquetas do BarTender (ZT) o conteúdo é
    gravado rotacionado, então descer no papel equivale a diminuir o Y."""
    try:
        margem = float(margem_mm or 0)
    except (TypeError, ValueError):
        margem = 0.0
    if margem <= 0:
        return codigo
    dy = int(round(margem / MM * int(dpi or 203)))
    if linguagem == "epl":
        if re.search(r"(?m)^ZT\s*$", codigo):
            dy = -dy
        return deslocar_epl(codigo, dy)
    return deslocar_zpl(codigo, dy)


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
            matriz = _qr_matriz(c.get("conteudo"))
            mag = _modulo_qr(c, dpi, len(matriz)) if matriz else max(1, _int(c.get("tamanho"), 4))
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
    gap = _dots(modelo.get("gap_mm", 3) or 0, dpi)
    linhas = [
        "N",
        f"q{_dots(modelo.get('largura_mm'), dpi)}",
        f"Q{_dots(modelo.get('altura_mm'), dpi)},{gap}",
        "S2",
        "D7",
    ]
    for c in campos:
        x = _dots(c.get("x_mm"), dpi)
        y = _dots(c.get("y_mm"), dpi)
        tipo = c.get("tipo")
        if tipo == "texto":
            fonte_epl, mult = _fonte_epl(c.get("tamanho"))
            rot = max(0, min(3, _int(c.get("rotacao"), 0) // 90))
            linhas.append(f'A{x},{y},{rot},{fonte_epl},{mult},{mult},N,"{_texto_epl(c.get("conteudo"))}"')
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
            linhas.append(_qr_epl(x, y, c, dpi))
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
