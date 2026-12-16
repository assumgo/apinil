"""Cadastro de pessoas e lançamentos de contas a pagar e a receber."""

from __future__ import annotations

import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
from email import message_from_bytes
from email.policy import default
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import psycopg

PESSOAS_PATH = "/restrito/cadastros/pessoas"
EMPRESAS_PATH = "/restrito/cadastros/empresas"
PAGAR_PATH = "/restrito/contas-a-pagar"
RECEBER_PATH = "/restrito/contas-a-receber"
RECIBOS_PATH = "/restrito/recibos"
RECIBO_PDF_PATH = "/restrito/recibos/pdf"
TITULOS_PATH = "/restrito/titulos"
CONSULTA_PATH = "/restrito/cadastros/pessoas/consulta"
CEP_PATH = "/restrito/cep"
ARQUIVO_PATH = "/restrito/lancamentos/arquivo"

COMBO_JS = r"""
// Busca de pessoa: combobox com filtro por nome ou CNPJ/CPF.
function semAcentoCombo(texto) {
  return (texto || "").toString().normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}
function iniciarCombo(combo) {
  const input = combo.querySelector(".combo-input");
  const oculto = combo.querySelector("input[type=hidden]");
  const lista = combo.querySelector(".combo-list");
  const itens = Array.from(lista.querySelectorAll(".combo-opcao"));
  function abrir() { lista.hidden = false; input.setAttribute("aria-expanded", "true"); }
  function fechar() { lista.hidden = true; input.setAttribute("aria-expanded", "false"); }
  function marcar(item) {
    itens.forEach((opcao) => opcao.classList.toggle("is-selected", opcao === item));
  }
  function escolher(item) {
    oculto.value = item.dataset.value;
    input.value = item.dataset.value ? item.textContent : "";
    marcar(item);
    fechar();
  }
  function filtrar() {
    const termo = semAcentoCombo(input.value).trim();
    itens.forEach((item) => {
      const alvo = semAcentoCombo(item.dataset.busca || item.textContent);
      item.hidden = Boolean(termo) && !alvo.includes(termo);
    });
  }
  input.addEventListener("focus", () => { filtrar(); abrir(); });
  input.addEventListener("input", () => {
    const exato = itens.find((item) => item.textContent === input.value);
    oculto.value = exato ? exato.dataset.value : "";
    itens.forEach((item) => item.classList.remove("is-active"));
    filtrar();
    abrir();
  });
  itens.forEach((item) => {
    item.addEventListener("mousedown", (event) => { event.preventDefault(); escolher(item); input.focus(); });
  });
  input.addEventListener("blur", () => { setTimeout(fechar, 150); });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { fechar(); return; }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const visiveis = itens.filter((item) => !item.hidden);
      if (!visiveis.length) return;
      const atual = visiveis.findIndex((item) => item.classList.contains("is-active"));
      let proximo = event.key === "ArrowDown" ? atual + 1 : atual - 1;
      if (proximo < 0) proximo = visiveis.length - 1;
      if (proximo >= visiveis.length) proximo = 0;
      visiveis.forEach((item) => item.classList.remove("is-active"));
      visiveis[proximo].classList.add("is-active");
      visiveis[proximo].scrollIntoView({ block: "nearest" });
      return;
    }
    if (event.key === "Enter") {
      const ativo = itens.find((item) => item.classList.contains("is-active") && !item.hidden);
      if (ativo) { event.preventDefault(); escolher(ativo); }
    }
  });
}
document.querySelectorAll("[data-combo]").forEach(iniciarCombo);
"""

PAPEIS = (("fornecedor", "Fornecedor"), ("cliente", "Cliente"), ("ambos", "Ambos"))
PIX_TIPOS = (
    ("cpf", "CPF"),
    ("cnpj", "CNPJ"),
    ("email", "E-mail"),
    ("telefone", "Telefone"),
    ("aleatoria", "Chave aleatória"),
)
CONTATOS = (
    ("fixo", "Telefone fixo", False),
    ("celular", "Celular", False),
    ("whatsapp", "WhatsApp", False),
    ("email", "E-mail", True),
    ("email_xml", "E-mail para XML", True),
    ("email_nfe", "E-mail para NF-e", True),
    ("email_boleto", "E-mail para boleto", True),
)
ENDERECOS = (("comercial", "Comercial"), ("entrega", "Entrega"), ("faturamento", "Faturamento"))
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def ui():
    import app
    return app


def only_digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def valid_cpf(digits: str) -> bool:
    if len(digits) != 11 or digits == digits[0] * 11:
        return False

    def dv(base: str, factor: int) -> int:
        total = sum(int(digit) * weight for digit, weight in zip(base, range(factor, 1, -1)))
        rest = (total * 10) % 11
        return 0 if rest == 10 else rest

    return dv(digits[:9], 10) == int(digits[9]) and dv(digits[:10], 11) == int(digits[10])


def valid_cnpj(digits: str) -> bool:
    if len(digits) != 14 or digits == digits[0] * 14:
        return False

    def dv(base: str, weights: list[int]) -> int:
        rest = sum(int(digit) * weight for digit, weight in zip(base, weights)) % 11
        return 0 if rest < 2 else 11 - rest

    first = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    second = [6, *first]
    return dv(digits[:12], first) == int(digits[12]) and dv(digits[:13], second) == int(digits[13])


def normalizar_pix(tipo: str, chave: str) -> str | None:
    tipo = (tipo or "").strip()
    texto = (chave or "").strip()
    if tipo == "cpf":
        digits = only_digits(texto)
        return digits if valid_cpf(digits) else None
    if tipo == "cnpj":
        digits = only_digits(texto)
        return digits if valid_cnpj(digits) else None
    if tipo == "email":
        email = texto.casefold()
        if EMAIL_RE.fullmatch(email) and len(email) <= 77:
            return email
        return None
    if tipo == "telefone":
        digits = only_digits(texto)
        if digits.startswith("55") and len(digits) in (12, 13):
            digits = digits[2:]
        if len(digits) not in (10, 11):
            return None
        return "+55" + digits
    if tipo == "aleatoria":
        hexes = texto.lower().replace("-", "")
        if not re.fullmatch(r"[0-9a-f]{32}", hexes):
            return None
        return f"{hexes[:8]}-{hexes[8:12]}-{hexes[12:16]}-{hexes[16:20]}-{hexes[20:]}"
    return None


def format_pix_chave(tipo: str, chave: str) -> str:
    if tipo in ("cpf", "cnpj"):
        return format_documento(only_digits(chave))
    if tipo == "telefone":
        digits = only_digits(chave)
        if digits.startswith("55"):
            digits = digits[2:]
        if len(digits) == 11:
            return f"+55 ({digits[:2]}) {digits[2:7]}-{digits[7:]}"
        if len(digits) == 10:
            return f"+55 ({digits[:2]}) {digits[2:6]}-{digits[6:]}"
    return chave or ""


def format_documento(digits: str) -> str:
    if len(digits) == 11:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"
    if len(digits) == 14:
        return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"
    return digits


def parse_valor(value: str) -> Decimal | None:
    number = parse_valor_assinado(value)
    if number is None or number <= 0:
        return None
    return number


def parse_valor_assinado(value: str) -> Decimal | None:
    text = (value or "").strip().replace("R$", "").replace(" ", "")
    if not text:
        return None
    negativo = text.startswith("-")
    if negativo:
        text = text[1:]
    if not text:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
        text = text.replace(".", "")
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    if number == 0 or number > Decimal("999999999999.99"):
        return None
    number = number.quantize(Decimal("0.01"))
    return -number if negativo else number


def format_valor(value) -> str:
    if isinstance(value, Decimal):
        number = value.quantize(Decimal("0.01"))
    else:
        number = parse_valor_assinado(str(value or ""))
        if number is None:
            return ""
    sinal = "-" if number < 0 else ""
    inteiro, frac = f"{abs(number):.2f}".split(".")
    grupos = []
    while inteiro:
        grupos.append(inteiro[-3:])
        inteiro = inteiro[:-3]
    return sinal + ".".join(reversed(grupos)) + "," + frac


def hoje_sp() -> date:
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


def parse_data(value: str) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    if "T" in text:
        text = text.split("T", 1)[0]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def format_data(value) -> str:
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    parsed = parse_data(str(value or ""))
    return parsed.strftime("%d/%m/%Y") if parsed else ""


def format_data_hora(value) -> str:
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    parsed = parse_data(str(value or ""))
    return parsed.strftime("%d/%m/%Y") if parsed else ""


def dias_da_condicao(nome: str, qtde: int) -> list[int]:
    qtde = max(1, min(48, qtde))
    if not (nome or "").strip():
        return [0] if qtde == 1 else [30 * (i + 1) for i in range(qtde)]
    normal = nome.upper().replace("À", "A")
    if normal.startswith("AVISTA") or normal.startswith("A VISTA"):
        return [0] if qtde == 1 else [30 * i for i in range(qtde)]
    nums = [int(item) for item in re.findall(r"\d+", nome)]
    if len(nums) >= qtde:
        return nums[:qtde]
    if len(nums) == 1:
        return [nums[0] * (i + 1) for i in range(qtde)]
    return [30 * (i + 1) for i in range(qtde)]


def dividir_valor(total: Decimal, qtde: int) -> list[Decimal]:
    cents = int((total * 100).to_integral_value())
    base, resto = divmod(cents, qtde)
    valores = [Decimal(base) / Decimal(100) for _ in range(qtde)]
    if qtde:
        valores[-1] = (Decimal(base + resto) / Decimal(100)).quantize(Decimal("0.01"))
    return valores


def read_request_form(headers, rfile, max_form: int, max_upload: int):
    ctype = headers.get("Content-Type", "")
    try:
        length = int(headers.get("Content-Length", "0") or 0)
    except ValueError:
        return {}, {}, True
    multipart = ctype.lower().startswith("multipart/form-data")
    limit = max_upload if multipart else max_form
    if length < 0 or length > limit:
        return {}, {}, True
    raw = rfile.read(length) if length else b""
    if not multipart:
        from urllib.parse import parse_qs
        parsed = parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True)
        form = {}
        for key, values in parsed.items():
            form[key] = values if key == "ids" and len(values) > 1 else values[0]
        return form, {}, False
    return parse_multipart(ctype, raw)


def parse_multipart(content_type: str, body: bytes):
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode()
    message = message_from_bytes(header + body, policy=default)
    form: dict[str, str] = {}
    files: dict[str, dict] = {}
    if not message.is_multipart():
        return form, files, False
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        if filename:
            files[name] = {
                "filename": filename,
                "data": payload,
                "type": part.get_content_type(),
            }
        else:
            form[name] = payload.decode("utf-8", "replace")
    return form, files, False


def fetch_json(url: str) -> dict | None:
    request = Request(url, headers={"User-Agent": "Apinil", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=8) as response:
            return json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def consultar_documento(documento: str) -> dict:
    digits = only_digits(documento)
    if len(digits) == 11:
        if not valid_cpf(digits):
            return {"ok": False, "mensagem": "CPF inválido."}
        return {
            "ok": True,
            "tipo": "F",
            "documento": format_documento(digits),
            "mensagem": "CPF válido. A Receita Federal não oferece consulta pública de CPF.",
        }
    if len(digits) != 14 or not valid_cnpj(digits):
        return {"ok": False, "mensagem": "Informe um CPF ou CNPJ válido."}
    data = fetch_json(f"https://brasilapi.com.br/api/cnpj/v1/{digits}")
    if not data or data.get("message"):
        return {
            "ok": False,
            "mensagem": "Não foi possível consultar o CNPJ agora. Confira o número e preencha os dados.",
        }
    phone = only_digits(str(data.get("ddd_telefone_1") or ""))
    return {
        "ok": True,
        "tipo": "J",
        "documento": format_documento(digits),
        "nome": data.get("razao_social") or "",
        "fantasia": data.get("nome_fantasia") or "",
        "telefone": phone,
        "email": data.get("email") or "",
        "cep": only_digits(str(data.get("cep") or "")),
        "logradouro": data.get("logradouro") or "",
        "numero": data.get("numero") or "",
        "complemento": data.get("complemento") or "",
        "bairro": data.get("bairro") or "",
        "cidade": data.get("municipio") or "",
        "uf": data.get("uf") or "",
        "mensagem": "Dados públicos do CNPJ localizados.",
    }


def consultar_cep(cep: str) -> dict:
    digits = only_digits(cep)
    if len(digits) != 8:
        return {"ok": False, "mensagem": "Informe o CEP com 8 números."}
    data = fetch_json(f"https://viacep.com.br/ws/{digits}/json/")
    if not data or data.get("erro"):
        return {"ok": False, "mensagem": "CEP não encontrado."}
    return {
        "ok": True,
        "cep": format_cep(digits),
        "logradouro": data.get("logradouro") or "",
        "bairro": data.get("bairro") or "",
        "cidade": data.get("localidade") or "",
        "uf": data.get("uf") or "",
    }


def format_cep(digits: str) -> str:
    return f"{digits[:5]}-{digits[5:]}" if len(digits) == 8 else digits


def parse_nfe(data: bytes) -> dict | None:
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return None

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    def first(node, name: str):
        if node is None:
            return None
        for element in node.iter():
            if local(element.tag) == name:
                return element
        return None

    def text(node, name: str) -> str:
        element = first(node, name)
        return (element.text or "").strip() if element is not None else ""

    emit = first(root, "emit")
    dest = first(root, "dest")
    ide = first(root, "ide")
    total = first(root, "ICMSTot")
    dups = []
    for element in root.iter():
        if local(element.tag) != "dup":
            continue
        dups.append({
            "vencimento": text(element, "dVenc"),
            "valor": text(element, "vDup"),
        })
    if emit is None and ide is None:
        return None
    return {
        "numero": text(ide, "nNF"),
        "emissao": text(ide, "dhEmi")[:10],
        "valor": text(total, "vNF"),
        "emit_doc": only_digits(text(emit, "CNPJ") or text(emit, "CPF")),
        "emit_nome": text(emit, "xNome"),
        "dest_doc": only_digits(text(dest, "CNPJ") or text(dest, "CPF")),
        "dest_nome": text(dest, "xNome"),
        "dups": dups,
    }


DINHEIRO_RE = re.compile(r"\d{1,3}(?:\.\d{3})*,\d{2}")
ROTULO_LINHA = re.compile(
    r"(?i)^(cnpj|cpf|nf-?e|n[º°]|n[uú]mero|nome|raz[aã]o|inscri|endere|bairro|cep|munic|"
    r"fone|natureza|destinat|emitente|protocolo|chave|s[eé]rie|data|valor|recebemos)\b"
)


def documentos_no_texto(text: str) -> list[tuple[int, str]]:
    ocupado = [False] * (len(text) + 1)
    found: list[tuple[int, str]] = []

    def marcar(inicio: int, fim: int, digits: str) -> None:
        if any(ocupado[inicio:fim]):
            return
        found.append((inicio, digits))
        for index in range(inicio, fim):
            ocupado[index] = True

    for match in re.finditer(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}", text):
        digits = only_digits(match.group(0))
        if valid_cnpj(digits):
            marcar(match.start(), match.end(), digits)
    for match in re.finditer(r"(?<!\d)\d{14}(?!\d)", text):
        if valid_cnpj(match.group(0)):
            marcar(match.start(), match.end(), match.group(0))
    for match in re.finditer(r"\d{3}\.\d{3}\.\d{3}-\d{2}", text):
        digits = only_digits(match.group(0))
        if valid_cpf(digits):
            marcar(match.start(), match.end(), digits)
    for match in re.finditer(r"(?<!\d)\d{11}(?!\d)", text):
        if valid_cpf(match.group(0)):
            marcar(match.start(), match.end(), match.group(0))
    found.sort()
    unicos = []
    vistos = set()
    for pos, digits in found:
        if digits in vistos:
            continue
        vistos.add(digits)
        unicos.append((pos, digits))
    return unicos


def nome_perto(text: str, start: int) -> str:
    linha_inicio = text.rfind("\n", 0, start) + 1
    mesma = text[linha_inicio:start]
    mesma = re.sub(r"(?i)\b(cnpj|cpf)\b[:\s/]*$", "", mesma).strip(" :-/")
    if re.search(r"[A-Za-zÀ-ÿ]{3,}", mesma):
        return re.sub(r"\s+", " ", mesma)[:160]
    antes = text[max(0, start - 320):linha_inicio]
    for linha in reversed([item.strip(" :-") for item in antes.splitlines() if item.strip()]):
        if ROTULO_LINHA.match(linha):
            continue
        if re.search(r"[A-Za-zÀ-ÿ]{3,}", linha) and not re.fullmatch(r"[\d.\-/\s]+", linha):
            return re.sub(r"\s+", " ", linha)[:160]
    return ""


def numero_da_nota(text: str) -> str:
    match = re.search(
        r"(?:N[º°o]\.?|N[UÚ]MERO)\s*[:.]?\s*(\d{1,3}(?:\.\d{3})+|\d{1,9})",
        text,
        re.I,
    )
    if not match:
        return ""
    digits = only_digits(match.group(1))
    return digits.lstrip("0") or "0"


def valor_da_nota(text: str) -> str:
    janela = re.search(r"VALOR\s+TOTAL(?:\s+DA\s+NOTA)?(.{0,80})", text, re.I | re.S)
    if janela:
        achados = DINHEIRO_RE.findall(janela.group(1))
        if achados:
            return achados[-1]
    achados = DINHEIRO_RE.findall(text)
    if not achados:
        return ""
    return max(achados, key=lambda item: parse_valor(item) or Decimal("0"))


def parse_nota_texto(text: str) -> dict | None:
    if not text or not text.strip():
        return None
    docs = documentos_no_texto(text)
    if not docs and not numero_da_nota(text) and not valor_da_nota(text):
        return None
    emissao = ""
    data = re.search(r"EMISS[AÃ]O.{0,40}?(\d{2}/\d{2}/\d{4})", text, re.I | re.S)
    if data:
        emissao = data.group(1)
    emit_doc = docs[0][1] if docs else ""
    dest_doc = docs[1][1] if len(docs) > 1 else ""
    return {
        "numero": numero_da_nota(text),
        "emissao": emissao,
        "valor": valor_da_nota(text),
        "emit_doc": emit_doc,
        "emit_nome": nome_perto(text, docs[0][0]) if docs else "",
        "dest_doc": dest_doc,
        "dest_nome": nome_perto(text, docs[1][0]) if len(docs) > 1 else "",
        "dups": [],
    }


def texto_de_pdf(data: bytes) -> str:
    from io import BytesIO
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def parse_pdf_nota(data: bytes) -> dict | None:
    try:
        text = texto_de_pdf(data)
    except Exception:
        return None
    return parse_nota_texto(text)


def blank_pessoa() -> dict:
    return {
        "id": "",
        "tipo": "F",
        "documento": "",
        "nome": "",
        "fantasia": "",
        "papel": "cliente",
        "pix_tipo": "",
        "pix_chave": "",
        "pix_instituicao": "",
        "contatos": {},
        "enderecos": {},
        "errors": {},
        "titulo": "Nova pessoa",
    }


def pessoa_from_form(form: dict) -> dict:
    editor = blank_pessoa()
    editor["id"] = form.get("id", "").strip()
    editor["tipo"] = "J" if form.get("tipo") == "J" else "F"
    editor["documento"] = form.get("documento", "").strip()
    editor["nome"] = " ".join(form.get("nome", "").split())
    editor["fantasia"] = " ".join(form.get("fantasia", "").split())
    editor["papel"] = form.get("papel", "")
    editor["pix_tipo"] = form.get("pix_tipo", "").strip()
    editor["pix_chave"] = form.get("pix_chave", "").strip()
    editor["pix_instituicao"] = " ".join(form.get("pix_instituicao", "").split())[:120]
    editor["titulo"] = "Editar pessoa" if editor["id"] else "Nova pessoa"
    for key, _label, _email in CONTATOS:
        editor["contatos"][key] = form.get(f"contato_{key}", "").strip()
    for key, _label in ENDERECOS:
        editor["enderecos"][key] = {
            "cep": form.get(f"end_{key}_cep", "").strip(),
            "logradouro": " ".join(form.get(f"end_{key}_logradouro", "").split()),
            "numero": form.get(f"end_{key}_numero", "").strip(),
            "complemento": " ".join(form.get(f"end_{key}_complemento", "").split()),
            "bairro": " ".join(form.get(f"end_{key}_bairro", "").split()),
            "cidade": " ".join(form.get(f"end_{key}_cidade", "").split()),
            "uf": form.get(f"end_{key}_uf", "").strip().upper(),
        }
    return editor


def validate_pessoa(editor: dict) -> dict[str, str]:
    errors = {}
    digits = only_digits(editor["documento"])
    if editor["tipo"] == "F":
        if not valid_cpf(digits):
            errors["documento"] = "Informe um CPF válido."
    elif not valid_cnpj(digits):
        errors["documento"] = "Informe um CNPJ válido."
    if not editor["nome"]:
        errors["nome"] = "Informe o nome ou a razão social."
    elif len(editor["nome"]) > 160:
        errors["nome"] = "Use no máximo 160 caracteres."
    if len(editor["fantasia"]) > 160:
        errors["fantasia"] = "Use no máximo 160 caracteres."
    if editor["papel"] not in {item[0] for item in PAPEIS}:
        errors["papel"] = "Classifique como fornecedor, cliente ou ambos."
    pix_tipo = editor.get("pix_tipo") or ""
    pix_chave = editor.get("pix_chave") or ""
    pix_instituicao = editor.get("pix_instituicao") or ""
    if pix_tipo and pix_tipo not in {item[0] for item in PIX_TIPOS}:
        errors["pix_tipo"] = "Escolha um tipo de chave PIX."
    elif (pix_chave or pix_instituicao) and not pix_tipo:
        errors["pix_tipo"] = "Escolha o tipo da chave PIX."
    elif pix_tipo and not pix_chave:
        errors["pix_chave"] = "Informe a chave PIX."
    elif pix_tipo and normalizar_pix(pix_tipo, pix_chave) is None:
        errors["pix_chave"] = "A chave PIX não confere com o tipo escolhido."
    if len(pix_instituicao) > 120:
        errors["pix_instituicao"] = "Use no máximo 120 caracteres."
    for key, label, is_email in CONTATOS:
        value = editor["contatos"].get(key, "")
        if not value:
            continue
        if is_email and (not EMAIL_RE.fullmatch(value) or len(value) > 120):
            errors[f"contato_{key}"] = f"Informe um e-mail válido em {label.lower()}."
        if not is_email and not 10 <= len(only_digits(value)) <= 11:
            errors[f"contato_{key}"] = f"Informe {label.lower()} com DDD e número."
    for key, label in ENDERECOS:
        address = editor["enderecos"].get(key) or {}
        used = any(address.values())
        if not used:
            continue
        cep = only_digits(address.get("cep", ""))
        if cep and len(cep) != 8:
            errors[f"end_{key}_cep"] = f"CEP do endereço {label.lower()} deve ter 8 números."
        if not address.get("logradouro"):
            errors[f"end_{key}_logradouro"] = f"Informe o logradouro do endereço {label.lower()}."
        if not address.get("cidade"):
            errors[f"end_{key}_cidade"] = f"Informe a cidade do endereço {label.lower()}."
        if not re.fullmatch(r"[A-Z]{2}", address.get("uf", "")):
            errors[f"end_{key}_uf"] = f"Informe a UF do endereço {label.lower()}."
    return errors


def list_pessoas(conn, q: str):
    if not q:
        return conn.execute(
            "SELECT id, tipo, documento, nome, fantasia, papel FROM pessoa ORDER BY nome, id"
        ).fetchall()
    like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return conn.execute(
        """
        SELECT id, tipo, documento, nome, fantasia, papel
        FROM pessoa
        WHERE nome ILIKE %s ESCAPE '\\'
           OR fantasia ILIKE %s ESCAPE '\\'
           OR documento ILIKE %s ESCAPE '\\'
        ORDER BY nome, id
        """,
        (like, like, like),
    ).fetchall()


def load_pessoa(conn, item_id: int) -> dict | None:
    row = conn.execute(
        """
        SELECT id, tipo, documento, nome, fantasia, papel, pix_tipo, pix_chave, pix_instituicao
        FROM pessoa WHERE id = %s
        """,
        (item_id,),
    ).fetchone()
    if row is None:
        return None
    editor = blank_pessoa()
    editor.update({
        "id": str(row[0]),
        "tipo": row[1],
        "documento": format_documento(row[2]),
        "nome": row[3],
        "fantasia": row[4],
        "papel": row[5],
        "pix_tipo": row[6] or "",
        "pix_chave": format_pix_chave(row[6] or "", row[7] or ""),
        "pix_instituicao": row[8] or "",
        "titulo": "Editar pessoa",
    })
    for tipo, valor in conn.execute(
        "SELECT tipo, valor FROM pessoa_contato WHERE pessoa_id = %s", (item_id,)
    ):
        editor["contatos"][tipo] = valor
    for item in conn.execute(
        """
        SELECT tipo, cep, logradouro, numero, complemento, bairro, cidade, uf
        FROM pessoa_endereco WHERE pessoa_id = %s
        """,
        (item_id,),
    ):
        editor["enderecos"][item[0]] = {
            "cep": format_cep(item[1]) if item[1] else "",
            "logradouro": item[2],
            "numero": item[3],
            "complemento": item[4],
            "bairro": item[5],
            "cidade": item[6],
            "uf": item[7],
        }
    return editor


def save_pessoa(conn, editor: dict) -> int:
    digits = only_digits(editor["documento"])
    item_id = ui().parse_record_id(editor["id"])
    pix_tipo = editor.get("pix_tipo") or ""
    pix_chave = normalizar_pix(pix_tipo, editor.get("pix_chave") or "") if pix_tipo else ""
    pix_instituicao = editor.get("pix_instituicao") or ""
    if item_id:
        conn.execute(
            """
            UPDATE pessoa
            SET tipo = %s, documento = %s, nome = %s, fantasia = %s, papel = %s,
                pix_tipo = %s, pix_chave = %s, pix_instituicao = %s, updated_at = now()
            WHERE id = %s
            """,
            (
                editor["tipo"], digits, editor["nome"], editor["fantasia"], editor["papel"],
                pix_tipo, pix_chave or "", pix_instituicao, item_id,
            ),
        )
    else:
        item_id = conn.execute(
            """
            INSERT INTO pessoa (tipo, documento, nome, fantasia, papel, pix_tipo, pix_chave, pix_instituicao)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                editor["tipo"], digits, editor["nome"], editor["fantasia"], editor["papel"],
                pix_tipo, pix_chave or "", pix_instituicao,
            ),
        ).fetchone()[0]
    conn.execute("DELETE FROM pessoa_contato WHERE pessoa_id = %s", (item_id,))
    for key, _label, _email in CONTATOS:
        value = editor["contatos"].get(key, "")
        if value:
            conn.execute(
                "INSERT INTO pessoa_contato (pessoa_id, tipo, valor) VALUES (%s, %s, %s)",
                (item_id, key, value),
            )
    conn.execute("DELETE FROM pessoa_endereco WHERE pessoa_id = %s", (item_id,))
    for key, _label in ENDERECOS:
        address = editor["enderecos"].get(key) or {}
        if not any(address.values()):
            continue
        conn.execute(
            """
            INSERT INTO pessoa_endereco
                (pessoa_id, tipo, cep, logradouro, numero, complemento, bairro, cidade, uf)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                item_id, key, only_digits(address.get("cep", "")), address.get("logradouro", ""),
                address.get("numero", ""), address.get("complemento", ""), address.get("bairro", ""),
                address.get("cidade", ""), address.get("uf", ""),
            ),
        )
    return item_id


def pessoas_page(rows, q: str, aviso: str, erro: str, editor: dict) -> bytes:
    app = ui()
    errors = editor.get("errors") or {}
    open_tab = "contato" if any(key.startswith("contato_") for key in errors) else "principais"
    if any(key.startswith("end_") for key in errors):
        open_tab = "enderecos"
    papel_options = []
    for value, label in PAPEIS:
        selected = " selected" if editor.get("papel") == value else ""
        papel_options.append(f'<option value="{value}"{selected}>{label}</option>')
    tipo_f = " checked" if editor.get("tipo") != "J" else ""
    tipo_j = " checked" if editor.get("tipo") == "J" else ""
    nome_label = "Razão social" if editor.get("tipo") == "J" else "Nome"
    fantasia_label = "Nome fantasia" if editor.get("tipo") == "J" else "Nome"
    contacts = []
    for key, label, _email in CONTATOS:
        contacts.append(
            f'<label>{app.esc(label)}<input name="contato_{key}" value="{app.esc(editor["contatos"].get(key, ""))}">'
            f'{app.field_error(errors, f"contato_{key}")}</label>'
        )
    addresses = []
    for key, label in ENDERECOS:
        address = editor["enderecos"].get(key) or {}
        addresses.append(f"""
<section class="addr">
  <h3>{app.esc(label)}</h3>
  <div class="cep-row">
    <label>CEP<input name="end_{key}_cep" value="{app.esc(address.get("cep", ""))}" data-cep="{key}" inputmode="numeric" maxlength="9">{app.field_error(errors, f"end_{key}_cep")}</label>
    <button type="button" class="inline-btn" data-buscar-cep="{key}">Buscar CEP</button>
  </div>
  <label>Logradouro<input name="end_{key}_logradouro" value="{app.esc(address.get("logradouro", ""))}">{app.field_error(errors, f"end_{key}_logradouro")}</label>
  <label>Número<input name="end_{key}_numero" value="{app.esc(address.get("numero", ""))}"></label>
  <label>Complemento<input name="end_{key}_complemento" value="{app.esc(address.get("complemento", ""))}"></label>
  <label>Bairro<input name="end_{key}_bairro" value="{app.esc(address.get("bairro", ""))}"></label>
  <label>Cidade<input name="end_{key}_cidade" value="{app.esc(address.get("cidade", ""))}">{app.field_error(errors, f"end_{key}_cidade")}</label>
  <label>UF<input name="end_{key}_uf" value="{app.esc(address.get("uf", ""))}" maxlength="2">{app.field_error(errors, f"end_{key}_uf")}</label>
</section>
""")
    cancel = ""
    if editor.get("id"):
        cancel = f'<a class="text-link" href="{app.esc(PESSOAS_PATH + ("?q=" + q if q else ""))}">Cancelar</a>'
    form = f"""
<form class="record-form" method="post" action="{PESSOAS_PATH}">
  <input type="hidden" name="acao" value="salvar">
  <input type="hidden" name="id" value="{app.esc(editor.get("id", ""))}">
  <input type="hidden" name="q" value="{app.esc(q)}">
  <div class="tabs">
    <button type="button" class="{'is-on' if open_tab == 'principais' else ''}" data-tab="principais">Principais</button>
    <button type="button" class="{'is-on' if open_tab == 'contato' else ''}" data-tab="contato">Contato</button>
    <button type="button" class="{'is-on' if open_tab == 'enderecos' else ''}" data-tab="enderecos">Endereços</button>
  </div>
  <div class="tab-panel {'is-on' if open_tab == 'principais' else ''}" data-panel="principais">
    <div class="checkline">
      <label><input type="radio" name="tipo" value="F"{tipo_f}> Física</label>
      <label><input type="radio" name="tipo" value="J"{tipo_j}> Jurídica</label>
    </div>
    <div class="doc-row">
      <label>CPF/CNPJ<input name="documento" value="{app.esc(editor.get("documento", ""))}" inputmode="numeric">{app.field_error(errors, "documento")}</label>
      <button type="button" class="inline-btn" id="buscar-receita">Buscar na Receita</button>
    </div>
    <p class="hint" id="consulta-msg"></p>
    <label id="label-nome">{nome_label}<input name="nome" maxlength="160" value="{app.esc(editor.get("nome", ""))}">{app.field_error(errors, "nome")}</label>
    <label id="label-fantasia">{fantasia_label}<input name="fantasia" maxlength="160" value="{app.esc(editor.get("fantasia", ""))}">{app.field_error(errors, "fantasia")}</label>
    <label>Classificação<select name="papel">{''.join(papel_options)}</select>{app.field_error(errors, "papel")}</label>
    <div class="pix-box">
      <h3>PIX</h3>
      <label>Tipo de chave<select name="pix_tipo" id="pix-tipo">{opcoes([(valor, rotulo, "") for valor, rotulo in PIX_TIPOS], editor.get("pix_tipo", ""), "Selecione")}</select>{app.field_error(errors, "pix_tipo")}</label>
      <label>Chave<input name="pix_chave" id="pix-chave" maxlength="120" value="{app.esc(editor.get("pix_chave", ""))}">{app.field_error(errors, "pix_chave")}</label>
      <label>Nome da instituição<input name="pix_instituicao" maxlength="120" value="{app.esc(editor.get("pix_instituicao", ""))}">{app.field_error(errors, "pix_instituicao")}</label>
    </div>
  </div>
  <div class="tab-panel {'is-on' if open_tab == 'contato' else ''}" data-panel="contato">{''.join(contacts)}</div>
  <div class="tab-panel {'is-on' if open_tab == 'enderecos' else ''}" data-panel="enderecos">{''.join(addresses)}</div>
  <button type="submit">{"Salvar alterações" if editor.get("id") else "Criar pessoa"}</button>
  {cancel}
</form>
<script>
document.querySelectorAll("[data-tab]").forEach((button) => {{
  button.addEventListener("click", () => {{
    document.querySelectorAll("[data-tab]").forEach((item) => item.classList.toggle("is-on", item === button));
    document.querySelectorAll("[data-panel]").forEach((panel) => panel.classList.toggle("is-on", panel.dataset.panel === button.dataset.tab));
  }});
}});
function tipoPessoa() {{
  const juridica = document.querySelector('input[name="tipo"]:checked')?.value === "J";
  document.getElementById("label-nome").childNodes[0].textContent = juridica ? "Razão social" : "Nome";
  document.getElementById("label-fantasia").childNodes[0].textContent = juridica ? "Nome fantasia" : "Nome";
}}
document.querySelectorAll('input[name="tipo"]').forEach((input) => input.addEventListener("change", tipoPessoa));
const pixDicas = {{
  cpf: "000.000.000-00",
  cnpj: "00.000.000/0000-00",
  email: "nome@exemplo.com",
  telefone: "+55 11 99999-9999",
  aleatoria: "00000000-0000-0000-0000-000000000000"
}};
const pixTipo = document.getElementById("pix-tipo");
const pixChave = document.getElementById("pix-chave");
function dicaPix() {{
  if (!pixTipo || !pixChave) return;
  pixChave.placeholder = pixDicas[pixTipo.value] || "";
}}
if (pixTipo) {{
  pixTipo.addEventListener("change", dicaPix);
  dicaPix();
}}
document.getElementById("buscar-receita").addEventListener("click", async () => {{
  const documento = document.querySelector('[name="documento"]').value;
  const resposta = await fetch("{CONSULTA_PATH}?documento=" + encodeURIComponent(documento));
  const dados = await resposta.json();
  document.getElementById("consulta-msg").textContent = dados.mensagem || "";
  if (!dados.ok || !dados.nome) return;
  document.querySelector('[name="documento"]').value = dados.documento || documento;
  document.querySelector('[name="nome"]').value = dados.nome || "";
  document.querySelector('[name="fantasia"]').value = dados.fantasia || "";
  document.querySelector('input[name="tipo"][value="J"]').checked = true;
  tipoPessoa();
  if (dados.telefone) document.querySelector('[name="contato_fixo"]').value = dados.telefone;
  if (dados.email) document.querySelector('[name="contato_email"]').value = dados.email;
  const prefixo = "end_comercial_";
  ["cep", "logradouro", "numero", "complemento", "bairro", "cidade", "uf"].forEach((campo) => {{
    if (dados[campo]) document.querySelector('[name="' + prefixo + campo + '"]').value = dados[campo];
  }});
}});
document.querySelectorAll("[data-buscar-cep]").forEach((button) => {{
  button.addEventListener("click", async () => {{
    const tipo = button.dataset.buscarCep;
    const cep = document.querySelector('[name="end_' + tipo + '_cep"]').value;
    const resposta = await fetch("{CEP_PATH}?cep=" + encodeURIComponent(cep));
    const dados = await resposta.json();
    document.getElementById("consulta-msg").textContent = dados.mensagem || (dados.ok ? "CEP localizado." : "");
    if (!dados.ok) return;
    ["cep", "logradouro", "bairro", "cidade", "uf"].forEach((campo) => {{
      const input = document.querySelector('[name="end_' + tipo + '_' + campo + '"]');
      if (input && dados[campo]) input.value = dados[campo];
    }});
  }});
}});
</script>
"""
    body_rows = []
    for item_id, tipo, documento, nome, fantasia, papel in rows:
        selected = " is-selected" if str(item_id) == str(editor.get("id") or "") else ""
        papel_label = dict(PAPEIS).get(papel, papel)
        body_rows.append(
            f'<tr class="{selected.strip()}">'
            f"<td><strong>{app.esc(format_documento(documento))}</strong><br>{'Jurídica' if tipo == 'J' else 'Física'}</td>"
            f"<td>{app.esc(nome)}<br><span class='hint'>{app.esc(fantasia)}</span></td>"
            f"<td><span class='pill'>{app.esc(papel_label)}</span></td>"
            f"<td>{app.row_actions(PESSOAS_PATH, item_id, q, 'Excluir esta pessoa?')}</td></tr>"
        )
    table = (
        "<table class='grid'><thead><tr><th>Documento</th><th>Nome</th><th>Classe</th><th>Ações</th></tr></thead><tbody>"
        + ("".join(body_rows) or "<tr><td colspan='4'>Nenhuma pessoa encontrada.</td></tr>")
        + "</tbody></table>"
    )
    body = f"""
<header class="page-head">
  <p class="eyebrow">CADASTROS</p>
  <h1>Pessoas</h1>
  <p class="lede">O mesmo formulário serve para pessoa física e jurídica. O CPF ou CNPJ é a chave única.</p>
</header>
{app.flashes_html(aviso, erro)}
<div class="pessoa-desk">
  <section class="panel pessoa-form"><h2>{app.esc(editor["titulo"])}</h2>{form}</section>
  <section class="panel pessoa-lista">
    <div class="panel-head"><h2>Pessoas cadastradas</h2><span>{app.esc(app.count_label(len(rows)))}</span></div>
    <div class="grid-wrap">{table}</div>
  </section>
</div>
"""
    return app.page(
        "Pessoas", body, logged=True, current=PESSOAS_PATH,
        search={"action": PESSOAS_PATH, "q": q, "placeholder": "Nome, fantasia ou documento"},
        action={"href": PESSOAS_PATH + "?acao=incluir" + (f"&q={q}" if q else ""), "label": "+ Nova pessoa"},
    )


def handle_pessoas_get(handler) -> None:
    app = ui()
    params = handler.query()
    q = params.get("q", "").strip()[:80]
    aviso = {"incluido": "Pessoa incluída.", "alterado": "Pessoa alterada.", "excluido": "Pessoa excluída."}.get(params.get("aviso", ""), "")
    erro = {"ausente": "Registro não encontrado.", "uso": "Esta pessoa está em lançamentos e não pode ser excluída."}.get(params.get("erro", ""), "")
    editor = blank_pessoa()
    with app.connect() as conn:
        if params.get("acao") == "editar":
            item_id = app.parse_record_id(params.get("id", ""))
            loaded = load_pessoa(conn, item_id) if item_id else None
            if loaded is None:
                erro = "Registro não encontrado."
            else:
                editor = loaded
        rows = list_pessoas(conn, q)
    handler.send_html(200, pessoas_page(rows, q, aviso, erro, editor))


def handle_pessoas_post(handler, form: dict) -> None:
    app = ui()
    q = form.get("q", "").strip()[:80]
    if form.get("acao") == "excluir":
        item_id = app.parse_record_id(form.get("id", ""))
        if item_id is None:
            handler.redirect(PESSOAS_PATH)
            return
        try:
            with app.connect() as conn:
                deleted = conn.execute("DELETE FROM pessoa WHERE id = %s", (item_id,)).rowcount
                conn.commit()
        except psycopg.errors.ForeignKeyViolation:
            handler.redirect(f"{PESSOAS_PATH}?erro=uso")
            return
        handler.redirect(f"{PESSOAS_PATH}?aviso=excluido" if deleted else f"{PESSOAS_PATH}?erro=ausente")
        return
    editor = pessoa_from_form(form)
    editor["errors"] = validate_pessoa(editor)
    if editor["errors"]:
        with app.connect() as conn:
            rows = list_pessoas(conn, q)
        handler.send_html(400, pessoas_page(rows, q, "", "", editor))
        return
    try:
        with app.connect() as conn:
            existed = bool(app.parse_record_id(editor["id"]))
            if existed and load_pessoa(conn, app.parse_record_id(editor["id"])) is None:
                handler.redirect(f"{PESSOAS_PATH}?erro=ausente")
                return
            save_pessoa(conn, editor)
            conn.commit()
    except psycopg.errors.UniqueViolation:
        editor["errors"] = {"documento": "Já existe uma pessoa com este CPF ou CNPJ."}
        with app.connect() as conn:
            rows = list_pessoas(conn, q)
        handler.send_html(400, pessoas_page(rows, q, "", "", editor))
        return
    handler.redirect(f"{PESSOAS_PATH}?aviso={'alterado' if app.parse_record_id(form.get('id', '')) else 'incluido'}")


def blank_empresa() -> dict:
    return {
        "id": "",
        "tipo": "J",
        "documento": "",
        "nome": "",
        "fantasia": "",
        "errors": {},
        "titulo": "Nova empresa",
    }


def empresa_from_form(form: dict) -> dict:
    editor = blank_empresa()
    editor["id"] = form.get("id", "").strip()
    editor["tipo"] = "J" if form.get("tipo") == "J" else "F"
    editor["documento"] = form.get("documento", "").strip()
    editor["nome"] = " ".join(form.get("nome", "").split())
    editor["fantasia"] = " ".join(form.get("fantasia", "").split())
    editor["titulo"] = "Editar empresa" if editor["id"] else "Nova empresa"
    return editor


def validate_empresa(editor: dict) -> dict[str, str]:
    errors = {}
    digits = only_digits(editor["documento"])
    if editor["tipo"] == "F":
        if not valid_cpf(digits):
            errors["documento"] = "Informe um CPF válido."
    elif not valid_cnpj(digits):
        errors["documento"] = "Informe um CNPJ válido."
    if not editor["nome"]:
        errors["nome"] = "Informe o nome ou a razão social."
    elif len(editor["nome"]) > 160:
        errors["nome"] = "Use no máximo 160 caracteres."
    if len(editor["fantasia"]) > 160:
        errors["fantasia"] = "Use no máximo 160 caracteres."
    return errors


def list_empresas(conn, q: str):
    if not q:
        return conn.execute(
            "SELECT id, tipo, documento, nome, fantasia FROM empresa ORDER BY nome, id"
        ).fetchall()
    like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return conn.execute(
        """
        SELECT id, tipo, documento, nome, fantasia
        FROM empresa
        WHERE nome ILIKE %s ESCAPE '\\' OR fantasia ILIKE %s ESCAPE '\\' OR documento ILIKE %s ESCAPE '\\'
        ORDER BY nome, id
        """,
        (like, like, like),
    ).fetchall()


def load_empresa(conn, item_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, tipo, documento, nome, fantasia FROM empresa WHERE id = %s",
        (item_id,),
    ).fetchone()
    if row is None:
        return None
    editor = blank_empresa()
    editor.update({
        "id": str(row[0]),
        "tipo": row[1] or "J",
        "documento": row[2] or "",
        "nome": row[3] or "",
        "fantasia": row[4] or "",
        "titulo": "Editar empresa",
    })
    return editor


def save_empresa(conn, editor: dict) -> int:
    app = ui()
    item_id = app.parse_record_id(editor["id"])
    valores = (editor["tipo"], only_digits(editor["documento"]), editor["nome"], editor["fantasia"])
    if item_id:
        conn.execute(
            """
            UPDATE empresa SET tipo = %s, documento = %s, nome = %s, fantasia = %s, updated_at = now()
            WHERE id = %s
            """,
            (*valores, item_id),
        )
        return item_id
    return conn.execute(
        "INSERT INTO empresa (tipo, documento, nome, fantasia) VALUES (%s, %s, %s, %s) RETURNING id",
        valores,
    ).fetchone()[0]


def empresas_page(rows, q: str, aviso: str, erro: str, editor: dict) -> bytes:
    app = ui()
    errors = editor.get("errors") or {}
    tipo_f = " checked" if editor.get("tipo") != "J" else ""
    tipo_j = " checked" if editor.get("tipo") == "J" else ""
    nome_label = "Razão social" if editor.get("tipo") == "J" else "Nome"
    fantasia_label = "Nome fantasia" if editor.get("tipo") == "J" else "Apelido"
    cancel = ""
    if editor.get("id"):
        cancel = f'<a class="text-link" href="{app.esc(EMPRESAS_PATH + ("?q=" + q if q else ""))}">Cancelar</a>'
    form = f"""
<form class="record-form" method="post" action="{EMPRESAS_PATH}">
  <input type="hidden" name="acao" value="salvar">
  <input type="hidden" name="id" value="{app.esc(editor.get("id", ""))}">
  <input type="hidden" name="q" value="{app.esc(q)}">
  <div class="checkline">
    <label><input type="radio" name="tipo" value="F"{tipo_f}> Física</label>
    <label><input type="radio" name="tipo" value="J"{tipo_j}> Jurídica</label>
  </div>
  <div class="doc-row">
    <label>CPF/CNPJ<input name="documento" value="{app.esc(editor.get("documento", ""))}" inputmode="numeric">{app.field_error(errors, "documento")}</label>
    <button type="button" class="inline-btn" id="buscar-receita">Buscar na Receita</button>
  </div>
  <p class="hint" id="consulta-msg"></p>
  <label id="label-nome">{nome_label}<input name="nome" maxlength="160" value="{app.esc(editor.get("nome", ""))}">{app.field_error(errors, "nome")}</label>
  <label id="label-fantasia">{fantasia_label}<input name="fantasia" maxlength="160" value="{app.esc(editor.get("fantasia", ""))}">{app.field_error(errors, "fantasia")}</label>
  <button type="submit">{"Salvar alterações" if editor.get("id") else "Criar empresa"}</button>
  {cancel}
</form>
<script>
function tipoEmpresa() {{
  const juridica = document.querySelector('input[name="tipo"]:checked')?.value === "J";
  document.getElementById("label-nome").childNodes[0].textContent = juridica ? "Razão social" : "Nome";
  document.getElementById("label-fantasia").childNodes[0].textContent = juridica ? "Nome fantasia" : "Apelido";
}}
document.querySelectorAll('input[name="tipo"]').forEach((input) => input.addEventListener("change", tipoEmpresa));
document.getElementById("buscar-receita").addEventListener("click", async () => {{
  const documento = document.querySelector('[name="documento"]').value;
  const resposta = await fetch("{CONSULTA_PATH}?documento=" + encodeURIComponent(documento));
  const dados = await resposta.json();
  document.getElementById("consulta-msg").textContent = dados.mensagem || "";
  if (!dados.ok || !dados.nome) return;
  document.querySelector('[name="documento"]').value = dados.documento || documento;
  document.querySelector('[name="nome"]').value = dados.nome || "";
  document.querySelector('[name="fantasia"]').value = dados.fantasia || "";
  document.querySelector('input[name="tipo"][value="J"]').checked = true;
  tipoEmpresa();
}});
</script>
"""
    body_rows = []
    for item_id, tipo, documento, nome, fantasia in rows:
        selected = " is-selected" if str(item_id) == str(editor.get("id") or "") else ""
        body_rows.append(
            f'<tr class="{selected.strip()}">'
            f"<td><strong>{app.esc(format_documento(documento))}</strong><br>{'Jurídica' if tipo == 'J' else 'Física'}</td>"
            f"<td>{app.esc(nome)}<br><span class='hint'>{app.esc(fantasia)}</span></td>"
            f"<td>{app.row_actions(EMPRESAS_PATH, item_id, q, 'Excluir esta empresa?')}</td></tr>"
        )
    table = (
        "<table class='grid'><thead><tr><th>Documento</th><th>Nome</th><th>Ações</th></tr></thead><tbody>"
        + ("".join(body_rows) or "<tr><td colspan='3'>Nenhuma empresa cadastrada.</td></tr>")
        + "</tbody></table>"
    )
    body = f"""
<header class="page-head">
  <p class="eyebrow">CADASTROS</p>
  <h1>Empresas</h1>
  <p class="lede">Empresas do grupo Apinil (física ou jurídica). A escolha da empresa é obrigatória nos recibos e nas contas a pagar e receber.</p>
</header>
{app.flashes_html(aviso, erro)}
<div class="pessoa-desk">
  <section class="panel pessoa-form"><h2>{app.esc(editor["titulo"])}</h2>{form}</section>
  <section class="panel pessoa-lista">
    <div class="panel-head"><h2>Empresas cadastradas</h2><span>{app.esc(app.count_label(len(rows)))}</span></div>
    <div class="grid-wrap">{table}</div>
  </section>
</div>
"""
    return app.page(
        "Empresas", body, logged=True, current=EMPRESAS_PATH,
        search={"action": EMPRESAS_PATH, "q": q, "placeholder": "Nome, fantasia ou documento"},
        action={"href": EMPRESAS_PATH + "?acao=incluir" + (f"&q={q}" if q else ""), "label": "+ Nova empresa"},
    )


def handle_empresas_get(handler) -> None:
    app = ui()
    params = handler.query()
    q = params.get("q", "").strip()[:80]
    aviso = {"incluido": "Empresa incluída.", "alterado": "Empresa alterada.", "excluido": "Empresa excluída."}.get(params.get("aviso", ""), "")
    erro = {"ausente": "Registro não encontrado.", "uso": "Esta empresa está em lançamentos e não pode ser excluída."}.get(params.get("erro", ""), "")
    editor = blank_empresa()
    with app.connect() as conn:
        if params.get("acao") == "editar":
            item_id = app.parse_record_id(params.get("id", ""))
            loaded = load_empresa(conn, item_id) if item_id else None
            if loaded is None:
                erro = "Registro não encontrado."
            else:
                editor = loaded
        rows = list_empresas(conn, q)
    handler.send_html(200, empresas_page(rows, q, aviso, erro, editor))


def handle_empresas_post(handler, form: dict) -> None:
    app = ui()
    q = form.get("q", "").strip()[:80]
    if form.get("acao") == "excluir":
        item_id = app.parse_record_id(form.get("id", ""))
        if item_id is None:
            handler.redirect(EMPRESAS_PATH)
            return
        try:
            with app.connect() as conn:
                deleted = conn.execute("DELETE FROM empresa WHERE id = %s", (item_id,)).rowcount
                conn.commit()
        except psycopg.errors.ForeignKeyViolation:
            handler.redirect(f"{EMPRESAS_PATH}?erro=uso")
            return
        handler.redirect(f"{EMPRESAS_PATH}?aviso=excluido" if deleted else f"{EMPRESAS_PATH}?erro=ausente")
        return
    editor = empresa_from_form(form)
    editor["errors"] = validate_empresa(editor)
    if editor["errors"]:
        with app.connect() as conn:
            rows = list_empresas(conn, q)
        handler.send_html(400, empresas_page(rows, q, "", "", editor))
        return
    try:
        with app.connect() as conn:
            save_empresa(conn, editor)
            conn.commit()
    except psycopg.errors.UniqueViolation:
        editor["errors"] = {"documento": "Já existe uma empresa com este CPF ou CNPJ."}
        with app.connect() as conn:
            rows = list_empresas(conn, q)
        handler.send_html(400, empresas_page(rows, q, "", "", editor))
        return
    handler.redirect(f"{EMPRESAS_PATH}?aviso={'alterado' if app.parse_record_id(form.get('id', '')) else 'incluido'}")


def opcoes(rows, selected: str, vazio: str) -> str:
    app = ui()
    html = [f'<option value="">{app.esc(vazio)}</option>']
    for item_id, label, extra in rows:
        mark = " selected" if str(item_id) == str(selected) else ""
        extra_attr = f" {extra}" if extra else ""
        html.append(f'<option value="{item_id}"{mark}{extra_attr}>{app.esc(label)}</option>')
    return "".join(html)


def pessoa_combo(pessoas, selected: str, vazio: str, nome: str = "pessoa_id") -> str:
    app = ui()
    alvo = str(selected or "")
    rotulo_atual = ""
    itens = [
        f'<li class="combo-opcao combo-vazio" role="option" data-value="" data-busca="">{app.esc(vazio)}</li>'
    ]
    for item_id, label, busca in pessoas:
        valor = str(item_id)
        classe = " is-selected" if valor == alvo else ""
        marcado = ' aria-selected="true"' if valor == alvo else ""
        if valor == alvo:
            rotulo_atual = label
        itens.append(
            f'<li class="combo-opcao{classe}" role="option" data-value="{app.esc(valor)}" '
            f'data-busca="{app.esc(busca)}"{marcado}>{app.esc(label)}</li>'
        )
    return (
        '<div class="combo" data-combo>'
        '<input type="text" class="combo-input" autocomplete="off" spellcheck="false" '
        'role="combobox" aria-expanded="false" aria-autocomplete="list" '
        f'placeholder="Digite o nome ou o CNPJ/CPF..." value="{app.esc(rotulo_atual)}">'
        f'<input type="hidden" name="{app.esc(nome)}" value="{app.esc(alvo)}">'
        f'<ul class="combo-list" role="listbox" hidden>{"".join(itens)}</ul>'
        "</div>"
    )


def sem_acento(texto: str) -> str:
    normal = unicodedata.normalize("NFD", texto or "")
    return "".join(ch for ch in normal if unicodedata.category(ch) != "Mn").casefold()


def prefixo_numero_automatico(nome: str, descricao: str) -> str:
    codigo = sem_acento(nome).upper()
    texto = sem_acento(descricao)
    if codigo == "REC" or texto == "recibo":
        return "REC"
    if codigo == "PRO" or texto == "promissoria":
        return "PRO"
    return ""


def preparar_numero_automatico(conn, editor: dict) -> None:
    editor["prefixo_numero"] = ""
    tipo_id = str(editor.get("tipo_documento_id", ""))
    if tipo_id.isdigit():
        row = conn.execute(
            "SELECT nome, descricao FROM tipo_documento WHERE id = %s",
            (int(tipo_id),),
        ).fetchone()
        if row:
            editor["prefixo_numero"] = prefixo_numero_automatico(row[0], row[1])
    editor["numero_automatico"] = bool(editor.get("prefixo_numero"))


def proximo_numero_documento(conn, prefixo: str) -> str:
    while True:
        ultimo = conn.execute(
            """
            INSERT INTO documento_sequencia (prefixo, ultimo)
            VALUES (%s, 1)
            ON CONFLICT (prefixo) DO UPDATE
            SET ultimo = documento_sequencia.ultimo + 1
            RETURNING ultimo
            """,
            (prefixo,),
        ).fetchone()[0]
        numero = f"{prefixo}-{ultimo:06d}"
        existe = conn.execute(
            "SELECT 1 FROM lancamento WHERE numero_documento = %s",
            (numero,),
        ).fetchone()
        if not existe:
            return numero


def carregar_apoio(conn, natureza: str):
    tipos = conn.execute(
        "SELECT id, nome, descricao FROM tipo_documento ORDER BY ordem, id"
    ).fetchall()
    papel = ("fornecedor", "ambos") if natureza == "pagar" else ("cliente", "ambos")
    pessoas = [
        (
            item_id,
            f"{nome} · {format_documento(documento)}",
            f"{sem_acento(nome or '')} {only_digits(documento or '')}".strip(),
        )
        for item_id, nome, documento in conn.execute(
            """
            SELECT id, nome, documento
            FROM pessoa
            WHERE papel IN (%s, %s)
            ORDER BY nome
            """,
            papel,
        )
    ]
    formas = conn.execute("SELECT id, descricao, '' FROM forma_pagamento ORDER BY descricao").fetchall()
    condicoes = []
    for item_id, qtde, nome in conn.execute(
        "SELECT id, qtde_parcelas, nome FROM condicao_pagamento ORDER BY nome"
    ):
        dias = ",".join(str(dia) for dia in dias_da_condicao(nome, qtde))
        condicoes.append((item_id, f"{nome} ({qtde})", f'data-qtde="{qtde}" data-dias="{dias}"'))
    return tipos, pessoas, formas, condicoes


def blank_lancamento(natureza: str) -> dict:
    return {
        "id": "",
        "natureza": natureza,
        "origem": "manual",
        "situacao": "rascunho",
        "tipo_documento_id": "",
        "pessoa_id": "",
        "empresa_id": "",
        "numero_documento": "",
        "plano_conta_id": "",
        "centro_custo_id": "",
        "forma_pagamento_id": "",
        "condicao_pagamento_id": "",
        "qtde_parcelas": "1",
        "valor_total": "",
        "data_emissao": "",
        "observacao": "",
        "arquivo_nome": "",
        "pessoa_documento": "",
        "pessoa_nome": "",
        "pessoa_rotulo": "",
        "criado_em": "",
        "parcelas": [],
        "errors": {},
        "titulo": "Nova entrada",
    }


def parcelas_do_form(form: dict, qtde: int) -> list[dict]:
    parcelas = []
    for numero in range(1, qtde + 1):
        parcelas.append({
            "numero": numero,
            "valor": form.get(f"parcela_valor_{numero}", "").strip(),
            "vencimento": form.get(f"parcela_vencimento_{numero}", "").strip(),
        })
    return parcelas


def lancamento_from_form(form: dict, natureza: str) -> dict:
    editor = blank_lancamento(natureza)
    editor["id"] = form.get("id", "").strip()
    editor["origem"] = form.get("origem") if form.get("origem") in ("manual", "xml", "pdf") else "manual"
    editor["tipo_documento_id"] = form.get("tipo_documento_id", "").strip()
    editor["pessoa_id"] = form.get("pessoa_id", "").strip()
    editor["empresa_id"] = form.get("empresa_id", "").strip()
    editor["numero_documento"] = form.get("numero_documento", "").strip()
    editor["plano_conta_id"] = form.get("plano_conta_id", "").strip()
    editor["centro_custo_id"] = form.get("centro_custo_id", "").strip()
    editor["forma_pagamento_id"] = form.get("forma_pagamento_id", "").strip()
    editor["condicao_pagamento_id"] = form.get("condicao_pagamento_id", "").strip()
    editor["qtde_parcelas"] = form.get("qtde_parcelas", "1").strip()
    editor["valor_total"] = form.get("valor_total", "").strip()
    editor["data_emissao"] = form.get("data_emissao", "").strip()
    editor["observacao"] = " ".join(form.get("observacao", "").split())[:150]
    editor["arquivo_nome"] = form.get("arquivo_nome", "").strip()
    editor["pessoa_documento"] = only_digits(form.get("pessoa_documento", ""))
    editor["pessoa_nome"] = " ".join(form.get("pessoa_nome", "").split())[:160]
    editor["titulo"] = "Editar entrada" if editor["id"] else "Nova entrada"
    qtde = int(editor["qtde_parcelas"]) if editor["qtde_parcelas"].isdigit() else 1
    editor["parcelas"] = parcelas_do_form(form, max(1, min(48, qtde)))
    return editor


def sugerir_parcelas(editor: dict, condicao_nome: str) -> list[dict]:
    qtde = int(editor["qtde_parcelas"]) if str(editor["qtde_parcelas"]).isdigit() else 1
    qtde = max(1, min(48, qtde))
    total = parse_valor_assinado(str(editor["valor_total"]))
    if total is None:
        total = Decimal("0.00")
    base = parse_data(editor.get("data_emissao", "")) or hoje_sp()
    dias = dias_da_condicao(condicao_nome, qtde)
    valores = dividir_valor(total, qtde) if total != 0 else [Decimal("0.00")] * qtde
    parcelas = []
    for numero, (valor, dia) in enumerate(zip(valores, dias), start=1):
        parcelas.append({
            "numero": numero,
            "valor": format_valor(valor) if valor else "",
            "vencimento": format_data(base + timedelta(days=dia)),
        })
    return parcelas


def validate_lancamento(editor: dict) -> dict[str, str]:
    errors = {}
    if not editor["tipo_documento_id"].isdigit():
        errors["tipo_documento_id"] = "Escolha o tipo de documento."
    if not str(editor.get("empresa_id", "")).isdigit():
        errors["empresa_id"] = "Escolha a empresa do grupo."
    pessoa_rotulo = "fornecedor" if editor.get("natureza") == "pagar" else "cliente"
    if editor["pessoa_id"] == "__nova__":
        digits = only_digits(editor.get("pessoa_documento", ""))
        if not (valid_cpf(digits) or valid_cnpj(digits)):
            errors["pessoa_id"] = "A nota não trouxe um CPF ou CNPJ válido."
        elif not editor.get("pessoa_nome"):
            errors["pessoa_id"] = "A nota não trouxe o nome do fornecedor ou do cliente."
    elif not str(editor["pessoa_id"]).isdigit():
        errors["pessoa_id"] = f"Escolha o {pessoa_rotulo}."
    if (editor.get("numero_opcional") or editor.get("numero_automatico")) and not editor["numero_documento"]:
        pass
    elif not editor["numero_documento"]:
        errors["numero_documento"] = "Informe o número do documento."
    elif len(editor["numero_documento"]) > 40:
        errors["numero_documento"] = "Use no máximo 40 caracteres."
    if not str(editor.get("plano_conta_id", "")).isdigit():
        errors["plano_conta_id"] = "Escolha o plano de contas."
    if not str(editor.get("centro_custo_id", "")).isdigit():
        errors["centro_custo_id"] = "Escolha o centro de custo."
    if not editor["forma_pagamento_id"].isdigit():
        errors["forma_pagamento_id"] = "Escolha a forma de pagamento."
    if not editor["condicao_pagamento_id"].isdigit():
        errors["condicao_pagamento_id"] = "Escolha a condição de pagamento."
    if not editor["qtde_parcelas"].isdigit() or not 1 <= int(editor["qtde_parcelas"]) <= 48:
        errors["qtde_parcelas"] = "Informe de 1 a 48 parcelas."
    total = parse_valor_assinado(editor["valor_total"])
    if total is None:
        errors["valor_total"] = "Informe o valor total."
    if parse_data(editor["data_emissao"]) is None:
        errors["data_emissao"] = "Informe a data de emissão."
    qtde = int(editor["qtde_parcelas"]) if editor["qtde_parcelas"].isdigit() else 0
    if qtde and len(editor["parcelas"]) != qtde:
        errors["parcelas"] = "Recalcule as parcelas antes de gerar os títulos."
    soma = Decimal("0.00")
    for parcela in editor["parcelas"]:
        valor = parse_valor_assinado(str(parcela["valor"]))
        if valor is None or parse_data(parcela["vencimento"]) is None:
            errors["parcelas"] = "Informe valor e vencimento em todas as parcelas."
            break
        soma += valor
    if total is not None and "parcelas" not in errors and soma != total:
        errors["parcelas"] = "A soma das parcelas precisa ser igual ao valor total."
    return errors


def garantir_pessoa(conn, documento: str, nome: str, natureza: str) -> int | None:
    digits = only_digits(documento)
    if not (valid_cpf(digits) or valid_cnpj(digits)):
        return None
    papel_alvo = "fornecedor" if natureza == "pagar" else "cliente"
    row = conn.execute("SELECT id, papel FROM pessoa WHERE documento = %s", (digits,)).fetchone()
    if row:
        if row[1] not in ("ambos", papel_alvo):
            conn.execute(
                "UPDATE pessoa SET papel = 'ambos', updated_at = now() WHERE id = %s",
                (row[0],),
            )
        return row[0]
    if not nome:
        return None
    tipo = "J" if len(digits) == 14 else "F"
    return conn.execute(
        """
        INSERT INTO pessoa (tipo, documento, nome, fantasia, papel)
        VALUES (%s, %s, %s, '', %s)
        RETURNING id
        """,
        (tipo, digits, nome[:160], papel_alvo),
    ).fetchone()[0]


def aplicar_nota(editor: dict, parsed: dict | None, conn, natureza: str, origem: str) -> str:
    if not parsed:
        return "Não foi possível ler os dados da nota nesse arquivo."
    if parsed.get("numero") and not editor["numero_documento"]:
        editor["numero_documento"] = str(parsed["numero"])[:40]
    if parsed.get("emissao"):
        editor["data_emissao"] = format_data(parsed["emissao"]) or editor["data_emissao"]
    if parsed.get("valor") and not editor["valor_total"]:
        editor["valor_total"] = format_valor(parsed["valor"])
    if not editor["tipo_documento_id"]:
        tipo = conn.execute("SELECT id FROM tipo_documento WHERE nome = 'NFe'").fetchone()
        if tipo:
            editor["tipo_documento_id"] = str(tipo[0])
    documento = parsed.get("emit_doc") if natureza == "pagar" else (parsed.get("dest_doc") or parsed.get("emit_doc"))
    nome = parsed.get("emit_nome") if natureza == "pagar" else (parsed.get("dest_nome") or parsed.get("emit_nome"))
    aviso = ""
    if documento and (valid_cpf(documento) or valid_cnpj(documento)):
        pessoa = conn.execute(
            "SELECT id, nome FROM pessoa WHERE documento = %s",
            (documento,),
        ).fetchone()
        editor["pessoa_documento"] = documento
        editor["pessoa_nome"] = (nome or (pessoa[1] if pessoa else ""))[:160]
        if pessoa:
            editor["pessoa_id"] = str(pessoa[0])
            editor["pessoa_rotulo"] = f"{pessoa[1]} · {format_documento(documento)}"
        else:
            editor["pessoa_id"] = "__nova__"
            if not editor["pessoa_nome"]:
                aviso = "A nota não trouxe o nome do fornecedor ou do cliente."
    else:
        aviso = "Não encontrei um CPF ou CNPJ válido na nota."
    if parsed.get("dups"):
        editor["qtde_parcelas"] = str(len(parsed["dups"]))
        editor["parcelas"] = [
            {
                "numero": numero,
                "valor": format_valor(dup.get("valor", "")),
                "vencimento": format_data(dup.get("vencimento", "")),
            }
            for numero, dup in enumerate(parsed["dups"], start=1)
        ]
    elif editor["valor_total"]:
        editor["parcelas"] = sugerir_parcelas(editor, "")
    editor["origem"] = origem
    return aviso


def aplicar_arquivo(editor: dict, data: bytes, filename: str, conn, natureza: str) -> str:
    nome = (filename or "").lower()
    if nome.endswith(".xml") or data.lstrip().startswith(b"<"):
        return aplicar_nota(editor, parse_nfe(data), conn, natureza, "xml")
    if nome.endswith(".pdf"):
        parsed = parse_pdf_nota(data)
        if parsed is None:
            editor["origem"] = "pdf"
            return "Não foi possível ler o PDF. Se for uma imagem, preencha número, pessoa e valor."
        return aplicar_nota(editor, parsed, conn, natureza, "pdf")
    return "Envie um arquivo XML ou PDF."


def like_param(value: str) -> str:
    return "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def filtros_da_busca(source: dict) -> dict:
    empresa = (source.get("empresa") or "").strip()[:20]
    return {
        "vencimento_de": (source.get("vencimento_de") or "").strip()[:10],
        "vencimento_ate": (source.get("vencimento_ate") or "").strip()[:10],
        "numero": (source.get("numero") or "").strip()[:40],
        "valor": (source.get("valor") or "").strip()[:20],
        "pessoa": (source.get("pessoa") or "").strip()[:80],
        "empresa": empresa if empresa.isdigit() else "",
        "q": (source.get("q") or "").strip()[:80],
        "pesquisar": "1" if str(source.get("pesquisar") or "") == "1" else "",
    }


def parcelas_sem_dados(parcelas) -> bool:
    if not parcelas:
        return True
    return all(
        not str(item.get("valor") or "").strip() and not str(item.get("vencimento") or "").strip()
        for item in parcelas
    )


def numero_efetivo(numero: str, item_id: int) -> str:
    texto = (numero or "").strip()
    return texto[:40] if texto else str(item_id)


def inconsistencias_lancamento(editor: dict, hoje: date | None = None) -> list[str]:
    hoje = hoje or hoje_sp()
    avisos = []
    total = parse_valor_assinado(str(editor.get("valor_total") or ""))
    if total is not None and total < 0:
        avisos.append("O valor total está negativo.")
    parcela_negativa = False
    for parcela in editor.get("parcelas") or []:
        valor = parse_valor_assinado(str(parcela.get("valor") or ""))
        if valor is not None and valor < 0:
            parcela_negativa = True
        vencimento = parse_data(str(parcela.get("vencimento") or ""))
        if vencimento is not None and vencimento < hoje:
            avisos.append(f"O vencimento {format_data(vencimento)} é anterior a hoje.")
    if parcela_negativa:
        avisos.append("Há parcela com valor negativo.")
    vistos = []
    for aviso in avisos:
        if aviso not in vistos:
            vistos.append(aviso)
    return vistos


def nome_condicao(conn, editor: dict) -> str:
    valor = str(editor.get("condicao_pagamento_id") or "")
    if not valor.isdigit():
        return ""
    row = conn.execute("SELECT nome FROM condicao_pagamento WHERE id = %s", (int(valor),)).fetchone()
    return row[0] if row else ""


def conferir_referencias(conn, editor: dict) -> dict[str, str]:
    errors = {}
    tipo_id = str(editor.get("tipo_documento_id") or "")
    if tipo_id.isdigit():
        row = conn.execute(
            "SELECT nome, descricao FROM tipo_documento WHERE id = %s",
            (int(tipo_id),),
        ).fetchone()
        if row is None:
            errors["tipo_documento_id"] = "Escolha um tipo de documento cadastrado."
        elif editor.get("somente_recibo") and not prefixo_numero_automatico(row[0], row[1]):
            errors["tipo_documento_id"] = "Escolha recibo (REC) ou promissória (PRO)."
    pessoa_id = str(editor.get("pessoa_id") or "")
    if pessoa_id.isdigit():
        papel_alvo = "fornecedor" if editor.get("natureza") == "pagar" else "cliente"
        row = conn.execute("SELECT papel FROM pessoa WHERE id = %s", (int(pessoa_id),)).fetchone()
        if row is None or row[0] not in ("ambos", papel_alvo):
            rotulo = "fornecedor" if papel_alvo == "fornecedor" else "cliente"
            errors["pessoa_id"] = f"Escolha um {rotulo} cadastrado."
    consultas = (
        ("forma_pagamento_id", "forma_pagamento", "Escolha uma forma de pagamento cadastrada."),
        ("condicao_pagamento_id", "condicao_pagamento", "Escolha uma condição de pagamento cadastrada."),
        ("plano_conta_id", "plano_conta", "Escolha um plano de contas cadastrado."),
        ("centro_custo_id", "centro_custo", "Escolha um centro de custo cadastrado."),
    )
    for campo, tabela, mensagem in consultas:
        valor = str(editor.get(campo) or "")
        if not valor.isdigit():
            continue
        row = conn.execute(f"SELECT id FROM {tabela} WHERE id = %s", (int(valor),)).fetchone()
        if row is None:
            errors[campo] = mensagem
    return errors


def lancamentos_visiveis(conn, natureza: str, filtros: dict):
    if filtros.get("pesquisar") != "1":
        return []
    return list_lancamentos(conn, natureza, filtros)


def dialogo_inconsistencia(avisos: list[str], form_id: str) -> str:
    app = ui()
    itens = "".join(f"<li>{app.esc(item)}</li>" for item in avisos)
    aberto = " open data-aberto=\"1\"" if avisos else ""
    return (
        f'<dialog class="modal" id="confirma-gravar"{aberto}>'
        "<h2>Dados fora do usual</h2>"
        "<p>A gravação tem estes pontos:</p>"
        f"<ul>{itens}</ul>"
        "<p>Deseja gravar mesmo assim?</p>"
        '<div class="dialog-actions">'
        '<form method="dialog"><button type="submit" class="btn-quiet" value="cancel">Cancelar</button></form>'
        f'<button type="submit" form="{app.esc(form_id)}" name="confirmar_inconsistencia" value="1">Gravar</button>'
        "</div></dialog>"
    )


def erros_da_busca(filtros: dict) -> dict[str, str]:
    erros = {}
    inicio = parse_data(filtros["vencimento_de"]) if filtros["vencimento_de"] else None
    fim = parse_data(filtros["vencimento_ate"]) if filtros["vencimento_ate"] else None
    if filtros["vencimento_de"] and inicio is None:
        erros["vencimento_de"] = "Use dd/mm/aaaa."
    if filtros["vencimento_ate"] and fim is None:
        erros["vencimento_ate"] = "Use dd/mm/aaaa."
    if inicio and fim and inicio > fim:
        erros["vencimento_ate"] = "O fim do intervalo é anterior ao início."
    if filtros["valor"] and parse_valor(filtros["valor"]) is None:
        erros["valor"] = "Use o valor no formato 1.234,56."
    return erros


def query_filtros(filtros: dict, **extra) -> str:
    dados = {chave: valor for chave, valor in filtros.items() if valor}
    dados.update({chave: valor for chave, valor in extra.items() if valor not in ("", None)})
    return urlencode(dados)


def list_lancamentos(conn, natureza: str, filtros: dict):
    clauses = ["l.natureza = %s"]
    params: list = [natureza]
    if filtros.get("numero"):
        clauses.append("l.numero_documento ILIKE %s ESCAPE '\\'")
        params.append(like_param(filtros["numero"]))
    if filtros.get("pessoa"):
        if str(filtros["pessoa"]).isdigit():
            clauses.append("l.pessoa_id = %s")
            params.append(int(filtros["pessoa"]))
        else:
            clauses.append("coalesce(p.nome, '') ILIKE %s ESCAPE '\\'")
            params.append(like_param(filtros["pessoa"]))
    if str(filtros.get("empresa") or "").isdigit():
        clauses.append("l.empresa_id = %s")
        params.append(int(filtros["empresa"]))
    if filtros.get("q"):
        clauses.append(
            "(l.numero_documento ILIKE %s ESCAPE '\\' OR coalesce(p.nome, '') ILIKE %s ESCAPE '\\')"
        )
        like = like_param(filtros["q"])
        params.extend([like, like])
    valor = parse_valor(filtros.get("valor") or "")
    if filtros.get("valor") and valor is not None:
        clauses.append(
            """(
                l.valor_total = %s
                OR EXISTS (
                    SELECT 1 FROM lancamento_parcela lp
                    WHERE lp.lancamento_id = l.id AND lp.valor = %s
                )
                OR EXISTS (
                    SELECT 1 FROM titulo t
                    WHERE t.lancamento_id = l.id AND t.valor = %s
                )
            )"""
        )
        params.extend([valor, valor, valor])
    inicio = parse_data(filtros.get("vencimento_de") or "") if filtros.get("vencimento_de") else None
    fim = parse_data(filtros.get("vencimento_ate") or "") if filtros.get("vencimento_ate") else None
    if inicio and fim and inicio > fim:
        inicio = fim = None
    if inicio or fim:
        def faixa(alias: str) -> tuple[str, list]:
            partes = []
            valores = []
            if inicio:
                partes.append(f"{alias}.vencimento >= %s")
                valores.append(inicio)
            if fim:
                partes.append(f"{alias}.vencimento <= %s")
                valores.append(fim)
            return " AND ".join(partes), valores

        parcela_sql, parcela_valores = faixa("lp")
        titulo_sql, titulo_valores = faixa("t")
        clauses.append(
            f"""(
                EXISTS (
                    SELECT 1 FROM lancamento_parcela lp
                    WHERE lp.lancamento_id = l.id AND {parcela_sql}
                )
                OR EXISTS (
                    SELECT 1 FROM titulo t
                    WHERE t.lancamento_id = l.id AND {titulo_sql}
                )
            )"""
        )
        params.extend(parcela_valores)
        params.extend(titulo_valores)
    return conn.execute(
        f"""
        SELECT l.id, l.numero_documento, l.situacao, l.valor_total, l.qtde_parcelas, p.nome
        FROM lancamento l
        LEFT JOIN pessoa p ON p.id = l.pessoa_id
        WHERE {' AND '.join(clauses)}
        ORDER BY l.id DESC
        """,
        params,
    ).fetchall()


def load_lancamento(conn, item_id: int, natureza: str) -> dict | None:
    row = conn.execute(
        """
        SELECT id, origem, situacao, tipo_documento_id, pessoa_id, numero_documento,
               forma_pagamento_id, condicao_pagamento_id, qtde_parcelas, valor_total,
               data_emissao, observacao, arquivo_nome, plano_conta_id, centro_custo_id,
               empresa_id, created_at
        FROM lancamento
        WHERE id = %s AND natureza = %s
        """,
        (item_id, natureza),
    ).fetchone()
    if row is None:
        return None
    editor = blank_lancamento(natureza)
    editor.update({
        "id": str(row[0]),
        "origem": row[1],
        "situacao": row[2],
        "tipo_documento_id": str(row[3] or ""),
        "pessoa_id": str(row[4] or ""),
        "numero_documento": row[5],
        "forma_pagamento_id": str(row[6] or ""),
        "condicao_pagamento_id": str(row[7] or ""),
        "qtde_parcelas": str(row[8]),
        "valor_total": format_valor(row[9]),
        "data_emissao": format_data(row[10]),
        "observacao": row[11],
        "arquivo_nome": row[12],
        "plano_conta_id": str(row[13] or ""),
        "centro_custo_id": str(row[14] or ""),
        "empresa_id": str(row[15] or ""),
        "criado_em": format_data_hora(row[16]),
        "titulo": "Editar entrada",
    })
    parcelas = conn.execute(
        """
        SELECT numero_parcela, valor, vencimento FROM titulo
        WHERE lancamento_id = %s ORDER BY numero_parcela
        """,
        (item_id,),
    ).fetchall()
    if not parcelas:
        parcelas = conn.execute(
            """
            SELECT numero, valor, vencimento FROM lancamento_parcela
            WHERE lancamento_id = %s ORDER BY numero
            """,
            (item_id,),
        ).fetchall()
    if parcelas:
        editor["parcelas"] = [
            {"numero": item[0], "valor": format_valor(item[1]), "vencimento": format_data(item[2])}
            for item in parcelas
        ]
        editor["qtde_parcelas"] = str(len(editor["parcelas"]))
    return editor


def salvar_lancamento(conn, editor: dict, arquivo: dict | None, gerar: bool) -> int:
    item_id = ui().parse_record_id(editor["id"])
    if editor.get("pessoa_id") == "__nova__":
        novo = garantir_pessoa(
            conn, editor.get("pessoa_documento", ""), editor.get("pessoa_nome", ""), editor["natureza"]
        )
        editor["pessoa_id"] = str(novo or "")
    elif str(editor.get("pessoa_id", "")).isdigit():
        papel_alvo = "fornecedor" if editor["natureza"] == "pagar" else "cliente"
        atual = conn.execute("SELECT papel FROM pessoa WHERE id = %s", (int(editor["pessoa_id"]),)).fetchone()
        if atual and atual[0] not in ("ambos", papel_alvo):
            conn.execute(
                "UPDATE pessoa SET papel = 'ambos', updated_at = now() WHERE id = %s",
                (int(editor["pessoa_id"]),),
            )
    if editor.get("numero_automatico") and not editor["numero_documento"]:
        editor["numero_documento"] = proximo_numero_documento(conn, editor["prefixo_numero"])
    plano_id = ui().parse_record_id(str(editor.get("plano_conta_id") or ""))
    centro_id = ui().parse_record_id(str(editor.get("centro_custo_id") or ""))
    empresa_id = ui().parse_record_id(str(editor.get("empresa_id") or ""))
    valores = (
        editor["natureza"], editor["origem"], "confirmado" if gerar else "rascunho",
        int(editor["tipo_documento_id"] or 0) or None,
        int(editor["pessoa_id"] or 0) or None,
        editor["numero_documento"],
        int(editor["forma_pagamento_id"] or 0) or None,
        int(editor["condicao_pagamento_id"] or 0) or None,
        int(editor["qtde_parcelas"]),
        parse_valor_assinado(editor["valor_total"]) or Decimal("0.00"),
        parse_data(editor["data_emissao"]),
        editor["observacao"],
        plano_id,
        centro_id,
        empresa_id,
    )
    if item_id:
        conn.execute(
            """
            UPDATE lancamento SET
                origem = %s, situacao = %s, tipo_documento_id = %s, pessoa_id = %s,
                numero_documento = %s, forma_pagamento_id = %s, condicao_pagamento_id = %s,
                qtde_parcelas = %s, valor_total = %s, data_emissao = %s, observacao = %s,
                plano_conta_id = %s, centro_custo_id = %s, empresa_id = %s, updated_at = now()
            WHERE id = %s AND natureza = %s
            """,
            (*valores[1:], item_id, editor["natureza"]),
        )
    else:
        item_id = conn.execute(
            """
            INSERT INTO lancamento (
                natureza, origem, situacao, tipo_documento_id, pessoa_id, numero_documento,
                forma_pagamento_id, condicao_pagamento_id, qtde_parcelas, valor_total,
                data_emissao, observacao, plano_conta_id, centro_custo_id, empresa_id
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            valores,
        ).fetchone()[0]
    if arquivo and arquivo.get("data"):
        conn.execute(
            """
            UPDATE lancamento
            SET arquivo_nome = %s, arquivo_tipo = %s, arquivo = %s
            WHERE id = %s
            """,
            (arquivo["filename"][:180], arquivo.get("type") or "", arquivo["data"], item_id),
        )
    travado = titulos_do_lancamento(conn, item_id) > 0
    if not travado:
        conn.execute("DELETE FROM lancamento_parcela WHERE lancamento_id = %s", (item_id,))
        for parcela in editor["parcelas"]:
            conn.execute(
                """
                INSERT INTO lancamento_parcela (lancamento_id, numero, valor, vencimento)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    item_id,
                    parcela["numero"],
                    parse_valor_assinado(str(parcela["valor"])) or Decimal("0.00"),
                    parse_data(parcela["vencimento"]),
                ),
            )
        if gerar:
            for parcela in editor["parcelas"]:
                conn.execute(
                    """
                    INSERT INTO titulo (
                        lancamento_id, natureza, pessoa_id, numero_documento, numero_parcela, valor, vencimento,
                        plano_conta_id, centro_custo_id
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        item_id, editor["natureza"], int(editor["pessoa_id"]), editor["numero_documento"],
                        parcela["numero"], parse_valor_assinado(str(parcela["valor"])), parse_data(parcela["vencimento"]),
                        plano_id, centro_id,
                    ),
                )
    return item_id


def lancamento_page(conn, natureza: str, rows, filtros: dict, aviso: str, erro: str, editor: dict, abrir_entrada: bool = False, sucesso: bool = False) -> bytes:
    app = ui()
    path = PAGAR_PATH if natureza == "pagar" else RECEBER_PATH
    title = "Contas a pagar" if natureza == "pagar" else "Contas a receber"
    pessoa_label = "Fornecedor" if natureza == "pagar" else "Cliente"
    if natureza == "pagar":
        page_lede = (
            "Tela para pesquisar e acompanhar as contas a pagar. "
            "Use os filtros (vencimento, número, valor ou pessoa) e o botão “+ Nova entrada” para cadastrar."
        )
        modal_lede = (
            "O XML ou o PDF preenche fornecedor, número e valor. "
            "A validação das parcelas aparece em uma janela antes de gerar os títulos."
        )
    else:
        page_lede = (
            "Tela para pesquisar e acompanhar as contas a receber. "
            "Use os filtros (vencimento, número, valor ou pessoa) e o botão “+ Nova entrada” para cadastrar."
        )
        modal_lede = (
            "O XML ou o PDF preenche cliente, número e valor. "
            "A validação das parcelas aparece em uma janela antes de gerar os títulos."
        )
    tipos, pessoas, formas, condicoes = carregar_apoio(conn, natureza)
    pessoas = list(pessoas)
    if editor.get("pessoa_id") == "__nova__" and editor.get("pessoa_nome"):
        rotulo = f"{editor['pessoa_nome']} · {format_documento(editor.get('pessoa_documento', ''))}"
        busca = f"{sem_acento(editor['pessoa_nome'])} {only_digits(editor.get('pessoa_documento', ''))}".strip()
        pessoas.insert(0, ("__nova__", rotulo, busca))
    elif editor.get("pessoa_id") and not any(str(item[0]) == str(editor["pessoa_id"]) for item in pessoas):
        rotulo = editor.get("pessoa_rotulo") or "Pessoa da nota"
        pessoas.insert(0, (editor["pessoa_id"], rotulo, sem_acento(rotulo)))
    errors = editor.get("errors") or {}
    editor_id = str(editor.get("id") or "")
    travado = editor_id.isdigit() and titulos_do_lancamento(conn, int(editor_id)) > 0
    origem = editor.get("origem") or "manual"
    radios = []
    for value, label in (("manual", "Manual"), ("xml", "XML"), ("pdf", "PDF")):
        checked = " checked" if origem == value else ""
        radios.append(f'<label><input type="radio" name="origem" value="{value}"{checked}> {label}</label>')
    mostrar_grade = bool(str(editor.get("id") or "")) or bool(editor.get("inconsistencias")) or bool(errors.get("parcelas"))
    parcelas_abertas = bool(errors.get("parcelas"))
    parcelas_html = []
    if mostrar_grade and editor.get("parcelas"):
        total_parcelas = len(editor["parcelas"])
        for parcela in editor["parcelas"]:
            numero = parcela["numero"]
            parcelas_html.append(
                "<tr>"
                f"<td>{numero}/{total_parcelas}</td>"
                f'<td><input form="entrada" name="parcela_valor_{numero}" value="{app.esc(str(parcela["valor"]))}" inputmode="decimal"></td>'
                f'<td><input form="entrada" name="parcela_vencimento_{numero}" value="{app.esc(str(parcela["vencimento"]))}" placeholder="dd/mm/aaaa"></td>'
                "</tr>"
            )
    else:
        parcelas_html.append("<tr><td colspan='3'>Clique em “Gerar parcelas” para montar e validar as parcelas.</td></tr>")
    if editor.get("arquivo_nome") and editor.get("id"):
        arquivo_link = (
            f'<a class="hint" href="{ARQUIVO_PATH}?id={app.esc(str(editor["id"]))}">'
            f'{app.esc(editor["arquivo_nome"])}</a>'
        )
    elif editor.get("arquivo_nome"):
        arquivo_link = f'<span class="hint">{app.esc(editor["arquivo_nome"])}</span>'
    else:
        arquivo_link = ""
    opcoes_tipo = []
    for item_id, nome, descricao in tipos:
        extra = 'data-auto="1"' if prefixo_numero_automatico(nome, descricao) else ""
        rotulo = f"{nome} · {descricao}" if descricao else nome
        opcoes_tipo.append((item_id, rotulo, extra))
    planos = [
        (item_id, f"{codigo} · {nome}", "")
        for item_id, codigo, nome in conn.execute(
            "SELECT id, codigo_reduzido, nome FROM plano_conta ORDER BY codigo_reduzido, id"
        )
    ]
    centros = [
        (item_id, f"{codigo} · {nome}", "")
        for item_id, codigo, nome in conn.execute(
            "SELECT id, codigo_reduzido, nome FROM centro_custo ORDER BY codigo_reduzido, id"
        )
    ]
    empresas = [
        (item_id, nome, "")
        for item_id, nome in conn.execute("SELECT id, nome FROM empresa ORDER BY nome, id")
    ]
    pessoas_filtro = [
        (pid, f"{nome} · {format_documento(doc)}", f"{sem_acento(nome or '')} {only_digits(doc or '')}".strip())
        for pid, nome, doc in conn.execute("SELECT id, nome, documento FROM pessoa ORDER BY nome, id")
    ]
    if travado:
        acoes_entrada = '<span class="hint">Parcelas travadas pelos títulos gerados.</span>'
    else:
        acoes_entrada = '<button type="submit" name="acao" value="gerar" id="btn-gerar-parcelas">Gerar parcelas</button>'
    if travado:
        importar_bloco = f"""
    <section class="entrada-bloco entrada-bloco-wide">
      <h3>Arquivo</h3>
      <p class="hint">Entrada travada pelos títulos gerados: não é possível importar nem reler o arquivo.</p>
      <div class="finance-origem">{arquivo_link}</div>
    </section>"""
    else:
        importar_bloco = f"""
    <section class="entrada-bloco entrada-bloco-wide">
      <h3>Importar arquivo (opcional)</h3>
      <div class="finance-origem">
        {''.join(radios)}
        <label class="file-btn">Escolher XML ou PDF<input type="file" name="arquivo" id="arquivo" accept=".xml,.pdf,application/pdf,text/xml"></label>
        <button type="submit" class="btn-quiet" name="acao" value="ler" id="btn-ler-arquivo" disabled>Ler arquivo</button>
        <span class="hint" id="nome-arquivo"></span>
        {arquivo_link}
      </div>
    </section>"""
    form = f"""
<form id="entrada" class="entrada-form" method="post" action="{path}" enctype="multipart/form-data">
  <input type="hidden" name="id" value="{app.esc(editor.get("id", ""))}">
  <input type="hidden" name="q" value="{app.esc(filtros.get("q", ""))}">
  <input type="hidden" name="vencimento_de" value="{app.esc(filtros.get("vencimento_de", ""))}">
  <input type="hidden" name="vencimento_ate" value="{app.esc(filtros.get("vencimento_ate", ""))}">
  <input type="hidden" name="numero" value="{app.esc(filtros.get("numero", ""))}">
  <input type="hidden" name="valor" value="{app.esc(filtros.get("valor", ""))}">
  <input type="hidden" name="pessoa" value="{app.esc(filtros.get("pessoa", ""))}">
  <input type="hidden" name="empresa" value="{app.esc(filtros.get("empresa", ""))}">
  <input type="hidden" name="pesquisar" value="{app.esc(filtros.get("pesquisar", ""))}">
  <input type="hidden" name="arquivo_nome" value="{app.esc(editor.get("arquivo_nome", ""))}">
  <input type="hidden" name="pessoa_documento" value="{app.esc(editor.get("pessoa_documento", ""))}">
  <input type="hidden" name="pessoa_nome" value="{app.esc(editor.get("pessoa_nome", ""))}">
  <div class="entrada-grid">
    {importar_bloco}
    <section class="entrada-bloco">
      <h3>Documento</h3>
      <div class="entrada-campos">
        <label class="campo-wide">Tipo de documento<select name="tipo_documento_id" id="tipo-documento">{opcoes(opcoes_tipo, editor.get("tipo_documento_id", ""), "Selecione")}</select>{app.field_error(errors, "tipo_documento_id")}</label>
        <label>Número<input name="numero_documento" id="numero-documento" maxlength="40" value="{app.esc(editor.get("numero_documento", ""))}">{app.field_error(errors, "numero_documento")}</label>
        <label>Emissão<input name="data_emissao" id="emissao" placeholder="dd/mm/aaaa" value="{app.esc(editor.get("data_emissao", ""))}" class="mask-data">{app.field_error(errors, "data_emissao")}</label>
        <label class="campo-wide">Valor total<input name="valor_total" id="valor-total" inputmode="decimal" placeholder="0,00" value="{app.esc(format_valor(editor.get("valor_total", "")) or editor.get("valor_total", ""))}" class="mask-valor">{app.field_error(errors, "valor_total")}</label>
      </div>
    </section>
    <section class="entrada-bloco">
      <h3>Empresa e {app.esc(pessoa_label.lower())}</h3>
      <div class="entrada-campos">
        <label class="campo-wide">Empresa do grupo<select name="empresa_id">{opcoes(empresas, editor.get("empresa_id", ""), "Selecione a empresa")}</select>{app.field_error(errors, "empresa_id")}</label>
        <label class="campo-wide">{app.esc(pessoa_label)}{pessoa_combo(pessoas, editor.get("pessoa_id", ""), "Selecione")}{app.field_error(errors, "pessoa_id")}</label>
      </div>
      {'' if empresas else '<p class="hint">Cadastre a empresa em Cadastros › Empresas.</p>'}
    </section>
    <section class="entrada-bloco">
      <h3>Pagamento</h3>
      <div class="entrada-campos">
        <label>Forma<select name="forma_pagamento_id">{opcoes(formas, editor.get("forma_pagamento_id", ""), "Selecione")}</select>{app.field_error(errors, "forma_pagamento_id")}</label>
        <label>Condição<select name="condicao_pagamento_id" id="condicao">{opcoes(condicoes, editor.get("condicao_pagamento_id", ""), "Selecione")}</select>{app.field_error(errors, "condicao_pagamento_id")}</label>
        <label class="campo-wide">Parcelas<input name="qtde_parcelas" id="qtde" inputmode="numeric" value="{app.esc(str(editor.get("qtde_parcelas", "1")))}">{app.field_error(errors, "qtde_parcelas")}</label>
      </div>
    </section>
    <section class="entrada-bloco">
      <h3>Classificação</h3>
      <div class="entrada-campos">
        <label class="campo-wide">Plano de contas<select name="plano_conta_id">{opcoes(planos, editor.get("plano_conta_id", ""), "Selecione")}</select>{app.field_error(errors, "plano_conta_id")}</label>
        <label class="campo-wide">Centro de custo<select name="centro_custo_id">{opcoes(centros, editor.get("centro_custo_id", ""), "Selecione")}</select>{app.field_error(errors, "centro_custo_id")}</label>
      </div>
    </section>
    <section class="entrada-bloco entrada-bloco-duplo">
      <h3>Observação</h3>
      <label class="campo-wide">Até 150 caracteres<input name="observacao" maxlength="150" value="{app.esc(editor.get("observacao", ""))}"></label>
    </section>
  </div>
  <div class="entrada-actions">
    <button type="button" class="btn-quiet" id="cancelar-entrada">Cancelar</button>
    {acoes_entrada}
  </div>
</form>
"""
    busca_erros = erros_da_busca(filtros)
    parcelas_mapa = parcelas_por_lancamento(conn, [item[0] for item in rows])
    body_rows = []
    for item_id, numero, situacao, valor, qtde, nome in rows:
        selecionado = str(item_id) == str(editor.get("id") or "")
        selected = " is-selected" if selecionado else ""
        pill = "Confirmado" if situacao == "confirmado" else "Rascunho"
        href = path + "?" + query_filtros(filtros, acao="editar", id=str(item_id))
        ocultos = "".join(
            f'<input type="hidden" name="{chave}" value="{app.esc(valor_filtro)}">'
            for chave, valor_filtro in filtros.items() if valor_filtro
        )
        parcelas_item = parcelas_mapa.get(item_id, [])
        aberto = selecionado and bool(parcelas_item)
        caret = (
            f'<span class="expander" aria-hidden="true">▶</span>' if parcelas_item else ""
        )
        body_rows.append(
            f'<tr class="conta-row{selected}{" is-open" if aberto else ""}" data-target="parc-{item_id}" '
            f'title="{"Recolher as parcelas" if aberto else "Expandir as parcelas"}">'
            f"<td class='expander-cell'>{caret}</td>"
            f"<td><strong>{app.esc(numero or '—')}</strong></td>"
            f"<td title=\"{app.esc(nome or 'Sem pessoa')}\">{app.esc(nome or 'Sem pessoa')}</td>"
            f"<td class='num'>{app.esc(format_valor(valor))}</td>"
            f"<td class='num'>{qtde}</td>"
            f"<td><span class='pill{' off' if situacao != 'confirmado' else ''}'>{pill}</span></td>"
            f"<td><div class='row-actions'>"
            f'<a href="{app.esc(href)}">Editar</a>'
            f'<form method="post" action="{app.esc(path)}" onsubmit="return confirm(\'Excluir esta entrada e os títulos dela?\')">'
            f'<input type="hidden" name="acao" value="excluir">'
            f'<input type="hidden" name="id" value="{item_id}">{ocultos}'
            f'<button type="submit" class="link-danger">Excluir</button></form></div></td></tr>'
        )
        if parcelas_item:
            body_rows.append(
                f'<tr class="parcela-row" id="parc-{item_id}"'
                + ("" if aberto else " hidden")
                + f"><td colspan='7' class='parcela-cell'>{subtabela_parcelas(parcelas_item, app)}</td></tr>"
            )
    filtro = f"""
<form class="pay-filters" method="get" action="{path}">
  <label>Vencimento de<input name="vencimento_de" placeholder="dd/mm/aaaa" value="{app.esc(filtros.get("vencimento_de", ""))}" class="mask-data">{app.field_error(busca_erros, "vencimento_de")}</label>
  <label>Vencimento até<input name="vencimento_ate" placeholder="dd/mm/aaaa" value="{app.esc(filtros.get("vencimento_ate", ""))}" class="mask-data">{app.field_error(busca_erros, "vencimento_ate")}</label>
  <label>Número<input name="numero" value="{app.esc(filtros.get("numero", ""))}"></label>
  <label>Valor<input name="valor" inputmode="decimal" placeholder="0,00" value="{app.esc(filtros.get("valor", ""))}" class="mask-valor">{app.field_error(busca_erros, "valor")}</label>
  <label>Pessoa{pessoa_combo(pessoas_filtro, filtros.get("pessoa", ""), "Todas", "pessoa")}</label>
  <label>Empresa<select name="empresa">{opcoes(empresas, filtros.get("empresa", ""), "Todas")}</select></label>
  <div class="pay-actions">
    <button type="submit" name="pesquisar" value="1">Pesquisar</button>
    <a class="btn-quiet" href="{path}">Limpar</a>
  </div>
</form>
"""
    vazio_lista = (
        "Nenhuma entrada encontrada."
        if filtros.get("pesquisar") == "1"
        else "Nenhuma conta para mostrar. Pesquise para listar."
    )
    total_valor = sum((row[3] or Decimal("0.00") for row in rows), Decimal("0.00"))
    rotulo_contas = "1 conta" if len(rows) == 1 else f"{len(rows)} contas"
    totalizador = (
        f'<span class="grid-total">{app.esc(rotulo_contas)} · '
        f'Total <b>{app.esc(format_valor(total_valor))}</b></span>'
    )
    table = (
        "<table class='grid contas-grid'><thead><tr><th class='expander-cell'></th><th>Nº</th><th>Pessoa</th><th class='num'>Valor</th><th class='num'>Parcelas</th><th>Situação</th><th>Ações</th></tr></thead><tbody>"
        + ("".join(body_rows) or f"<tr><td colspan='7'>{vazio_lista}</td></tr>")
        + "</tbody></table>"
    )
    dialogo = dialogo_inconsistencia(list(editor.get("inconsistencias") or []), "entrada")
    parcelas_aberto = ' open data-aberto="1"' if parcelas_abertas else ""
    parcelas_dialogo = f"""
<dialog class="modal parcelas-modal" id="parcelas-dialog"{parcelas_aberto}>
  <div class="parcelas-head">
    <h2>Validação das parcelas</h2>
    <p class="hint">Confira valor e vencimento de cada parcela antes de gerar os títulos.</p>
  </div>
  <div class="grid-wrap">
    <table class="grid parcelas-grid">
      <thead><tr><th>Parcela</th><th>Valor</th><th>Vencimento</th></tr></thead>
      <tbody id="parcelas" data-viva="{'1' if mostrar_grade else '0'}">{''.join(parcelas_html)}</tbody>
    </table>
  </div>
  <p class="hint resumo-parcelas" id="parcelas-resumo"></p>
  {app.field_error(errors, "parcelas")}
  <div class="dialog-actions">
    <button type="button" class="btn-quiet" id="recalcular-parcelas">Recalcular</button>
    <button type="button" class="btn-quiet" id="cancelar-parcelas">Cancelar</button>
    <button type="button" id="confirmar-parcelas">Confirmar e gerar títulos</button>
  </div>
</dialog>
"""
    entrada_aberto = ' open data-aberto="1"' if abrir_entrada else ""
    criado_info = (
        f'<p class="hint">Incluído em {app.esc(editor["criado_em"])}.</p>'
        if editor.get("criado_em") else ""
    )
    entrada_dialogo = f"""
<dialog class="modal entrada-modal" id="entrada-dialog"{entrada_aberto}>
  <div class="entrada-head">
    <div>
      <h2>{app.esc(editor["titulo"])}</h2>
      <p class="hint">{app.esc(modal_lede)}</p>
      {criado_info}
    </div>
    <button type="button" class="icon-btn entrada-close" id="fechar-entrada" aria-label="Fechar">✕</button>
  </div>
  {app.flashes_html(aviso, erro)}
  {form}
</dialog>
"""
    sucesso_dialogo = ""
    if sucesso:
        sucesso_dialogo = """
<dialog class="modal sucesso-modal" id="sucesso-dialog" open data-aberto="1">
  <h2>Títulos gerados com sucesso</h2>
  <p>Os títulos foram gerados. Feche esta janela para iniciar uma nova entrada.</p>
  <div class="dialog-actions">
    <button type="button" id="fechar-sucesso">Nova entrada</button>
  </div>
</dialog>
"""
    body = f"""
<div class="finance-desk">
<header class="page-head">
  <p class="eyebrow">FINANCEIRO</p>
  <h1>{app.esc(title)}</h1>
  <p class="lede">{app.esc(page_lede)}</p>
</header>
<section class="panel finance-list">
  <div class="panel-head"><h2>{app.esc(title)}</h2>{totalizador}</div>
  {filtro}
  <div class="grid-wrap">{table}</div>
</section>
</div>
{entrada_dialogo}
{sucesso_dialogo}
{dialogo}
{parcelas_dialogo}
<script>
function dataBR(texto) {{
  const m = /^(\\d{{2}})\\/(\\d{{2}})\\/(\\d{{4}})$/.exec((texto || "").trim());
  if (!m) return null;
  const dia = Number(m[1]), mes = Number(m[2]), ano = Number(m[3]);
  const data = new Date(ano, mes - 1, dia, 12);
  if (data.getFullYear() !== ano || data.getMonth() !== mes - 1 || data.getDate() !== dia) return null;
  return data;
}}
function formatData(data) {{
  return String(data.getDate()).padStart(2, "0") + "/" + String(data.getMonth() + 1).padStart(2, "0") + "/" + data.getFullYear();
}}
function parseValor(texto) {{
  let t = (texto || "").trim().replace("R$", "").replace(/\\s/g, "");
  if (!t) return 0;
  let negativo = false;
  if (t.startsWith("-")) {{ negativo = true; t = t.slice(1); }}
  if (t.includes(",")) t = t.replace(/\\./g, "").replace(",", ".");
  else if (/^\\d{{1,3}}(\\.\\d{{3}})+$/.test(t)) t = t.replace(/\\./g, "");
  const n = Number(t);
  if (!Number.isFinite(n)) return 0;
  return negativo ? -n : n;
}}
function formatValor(cents) {{
  const sinal = cents < 0 ? "-" : "";
  const abs = Math.abs(cents);
  const inteiro = Math.floor(abs / 100);
  const frac = String(abs % 100).padStart(2, "0");
  return sinal + String(inteiro).replace(/\\B(?=(\\d{{3}})+(?!\\d))/g, ".") + "," + frac;
}}
function gerarParcelas() {{
  const qtde = Math.max(1, Math.min(48, Number(document.getElementById("qtde").value || 1)));
  document.getElementById("qtde").value = String(qtde);
  const cents = Math.round(parseValor(document.getElementById("valor-total").value) * 100);
  const base = Math.floor(cents / qtde);
  const resto = cents - base * qtde;
  const option = document.getElementById("condicao").selectedOptions[0];
  let dias = (option && option.dataset.dias ? option.dataset.dias.split(",") : []).map(Number).filter((n) => !Number.isNaN(n));
  if (!dias.length) dias = qtde === 1 ? [0] : Array.from({{length: qtde}}, (_, i) => 30 * (i + 1));
  const inicio = dataBR(document.getElementById("emissao").value) || new Date();
  const alvo = document.getElementById("parcelas");
  alvo.innerHTML = "";
  for (let numero = 1; numero <= qtde; numero += 1) {{
    const extra = numero === qtde ? resto : 0;
    const valor = cents !== 0 ? formatValor(base + extra) : "";
    const dia = dias[numero - 1] === undefined ? 30 * numero : dias[numero - 1];
    const vencimento = formatData(new Date(inicio.getFullYear(), inicio.getMonth(), inicio.getDate() + dia, 12));
    alvo.insertAdjacentHTML("beforeend",
      "<tr><td>" + numero + "/" + qtde + "</td><td><input form=\\"entrada\\" name=\\"parcela_valor_" + numero + "\\" value=\\"" + valor + "\\" inputmode=\\"decimal\\"></td><td><input form=\\"entrada\\" name=\\"parcela_vencimento_" + numero + "\\" value=\\"" + vencimento + "\\" placeholder=\\"dd/mm/aaaa\\"></td></tr>");
  }}
}}
const tipoDoc = document.getElementById("tipo-documento");
const numeroDoc = document.getElementById("numero-documento");
function atualizarNumero() {{
  if (!tipoDoc || !numeroDoc) return;
  const option = tipoDoc.selectedOptions[0];
  numeroDoc.placeholder = option && option.dataset.auto === "1" ? "Automático" : "";
}}
if (tipoDoc) {{
  tipoDoc.addEventListener("change", atualizarNumero);
  atualizarNumero();
}}
document.getElementById("condicao").addEventListener("change", (event) => {{
  const option = event.target.selectedOptions[0];
  if (option && option.dataset.qtde) document.getElementById("qtde").value = option.dataset.qtde;
}});
const arquivoInput = document.getElementById("arquivo");
const btnLerArquivo = document.getElementById("btn-ler-arquivo");
function sincronizarLerArquivo() {{
  if (btnLerArquivo) btnLerArquivo.disabled = !(arquivoInput && arquivoInput.files && arquivoInput.files.length);
}}
if (arquivoInput) {{
  arquivoInput.addEventListener("change", (event) => {{
    const file = event.target.files && event.target.files[0];
    const rotulo = document.getElementById("nome-arquivo");
    if (rotulo) rotulo.textContent = file ? file.name : "";
    if (file) {{
      const nome = file.name.toLowerCase();
      const origem = nome.endsWith(".pdf") ? "pdf" : (nome.endsWith(".xml") ? "xml" : "");
      if (origem) {{
        const radio = document.querySelector('input[name="origem"][value="' + origem + '"]');
        if (radio) radio.checked = true;
      }}
    }}
    sincronizarLerArquivo();
  }});
}}
sincronizarLerArquivo();
function mascararData(input) {{
  let valor = input.value.replace(/\\D/g, "");
  if (valor.length > 8) valor = valor.slice(0, 8);
  if (valor.length <= 2) {{
    input.value = valor;
  }} else if (valor.length <= 4) {{
    input.value = valor.slice(0, 2) + "/" + valor.slice(2);
  }} else {{
    let ano = valor.slice(4);
    if (ano.length === 2) ano = "20" + ano;
    input.value = valor.slice(0, 2) + "/" + valor.slice(2, 4) + "/" + ano;
  }}
}}
function mascararValor(input) {{
  const original = input.value.trim();
  if (!original) {{
    input.value = "";
    return;
  }}
  const neg = original.startsWith("-");
  const corpo = original.replace(/^-/, "");
  if (corpo.includes(",")) {{
    const partes = corpo.split(",");
    const inteiro = partes[0].replace(/\\D/g, "") || "0";
    const decimal = (partes[1] || "").replace(/\\D/g, "").slice(0, 2).padEnd(2, "0");
    input.value = (neg ? "-" : "") + parseInt(inteiro, 10).toLocaleString("pt-BR") + "," + decimal;
  }} else {{
    const inteiro = corpo.replace(/\\D/g, "");
    if (!inteiro) {{ input.value = ""; return; }}
    input.value = (neg ? "-" : "") + parseInt(inteiro, 10).toLocaleString("pt-BR") + ",00";
  }}
}}
document.querySelectorAll(".mask-data").forEach((input) => {{
  input.addEventListener("blur", () => mascararData(input));
}});
document.querySelectorAll(".mask-valor").forEach((input) => {{
  input.addEventListener("blur", () => mascararValor(input));
}});
// Linhas expansíveis: mostra/recolhe as parcelas da conta.
document.querySelectorAll("tr.conta-row").forEach((row) => {{
  row.addEventListener("click", (event) => {{
    if (event.target.closest("a, button, form, input")) return;
    const alvo = document.getElementById(row.dataset.target);
    if (!alvo) return;
    const recolhido = alvo.hasAttribute("hidden");
    if (recolhido) alvo.removeAttribute("hidden");
    else alvo.setAttribute("hidden", "");
    row.classList.toggle("is-open", recolhido);
  }});
}});
// Popup de validação das parcelas: abre antes de gerar os títulos.
const formEntrada = document.getElementById("entrada");
const dialogoParcelas = document.getElementById("parcelas-dialog");
const btnGerarParcelas = document.getElementById("btn-gerar-parcelas");
let parcelasValidadas = false;
function inputsParcelas() {{
  return Array.from(document.querySelectorAll("#parcelas input[name^=parcela_valor_]"));
}}
function vencimentoDaLinha(input) {{
  const linha = input.closest("tr");
  return linha ? linha.querySelector("input[name^=parcela_vencimento_]") : null;
}}
function aplicarMascarasParcelas() {{
  document.querySelectorAll("#parcelas input[name^=parcela_vencimento_]").forEach((inp) => {{
    if (inp.dataset.mask === "1") return;
    inp.dataset.mask = "1";
    inp.addEventListener("blur", () => mascararData(inp));
  }});
  document.querySelectorAll("#parcelas input[name^=parcela_valor_]").forEach((inp) => {{
    if (inp.dataset.mask === "1") return;
    inp.dataset.mask = "1";
    inp.addEventListener("blur", () => mascararValor(inp));
  }});
}}
function resumoParcelas() {{
  const alvo = document.getElementById("parcelas-resumo");
  if (!alvo) return;
  const linhas = inputsParcelas();
  let soma = 0;
  linhas.forEach((inp) => {{ soma += parseValor(inp.value); }});
  const total = parseValor(document.getElementById("valor-total").value);
  alvo.textContent = linhas.length + (linhas.length === 1 ? " parcela" : " parcelas") +
    " · soma " + formatValor(Math.round(soma * 100)) + " / total " + formatValor(Math.round(total * 100));
  alvo.classList.toggle("error", linhas.length > 0 && Math.abs(soma - total) > 0.005);
}}
function abrirValidacaoParcelas() {{
  if (!inputsParcelas().length) gerarParcelas();
  aplicarMascarasParcelas();
  resumoParcelas();
  if (dialogoParcelas && !dialogoParcelas.open) {{
    try {{ dialogoParcelas.showModal(); }} catch (erro) {{ dialogoParcelas.setAttribute("open", ""); }}
  }}
}}
function confirmarParcelas() {{
  const linhas = inputsParcelas();
  if (!linhas.length) {{ alert("Gere as parcelas antes de confirmar."); return; }}
  let soma = 0;
  let faltando = false;
  linhas.forEach((inp) => {{
    const venc = vencimentoDaLinha(inp);
    if (!inp.value.trim() || !venc || !venc.value.trim()) faltando = true;
    soma += parseValor(inp.value);
  }});
  const total = parseValor(document.getElementById("valor-total").value);
  if (faltando) {{ alert("Informe valor e vencimento em todas as parcelas."); return; }}
  if (Math.abs(soma - total) > 0.005) {{
    alert("A soma das parcelas (" + formatValor(Math.round(soma * 100)) + ") precisa ser igual ao valor total (" + formatValor(Math.round(total * 100)) + ").");
    return;
  }}
  parcelasValidadas = true;
  if (dialogoParcelas) dialogoParcelas.close();
  if (btnGerarParcelas) {{
    if (typeof formEntrada.requestSubmit === "function") formEntrada.requestSubmit(btnGerarParcelas);
    else btnGerarParcelas.click();
  }}
}}
if (dialogoParcelas) {{
  const btnRecalcular = document.getElementById("recalcular-parcelas");
  const btnCancelar = document.getElementById("cancelar-parcelas");
  const btnConfirmar = document.getElementById("confirmar-parcelas");
  if (btnRecalcular) btnRecalcular.addEventListener("click", () => {{ gerarParcelas(); aplicarMascarasParcelas(); resumoParcelas(); }});
  if (btnCancelar) btnCancelar.addEventListener("click", () => dialogoParcelas.close());
  if (btnConfirmar) btnConfirmar.addEventListener("click", confirmarParcelas);
  const grade = document.getElementById("parcelas");
  if (grade) {{
    grade.addEventListener("input", resumoParcelas);
    grade.addEventListener("change", resumoParcelas);
  }}
  aplicarMascarasParcelas();
  resumoParcelas();
  if (dialogoParcelas.dataset.aberto === "1") {{
    try {{ if (dialogoParcelas.open) dialogoParcelas.close(); dialogoParcelas.showModal(); }} catch (erro) {{}}
  }}
}}
formEntrada.addEventListener("submit", (event) => {{
  const acao = event.submitter ? event.submitter.value : "";
  if (acao !== "gerar") return;
  if (parcelasValidadas) {{ parcelasValidadas = false; return; }}
  event.preventDefault();
  abrirValidacaoParcelas();
}});
// Confirmação de dados fora do usual (retorno do servidor).
const dialogoGravar = document.getElementById("confirma-gravar");
if (dialogoGravar && dialogoGravar.dataset.aberto === "1") {{
  try {{ if (dialogoGravar.open) dialogoGravar.close(); dialogoGravar.showModal(); }} catch (erro) {{}}
}}
formEntrada.addEventListener("input", () => {{
  const campo = formEntrada.querySelector("[name=confirmar_inconsistencia]");
  if (campo) campo.value = "";
}});
// Janela de entrada: abre no "+ Nova entrada" e ao editar; fecha no Cancelar/✕.
const dialogEntrada = document.getElementById("entrada-dialog");
function abrirEntrada() {{
  if (!dialogEntrada || dialogEntrada.open) return;
  try {{ dialogEntrada.showModal(); }} catch (erro) {{ dialogEntrada.setAttribute("open", ""); }}
}}
function fecharEntrada() {{
  if (dialogEntrada && dialogEntrada.open) {{
    try {{ dialogEntrada.close(); }} catch (erro) {{ dialogEntrada.removeAttribute("open"); }}
  }}
  const url = new URL(window.location.href);
  if (url.searchParams.has("acao") || url.searchParams.has("id")) {{
    url.searchParams.delete("acao");
    url.searchParams.delete("id");
    history.replaceState(null, "", url.pathname + (url.search ? url.search : ""));
  }}
}}
if (dialogEntrada) {{
  const btnFechar = document.getElementById("fechar-entrada");
  const btnCancelar = document.getElementById("cancelar-entrada");
  if (btnFechar) btnFechar.addEventListener("click", fecharEntrada);
  if (btnCancelar) btnCancelar.addEventListener("click", fecharEntrada);
  dialogEntrada.addEventListener("cancel", (event) => {{ event.preventDefault(); fecharEntrada(); }});
  if (dialogEntrada.dataset.aberto === "1") {{
    try {{ if (dialogEntrada.open) dialogEntrada.close(); dialogEntrada.showModal(); }} catch (erro) {{}}
  }}
  const btnNova = document.getElementById("btn-nova-entrada");
  if (btnNova) btnNova.addEventListener("click", (event) => {{
    const campoId = formEntrada.querySelector("[name=id]");
    if (campoId && !campoId.value) {{ event.preventDefault(); abrirEntrada(); }}
  }});
}}
// Popup de sucesso: apos gerar os titulos, fecha e volta para a nova entrada (zerada).
const dialogoSucesso = document.getElementById("sucesso-dialog");
function fecharSucesso() {{
  if (dialogoSucesso && dialogoSucesso.open) {{
    try {{ dialogoSucesso.close(); }} catch (erro) {{ dialogoSucesso.removeAttribute("open"); }}
  }}
  const url = new URL(window.location.href);
  if (url.searchParams.has("sucesso")) {{
    url.searchParams.delete("sucesso");
    history.replaceState(null, "", url.pathname + (url.search ? url.search : ""));
  }}
}}
if (dialogoSucesso) {{
  const btnSucesso = document.getElementById("fechar-sucesso");
  if (btnSucesso) btnSucesso.addEventListener("click", fecharSucesso);
  dialogoSucesso.addEventListener("cancel", (event) => {{ event.preventDefault(); fecharSucesso(); }});
  if (dialogoSucesso.dataset.aberto === "1") {{
    try {{ if (dialogoSucesso.open) dialogoSucesso.close(); dialogoSucesso.showModal(); }} catch (erro) {{}}
  }}
}}
// Busca de pessoa: combobox com filtro por nome ou CNPJ/CPF.
{COMBO_JS}
</script>
"""
    return app.page(
        title, body, logged=True, current=path,
        action={"href": path + "?" + query_filtros(filtros, acao="incluir"), "label": "+ Nova entrada", "id": "btn-nova-entrada"},
    )


def handle_lancamento_get(handler, natureza: str) -> None:
    app = ui()
    params = handler.query()
    filtros = filtros_da_busca(params)
    path = PAGAR_PATH if natureza == "pagar" else RECEBER_PATH
    aviso = {
        "incluido": "Títulos gerados.",
        "alterado": "Entrada atualizada e títulos gerados de novo.",
        "lido": "Arquivo lido. Confira as parcelas antes de gerar os títulos.",
        "rascunho": "Rascunho salvo. Ajuste as parcelas e gere os títulos quando estiver certo.",
        "excluido": "Entrada excluída.",
    }.get(params.get("aviso", ""), "")
    erro = {"ausente": "Registro não encontrado."}.get(params.get("erro", ""), "")
    editor = blank_lancamento(natureza)
    abrir_entrada = params.get("acao") == "incluir"
    sucesso = params.get("sucesso") == "1"
    with app.connect() as conn:
        if params.get("acao") == "editar":
            item_id = app.parse_record_id(params.get("id", ""))
            loaded = load_lancamento(conn, item_id, natureza) if item_id else None
            if loaded is None:
                erro = "Registro não encontrado."
            else:
                editor = loaded
                abrir_entrada = True
        rows = lancamentos_visiveis(conn, natureza, filtros)
        payload = lancamento_page(conn, natureza, rows, filtros, aviso, erro, editor, abrir_entrada, sucesso)
    handler.send_html(200, payload)


def arquivo_do_pedido(handler) -> dict | None:
    arquivo = getattr(handler, "uploads", {}).get("arquivo")
    if not arquivo or not arquivo.get("filename") or not arquivo.get("data"):
        return None
    nome = arquivo["filename"].lower()
    if not nome.endswith((".xml", ".pdf")):
        return {"erro": "Envie um arquivo XML ou PDF."}
    return arquivo


def handle_lancamento_post(handler, form: dict, natureza: str) -> None:
    app = ui()
    path = PAGAR_PATH if natureza == "pagar" else RECEBER_PATH
    filtros = filtros_da_busca(form)
    if form.get("acao") == "excluir":
        item_id = app.parse_record_id(form.get("id", ""))
        if item_id is None:
            handler.redirect(path + "?" + query_filtros(filtros))
            return
        with app.connect() as conn:
            deleted = conn.execute(
                "DELETE FROM lancamento WHERE id = %s AND natureza = %s", (item_id, natureza)
            ).rowcount
            conn.commit()
        aviso_excluir = "excluido" if deleted else ""
        erro_excluir = "" if deleted else "ausente"
        handler.redirect(path + "?" + query_filtros(filtros, aviso=aviso_excluir, erro=erro_excluir))
        return
    editor = lancamento_from_form(form, natureza)
    arquivo = arquivo_do_pedido(handler)
    aviso_xml = ""
    if isinstance(arquivo, dict) and arquivo.get("erro"):
        editor["errors"] = {"parcelas": arquivo["erro"]}
        arquivo = None
    elif arquivo:
        editor["arquivo_nome"] = arquivo["filename"]
        with app.connect() as conn:
            aviso_xml = aplicar_arquivo(editor, arquivo["data"], arquivo["filename"], conn, natureza)
    erros_arquivo = editor["errors"]
    confirmado = str(form.get("confirmar_inconsistencia") or "") == "1"
    gerar = form.get("acao") == "gerar" or confirmado
    with app.connect() as conn:
        preparar_numero_automatico(conn, editor)
        if gerar and parcelas_sem_dados(editor["parcelas"]):
            editor["parcelas"] = sugerir_parcelas(editor, nome_condicao(conn, editor))
            if editor["parcelas"]:
                editor["qtde_parcelas"] = str(len(editor["parcelas"]))
        if gerar:
            editor["errors"] = {**erros_arquivo, **validate_lancamento(editor), **conferir_referencias(conn, editor)}
            if not editor["errors"]:
                avisos = inconsistencias_lancamento(editor)
                if avisos and not confirmado:
                    editor["inconsistencias"] = avisos
    if not gerar:
        editor["errors"] = dict(erros_arquivo)
        if (
            not editor["numero_documento"]
            and not editor.get("numero_automatico")
            and not arquivo
            and not erros_arquivo
        ):
            editor["errors"]["numero_documento"] = "Envie um XML ou PDF, ou informe o documento."
    if editor["errors"] or editor.get("inconsistencias") or (aviso_xml and gerar and not editor["pessoa_id"]):
        if aviso_xml and not editor["pessoa_id"]:
            editor["errors"]["pessoa_id"] = aviso_xml
        with app.connect() as conn:
            rows = lancamentos_visiveis(conn, natureza, filtros)
            payload = lancamento_page(conn, natureza, rows, filtros, "", aviso_xml, editor, True)
        handler.send_html(400, payload)
        return
    if not gerar and not editor["parcelas"]:
        editor["parcelas"] = sugerir_parcelas(editor, "")
    if not str(editor["qtde_parcelas"]).isdigit() or not 1 <= int(editor["qtde_parcelas"]) <= 48:
        editor["qtde_parcelas"] = str(max(1, min(48, len(editor["parcelas"]) or 1)))
    try:
        with app.connect() as conn:
            existed = bool(app.parse_record_id(editor["id"]))
            item_id = salvar_lancamento(conn, editor, arquivo if isinstance(arquivo, dict) else None, gerar)
            conn.commit()
    except (psycopg.Error, ValueError):
        editor["errors"] = {
            "tipo_documento_id": (
                "Não foi possível gravar. Confira tipo, fornecedor, forma, condição, plano de contas e centro de custo."
                if natureza == "pagar"
                else "Não foi possível gravar. Confira tipo, cliente, forma, condição, plano de contas e centro de custo."
            )
        }
        with app.connect() as conn:
            rows = lancamentos_visiveis(conn, natureza, filtros)
            payload = lancamento_page(conn, natureza, rows, filtros, "", "", editor, True)
        handler.send_html(400, payload)
        return
    if gerar:
        handler.redirect(path + "?" + query_filtros(filtros, acao="incluir", sucesso="1"))
        return
    aviso = "lido" if arquivo else "rascunho"
    extra = {"acao": "editar", "id": item_id, "aviso": aviso}
    handler.redirect(path + "?" + query_filtros(filtros, **extra))


TITULOS_SQL = """
SELECT t.id, t.natureza, p.nome, t.numero_documento, t.numero_parcela,
       COUNT(*) OVER (PARTITION BY t.lancamento_id),
       t.valor, t.vencimento, t.status, t.data_baixa, fp.descricao, t.conta, t.valor_baixado
FROM titulo t
LEFT JOIN pessoa p ON p.id = t.pessoa_id
LEFT JOIN forma_pagamento fp ON fp.id = t.forma_pagamento_id
LEFT JOIN lancamento l ON l.id = t.lancamento_id
"""


STATUS_TITULO_ROTULO = {"aberto": "Aberto", "parcial": "Parcial", "baixado": "Baixado"}


def saldo_do_titulo(valor, valor_baixado) -> Decimal:
    saldo = (valor or Decimal("0.00")) - (valor_baixado or Decimal("0.00"))
    return saldo if saldo > Decimal("0.00") else Decimal("0.00")


def recalcular_titulo(conn, titulo_id: int) -> None:
    row = conn.execute("SELECT valor FROM titulo WHERE id = %s", (titulo_id,)).fetchone()
    if row is None:
        return
    valor = row[0] or Decimal("0.00")
    baixado = conn.execute(
        """
        SELECT COALESCE(SUM(CASE WHEN tipo = 'baixa' THEN valor ELSE -valor END), 0)
        FROM titulo_baixa WHERE titulo_id = %s
        """,
        (titulo_id,),
    ).fetchone()[0] or Decimal("0.00")
    if baixado < Decimal("0.00"):
        baixado = Decimal("0.00")
    if baixado <= Decimal("0.00"):
        status = "aberto"
    elif baixado < valor:
        status = "parcial"
    else:
        status = "baixado"
    conn.execute(
        "UPDATE titulo SET valor_baixado = %s, status = %s WHERE id = %s",
        (baixado, status, titulo_id),
    )


def registrar_baixa(conn, titulo_id: int, valor: Decimal, data, forma_id, conta_id, conta_rotulo: str,
                    usuario: str, observacao: str = "") -> None:
    conn.execute(
        """
        INSERT INTO titulo_baixa (
            titulo_id, tipo, valor, data, forma_pagamento_id, conta_id, conta, usuario, observacao
        ) VALUES (%s, 'baixa', %s, %s, %s, %s, %s, %s, %s)
        """,
        (titulo_id, valor, data, forma_id, conta_id, conta_rotulo, usuario, observacao),
    )
    conn.execute(
        """
        UPDATE titulo
        SET data_baixa = %s, forma_pagamento_id = %s, conta = %s, conta_id = %s
        WHERE id = %s
        """,
        (data, forma_id, conta_rotulo, conta_id, titulo_id),
    )
    recalcular_titulo(conn, titulo_id)


def estornar_titulo(conn, titulo_id: int, usuario: str) -> bool:
    row = conn.execute("SELECT valor_baixado FROM titulo WHERE id = %s", (titulo_id,)).fetchone()
    if row is None or (row[0] or Decimal("0.00")) <= Decimal("0.00"):
        return False
    conn.execute(
        """
        INSERT INTO titulo_baixa (titulo_id, tipo, valor, data, usuario, observacao)
        VALUES (%s, 'estorno', %s, %s, %s, %s)
        """,
        (titulo_id, row[0], hoje_sp(), usuario, "Estorno de baixa"),
    )
    conn.execute(
        """
        UPDATE titulo
        SET data_baixa = NULL, forma_pagamento_id = NULL, conta = '', conta_id = NULL
        WHERE id = %s
        """,
        (titulo_id,),
    )
    recalcular_titulo(conn, titulo_id)
    return True


def parcelas_da_conta(conn, lancamento_id: int):
    return conn.execute(
        """
        SELECT lp.numero, lp.valor, lp.vencimento, t.id, t.status, t.valor_baixado
        FROM lancamento_parcela lp
        LEFT JOIN titulo t
          ON t.lancamento_id = lp.lancamento_id AND t.numero_parcela = lp.numero
        WHERE lp.lancamento_id = %s
        ORDER BY lp.numero
        """,
        (lancamento_id,),
    ).fetchall()


def parcelas_por_lancamento(conn, ids) -> dict:
    ids = [item for item in ids if item]
    if not ids:
        return {}
    rows = conn.execute(
        """
        SELECT lp.lancamento_id, lp.numero, lp.valor, lp.vencimento, t.id, t.status, t.valor_baixado
        FROM lancamento_parcela lp
        LEFT JOIN titulo t
          ON t.lancamento_id = lp.lancamento_id AND t.numero_parcela = lp.numero
        WHERE lp.lancamento_id = ANY(%s)
        ORDER BY lp.lancamento_id, lp.numero
        """,
        (ids,),
    ).fetchall()
    mapa: dict[int, list] = {}
    for lancamento_id, *campos in rows:
        mapa.setdefault(lancamento_id, []).append(tuple(campos))
    return mapa


def subtabela_parcelas(parcelas, app) -> str:
    total = len(parcelas)
    pill = {"aberto": "off", "parcial": "warn", "baixado": ""}
    linhas = []
    for numero, valor, vencimento, titulo_id, status_t, valor_baixado in parcelas:
        if titulo_id:
            titulo_cel = f"<strong>#{titulo_id}</strong>"
            status_cel = (
                f"<span class='pill {pill.get(status_t or '', '')}'>"
                f"{app.esc(STATUS_TITULO_ROTULO.get(status_t or '', status_t or ''))}</span>"
            )
            if status_t in ("parcial", "baixado") and (valor_baixado or 0) > 0:
                status_cel += f" <span class='hint'>baixado {app.esc(format_valor(valor_baixado))}</span>"
        else:
            titulo_cel = "<span class='hint'>—</span>"
            status_cel = "<span class='hint'>—</span>"
        linhas.append(
            "<tr>"
            f"<td>{numero}/{total}</td>"
            f"<td class='num'>{app.esc(format_valor(valor))}</td>"
            f"<td>{app.esc(format_data(vencimento))}</td>"
            f"<td>{titulo_cel}</td>"
            f"<td>{status_cel}</td>"
            "</tr>"
        )
    return (
        "<table class='parcelas-sub'>"
        "<thead><tr><th>Parcela</th><th class='num'>Valor</th><th>Vencimento</th><th>Título</th><th>Status</th></tr></thead>"
        f"<tbody>{''.join(linhas)}</tbody></table>"
    )


def titulos_do_lancamento(conn, lancamento_id: int) -> int:
    return conn.execute(
        "SELECT count(*) FROM titulo WHERE lancamento_id = %s", (lancamento_id,)
    ).fetchone()[0]


def hoje_br() -> str:
    return format_data(hoje_sp())


def ids_marcados(form: dict) -> list[int]:
    app = ui()
    somente = str(form.get("somente", "") or "").strip()
    bruto = [somente] if somente else form.get("ids", "")
    if isinstance(bruto, str):
        bruto = [bruto] if bruto else []
    ids = []
    for item in bruto:
        parsed = app.parse_record_id(str(item))
        if parsed and parsed not in ids:
            ids.append(parsed)
    return ids[:200]


def filtros_dos_titulos(source: dict) -> dict:
    situacao = (source.get("situacao") or "").strip()
    empresa = (source.get("empresa") or "").strip()[:20]
    return {
        "vencimento_de": (source.get("vencimento_de") or "").strip()[:10],
        "vencimento_ate": (source.get("vencimento_ate") or "").strip()[:10],
        "natureza": (source.get("natureza") or "").strip(),
        "pessoa": (source.get("pessoa") or "").strip()[:80],
        "valor": (source.get("valor") or "").strip()[:20],
        "empresa": empresa if empresa.isdigit() else "",
        "situacao": situacao if situacao in ("aberto", "parcial", "baixado") else "",
    }


def criterios_dos_titulos(filtros: dict) -> bool:
    return any(
        filtros.get(chave)
        for chave in ("vencimento_de", "vencimento_ate", "natureza", "pessoa", "valor", "empresa", "situacao")
    )


def erros_dos_titulos(filtros: dict, *, exigido: bool = False) -> dict[str, str]:
    erros: dict[str, str] = {}
    inicio = parse_data(filtros["vencimento_de"]) if filtros["vencimento_de"] else None
    fim = parse_data(filtros["vencimento_ate"]) if filtros["vencimento_ate"] else None
    if filtros["vencimento_de"] and inicio is None:
        erros["vencimento_de"] = "Use dd/mm/aaaa."
    if filtros["vencimento_ate"] and fim is None:
        erros["vencimento_ate"] = "Use dd/mm/aaaa."
    if inicio and fim and inicio > fim:
        erros["vencimento_ate"] = "O fim do intervalo é anterior ao início."
    if filtros["natureza"] not in ("", "pagar", "receber"):
        erros["natureza"] = "Escolha pagar ou receber."
    if filtros["valor"] and parse_valor(filtros["valor"]) is None:
        erros["valor"] = "Use o valor no formato 1.234,56."
    if exigido and not criterios_dos_titulos(filtros):
        erros["busca"] = "Informe ao menos um item para pesquisar."
    return erros


def pesquisa_de_titulos(source: dict) -> tuple[dict, dict[str, str], bool]:
    filtros = filtros_dos_titulos(source)
    pesquisou = str(source.get("pesquisar") or "") == "1" or criterios_dos_titulos(filtros)
    return filtros, erros_dos_titulos(filtros, exigido=pesquisou), pesquisou


def listar_titulos(conn, filtros: dict):
    if erros_dos_titulos(filtros, exigido=True):
        return []
    clauses = []
    params: list = []
    inicio = parse_data(filtros["vencimento_de"]) if filtros["vencimento_de"] else None
    fim = parse_data(filtros["vencimento_ate"]) if filtros["vencimento_ate"] else None
    if inicio:
        clauses.append("t.vencimento >= %s")
        params.append(inicio)
    if fim:
        clauses.append("t.vencimento <= %s")
        params.append(fim)
    if filtros["natureza"] in ("pagar", "receber"):
        clauses.append("t.natureza = %s")
        params.append(filtros["natureza"])
    if filtros["pessoa"]:
        if str(filtros["pessoa"]).isdigit():
            clauses.append("t.pessoa_id = %s")
            params.append(int(filtros["pessoa"]))
        else:
            clauses.append("coalesce(p.nome, '') ILIKE %s ESCAPE '\\'")
            params.append(like_param(filtros["pessoa"]))
    if str(filtros.get("empresa") or "").isdigit():
        clauses.append("l.empresa_id = %s")
        params.append(int(filtros["empresa"]))
    valor = parse_valor(filtros["valor"])
    if valor is not None:
        clauses.append("t.valor = %s")
        params.append(valor)
    if filtros.get("situacao") in ("aberto", "parcial", "baixado"):
        clauses.append("t.status = %s")
        params.append(filtros["situacao"])
    if not clauses:
        return []
    return conn.execute(
        TITULOS_SQL + " WHERE " + " AND ".join(clauses) + " ORDER BY t.vencimento, t.id",
        params,
    ).fetchall()


def titulos_page(conn, rows, filtros: dict, erros: dict, aviso: str, erro: str, baixa: dict, pesquisou: bool) -> bytes:
    app = ui()
    errors = baixa.get("errors") or {}
    marcados = set(baixa.get("ids") or [])
    formas = conn.execute("SELECT id, descricao, '' FROM forma_pagamento ORDER BY descricao").fetchall()
    contas = app.contas_para_baixa(conn)
    empresas = [
        (item_id, nome, "")
        for item_id, nome in conn.execute("SELECT id, nome FROM empresa ORDER BY nome, id")
    ]
    pessoas_filtro = [
        (pid, f"{nome} · {format_documento(doc)}", f"{sem_acento(nome or '')} {only_digits(doc or '')}".strip())
        for pid, nome, doc in conn.execute("SELECT id, nome, documento FROM pessoa ORDER BY nome, id")
    ]
    data_valor = baixa.get("data") or hoje_br()
    ocultos = "".join(
        f'<input type="hidden" name="{chave}" value="{app.esc(filtros.get(chave, ""))}">'
        for chave in ("vencimento_de", "vencimento_ate", "natureza", "pessoa", "valor", "empresa", "situacao")
    )
    if pesquisou:
        ocultos += '<input type="hidden" name="pesquisar" value="1">'
    abertos = 0
    body_rows = []
    for item_id, natureza, nome, numero, parcela, total, valor, vencimento, status, data_baixa, forma, conta, valor_baixado in rows:
        valor = valor or Decimal("0.00")
        valor_baixado = valor_baixado or Decimal("0.00")
        saldo = saldo_do_titulo(valor, valor_baixado)
        em_aberto = status in ("aberto", "parcial")
        if em_aberto:
            abertos += 1
        checked = " checked" if item_id in marcados else ""
        marca = (
            f'<input type="checkbox" form="baixa" name="ids" value="{item_id}"{checked} aria-label="Selecionar título">'
            if em_aberto else ""
        )
        pill = {"aberto": "off", "parcial": "warn", "baixado": ""}.get(status, "")
        detalhe = f"<span class='pill {pill}'>{app.esc(STATUS_TITULO_ROTULO.get(status, status))}</span>"
        if status != "aberto":
            extra = " · ".join(
                part for part in (format_data(data_baixa), forma or "", conta or "") if part
            )
            if extra:
                detalhe += f"<br><span class='hint'>{app.esc(extra)}</span>"
        acoes = []
        if em_aberto:
            acoes.append(
                f'<button type="button" class="link-baixa" data-titulo="{item_id}" '
                f'data-saldo="{app.esc(format_valor(saldo))}" data-pessoa="{app.esc(nome or "")}" '
                f'data-parcela="{parcela}/{total}">Baixar</button>'
            )
        if status in ("parcial", "baixado") and valor_baixado > 0:
            acoes.append(
                f'<form method="post" action="{TITULOS_PATH}" onsubmit="return confirm(\'Estornar a baixa deste título?\')">'
                f'<input type="hidden" name="acao" value="estornar">'
                f'<input type="hidden" name="titulo_id" value="{item_id}">{ocultos}</form>'
            )
        saldo_html = app.esc(format_valor(saldo))
        if valor_baixado > 0 and status != "baixado":
            saldo_html += f"<br><span class='hint'>baixado {app.esc(format_valor(valor_baixado))}</span>"
        body_rows.append(
            "<tr>"
            f"<td>{marca}</td>"
            f"<td>{'Pagar' if natureza == 'pagar' else 'Receber'}</td>"
            f"<td><strong>{app.esc(nome or '—')}</strong><br><span class='hint'>{app.esc(numero)}</span></td>"
            f"<td>{parcela}/{total}</td><td class='num'>{app.esc(format_valor(valor))}</td>"
            f"<td class='num'>{saldo_html}</td>"
            f"<td>{app.esc(format_data(vencimento))}</td><td>{detalhe}</td>"
            f"<td class='row-actions-cell'><div class='row-actions'>{''.join(acoes)}</div></td></tr>"
        )
    marcar = '<input type="checkbox" id="marcar-titulos" aria-label="Selecionar títulos em aberto">' if abertos else ""
    if not pesquisou:
        vazio = "Informe um filtro e pesquise."
    elif erros:
        vazio = "Ajuste a pesquisa para ver os títulos."
    else:
        vazio = "Nenhum título encontrado."
    table = (
        "<table class='grid'><thead><tr>"
        f"<th>{marcar}</th><th>Natureza</th><th>Pessoa</th><th>Parcela</th><th class='num'>Valor</th>"
        "<th class='num'>Saldo</th><th>Vencimento</th><th>Status</th><th></th></tr></thead><tbody>"
        + ("".join(body_rows) or f"<tr><td colspan='9'>{vazio}</td></tr>")
        + "</tbody></table>"
    )
    total_titulos = len(rows)
    total_valor = sum((row[6] or Decimal("0.00") for row in rows), Decimal("0.00"))
    rotulo_titulos = "1 título" if total_titulos == 1 else f"{total_titulos} títulos"
    totalizador = (
        f'<span class="grid-total">{app.esc(rotulo_titulos)} · '
        f'Total <b>{app.esc(format_valor(total_valor))}</b></span>'
    )
    natureza = filtros.get("natureza", "")
    opcoes_natureza = (
        f'<option value=""{"" if natureza else " selected"}>Selecione</option>'
        f'<option value="pagar"{" selected" if natureza == "pagar" else ""}>Pagar</option>'
        f'<option value="receber"{" selected" if natureza == "receber" else ""}>Receber</option>'
    )
    situacao = filtros.get("situacao", "")
    opcoes_situacao = f'<option value=""{"" if situacao else " selected"}>Todos</option>' + "".join(
        f'<option value="{valor}"{" selected" if situacao == valor else ""}>{rotulo}</option>'
        for valor, rotulo in (("aberto", "Aberto"), ("parcial", "Parcial"), ("baixado", "Baixado"))
    )
    aviso_busca = (
        f'<p class="error busca-erro">{app.esc(erros["busca"])}</p>' if erros.get("busca") else ""
    )
    situacao = filtros.get("situacao", "")
    if situacao == "aberto":
        recorte = '<p class="hint">A lista está restrita aos títulos em aberto.</p>'
    elif situacao == "parcial":
        recorte = '<p class="hint">A lista está restrita aos títulos com baixa parcial.</p>'
    elif situacao == "baixado":
        recorte = '<p class="hint">A lista está restrita aos títulos baixados.</p>'
    else:
        recorte = ""
    baixa_aberto = ' open data-aberto="1"' if baixa.get("abrir") else ""
    dialogo_baixa = f"""
<dialog class="modal baixa-modal" id="baixa-dialog"{baixa_aberto}>
  <form id="baixa-dialogo" method="post" action="{TITULOS_PATH}">
    <input type="hidden" name="acao" value="baixar">
    <input type="hidden" name="titulo_id" id="baixa-titulo" value="{app.esc(baixa.get('titulo_id', ''))}">
    {ocultos}
    <h2>Baixa do título</h2>
    <p class="hint" id="baixa-info"></p>
    <div class="baixa-fields">
      <label>Data da baixa<input name="data_baixa" placeholder="dd/mm/aaaa" value="{app.esc(data_valor)}" class="mask-data">{app.field_error(errors, "data_baixa")}</label>
      <label>Valor<input name="valor_baixa" id="baixa-valor" inputmode="decimal" placeholder="0,00" class="mask-valor" value="{app.esc(baixa.get('valor', ''))}">{app.field_error(errors, "valor")}</label>
      <label>Forma<select name="forma_pagamento_id">{opcoes(formas, baixa.get("forma", ""), "Selecione")}</select>{app.field_error(errors, "forma_pagamento_id")}</label>
      <label>Conta<select name="conta_id">{opcoes(contas, baixa.get("conta_id", ""), "Selecione")}</select>{app.field_error(errors, "conta_id")}</label>
    </div>
    <div class="dialog-actions">
      <button type="button" class="btn-quiet" id="baixa-cancelar">Cancelar</button>
      <button type="submit">Confirmar baixa</button>
    </div>
  </form>
</dialog>
"""
    body = f"""
<header class="page-head">
  <p class="eyebrow">FINANCEIRO</p>
  <h1>Títulos</h1>
  <p class="lede">Pesquise por vencimento, natureza, pessoa ou valor. Baixe um título (total ou parcial) e estorne a baixa quando precisar.</p>
</header>
{app.flashes_html(aviso, erro)}
<section class="panel">
  <form class="title-filters" method="get" action="{TITULOS_PATH}">
    <label>Vencimento de<input name="vencimento_de" placeholder="dd/mm/aaaa" value="{app.esc(filtros.get("vencimento_de", ""))}">{app.field_error(erros, "vencimento_de")}</label>
    <label>Vencimento até<input name="vencimento_ate" placeholder="dd/mm/aaaa" value="{app.esc(filtros.get("vencimento_ate", ""))}">{app.field_error(erros, "vencimento_ate")}</label>
    <label>Natureza<select name="natureza">{opcoes_natureza}</select>{app.field_error(erros, "natureza")}</label>
    <label>Status<select name="situacao">{opcoes_situacao}</select>{app.field_error(erros, "situacao")}</label>
    <label>Empresa<select name="empresa">{opcoes(empresas, filtros.get("empresa", ""), "Todas")}</select></label>
    <label>Pessoa{pessoa_combo(pessoas_filtro, filtros.get("pessoa", ""), "Todas", "pessoa")}</label>
    <label>Valor<input name="valor" inputmode="decimal" placeholder="0,00" value="{app.esc(filtros.get("valor", ""))}">{app.field_error(erros, "valor")}</label>
    <div class="title-action"><button type="submit" name="pesquisar" value="1">Pesquisar</button></div>
    {aviso_busca}
  </form>
  {recorte}
  <div class="panel-head"><h2>Títulos gerados</h2>{totalizador}</div>
  <form id="baixa" class="baixa-bar" method="post" action="{TITULOS_PATH}" onsubmit="return confirm('Confirmar a baixa dos títulos selecionados?')">
    <input type="hidden" name="acao" value="baixar">
    {ocultos}
    <div class="baixa-fields">
      <label>Data da baixa<input name="data_baixa" placeholder="dd/mm/aaaa" value="{app.esc(data_valor)}"></label>
      <label>Forma<select name="forma_pagamento_id">{opcoes(formas, baixa.get("forma", ""), "Selecione")}</select>{app.field_error(errors, "forma_pagamento_id")}</label>
      <label>Conta<select name="conta_id">{opcoes(contas, baixa.get("conta_id", ""), "Selecione")}</select>{app.field_error(errors, "conta_id")}</label>
      <div class="baixa-action"><button type="submit">Baixar selecionados</button></div>
    </div>
    <p class="hint">Marque títulos em aberto para baixar o saldo integral, ou use “Baixar” na linha para uma baixa parcial.</p>
  </form>
  <div class="grid-wrap">{table}</div>
</section>
{dialogo_baixa}
<script>
const marcar = document.getElementById("marcar-titulos");
if (marcar) marcar.addEventListener("change", () => {{
  document.querySelectorAll('#baixa input[name="ids"]').forEach((box) => {{ box.checked = marcar.checked; }});
}});
const dialogoBaixa = document.getElementById("baixa-dialog");
function abrirBaixa(botao) {{
  if (!dialogoBaixa) return;
  document.getElementById("baixa-titulo").value = botao.dataset.titulo || "";
  document.getElementById("baixa-valor").value = botao.dataset.saldo || "";
  const info = botao.dataset.pessoa ? botao.dataset.pessoa + " · parcela " + botao.dataset.parcela : "";
  document.getElementById("baixa-info").textContent = info;
  if (!dialogoBaixa.open) dialogoBaixa.showModal();
}}
document.querySelectorAll(".link-baixa").forEach((botao) => {{
  botao.addEventListener("click", () => abrirBaixa(botao));
}});
const cancelarBaixa = document.getElementById("baixa-cancelar");
if (cancelarBaixa) cancelarBaixa.addEventListener("click", () => dialogoBaixa.close());
if (dialogoBaixa && dialogoBaixa.dataset.aberto === "1") {{
  try {{ if (dialogoBaixa.open) dialogoBaixa.close(); dialogoBaixa.showModal(); }} catch (erro) {{}}
}}
function mascararData(input) {{
  let valor = input.value.replace(/\\D/g, "");
  if (valor.length > 8) valor = valor.slice(0, 8);
  if (valor.length <= 2) {{ input.value = valor; }}
  else if (valor.length <= 4) {{ input.value = valor.slice(0, 2) + "/" + valor.slice(2); }}
  else {{
    let ano = valor.slice(4);
    if (ano.length === 2) ano = "20" + ano;
    input.value = valor.slice(0, 2) + "/" + valor.slice(2, 4) + "/" + ano;
  }}
}}
function mascararValor(input) {{
  const original = input.value.trim();
  if (!original) {{
    input.value = "";
    return;
  }}
  const neg = original.startsWith("-");
  const corpo = original.replace(/^-/, "");
  if (corpo.includes(",")) {{
    const partes = corpo.split(",");
    const inteiro = partes[0].replace(/\\D/g, "") || "0";
    const decimal = (partes[1] || "").replace(/\\D/g, "").slice(0, 2).padEnd(2, "0");
    input.value = (neg ? "-" : "") + parseInt(inteiro, 10).toLocaleString("pt-BR") + "," + decimal;
  }} else {{
    const inteiro = corpo.replace(/\\D/g, "");
    if (!inteiro) {{ input.value = ""; return; }}
    input.value = (neg ? "-" : "") + parseInt(inteiro, 10).toLocaleString("pt-BR") + ",00";
  }}
}}
document.querySelectorAll(".mask-data").forEach((input) => input.addEventListener("blur", () => mascararData(input)));
document.querySelectorAll(".mask-valor").forEach((input) => input.addEventListener("blur", () => mascararValor(input)));
{COMBO_JS}
</script>
"""
    return app.page("Títulos", body, logged=True, current=TITULOS_PATH)


def filtros_do_relatorio(source: dict) -> dict:
    empresa = (source.get("empresa") or "").strip()[:20]
    return {
        "de": (source.get("de") or "").strip()[:10],
        "ate": (source.get("ate") or "").strip()[:10],
        "natureza": (source.get("natureza") or "").strip(),
        "pessoa": (source.get("pessoa") or "").strip()[:80],
        "empresa": empresa if empresa.isdigit() else "",
    }


def erros_do_relatorio(filtros: dict) -> dict:
    erros = {}
    inicio = parse_data(filtros["de"]) if filtros["de"] else None
    fim = parse_data(filtros["ate"]) if filtros["ate"] else None
    if filtros["de"] and inicio is None:
        erros["de"] = "Use dd/mm/aaaa."
    if filtros["ate"] and fim is None:
        erros["ate"] = "Use dd/mm/aaaa."
    if inicio and fim and inicio > fim:
        erros["ate"] = "O fim do intervalo é anterior ao início."
    if filtros["natureza"] not in ("", "pagar", "receber"):
        erros["natureza"] = "Escolha pagar ou receber."
    return erros


def listar_relatorio(conn, status: str, filtros: dict):
    coluna = "t.vencimento" if status == "aberto" else "t.data_baixa"
    if status == "aberto":
        clauses = ["t.status IN ('aberto', 'parcial')"]
    else:
        clauses = ["t.status IN ('baixado', 'parcial')"]
    params: list = []
    erros = erros_do_relatorio(filtros)
    inicio = parse_data(filtros["de"]) if filtros["de"] and "de" not in erros else None
    fim = parse_data(filtros["ate"]) if filtros["ate"] and "ate" not in erros else None
    if inicio:
        clauses.append(f"{coluna} >= %s")
        params.append(inicio)
    if fim:
        clauses.append(f"{coluna} <= %s")
        params.append(fim)
    if filtros["natureza"] in ("pagar", "receber"):
        clauses.append("t.natureza = %s")
        params.append(filtros["natureza"])
    if filtros["pessoa"]:
        if str(filtros["pessoa"]).isdigit():
            clauses.append("t.pessoa_id = %s")
            params.append(int(filtros["pessoa"]))
        else:
            like = "%" + filtros["pessoa"].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            clauses.append("coalesce(p.nome, '') ILIKE %s ESCAPE '\\'")
            params.append(like)
    if filtros.get("empresa"):
        clauses.append("l.empresa_id = %s")
        params.append(int(filtros["empresa"]))
    return conn.execute(
        f"""
        SELECT t.natureza, p.nome, t.numero_documento, t.numero_parcela,
               COUNT(*) OVER (PARTITION BY t.lancamento_id),
               t.valor, t.vencimento, t.data_baixa, fp.descricao, t.conta, t.valor_baixado,
               coalesce(e.nome, '')
        FROM titulo t
        LEFT JOIN pessoa p ON p.id = t.pessoa_id
        LEFT JOIN forma_pagamento fp ON fp.id = t.forma_pagamento_id
        LEFT JOIN lancamento l ON l.id = t.lancamento_id
        LEFT JOIN empresa e ON e.id = l.empresa_id
        WHERE {" AND ".join(clauses)}
        ORDER BY {coluna}, t.id
        """,
        params,
    ).fetchall()


def relatorio_page(conn, status: str, rows, filtros: dict, erros: dict) -> bytes:
    app = ui()
    aberto = status == "aberto"
    path = "/restrito/relatorios/titulos-em-aberto" if aberto else "/restrito/relatorios/titulos-baixados"
    title = "Títulos em aberto" if aberto else "Títulos baixados"
    data_label = "Vencimento" if aberto else "Baixa"
    natureza = filtros.get("natureza", "")
    opcoes_natureza = (
        f'<option value=""{"" if natureza else " selected"}>Todos</option>'
        f'<option value="pagar"{" selected" if natureza == "pagar" else ""}>Pagar</option>'
        f'<option value="receber"{" selected" if natureza == "receber" else ""}>Receber</option>'
    )
    empresas = [
        (item_id, nome, "")
        for item_id, nome in conn.execute("SELECT id, nome FROM empresa ORDER BY nome, id")
    ]
    pessoas_filtro = [
        (pid, f"{nome} · {format_documento(doc)}", f"{sem_acento(nome or '')} {only_digits(doc or '')}".strip())
        for pid, nome, doc in conn.execute("SELECT id, nome, documento FROM pessoa ORDER BY nome, id")
    ]
    body_rows = []
    total = Decimal("0.00")
    for (
        item_natureza, nome, numero, parcela, qtde, valor, vencimento, data_baixa,
        forma, conta, valor_baixado, empresa_nome,
    ) in rows:
        valor = valor or Decimal("0.00")
        valor_baixado = valor_baixado or Decimal("0.00")
        saldo = saldo_do_titulo(valor, valor_baixado)
        total += saldo if aberto else valor_baixado
        datas = f"<td>{app.esc(format_data(vencimento))}</td>"
        if aberto:
            extra = f"<td class='num'>{app.esc(format_valor(saldo))}</td>"
        else:
            datas = (
                f"<td>{app.esc(format_data(vencimento))}</td>"
                f"<td class='num'>{app.esc(format_valor(valor_baixado))}</td>"
                f"<td>{app.esc(format_data(data_baixa))}</td>"
            )
            extra = f"<td>{app.esc(forma or '—')}</td><td>{app.esc(conta or '—')}</td>"
        body_rows.append(
            "<tr>"
            f"<td>{'Pagar' if item_natureza == 'pagar' else 'Receber'}</td>"
            f"<td>{app.esc(empresa_nome or '—')}</td>"
            f"<td><strong>{app.esc(nome or '—')}</strong><br><span class='hint'>{app.esc(numero)}</span></td>"
            f"<td>{parcela}/{qtde}</td>"
            f"<td class='num'>{app.esc(format_valor(valor))}</td>"
            f"{datas}{extra}</tr>"
        )
    cabeca = "<th>Natureza</th><th>Empresa</th><th>Pessoa</th><th>Parcela</th><th class='num'>Valor</th><th>Vencimento</th>"
    if aberto:
        cabeca += "<th class='num'>Saldo</th>"
    else:
        cabeca += "<th class='num'>Baixado</th><th>Baixa</th><th>Forma</th><th>Conta</th>"
    vazio = "Nenhum título em aberto." if aberto else "Nenhum título baixado."
    colspan = 10 if not aberto else 7
    table = (
        f"<table class='grid'><thead><tr>{cabeca}</tr></thead><tbody>"
        + ("".join(body_rows) or f"<tr><td colspan='{colspan}'>{vazio}</td></tr>")
        + "</tbody></table>"
    )
    rotulo_titulos = "1 título" if len(rows) == 1 else f"{len(rows)} títulos"
    totalizador = (
        f'<span class="grid-total">{app.esc(rotulo_titulos)} · '
        f'Total <b>{app.esc(format_valor(total))}</b></span>'
    )
    body = f"""
<header class="page-head">
  <p class="eyebrow">RELATÓRIOS</p>
  <h1>{app.esc(title)}</h1>
  <p class="lede">{"Títulos que ainda estão em aberto." if aberto else "Títulos já pagos ou recebidos."}</p>
</header>
<section class="panel">
  <div class="panel-head"><h2>{app.esc(title)}</h2>{totalizador}</div>
  <form class="report-filters" method="get" action="{path}">
    <label>{data_label} de<input name="de" placeholder="dd/mm/aaaa" value="{app.esc(filtros.get("de", ""))}">{app.field_error(erros, "de")}</label>
    <label>{data_label} até<input name="ate" placeholder="dd/mm/aaaa" value="{app.esc(filtros.get("ate", ""))}">{app.field_error(erros, "ate")}</label>
    <label>Natureza<select name="natureza">{opcoes_natureza}</select>{app.field_error(erros, "natureza")}</label>
    <label>Empresa<select name="empresa">{opcoes(empresas, filtros.get("empresa", ""), "Todas")}</select></label>
    <label>Pessoa{pessoa_combo(pessoas_filtro, filtros.get("pessoa", ""), "Todas", "pessoa")}</label>
    <div class="report-action"><button type="submit">Pesquisar</button></div>
  </form>
  <div class="grid-wrap">{table}</div>
</section>
<script>{COMBO_JS}</script>
"""
    return app.page(title, body, logged=True, current=path)


def handle_relatorio_get(handler, status: str) -> None:
    filtros = filtros_do_relatorio(handler.query())
    erros = erros_do_relatorio(filtros)
    with ui().connect() as conn:
        rows = listar_relatorio(conn, status, filtros)
        payload = relatorio_page(conn, status, rows, filtros, erros)
    handler.send_html(200, payload)


def handle_titulos_get(handler) -> None:
    app = ui()
    params = handler.query()
    filtros, erros, pesquisou = pesquisa_de_titulos(params)
    n = params.get("n", "")
    aviso = ""
    if params.get("aviso") == "baixado" and n.isdigit():
        aviso = "1 título baixado." if n == "1" else f"{n} títulos baixados."
    elif params.get("aviso") == "estornado" and n.isdigit():
        aviso = "Baixa estornada." if n == "1" else f"{n} baixas estornadas."
    with app.connect() as conn:
        rows = listar_titulos(conn, filtros) if pesquisou and not erros else []
        payload = titulos_page(conn, rows, filtros, erros, aviso, "", {"data": hoje_br()}, pesquisou)
    handler.send_html(200, payload)


def handle_titulos_post(handler, form: dict) -> None:
    app = ui()
    filtros, erros_busca, pesquisou = pesquisa_de_titulos(form)
    acao = str(form.get("acao") or "")
    baixa = {
        "data": str(form.get("data_baixa", "") or "").strip(),
        "forma": str(form.get("forma_pagamento_id", "") or "").strip(),
        "conta_id": str(form.get("conta_id", "") or "").strip(),
        "valor": str(form.get("valor_baixa", "") or "").strip(),
        "titulo_id": str(form.get("titulo_id", "") or "").strip(),
        "ids": ids_marcados(form),
        "abrir": False,
        "errors": {},
    }
    usuario = app.VIEWER.get() or {}
    nome_usuario = usuario.get("display_name") or usuario.get("username") or ""

    def responder(conn, status: int, erro: str = "") -> None:
        rows = listar_titulos(conn, filtros) if pesquisou and not erros_busca else []
        payload = titulos_page(conn, rows, filtros, erros_busca, "", erro, baixa, pesquisou)
        handler.send_html(status, payload)

    if acao == "estornar":
        alvos = [app.parse_record_id(baixa["titulo_id"])]
        alvos = [i for i in alvos if i] or baixa["ids"]
        if not alvos:
            with app.connect() as conn:
                responder(conn, 400, "Selecione o título para estornar.")
            return
        with app.connect() as conn:
            total = 0
            for tid in alvos:
                if estornar_titulo(conn, tid, nome_usuario):
                    total += 1
            conn.commit()
            if not total:
                responder(conn, 400, "Nenhuma baixa para estornar.")
                return
        destino = TITULOS_PATH + "?" + query_filtros(
            filtros, aviso="estornado", n=str(total), pesquisar="1"
        )
        handler.redirect(destino)
        return

    individual = app.parse_record_id(baixa["titulo_id"]) is not None
    if individual:
        baixa["ids"] = [app.parse_record_id(baixa["titulo_id"])]
    if not baixa["ids"]:
        baixa["errors"]["data_baixa"] = "Selecione ao menos um título em aberto."
    elif parse_data(baixa["data"]) is None:
        baixa["errors"]["data_baixa"] = "Informe a data da baixa no formato dd/mm/aaaa."
    elif not baixa["forma"].isdigit():
        baixa["errors"]["forma_pagamento_id"] = "Escolha a forma de pagamento ou recebimento."
    elif app.parse_record_id(baixa["conta_id"]) is None:
        baixa["errors"]["conta_id"] = "Escolha a conta."

    def falhar(conn, erro: str = "") -> None:
        baixa["abrir"] = individual
        responder(conn, 400, erro)

    if baixa["errors"]:
        with app.connect() as conn:
            falhar(conn)
        return
    with app.connect() as conn:
        forma = conn.execute(
            "SELECT id FROM forma_pagamento WHERE id = %s", (int(baixa["forma"]),)
        ).fetchone()
        if forma is None:
            baixa["errors"]["forma_pagamento_id"] = "Escolha a forma de pagamento ou recebimento."
            falhar(conn)
            return
        conta = conn.execute(
            """
            SELECT id, tipo, banco, agencia, agencia_nome, numero, modalidade
            FROM conta WHERE id = %s
            """,
            (int(baixa["conta_id"]),),
        ).fetchone()
        if conta is None:
            baixa["errors"]["conta_id"] = "Escolha uma conta cadastrada."
            falhar(conn)
            return
        rotulo = app.rotulo_conta(conta[1], conta[2], conta[3], conta[5], conta[6], conta[4])
        data_baixa = parse_data(baixa["data"])
        informado = parse_valor(baixa["valor"]) if individual else None
        total = 0
        for tid in baixa["ids"]:
            row = conn.execute(
                "SELECT valor, valor_baixado, status FROM titulo WHERE id = %s", (tid,)
            ).fetchone()
            if row is None or row[2] == "baixado":
                continue
            saldo = saldo_do_titulo(row[0] or Decimal("0.00"), row[1] or Decimal("0.00"))
            if individual:
                if informado is None or informado <= 0:
                    baixa["errors"]["valor"] = "Informe um valor de baixa maior que zero."
                    falhar(conn)
                    return
                if informado > saldo:
                    baixa["errors"]["valor"] = "O valor não pode ser maior que o saldo do título."
                    falhar(conn)
                    return
                alvo = informado
            else:
                alvo = saldo
            if alvo <= 0:
                continue
            registrar_baixa(
                conn, tid, alvo, data_baixa, int(baixa["forma"]), conta[0], rotulo, nome_usuario
            )
            total += 1
        conn.commit()
        if not total:
            falhar(conn, "Nenhum título em aberto para baixar.")
            return
    destino = TITULOS_PATH + "?" + query_filtros(
        filtros, aviso="baixado", n=str(total), pesquisar="1"
    )
    handler.redirect(destino)


def handle_arquivo_get(handler) -> None:
    app = ui()
    item_id = app.parse_record_id(handler.query().get("id", ""))
    if item_id is None:
        handler.send_html(404, app.page("Arquivo", "<h1>Arquivo não encontrado</h1>", logged=True))
        return
    with app.connect() as conn:
        row = conn.execute(
            "SELECT arquivo_nome, arquivo_tipo, arquivo FROM lancamento WHERE id = %s",
            (item_id,),
        ).fetchone()
    if row is None or not row[2]:
        handler.send_html(404, app.page("Arquivo", "<h1>Arquivo não encontrado</h1>", logged=True))
        return
    nome = re.sub(r"[^A-Za-z0-9._-]", "_", row[0] or "arquivo")
    usuario = app.VIEWER.get()
    if usuario:
        from painel import registrar_direto
        registrar_direto(
            usuario, "visualizacao", "Arquivo do lançamento", str(item_id),
            "Abriu o arquivo do lançamento", app.client_ip(handler),
        )
    body = bytes(row[2])
    handler.send_response(200)
    handler.send_header("Content-Type", row[1] or "application/octet-stream")
    handler.send_header("Content-Disposition", f'attachment; filename="{nome}"')
    handler.add_security_headers()
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def resumo_recibo(conn, item_id: int) -> dict | None:
    row = conn.execute(
        """
        SELECT l.id, l.numero_documento, coalesce(p.nome, ''), l.valor_total, l.qtde_parcelas,
               coalesce(td.nome, ''), coalesce(td.descricao, '')
        FROM lancamento l
        LEFT JOIN pessoa p ON p.id = l.pessoa_id
        LEFT JOIN tipo_documento td ON td.id = l.tipo_documento_id
        WHERE l.id = %s AND l.natureza = 'pagar'
        """,
        (item_id,),
    ).fetchone()
    if not row or not prefixo_numero_automatico(row[5], row[6]):
        return None
    return {
        "id": row[0],
        "numero": row[1] or str(row[0]),
        "fornecedor": row[2] or "Sem fornecedor",
        "valor": row[3],
        "parcelas": row[4],
    }


def dialogo_recibo(resumo: dict | None) -> str:
    if not resumo:
        return ""
    app = ui()
    return (
        '<dialog class="modal" id="recibo-ok" open data-aberto="1">'
        "<h2>Gravado com sucesso</h2>"
        f"<p>ID <strong>{app.esc(str(resumo['id']))}</strong></p>"
        f"<p>Número <strong>{app.esc(str(resumo['numero']))}</strong></p>"
        f"<p>Fornecedor <strong>{app.esc(str(resumo['fornecedor']))}</strong></p>"
        f"<p>Valor <strong>{app.esc(format_valor(resumo['valor']))}</strong></p>"
        f"<p>Parcelas <strong>{app.esc(str(resumo['parcelas']))}</strong></p>"
        "<p>Os dados foram gravados com sucesso.</p>"
        '<div class="dialog-actions">'
        f'<a class="btn-quiet" href="{RECIBO_PDF_PATH}?id={app.esc(str(resumo["id"]))}">Baixar PDF (2 vias)</a>'
        '<button type="button" id="fechar-recibo">Fechar</button>'
        "</div>"
        "</dialog>"
    )


_UNIDADES_EXTENSO = (
    "", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove",
    "dez", "onze", "doze", "treze", "quatorze", "quinze", "dezesseis", "dezessete",
    "dezoito", "dezenove",
)
_DEZENAS_EXTENSO = (
    "", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa",
)
_CENTENAS_EXTENSO = (
    "", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos",
    "seiscentos", "setecentos", "oitocentos", "novecentos",
)


def _extenso_grupo(numero: int) -> str:
    if numero == 0:
        return ""
    if numero == 100:
        return "cem"
    partes = []
    centena = numero // 100
    if centena:
        partes.append(_CENTENAS_EXTENSO[centena])
    resto = numero % 100
    if resto:
        if resto < 20:
            partes.append(_UNIDADES_EXTENSO[resto])
        else:
            dezena, unidade = divmod(resto, 10)
            partes.append(
                f"{_DEZENAS_EXTENSO[dezena]} e {_UNIDADES_EXTENSO[unidade]}"
                if unidade else _DEZENAS_EXTENSO[dezena]
            )
    return " e ".join(partes)


def valor_por_extenso(valor) -> str:
    total = int((Decimal(valor or 0) * 100).to_integral_value())
    reais, centavos = divmod(abs(total), 100)
    milhoes, resto = divmod(reais, 1_000_000)
    milhares, unidades = divmod(resto, 1_000)
    blocos = []
    if milhoes:
        blocos.append(_extenso_grupo(milhoes) + (" milhão" if milhoes == 1 else " milhões"))
    if milhares:
        blocos.append("mil" if milhares == 1 else _extenso_grupo(milhares) + " mil")
    if unidades:
        blocos.append(_extenso_grupo(unidades))
    if reais == 0 and centavos:
        texto = ""
    else:
        if not blocos:
            blocos.append("zero")
        texto = blocos[0] if len(blocos) == 1 else ", ".join(blocos[:-1]) + " e " + blocos[-1]
        texto += " real" if reais == 1 else " reais"
    if centavos:
        texto = (texto + " e " if texto else "") + _extenso_grupo(centavos) + (" centavo" if centavos == 1 else " centavos")
    return texto


def dados_recibo(conn, item_id: int) -> dict | None:
    row = conn.execute(
        """
        SELECT l.id, l.numero_documento, coalesce(p.nome, ''), coalesce(p.documento, ''),
               l.valor_total, l.qtde_parcelas, l.data_emissao, l.observacao,
               coalesce(td.nome, ''), coalesce(f.descricao, ''), coalesce(cp.nome, '')
        FROM lancamento l
        LEFT JOIN pessoa p ON p.id = l.pessoa_id
        LEFT JOIN tipo_documento td ON td.id = l.tipo_documento_id
        LEFT JOIN forma_pagamento f ON f.id = l.forma_pagamento_id
        LEFT JOIN condicao_pagamento cp ON cp.id = l.condicao_pagamento_id
        WHERE l.id = %s AND l.natureza = 'pagar'
        """,
        (item_id,),
    ).fetchone()
    if row is None:
        return None
    parcelas = conn.execute(
        "SELECT numero_parcela, valor, vencimento FROM titulo WHERE lancamento_id = %s ORDER BY numero_parcela",
        (item_id,),
    ).fetchall()
    if not parcelas:
        parcelas = conn.execute(
            "SELECT numero, valor, vencimento FROM lancamento_parcela WHERE lancamento_id = %s ORDER BY numero",
            (item_id,),
        ).fetchall()
    return {
        "id": row[0],
        "numero": row[1] or str(row[0]),
        "pessoa": row[2] or "—",
        "documento": format_documento(row[3]) if row[3] else "",
        "valor": row[4] or Decimal("0.00"),
        "parcelas_qtd": row[5],
        "emissao": format_data(row[6]),
        "observacao": row[7] or "",
        "tipo": row[8] or "",
        "forma": row[9] or "",
        "condicao": row[10] or "",
        "parcelas": [(p[0], p[1], format_data(p[2])) for p in parcelas],
    }


def _via_recibo(pdf, x0, y0, largura, altura, dados, via) -> None:
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    esq = x0 + 10 * mm
    dirr = x0 + largura - 10 * mm
    largura_texto = dirr - esq
    topo = y0 + altura - 9 * mm
    base = y0 + 9 * mm

    pdf.setStrokeColor(colors.HexColor("#c8d8ce"))
    pdf.setLineWidth(0.7)
    pdf.rect(x0 + 5 * mm, y0 + 5 * mm, largura - 10 * mm, altura - 10 * mm)

    y = topo
    pdf.setFillColor(colors.HexColor("#114d2c"))
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(esq, y - 14, "RECIBO")
    pdf.setFillColor(colors.HexColor("#666666"))
    pdf.setFont("Helvetica", 9)
    pdf.drawRightString(dirr, y - 12, via)
    y -= 18
    pdf.setStrokeColor(colors.HexColor("#114d2c"))
    pdf.setLineWidth(1)
    pdf.line(esq, y, dirr, y)
    y -= 16

    pdf.setFillColor(colors.black)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(esq, y, f"Nº: {dados['numero']}")
    pdf.drawRightString(dirr, y, f"Data: {dados['emissao'] or '—'}")
    y -= 16
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(esq, y, f"Valor: R$ {format_valor(dados['valor'])}")
    y -= 18

    pessoa = dados["pessoa"]
    documento = f" ({dados['documento']})" if dados["documento"] else ""
    referencia = f"{dados['tipo']} nº {dados['numero']}".strip()
    texto = (
        f"Recebi(emos) de {pessoa}{documento} a importância de "
        f"R$ {format_valor(dados['valor'])} ({valor_por_extenso(dados['valor'])})"
        + (f", referente a {referencia}." if referencia else ".")
    )
    y = _paragrafo_pdf(pdf, texto, esq, y, largura_texto, 10, 13)
    y -= 4

    resumo = [f"Parcelas: {dados['parcelas_qtd']}"]
    if dados["forma"]:
        resumo.insert(0, f"Forma: {dados['forma']}")
    if dados["condicao"]:
        resumo.append(f"Condição: {dados['condicao']}")
    pdf.setFont("Helvetica", 10)
    pdf.setFillColor(colors.black)
    pdf.drawString(esq, y, "     ".join(resumo))
    y -= 14

    if dados["parcelas"]:
        itens = "   ".join(
            f"{numero}/{dados['parcelas_qtd']} R$ {format_valor(valor)} venc {venc}"
            for numero, valor, venc in dados["parcelas"][:8]
        )
        y = _paragrafo_pdf(pdf, f"Vencimentos: {itens}", esq, y, largura_texto, 8.5, 11)
    if dados["observacao"]:
        y = _paragrafo_pdf(pdf, f"Observação: {dados['observacao']}", esq, y, largura_texto, 9, 12)

    assinatura = base + 24
    pdf.setStrokeColor(colors.HexColor("#333333"))
    pdf.setLineWidth(0.8)
    pdf.line(esq, assinatura, esq + 90 * mm, assinatura)
    pdf.setFont("Helvetica", 9)
    pdf.setFillColor(colors.black)
    pdf.drawString(esq, assinatura - 11, pessoa)
    pdf.setFillColor(colors.HexColor("#666666"))
    pdf.drawRightString(dirr, base, f"Emitido em {format_data(hoje_sp())}")


def _paragrafo_pdf(pdf, texto, x, y, largura, tamanho, altura_linha) -> float:
    pdf.setFont("Helvetica", tamanho)
    linha = ""
    for palavra in str(texto).split():
        teste = f"{linha} {palavra}".strip()
        if pdf.stringWidth(teste, "Helvetica", tamanho) <= largura:
            linha = teste
        else:
            pdf.drawString(x, y, linha)
            y -= altura_linha
            linha = palavra
    if linha:
        pdf.drawString(x, y, linha)
        y -= altura_linha
    return y


def recibo_pdf_bytes(dados: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    largura, altura = A4
    meia = altura / 2
    _via_recibo(pdf, 0, meia, largura, meia, dados, "1ª via")
    _via_recibo(pdf, 0, 0, largura, meia, dados, "2ª via")
    pdf.setStrokeColor(colors.HexColor("#999999"))
    pdf.setDash(2, 3)
    pdf.line(8 * mm, meia, largura - 8 * mm, meia)
    pdf.setDash()
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def handle_recibo_pdf_get(handler) -> None:
    app = ui()
    item_id = app.parse_record_id(handler.query().get("id", ""))
    dados = None
    if item_id is not None:
        with app.connect() as conn:
            dados = dados_recibo(conn, item_id)
    if dados is None:
        handler.send_html(404, app.page("Recibo", "<h1>Recibo não encontrado</h1>", logged=True))
        return
    try:
        body = recibo_pdf_bytes(dados)
    except Exception:
        handler.send_html(500, app.page("Recibo", "<h1>Não foi possível gerar o PDF do recibo.</h1>", logged=True))
        return
    nome = re.sub(r"[^A-Za-z0-9._-]", "_", f"recibo-{dados['numero']}") or "recibo"
    usuario = app.VIEWER.get()
    if usuario:
        from painel import registrar_direto
        registrar_direto(
            usuario, "visualizacao", "Recibo (PDF)", str(item_id),
            "Baixou o recibo em PDF (2 vias)", app.client_ip(handler),
        )
    handler.send_response(200)
    handler.send_header("Content-Type", "application/pdf")
    handler.send_header("Content-Disposition", f'attachment; filename="{nome}.pdf"')
    handler.add_security_headers()
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def recibos_page(conn, editor: dict, aviso: str, erro: str, resumo: dict | None) -> bytes:
    app = ui()
    tipos, pessoas, formas, condicoes = carregar_apoio(conn, "pagar")
    tipos = [item for item in tipos if prefixo_numero_automatico(item[1], item[2])]
    errors = editor.get("errors") or {}
    empresas = [
        (item_id, nome, "")
        for item_id, nome in conn.execute("SELECT id, nome FROM empresa ORDER BY nome, id")
    ]
    planos = [
        (item_id, f"{codigo} · {nome}", "")
        for item_id, codigo, nome in conn.execute(
            "SELECT id, codigo_reduzido, nome FROM plano_conta ORDER BY codigo_reduzido, id"
        )
    ]
    centros = [
        (item_id, f"{codigo} · {nome}", "")
        for item_id, codigo, nome in conn.execute(
            "SELECT id, codigo_reduzido, nome FROM centro_custo ORDER BY codigo_reduzido, id"
        )
    ]
    opcoes_tipo = []
    for item_id, nome, descricao in tipos:
        rotulo = f"{nome} · {descricao}" if descricao else nome
        opcoes_tipo.append((item_id, rotulo, ""))
    parcelas_html = []
    if editor.get("parcelas"):
        total = len(editor["parcelas"])
        for parcela in editor["parcelas"]:
            numero = parcela["numero"]
            parcelas_html.append(
                "<tr>"
                f"<td>{numero}/{total}</td>"
                f'<td><input form="recibo" name="parcela_valor_{numero}" value="{app.esc(str(parcela["valor"]))}" inputmode="decimal"></td>'
                f'<td><input form="recibo" name="parcela_vencimento_{numero}" value="{app.esc(str(parcela["vencimento"]))}" placeholder="dd/mm/aaaa"></td>'
                "</tr>"
            )
    else:
        parcelas_html.append(
            "<tr><td colspan='3'>As parcelas aparecem ao informar valor, emissão e condição.</td></tr>"
        )
    aviso_tipos = "" if tipos else "Cadastre os tipos REC e PRO antes de incluir um recibo."
    form = f"""
<form id="recibo" class="record-form finance-form" method="post" action="{RECIBOS_PATH}">
  <label>Tipo de documento<select name="tipo_documento_id" id="tipo-documento">{opcoes(opcoes_tipo, editor.get("tipo_documento_id", ""), "REC ou PRO")}</select>{app.field_error(errors, "tipo_documento_id")}</label>
  <label>Empresa do grupo<select name="empresa_id">{opcoes(empresas, editor.get("empresa_id", ""), "Selecione a empresa")}</select>{app.field_error(errors, "empresa_id")}</label>
  <label class="span-2">Fornecedor<select name="pessoa_id">{opcoes([(pid, rot, "") for pid, rot, _busca in pessoas], editor.get("pessoa_id", ""), "Selecione")}</select>{app.field_error(errors, "pessoa_id")}</label>
  <label>Número<input name="numero_documento" id="numero-documento" maxlength="40" placeholder="Se vazio, usa o ID" value="{app.esc(editor.get("numero_documento", ""))}">{app.field_error(errors, "numero_documento")}</label>
  <label>Valor total<input name="valor_total" id="valor-total" inputmode="decimal" placeholder="0,00" value="{app.esc(format_valor(editor.get("valor_total", "")) or editor.get("valor_total", ""))}" class="mask-valor">{app.field_error(errors, "valor_total")}</label>
  <label>Emissão<input name="data_emissao" id="emissao" placeholder="dd/mm/aaaa" value="{app.esc(editor.get("data_emissao", ""))}" class="mask-data">{app.field_error(errors, "data_emissao")}</label>
  <label>Forma<select name="forma_pagamento_id">{opcoes(formas, editor.get("forma_pagamento_id", ""), "Selecione")}</select>{app.field_error(errors, "forma_pagamento_id")}</label>
  <label>Condição<select name="condicao_pagamento_id" id="condicao">{opcoes(condicoes, editor.get("condicao_pagamento_id", ""), "Selecione")}</select>{app.field_error(errors, "condicao_pagamento_id")}</label>
  <label>Parcelas<input name="qtde_parcelas" id="qtde" inputmode="numeric" value="{app.esc(str(editor.get("qtde_parcelas", "1")))}">{app.field_error(errors, "qtde_parcelas")}</label>
  <label class="plano-campo">Plano de contas<select name="plano_conta_id">{opcoes(planos, editor.get("plano_conta_id", ""), "Selecione")}</select>{app.field_error(errors, "plano_conta_id")}</label>
  <label class="centro-campo">Centro de custo<select name="centro_custo_id">{opcoes(centros, editor.get("centro_custo_id", ""), "Selecione")}</select>{app.field_error(errors, "centro_custo_id")}</label>
  <label class="span-2">Observação<input name="observacao" maxlength="180" value="{app.esc(editor.get("observacao", ""))}"></label>
</form>
"""
    parcelas = (
        "<table class='grid parcelas-grid'><thead><tr><th>Parcela</th><th>Valor</th><th>Vencimento</th></tr></thead>"
        f"<tbody id='parcelas' data-viva='1'>{''.join(parcelas_html)}</tbody></table>"
    )
    dialogo = dialogo_inconsistencia(list(editor.get("inconsistencias") or []), "recibo")
    sucesso = dialogo_recibo(resumo)
    script = r"""
<script>
function dataBR(texto) {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec((texto || "").trim());
  if (!m) return null;
  const dia = Number(m[1]), mes = Number(m[2]), ano = Number(m[3]);
  const data = new Date(ano, mes - 1, dia, 12);
  if (data.getFullYear() !== ano || data.getMonth() !== mes - 1 || data.getDate() !== dia) return null;
  return data;
}
function formatData(data) {
  return String(data.getDate()).padStart(2, "0") + "/" + String(data.getMonth() + 1).padStart(2, "0") + "/" + data.getFullYear();
}
function parseValor(texto) {
  let t = (texto || "").trim().replace("R$", "").replace(/\s/g, "");
  if (!t) return 0;
  let negativo = false;
  if (t.startsWith("-")) { negativo = true; t = t.slice(1); }
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, "");
  const n = Number(t);
  if (!Number.isFinite(n)) return 0;
  return negativo ? -n : n;
}
function formatValor(cents) {
  const sinal = cents < 0 ? "-" : "";
  const abs = Math.abs(cents);
  const inteiro = Math.floor(abs / 100);
  const frac = String(abs % 100).padStart(2, "0");
  return sinal + String(inteiro).replace(/\B(?=(\d{3})+(?!\d))/g, ".") + "," + frac;
}
function gerarParcelas() {
  const qtde = Math.max(1, Math.min(48, Number(document.getElementById("qtde").value || 1)));
  document.getElementById("qtde").value = String(qtde);
  const cents = Math.round(parseValor(document.getElementById("valor-total").value) * 100);
  const base = Math.floor(cents / qtde);
  const resto = cents - base * qtde;
  const option = document.getElementById("condicao").selectedOptions[0];
  let dias = (option && option.dataset.dias ? option.dataset.dias.split(",") : []).map(Number).filter((n) => !Number.isNaN(n));
  if (!dias.length) dias = qtde === 1 ? [0] : Array.from({length: qtde}, (_, i) => 30 * (i + 1));
  const inicio = dataBR(document.getElementById("emissao").value) || new Date();
  const alvo = document.getElementById("parcelas");
  alvo.innerHTML = "";
  for (let numero = 1; numero <= qtde; numero += 1) {
    const extra = numero === qtde ? resto : 0;
    const valor = cents !== 0 ? formatValor(base + extra) : "";
    const dia = dias[numero - 1] === undefined ? 30 * numero : dias[numero - 1];
    const vencimento = formatData(new Date(inicio.getFullYear(), inicio.getMonth(), inicio.getDate() + dia, 12));
    alvo.insertAdjacentHTML("beforeend",
      "<tr><td>" + numero + "/" + qtde + "</td><td><input form=\"recibo\" name=\"parcela_valor_" + numero + "\" value=\"" + valor + "\" inputmode=\"decimal\"></td><td><input form=\"recibo\" name=\"parcela_vencimento_" + numero + "\" value=\"" + vencimento + "\" placeholder=\"dd/mm/aaaa\"></td></tr>");
  }
}
document.getElementById("condicao").addEventListener("change", (event) => {
  const option = event.target.selectedOptions[0];
  if (option && option.dataset.qtde) document.getElementById("qtde").value = option.dataset.qtde;
  gerarParcelas();
});
["qtde", "valor-total", "emissao"].forEach((id) => {
  document.getElementById(id).addEventListener("change", gerarParcelas);
  document.getElementById(id).addEventListener("input", gerarParcelas);
});
const formRecibo = document.getElementById("recibo");
const dialogoGravar = document.getElementById("confirma-gravar");
function problemasDoFormulario() {
  const lista = [];
  if (parseValor(document.getElementById("valor-total").value) < 0) lista.push("O valor total está negativo.");
  let parcelaNegativa = false;
  let vencido = false;
  const hoje = new Date();
  hoje.setHours(12, 0, 0, 0);
  document.querySelectorAll("#parcelas input[name^=parcela_valor_]").forEach((input) => {
    if (parseValor(input.value) < 0) parcelaNegativa = true;
  });
  document.querySelectorAll("#parcelas input[name^=parcela_vencimento_]").forEach((input) => {
    const data = dataBR(input.value);
    if (data && data < hoje) vencido = true;
  });
  if (parcelaNegativa) lista.push("Há parcela com valor negativo.");
  if (vencido) lista.push("Há vencimento anterior à data de hoje.");
  return lista;
}
function abrirConfirmacao(lista) {
  if (!dialogoGravar) return;
  const ul = dialogoGravar.querySelector("ul");
  if (ul) ul.innerHTML = lista.map((item) => "<li>" + String(item).replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</li>").join("");
  if (!dialogoGravar.open) dialogoGravar.showModal();
}
if (dialogoGravar && dialogoGravar.dataset.aberto === "1") {
  try { if (dialogoGravar.open) dialogoGravar.close(); dialogoGravar.showModal(); } catch (erro) {}
}
const reciboOk = document.getElementById("recibo-ok");
if (reciboOk && reciboOk.dataset.aberto === "1") {
  try { if (reciboOk.open) reciboOk.close(); reciboOk.showModal(); } catch (erro) {}
}
document.getElementById("fechar-recibo")?.addEventListener("click", () => {
  if (reciboOk) reciboOk.close();
  if (location.search.indexOf("gravado=") >= 0) history.replaceState({}, "", location.pathname);
});
formRecibo.addEventListener("submit", (event) => {
  const acao = event.submitter ? event.submitter.name : "";
  if (acao === "confirmar_inconsistencia") return;
  if (!document.querySelector("#parcelas input[name^=parcela_valor_]")) return;
  const lista = problemasDoFormulario();
  if (!lista.length) return;
  event.preventDefault();
  abrirConfirmacao(lista);
});
// Máscaras para recibos
function mascararData(input) {
  let valor = input.value.replace(/\D/g, "");
  if (valor.length > 8) valor = valor.slice(0, 8);
  if (valor.length <= 2) {
    input.value = valor;
  } else if (valor.length <= 4) {
    input.value = valor.slice(0, 2) + "/" + valor.slice(2);
  } else {
    let ano = valor.slice(4);
    if (ano.length === 2) ano = "20" + ano;
    input.value = valor.slice(0, 2) + "/" + valor.slice(2, 4) + "/" + ano;
  }
}
function mascararValor(input) {
  const original = input.value.trim();
  if (!original) {
    input.value = "";
    return;
  }
  const neg = original.startsWith("-");
  const corpo = original.replace(/^-/, "");
  if (corpo.includes(",")) {
    const partes = corpo.split(",");
    const inteiro = partes[0].replace(/\D/g, "") || "0";
    const decimal = (partes[1] || "").replace(/\D/g, "").slice(0, 2).padEnd(2, "0");
    input.value = (neg ? "-" : "") + parseInt(inteiro, 10).toLocaleString("pt-BR") + "," + decimal;
  } else {
    const inteiro = corpo.replace(/\D/g, "");
    if (!inteiro) { input.value = ""; return; }
    input.value = (neg ? "-" : "") + parseInt(inteiro, 10).toLocaleString("pt-BR") + ",00";
  }
}
document.querySelectorAll(".mask-data").forEach((input) => {
  input.addEventListener("blur", () => mascararData(input));
});
document.querySelectorAll(".mask-valor").forEach((input) => {
  input.addEventListener("blur", () => mascararValor(input));
});
// Aplicar máscaras aos inputs de parcelas dinamicamente gerados
const originalGerarParcelas = window.gerarParcelas;
window.gerarParcelas = function() {
  originalGerarParcelas.call(this);
  document.querySelectorAll("#parcelas input[name^=parcela_vencimento_]").forEach((inp) => {
    inp.classList.add("mask-data");
    inp.addEventListener("blur", () => mascararData(inp));
  });
  document.querySelectorAll("#parcelas input[name^=parcela_valor_]").forEach((inp) => {
    inp.classList.add("mask-valor");
    inp.addEventListener("blur", () => mascararValor(inp));
  });
};
</script>
"""
    body = f"""
<div class="finance-desk recibo-desk">
<header class="page-head">
  <p class="eyebrow">FINANCEIRO</p>
  <h1>Recibos</h1>
  <p class="lede">Inclui recibo ou promissória e gera a entrada em contas a pagar. O ID é automático. Sem número, o documento fica com o mesmo número do ID.</p>
</header>
<section class="panel finance-entry">
  <div class="panel-head"><h2>Novo recibo</h2>
    <div class="form-actions"><button form="recibo" type="submit" name="acao" value="gravar">Gravar</button></div>
  </div>
  {app.flashes_html(aviso, erro or aviso_tipos)}
  {form}
</section>
<section class="panel finance-parcelas">
  <div class="panel-head"><h2>Parcelas</h2><span class="hint">Dá para ajustar uma célula antes de gravar.</span></div>
  <div class="grid-wrap">{parcelas}</div>
  {app.field_error(errors, "parcelas")}
</section>
</div>
{dialogo}
{sucesso}
{script}
"""
    return app.page("Recibos", body, logged=True, current=RECIBOS_PATH)


def handle_recibos_get(handler) -> None:
    app = ui()
    params = handler.query()
    editor = blank_lancamento("pagar")
    editor["somente_recibo"] = True
    editor["numero_opcional"] = True
    resumo = None
    with app.connect() as conn:
        item_id = app.parse_record_id(params.get("gravado", ""))
        if item_id:
            resumo = resumo_recibo(conn, item_id)
        payload = recibos_page(conn, editor, "", "", resumo)
    handler.send_html(200, payload)


def handle_recibos_post(handler, form: dict) -> None:
    app = ui()
    confirmado = str(form.get("confirmar_inconsistencia") or "") == "1"
    editor = lancamento_from_form(form, "pagar")
    editor["origem"] = "manual"
    editor["numero_opcional"] = True
    editor["somente_recibo"] = True
    editor["numero_automatico"] = False
    with app.connect() as conn:
        if parcelas_sem_dados(editor["parcelas"]):
            editor["parcelas"] = sugerir_parcelas(editor, nome_condicao(conn, editor))
            if editor["parcelas"]:
                editor["qtde_parcelas"] = str(len(editor["parcelas"]))
        editor["errors"] = {**validate_lancamento(editor), **conferir_referencias(conn, editor)}
        if not editor["errors"]:
            avisos = inconsistencias_lancamento(editor)
            if avisos and not confirmado:
                editor["inconsistencias"] = avisos
        if editor["errors"] or editor.get("inconsistencias"):
            payload = recibos_page(conn, editor, "", "", None)
            handler.send_html(400, payload)
            return
        try:
            item_id = salvar_lancamento(conn, editor, None, True)
            if not (editor.get("numero_documento") or "").strip():
                numero = numero_efetivo("", item_id)
                conn.execute(
                    "UPDATE lancamento SET numero_documento = %s WHERE id = %s",
                    (numero, item_id),
                )
                conn.execute(
                    "UPDATE titulo SET numero_documento = %s WHERE lancamento_id = %s",
                    (numero, item_id),
                )
            conn.commit()
        except (psycopg.Error, ValueError):
            editor["errors"] = {
                "tipo_documento_id": "Não foi possível gravar. Confira tipo, fornecedor, forma, condição, plano de contas e centro de custo."
            }
            payload = recibos_page(conn, editor, "", "", None)
            handler.send_html(400, payload)
            return
    handler.redirect(RECIBOS_PATH + "?" + urlencode({"gravado": str(item_id)}))


def handle_financeiro_get(handler, path: str) -> None:
    if path == CONSULTA_PATH:
        handler.send_json(200, consultar_documento(handler.query().get("documento", "")))
        return
    if path == CEP_PATH:
        handler.send_json(200, consultar_cep(handler.query().get("cep", "")))
        return
    if path == ARQUIVO_PATH:
        handle_arquivo_get(handler)
        return
    if path == PESSOAS_PATH:
        handle_pessoas_get(handler)
        return
    if path == EMPRESAS_PATH:
        handle_empresas_get(handler)
        return
    if path == PAGAR_PATH:
        handle_lancamento_get(handler, "pagar")
        return
    if path == RECEBER_PATH:
        handle_lancamento_get(handler, "receber")
        return
    if path == RECIBO_PDF_PATH:
        handle_recibo_pdf_get(handler)
        return
    if path == RECIBOS_PATH:
        handle_recibos_get(handler)
        return
    if path == TITULOS_PATH:
        handle_titulos_get(handler)
        return
    if path in ("/restrito/relatorios/titulos-em-aberto", "/restrito/relatorios/titulos-baixados"):
        handle_relatorio_get(handler, "aberto" if path.endswith("aberto") else "baixado")
        return
    handler.send_html(404, ui().page("Não encontrado", "<h1>Página não encontrada</h1>", logged=True))


def handle_financeiro_post(handler, path: str, form: dict) -> None:
    if path == PESSOAS_PATH:
        handle_pessoas_post(handler, form)
        return
    if path == EMPRESAS_PATH:
        handle_empresas_post(handler, form)
        return
    if path == PAGAR_PATH:
        handle_lancamento_post(handler, form, "pagar")
        return
    if path == RECEBER_PATH:
        handle_lancamento_post(handler, form, "receber")
        return
    if path == RECIBOS_PATH:
        handle_recibos_post(handler, form)
        return
    if path == TITULOS_PATH:
        handle_titulos_post(handler, form)
        return
    handler.send_html(404, ui().page("Não encontrado", "<h1>Página não encontrada</h1>", logged=True))
