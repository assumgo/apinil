"use strict";

const BASE = "/etiquetas";

const MENU = [
  { chave: "etiquetas.ver", rota: "etiquetas", rotulo: "Etiquetas" },
  { chave: "etiquetas.criar", rota: "designer", rotulo: "Designer" },
  { chave: "etiquetas.importar", rota: "importar", rotulo: "Importar" },
  { chave: "etiquetas.imprimir", rota: "imprimir", rotulo: "Imprimir" },
  { chave: "etiquetas.impressoras", rota: "impressoras", rotulo: "Impressoras" },
  { chave: "etiquetas.fontes", rota: "fontes", rotulo: "Fontes de dados" },
  { chave: "etiquetas.grupos", rota: "grupos", rotulo: "Grupos e permissões" },
];

let estado = { usuario: null, permissoes: [], admin: false, versao: "", permissoesDisponiveis: [], usuarios: [] };

function pode(chave) { return estado.admin || estado.permissoes.includes(chave); }

function escapar(texto) {
  return String(texto == null ? "" : texto)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function opcoes(lista, atual) {
  return lista
    .map((o) => '<option value="' + escapar(o.v) + '"' + (String(o.v) === String(atual) ? " selected" : "") + ">" + escapar(o.t) + "</option>")
    .join("");
}

async function api(caminho, opcoesReq) {
  const cfg = Object.assign({ credentials: "same-origin" }, opcoesReq || {});
  if (cfg.body && typeof cfg.body !== "string") {
    cfg.headers = Object.assign({ "Content-Type": "application/json" }, cfg.headers || {});
    cfg.body = JSON.stringify(cfg.body);
  }
  const resposta = await fetch(BASE + "/api" + caminho, cfg);
  if (resposta.status === 401) { location.href = "/restrito/login"; throw new Error("401"); }
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(dados.detail || "Erro na operação.");
  return dados;
}

function rotaAtual() { return location.hash.replace(/^#\/?/, "").trim() || "etiquetas"; }
function painel(html) { document.getElementById("painel").innerHTML = html; }

function montarMenu() {
  const menu = document.getElementById("menu");
  menu.innerHTML = "";
  const atual = rotaAtual();
  MENU.filter((item) => pode(item.chave)).forEach((item) => {
    const link = document.createElement("a");
    link.href = "#/" + item.rota;
    link.textContent = item.rotulo;
    if (item.rota === atual) link.setAttribute("aria-current", "page");
    menu.appendChild(link);
  });
}

function renderRota() {
  const rota = rotaAtual();
  const item = MENU.find((m) => m.rota === rota);
  document.getElementById("titulo").textContent = item ? item.rotulo : "Etiquetas";
  if (item && !pode(item.chave)) {
    painel('<h2>Sem acesso</h2><p class="aviso">Você não tem permissão para este menu.</p>');
    return;
  }
  if (rota === "grupos") return renderGrupos();
  if (rota === "impressoras") return renderImpressoras();
  if (rota === "fontes") return renderFontes();
  if (rota === "designer") return renderDesigner();
  if (rota === "importar") return renderImportar();
  if (rota === "imprimir") return renderImprimir();
  if (rota === "etiquetas") return renderInicio();
  painel("<h2>" + escapar(item ? item.rotulo : "Etiquetas") + "</h2><p>Esta tela será construída nas próximas fases do plano.</p>");
}

/* ===================== Início ===================== */

let inicioSel = null;

async function codigoParaPrevia(modelo) {
  if (modelo.fidelidade && (modelo.artefato_epl || modelo.artefato_zpl)) {
    return modelo.artefato_epl
      ? { codigo: modelo.artefato_epl, linguagem: "epl" }
      : { codigo: modelo.artefato_zpl, linguagem: "zpl" };
  }
  try {
    const r = await api("/modelos/" + modelo.id + "/gerar?linguagem=epl", { method: "POST" });
    return { codigo: r.codigo, linguagem: "epl" };
  } catch (e) {
    const r = await api("/modelos/" + modelo.id + "/gerar?linguagem=zpl", { method: "POST" });
    return { codigo: r.codigo, linguagem: "zpl" };
  }
}

async function mostrarPreviaInicio(id) {
  const alvo = document.getElementById("inicio-previa");
  if (!alvo) return;
  alvo.innerHTML = '<p class="carregando">Gerando prévia…</p>';
  try {
    const modelo = await api("/modelos/" + id);
    const { codigo, linguagem } = await codigoParaPrevia(modelo);
    alvo.innerHTML =
      '<div class="cabeca"><h2>' + escapar(modelo.nome) + '</h2>' +
      '<a class="fraco" href="#/designer" data-abrir="' + modelo.id + '">Abrir no designer</a></div>' +
      previaHtml(codigo, linguagem, modelo.largura_mm, modelo.altura_mm, 0);
    const abrir = alvo.querySelector("[data-abrir]");
    if (abrir) abrir.addEventListener("click", () => setTimeout(() => abrirEtiqueta(modelo.id), 60));
  } catch (erro) {
    alvo.innerHTML = '<p class="aviso">' + escapar(erro.message) + "</p>";
  }
}

async function renderInicio() {
  painel('<p class="carregando">Carregando…</p>');
  let dados, listaModelos;
  try {
    [dados, listaModelos] = await Promise.all([api("/painel"), api("/modelos")]);
  } catch (e) {
    painel('<h2>Etiquetas</h2><p class="aviso">' + escapar(e.message) + "</p>");
    return;
  }
  const c = dados.contadores;
  const modelos = listaModelos.modelos || [];
  if (!inicioSel && modelos.length) inicioSel = modelos[0].id;
  const card = (rotulo, valor, sub) =>
    '<article class="metric"><span class="metric-rotulo">' + rotulo + "</span><strong>" + valor +
    '</strong><span class="fraco">' + sub + "</span></article>";
  const lista = modelos.length
    ? modelos.map((m) =>
        '<li class="item' + (m.id === inicioSel ? " ativo" : "") + '" data-mod="' + m.id + '">' +
        "<strong>" + escapar(m.nome) + "</strong>" +
        '<span class="fraco">' + m.largura_mm + "×" + m.altura_mm + " mm · " + m.dpi + " dpi · " + escapar(m.origem) + "</span></li>").join("")
    : '<li class="fraco">Nenhuma etiqueta ainda.</li>';
  const ultimas = dados.ultimas_impressoes.length
    ? '<table class="tabela"><thead><tr><th>Etiqueta</th><th>Impressora</th><th>Qtd</th><th>Status</th></tr></thead><tbody>' +
      dados.ultimas_impressoes.map((i) =>
        "<tr><td>" + escapar(i.etiqueta || "") + "</td><td>" + escapar(i.impressora || "") + "</td><td>" +
        i.quantidade + "</td><td>" + escapar(i.status) + "</td></tr>").join("") + "</tbody></table>"
    : '<p class="fraco">Nenhuma impressão ainda.</p>';
  painel(
    '<div class="barra-designer">' +
      '<a class="btn" href="#/designer">Nova etiqueta</a>' +
      '<a class="btn-sec" href="#/importar">Importar</a>' +
      '<a class="btn-sec" href="#/imprimir">Imprimir</a></div>' +
    '<section class="metricas">' +
      card("Etiquetas", c.etiquetas, "cadastradas") +
      card("Impressoras", c.impressoras, "ativas") +
      card("Fontes", c.fontes, "de dados") +
      card("Impressões hoje", c.impressoes_hoje, "de " + c.impressoes + " no total") +
    "</section>" +
    (c.conversoes_pendentes ? '<p class="aviso" style="margin-top:12px">' + c.conversoes_pendentes + " conversão(ões) aguardando o agente local.</p>" : "") +
    '<div class="colunas painel-inicio" style="margin-top:16px">' +
      '<section class="cartao"><div class="cabeca"><h2>Etiquetas</h2><a class="fraco" href="#/designer">Designer</a></div>' +
        '<ul class="lista" id="inicio-lista">' + lista + "</ul></section>" +
      '<section class="cartao" id="inicio-previa"></section>' +
    "</div>" +
    '<section class="cartao" style="margin-top:16px"><div class="cabeca"><h2>Últimas impressões</h2>' +
      '<a class="fraco" href="#/imprimir">Histórico</a></div>' + ultimas + "</section>"
  );
  document.querySelectorAll("#inicio-lista .item[data-mod]").forEach((el) =>
    el.addEventListener("click", () => {
      inicioSel = Number(el.dataset.mod);
      document.querySelectorAll("#inicio-lista .item").forEach((i) => i.classList.remove("ativo"));
      el.classList.add("ativo");
      mostrarPreviaInicio(inicioSel);
    }));
  if (inicioSel) mostrarPreviaInicio(inicioSel);
  else document.getElementById("inicio-previa").innerHTML = '<p class="fraco">Cadastre uma etiqueta para ver a prévia.</p>';
}

/* ===================== Grupos e permissões ===================== */

let grupoSelecionado = null;

function caixasPermissoes(selecionadas, prefixo) {
  return estado.permissoesDisponiveis
    .map((p) =>
      '<label class="caixa"><input type="checkbox" data-perm="' + prefixo + '" value="' + escapar(p.chave) + '"' +
      (selecionadas.includes(p.chave) ? " checked" : "") + "> " + escapar(p.descricao) +
      " <code>" + escapar(p.chave) + "</code></label>"
    )
    .join("");
}

async function renderGrupos() {
  painel('<p class="carregando">Carregando…</p>');
  try {
    const [grupos, usuarios, permissoes] = await Promise.all([api("/grupos"), api("/usuarios"), api("/permissoes")]);
    estado.permissoesDisponiveis = permissoes.disponiveis || [];
    estado.usuarios = usuarios.usuarios || [];
    const lista = grupos.grupos.length
      ? grupos.grupos.map((g) =>
          '<li class="item' + (g.id === grupoSelecionado ? " ativo" : "") + '" data-grupo="' + g.id + '">' +
          "<strong>" + escapar(g.nome) + "</strong>" +
          '<span class="fraco">' + g.membros + " usuário(s) · " + g.permissoes + " permissão(ões)</span></li>").join("")
      : '<li class="fraco">Nenhum grupo ainda.</li>';
    painel(
      '<div class="colunas"><section class="cartao">' +
        '<div class="cabeca"><h2>Grupos</h2><button id="novo-grupo" class="btn">+ Novo grupo</button></div>' +
        '<ul class="lista" id="lista-grupos">' + lista + "</ul></section>" +
        '<section class="cartao" id="detalhe-grupo"><p class="fraco">Selecione um grupo para editar.</p></section></div>' +
        '<section class="cartao" style="margin-top:16px"><h2>Permissões por usuário</h2>' +
        '<p class="fraco">Além dos grupos, dá para liberar permissões direto para um usuário.</p>' +
        '<label class="campo">Usuário<select id="sel-usuario"><option value="">Selecione…</option>' +
        estado.usuarios.map((u) => '<option value="' + u.id + '">' + escapar(u.nome || u.login) + "</option>").join("") +
        '</select></label><div id="perm-usuario" class="perm-lista"></div></section>'
    );
    document.getElementById("novo-grupo").addEventListener("click", novoGrupo);
    document.querySelectorAll("#lista-grupos .item[data-grupo]").forEach((el) =>
      el.addEventListener("click", () => { grupoSelecionado = Number(el.dataset.grupo); renderGrupos(); }));
    document.getElementById("sel-usuario").addEventListener("change", (e) => {
      if (e.target.value) abrirPermissoesUsuario(Number(e.target.value));
      else document.getElementById("perm-usuario").innerHTML = "";
    });
    if (grupoSelecionado) abrirGrupo(grupoSelecionado);
  } catch (erro) {
    painel('<h2>Grupos e permissões</h2><p class="aviso">' + escapar(erro.message) + "</p>");
  }
}

async function novoGrupo() {
  const nome = prompt("Nome do grupo:");
  if (!nome) return;
  try { const r = await api("/grupos", { method: "POST", body: { nome } }); grupoSelecionado = r.id; renderGrupos(); }
  catch (erro) { alert(erro.message); }
}

async function abrirGrupo(id) {
  grupoSelecionado = id;
  const alvo = document.getElementById("detalhe-grupo");
  if (!alvo) return;
  alvo.innerHTML = '<p class="carregando">Carregando…</p>';
  try {
    const g = await api("/grupos/" + id);
    const membros = estado.usuarios
      .map((u) => '<label class="caixa"><input type="checkbox" data-membro value="' + u.id + '"' +
        (g.usuarios.includes(u.id) ? " checked" : "") + "> " + escapar(u.nome || u.login) + "</label>").join("");
    alvo.innerHTML =
      '<div class="cabeca"><h2>Grupo</h2><button id="excluir-grupo" class="btn-perigo">Excluir grupo</button></div>' +
      '<label class="campo">Nome<input id="g-nome" value="' + escapar(g.nome) + '"></label>' +
      '<label class="campo">Descrição<input id="g-desc" value="' + escapar(g.descricao) + '"></label>' +
      '<div class="bloco"><h3>Usuários do grupo</h3>' + (membros || '<span class="fraco">Sem usuários.</span>') + "</div>" +
      '<div class="bloco"><h3>Permissões do grupo</h3>' + caixasPermissoes(g.chaves, "g") + "</div>" +
      '<div class="acoes"><button id="salvar-grupo" class="btn">Salvar grupo</button>' +
      '<button id="salvar-membros" class="btn-sec">Salvar usuários</button>' +
      '<button id="salvar-perm-grupo" class="btn-sec">Salvar permissões</button></div>';
    document.getElementById("excluir-grupo").addEventListener("click", excluirGrupo);
    document.getElementById("salvar-grupo").addEventListener("click", async () => {
      try { await api("/grupos/" + id, { method: "PUT", body: { nome: document.getElementById("g-nome").value, descricao: document.getElementById("g-desc").value } }); renderGrupos(); }
      catch (erro) { alert(erro.message); }
    });
    document.getElementById("salvar-membros").addEventListener("click", async () => {
      const ids = Array.from(alvo.querySelectorAll("[data-membro]:checked")).map((c) => Number(c.value));
      try { await api("/grupos/" + id + "/usuarios", { method: "POST", body: { ids } }); renderGrupos(); } catch (erro) { alert(erro.message); }
    });
    document.getElementById("salvar-perm-grupo").addEventListener("click", async () => {
      const chaves = Array.from(alvo.querySelectorAll("[data-perm=g]:checked")).map((c) => c.value);
      try { await api("/grupos/" + id + "/permissoes", { method: "POST", body: { chaves } }); renderGrupos(); } catch (erro) { alert(erro.message); }
    });
  } catch (erro) { alvo.innerHTML = '<p class="aviso">' + escapar(erro.message) + "</p>"; }
}

async function excluirGrupo() {
  if (!confirm("Excluir este grupo?")) return;
  try { await api("/grupos/" + grupoSelecionado, { method: "DELETE" }); grupoSelecionado = null; renderGrupos(); }
  catch (erro) { alert(erro.message); }
}

async function abrirPermissoesUsuario(id) {
  const alvo = document.getElementById("perm-usuario");
  alvo.innerHTML = '<p class="carregando">Carregando…</p>';
  try {
    const dados = await api("/usuarios/" + id + "/permissoes");
    alvo.innerHTML = caixasPermissoes(dados.chaves, "u") +
      '<div class="acoes"><button id="salvar-perm-user" class="btn">Salvar permissões do usuário</button></div>';
    document.getElementById("salvar-perm-user").addEventListener("click", async () => {
      const chaves = Array.from(alvo.querySelectorAll("[data-perm=u]:checked")).map((c) => c.value);
      try { await api("/usuarios/" + id + "/permissoes", { method: "POST", body: { chaves } }); alert("Permissões do usuário salvas."); }
      catch (erro) { alert(erro.message); }
    });
  } catch (erro) { alvo.innerHTML = '<p class="aviso">' + escapar(erro.message) + "</p>"; }
}

/* ===================== Impressoras ===================== */

let impressoraSel = null;

async function renderImpressoras() {
  painel('<p class="carregando">Carregando…</p>');
  let dados;
  try { dados = await api("/impressoras"); } catch (e) { painel('<h2>Impressoras</h2><p class="aviso">' + escapar(e.message) + "</p>"); return; }
  estado.impressoras = dados.impressoras || [];
  const lista = estado.impressoras.length
    ? estado.impressoras.map((i) =>
        '<li class="item' + (i.id === impressoraSel ? " ativo" : "") + '" data-imp="' + i.id + '">' +
        "<strong>" + escapar(i.nome) + "</strong>" +
        '<span class="fraco">' + escapar(i.marca) + " · " + escapar(i.linguagem.toUpperCase()) + " · " + escapar(i.conexao) +
        (i.ativo ? "" : " · inativa") + "</span></li>").join("")
    : '<li class="fraco">Nenhuma impressora cadastrada.</li>';
  painel(
    '<div class="colunas"><section class="cartao">' +
      '<div class="cabeca"><h2>Impressoras</h2><button id="nova-imp" class="btn">+ Nova</button></div>' +
      '<ul class="lista" id="lista-imp">' + lista + "</ul></section>" +
      '<section class="cartao" id="form-imp"></section></div>'
  );
  document.getElementById("nova-imp").addEventListener("click", () => { impressoraSel = null; renderImpressoras(); });
  document.querySelectorAll("#lista-imp .item[data-imp]").forEach((el) =>
    el.addEventListener("click", () => { impressoraSel = Number(el.dataset.imp); renderImpressoras(); }));
  const item = impressoraSel ? estado.impressoras.find((x) => x.id === impressoraSel) : null;
  formImpressora(item || null);
}

function formImpressora(item) {
  const alvo = document.getElementById("form-imp");
  const i = item || { nome: "", marca: "zebra", modelo: "", linguagem: "zpl", conexao: "rede", endereco: "", porta: 9100, nome_local: "", dpi: 203, largura_mm: 100, altura_mm: 50, gap_mm: 3, margem_mm: 0, ativo: true };
  alvo.innerHTML =
    '<div class="cabeca"><h2>' + (item ? "Editar impressora" : "Nova impressora") + "</h2>" +
    (item ? '<button id="exc-imp" class="btn-perigo">Excluir</button>' : "") + "</div>" +
    '<label class="campo">Nome<input id="i-nome" value="' + escapar(i.nome) + '"></label>' +
    '<div class="dupla">' +
    '<label class="campo">Marca<select id="i-marca">' + opcoes([{ v: "zebra", t: "Zebra" }, { v: "elgin", t: "Elgin" }], i.marca) + "</select></label>" +
    '<label class="campo">Linguagem<select id="i-ling">' + opcoes([{ v: "zpl", t: "ZPL" }, { v: "epl", t: "EPL2" }], i.linguagem) + "</select></label></div>" +
    '<label class="campo">Modelo<input id="i-modelo" value="' + escapar(i.modelo) + '"></label>' +
    '<div class="dupla">' +
    '<label class="campo">Conexão<select id="i-conexao">' + opcoes([{ v: "rede", t: "Rede (IP)" }, { v: "usb", t: "USB (agente local)" }], i.conexao) + "</select></label>" +
    '<label class="campo">DPI<select id="i-dpi">' + opcoes([{ v: 203, t: "203" }, { v: 300, t: "300" }, { v: 600, t: "600" }], i.dpi) + "</select></label></div>" +
    '<div class="dupla" id="bloco-rede">' +
    '<label class="campo">IP<input id="i-endereco" value="' + escapar(i.endereco) + '" placeholder="192.168.0.10"></label>' +
    '<label class="campo">Porta<input id="i-porta" type="number" value="' + (i.porta || 9100) + '"></label></div>' +
    '<label class="campo" id="bloco-usb">Nome local (Windows)<input id="i-local" value="' + escapar(i.nome_local) + '" placeholder="ZDesigner ..."></label>' +
    '<div class="dupla">' +
    '<label class="campo">Largura (mm)<input id="i-larg" type="number" step="0.1" value="' + i.largura_mm + '"></label>' +
    '<label class="campo">Altura (mm)<input id="i-alt" type="number" step="0.1" value="' + i.altura_mm + '"></label></div>' +
    '<div class="dupla">' +
    '<label class="campo">Gap entre etiquetas (mm)<input id="i-gap" type="number" step="0.1" value="' + (i.gap_mm != null ? i.gap_mm : 3) + '"></label>' +
    '<label class="campo">Margem superior (mm)<input id="i-margem" type="number" step="0.1" value="' + (i.margem_mm != null ? i.margem_mm : 0) + '"></label></div>' +
    '<label class="caixa"><input type="checkbox" id="i-ativo"' + (i.ativo ? " checked" : "") + "> Ativa</label>" +
    '<div class="acoes"><button id="salvar-imp" class="btn">Salvar</button>' +
    (item ? '<button id="testar-imp" class="btn-sec">Testar</button>' : "") +
    '<span id="imp-msg" class="fraco"></span></div>';

  const toggle = () => {
    const rede = document.getElementById("i-conexao").value === "rede";
    document.getElementById("bloco-rede").style.display = rede ? "" : "none";
    document.getElementById("bloco-usb").style.display = rede ? "none" : "";
  };
  document.getElementById("i-conexao").addEventListener("change", toggle);
  toggle();

  const coletar = () => ({
    nome: document.getElementById("i-nome").value,
    marca: document.getElementById("i-marca").value,
    modelo: document.getElementById("i-modelo").value,
    linguagem: document.getElementById("i-ling").value,
    conexao: document.getElementById("i-conexao").value,
    endereco: document.getElementById("i-endereco").value,
    porta: Number(document.getElementById("i-porta").value) || 9100,
    nome_local: document.getElementById("i-local").value,
    dpi: Number(document.getElementById("i-dpi").value),
    largura_mm: Number(document.getElementById("i-larg").value) || 100,
    altura_mm: Number(document.getElementById("i-alt").value) || 50,
    gap_mm: Number(document.getElementById("i-gap").value) || 0,
    margem_mm: Number(document.getElementById("i-margem").value) || 0,
    ativo: document.getElementById("i-ativo").checked,
  });

  document.getElementById("salvar-imp").addEventListener("click", async () => {
    try {
      if (item) { await api("/impressoras/" + item.id, { method: "PUT", body: coletar() }); }
      else { const r = await api("/impressoras", { method: "POST", body: coletar() }); impressoraSel = r.id; }
      renderImpressoras();
    } catch (erro) { document.getElementById("imp-msg").textContent = erro.message; }
  });
  if (item) {
    document.getElementById("exc-imp").addEventListener("click", async () => {
      if (!confirm("Excluir esta impressora?")) return;
      try { await api("/impressoras/" + item.id, { method: "DELETE" }); impressoraSel = null; renderImpressoras(); } catch (erro) { alert(erro.message); }
    });
    document.getElementById("testar-imp").addEventListener("click", async () => {
      const msg = document.getElementById("imp-msg");
      msg.textContent = "Testando…";
      try { const r = await api("/impressoras/" + item.id + "/teste", { method: "POST" }); msg.textContent = (r.ok ? "✔ " : "✖ ") + r.mensagem; msg.className = r.ok ? "ok" : "aviso"; }
      catch (erro) { msg.textContent = erro.message; msg.className = "aviso"; }
    });
  }
}

/* ===================== Fontes de dados ===================== */

let fonteSel = null;

async function renderFontes() {
  painel('<p class="carregando">Carregando…</p>');
  let dados;
  try { dados = await api("/fontes"); } catch (e) { painel('<h2>Fontes de dados</h2><p class="aviso">' + escapar(e.message) + "</p>"); return; }
  estado.fontes = dados.fontes || [];
  const lista = estado.fontes.length
    ? estado.fontes.map((f) =>
        '<li class="item' + (f.id === fonteSel ? " ativo" : "") + '" data-fonte="' + f.id + '">' +
        "<strong>" + escapar(f.nome) + "</strong><span class=\"fraco\">" + escapar(f.tipo) + "</span></li>").join("")
    : '<li class="fraco">Nenhuma fonte cadastrada.</li>';
  painel(
    '<div class="colunas"><section class="cartao">' +
      '<div class="cabeca"><h2>Fontes</h2><button id="nova-fonte" class="btn">+ Nova</button></div>' +
      '<ul class="lista" id="lista-fonte">' + lista + "</ul></section>" +
      '<section class="cartao" id="form-fonte"></section></div>'
  );
  document.getElementById("nova-fonte").addEventListener("click", () => { fonteSel = null; renderFontes(); });
  document.querySelectorAll("#lista-fonte .item[data-fonte]").forEach((el) =>
    el.addEventListener("click", () => { fonteSel = Number(el.dataset.fonte); renderFontes(); }));
  formFonte(fonteSel ? estado.fontes.find((x) => x.id === fonteSel) : null);
}

function formFonte(item) {
  const alvo = document.getElementById("form-fonte");
  const f = item || { nome: "", tipo: "manual", config: "" };
  alvo.innerHTML =
    '<div class="cabeca"><h2>' + (item ? "Editar fonte" : "Nova fonte") + "</h2>" +
    (item ? '<button id="exc-fonte" class="btn-perigo">Excluir</button>' : "") + "</div>" +
    '<label class="campo">Nome<input id="f-nome" value="' + escapar(f.nome) + '"></label>' +
    '<label class="campo">Tipo<select id="f-tipo">' +
    opcoes([{ v: "manual", t: "Manual" }, { v: "csv", t: "CSV" }, { v: "consulta", t: "Consulta ao banco" }, { v: "http", t: "HTTP/JSON" }], f.tipo) +
    "</select></label>" +
    '<label class="campo">Configuração (JSON)<textarea id="f-config" rows="5" placeholder=\'{"url": "https://..."}\'>' + escapar(f.config) + "</textarea></label>" +
    '<div class="acoes"><button id="salvar-fonte" class="btn">Salvar</button><span id="fonte-msg" class="fraco"></span></div>';

  document.getElementById("salvar-fonte").addEventListener("click", async () => {
    const corpo = { nome: document.getElementById("f-nome").value, tipo: document.getElementById("f-tipo").value, config: document.getElementById("f-config").value };
    try {
      if (item) await api("/fontes/" + item.id, { method: "PUT", body: corpo });
      else { const r = await api("/fontes", { method: "POST", body: corpo }); fonteSel = r.id; }
      renderFontes();
    } catch (erro) { document.getElementById("fonte-msg").textContent = erro.message; }
  });
  if (item) {
    document.getElementById("exc-fonte").addEventListener("click", async () => {
      if (!confirm("Excluir esta fonte?")) return;
      try { await api("/fontes/" + item.id, { method: "DELETE" }); fonteSel = null; renderFontes(); } catch (erro) { alert(erro.message); }
    });
  }
}

/* ===================== Designer ===================== */

const ESCALA = 3.0;
let etq = null;
let arrastando = null;

function campoPadrao(tipo) {
  const base = { tipo, x_mm: 6, y_mm: 6, largura_mm: 40, altura_mm: 10, fonte: "A", tamanho: 30, rotacao: 0, alinhamento: "left", conteudo: "", tag: "", subtipo: "" };
  if (tipo === "texto") return Object.assign(base, { conteudo: "Texto", tamanho: 30 });
  if (tipo === "barcode") return Object.assign(base, { conteudo: "123456789012", tamanho: 80, largura_mm: 45, altura_mm: 15, subtipo: "code128" });
  if (tipo === "qr") return Object.assign(base, { conteudo: "https://apinil.com", tamanho: 4, largura_mm: 18, altura_mm: 18 });
  if (tipo === "linha") return Object.assign(base, { largura_mm: 60, altura_mm: 0, tamanho: 2 });
  if (tipo === "retangulo") return Object.assign(base, { largura_mm: 45, altura_mm: 25, tamanho: 2 });
  return base;
}

let escalaAtual = 4;
let zoomDesigner = "auto";

function calcularEscala() {
  const pxPorMm = 96 / 25.4; // tamanho real na tela
  if (zoomDesigner !== "auto") {
    const z = Number(zoomDesigner) || 100;
    return Math.max(1, Math.min(30, (pxPorMm * z) / 100));
  }
  const palco = document.querySelector(".etq-palco");
  const dispW = palco && palco.clientWidth > 0 ? palco.clientWidth - 40 : 640;
  const dispH = Math.max(280, Math.round(window.innerHeight * 0.6));
  const s = Math.min(dispW / (etq.largura_mm || 100), dispH / (etq.altura_mm || 50));
  // nunca menor que ~130% do tamanho real (fica difícil editar detalhes)
  return Math.max(5, Math.min(12, s));
}

function rotuloCampo(c) {
  const nomes = { texto: "Texto", barcode: "Código de barras", qr: "QR", linha: "Linha", retangulo: "Retângulo", imagem: "Imagem" };
  return nomes[c.tipo] || c.tipo;
}

function desenharCamposLista() {
  const alvo = document.getElementById("lista-campos");
  if (!alvo || !etq) return;
  if (!etq.campos.length) {
    alvo.innerHTML = '<li class="fraco">Nenhum campo. Use os botões “+ Texto”, “+ Linha”…</li>';
    return;
  }
  alvo.innerHTML = etq.campos.map((c, idx) =>
    '<li class="campo-item' + (idx === etq.selecionado ? " ativo" : "") + '" data-campo="' + idx + '">' +
    "<span><strong>" + rotuloCampo(c) + "</strong> " +
    '<span class="fraco">' + (c.tag ? "{{" + escapar(c.tag) + "}}" : escapar((c.conteudo || "").slice(0, 20) || "—")) + "</span></span>" +
    '<button class="btn-perigo btn-mini" data-excluir="' + idx + '" title="Excluir este campo">×</button></li>').join("");
  alvo.querySelectorAll(".campo-item").forEach((el) =>
    el.addEventListener("click", (ev) => {
      if (ev.target.hasAttribute("data-excluir")) return;
      etq.selecionado = Number(el.dataset.campo);
      desenharCanvas(); desenharProps(); desenharCamposLista();
    }));
  alvo.querySelectorAll("[data-excluir]").forEach((b) =>
    b.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const idx = Number(b.dataset.excluir);
      if (!confirm("Excluir este campo da etiqueta?")) return;
      etq.campos.splice(idx, 1);
      etq.selecionado = -1;
      desenharCanvas(); desenharProps(); desenharCamposLista();
    }));
}

function dotsParaPx(dots) { return (Number(dots) || 0) / ((etq && etq.dpi) || 203) * 25.4 * escalaAtual; }

async function renderDesigner() {
  painel('<p class="carregando">Carregando…</p>');
  let dados;
  try { dados = await api("/modelos"); } catch (e) { painel('<h2>Designer</h2><p class="aviso">' + escapar(e.message) + "</p>"); return; }
  estado.modelos = dados.modelos || [];
  const opcoesEtq = estado.modelos.map((m) =>
    '<option value="' + m.id + '"' + (etq && etq.id === m.id ? " selected" : "") + ">" + escapar(m.nome) + "</option>").join("");
  painel(
    '<section class="cartao designer-full">' +
      '<div class="designer-topo">' +
        '<label class="campo" style="margin:0;flex:1">Etiqueta<select id="sel-etq">' +
        (opcoesEtq || '<option value="">(nenhuma)</option>') + "</select></label>" +
        '<label class="campo" style="margin:0;width:170px">Zoom (edição)<select id="sel-zoom">' +
        opcoes([{ v: "auto", t: "Ajustar à tela" }, { v: 100, t: "100% (real)" }, { v: 150, t: "150%" }, { v: 200, t: "200%" }, { v: 300, t: "300%" }, { v: 400, t: "400%" }], zoomDesigner) +
        "</select></label>" +
        '<div class="acoes" style="margin:0">' +
        '<button id="nova-etq" class="btn">+ Nova</button>' +
        '<button id="nova-padrao" class="btn-sec">+ Padrão</button></div>' +
      "</div>" +
      '<div id="area-designer"></div>' +
    "</section>"
  );
  document.getElementById("nova-etq").addEventListener("click", novaEtiqueta);
  document.getElementById("nova-padrao").addEventListener("click", novaEtiquetaPadrao);
  const sel = document.getElementById("sel-etq");
  if (sel) sel.addEventListener("change", (e) => { if (e.target.value) abrirEtiqueta(Number(e.target.value)); });
  const zoom = document.getElementById("sel-zoom");
  if (zoom) zoom.addEventListener("change", (e) => { zoomDesigner = e.target.value; desenharCanvas(); });
  if (etq) desenharDesigner();
  else if (estado.modelos.length) abrirEtiqueta(estado.modelos[0].id);
  else document.getElementById("area-designer").innerHTML = '<p class="fraco">Crie uma etiqueta com “+ Nova” ou “+ Padrão”.</p>';
}

async function novaEtiqueta() {
  const nome = prompt("Nome da etiqueta:");
  if (!nome) return;
  try {
    const r = await api("/modelos", { method: "POST", body: { nome, largura_mm: 100, altura_mm: 50, dpi: 203, campos: [] } });
    etq = null;
    await renderDesigner();
    await abrirEtiqueta(r.id);
  } catch (erro) { alert(erro.message); }
}

async function novaEtiquetaPadrao() {
  const nome = prompt("Nome da etiqueta padrão:", "Etiqueta padrão");
  if (!nome) return;
  try {
    const r = await api("/modelos/padrao", { method: "POST", body: { nome } });
    etq = null;
    await renderDesigner();
    await abrirEtiqueta(r.id);
  } catch (erro) { alert(erro.message); }
}

async function abrirEtiqueta(id) {
  try {
    const m = await api("/modelos/" + id);
    m.selecionado = m.campos.length ? 0 : -1;
    etq = m;
    if (!document.getElementById("area-designer")) { renderDesigner(); return; }
    const sel = document.getElementById("sel-etq");
    if (sel) sel.value = String(id);
    desenharDesigner();
  } catch (erro) { alert(erro.message); }
}

function desenharDesigner() {
  const area = document.getElementById("area-designer");
  if (!area || !etq) return;
  const larguraPx = Math.round(etq.largura_mm * escalaAtual);
  const alturaPx = Math.round(etq.altura_mm * escalaAtual);
  area.innerHTML =
    '<div class="cabeca"><h2>' + escapar(etq.nome) + "</h2>" +
    (etq.origem === "importado" ? '<span class="fraco">importada' + (etq.arquivo_nome ? " de " + escapar(etq.arquivo_nome) : "") + "</span>" : "") +
    '<button id="exc-etq" class="btn-perigo">Excluir</button></div>' +
    '<div class="dupla">' +
    '<label class="campo">Nome<input id="e-nome" value="' + escapar(etq.nome) + '"></label>' +
    '<label class="campo">DPI<select id="e-dpi">' + opcoes([{ v: 203, t: "203" }, { v: 300, t: "300" }, { v: 600, t: "600" }], etq.dpi) + "</select></label></div>" +
    '<div class="dupla">' +
    '<label class="campo">Largura (mm)<input id="e-larg" type="number" step="0.1" value="' + etq.largura_mm + '"></label>' +
    '<label class="campo">Altura (mm)<input id="e-alt" type="number" step="0.1" value="' + etq.altura_mm + '"></label></div>' +
    ((etq.artefato_epl || etq.artefato_zpl) ? '<label class="caixa"><input type="checkbox" id="e-fidelidade"' + (etq.fidelidade ? " checked" : "") + "> Imprimir o código importado como veio (fidelidade total)</label>" : "") +
    ((etq.artefato_epl || etq.artefato_zpl) && etq.fidelidade
      ? '<p class="fraco">Etiqueta importada: a impressão usa o código original do BarTender. Para criar/editar um layout, use <a href="#/designer">+ Nova</a> ou desmarque a fidelidade (os campos interpretados são aproximados).</p>'
      : '<div class="barra-designer">' +
        '<button class="btn-sec" data-add="texto">+ Texto</button>' +
        '<button class="btn-sec" data-add="barcode">+ Código de barras</button>' +
        '<button class="btn-sec" data-add="qr">+ QR</button>' +
        '<button class="btn-sec" data-add="linha">+ Linha</button>' +
        '<button class="btn-sec" data-add="retangulo">+ Retângulo</button></div>') +
    '<div class="designer-editor">' +
    '<div class="designer-canvas-col">' +
    '<div class="etq-palco"><div class="etq-canvas" id="etq-canvas"></div></div>' +
    '<p class="fraco" style="text-align:center">' + etq.largura_mm + " × " + etq.altura_mm + " mm · " + etq.dpi + " dpi" +
    ((etq.artefato_epl || etq.artefato_zpl) && etq.fidelidade ? " · exibindo a etiqueta importada" : "") + "</p>" +
    "</div>" +
    '<aside class="designer-lateral">' +
    '<div class="bloco"><h3>Propriedades do campo</h3><div id="etq-props"></div></div>' +
    '<div class="bloco"><h3>Campos da etiqueta</h3><ul class="lista" id="lista-campos"></ul></div>' +
    "</aside></div>" +
    '<div class="acoes"><button id="salvar-etq" class="btn">Salvar</button>' +
    '<button id="gerar-zpl" class="btn-sec">Ver ZPL</button>' +
    '<button id="gerar-epl" class="btn-sec">Ver EPL</button>' +
    '<button id="regerar-previa" class="btn-sec">Atualizar prévia</button></div>' +
    '<div id="etq-codigo" class="codigo"></div>' +
    '<div class="bloco"><h3>Dados (tags)</h3><div id="etq-dados"></div></div>';

  document.getElementById("e-dpi").addEventListener("change", (e) => { etq.dpi = Number(e.target.value); });
  document.getElementById("e-larg").addEventListener("change", (e) => { etq.largura_mm = Number(e.target.value) || 100; desenharCanvas(); });
  document.getElementById("e-alt").addEventListener("change", (e) => { etq.altura_mm = Number(e.target.value) || 50; desenharCanvas(); });
  document.querySelectorAll("[data-add]").forEach((b) => b.addEventListener("click", () => adicionarCampo(b.dataset.add)));
  document.getElementById("salvar-etq").addEventListener("click", salvarEtiqueta);
  document.getElementById("exc-etq").addEventListener("click", excluirEtiqueta);
  document.getElementById("gerar-zpl").addEventListener("click", () => gerarCodigo("zpl"));
  document.getElementById("gerar-epl").addEventListener("click", () => gerarCodigo("epl"));
  document.getElementById("regerar-previa").addEventListener("click", () => {
    const f = document.getElementById("e-fidelidade");
    etq.fidelidade = f ? f.checked : etq.fidelidade;
    gerarFundo().then(desenharCanvas);
  });

  desenharCanvas();
  desenharProps();
  desenharDados();
  desenharCamposLista();
  gerarFundo().then(desenharCanvas);
  setTimeout(desenharCanvas, 60); // recalcula a escala depois do layout assentar
}

/** Gera a imagem fiel da etiqueta (código importado) para usar como fundo do canvas. */
async function gerarFundo() {
  if (!etq) return;
  etq._fundo = null;
  const artefato = etq.artefato_epl || etq.artefato_zpl;
  if (!(etq.fidelidade && artefato)) return;
  try {
    const linguagem = etq.artefato_epl ? "epl" : "zpl";
    const img = imagemPrevia(artefato, linguagem);
    if (img) etq._fundo = img.url;
  } catch (e) { /* sem fundo */ }
}

function desenharCanvas() {
  const canvas = document.getElementById("etq-canvas");
  if (!canvas) return;
  escalaAtual = calcularEscala();
  canvas.style.width = Math.round(etq.largura_mm * escalaAtual) + "px";
  canvas.style.height = Math.round(etq.altura_mm * escalaAtual) + "px";
  canvas.innerHTML = "";
  if (etq._fundo) {
    const fundo = document.createElement("img");
    fundo.className = "etq-fundo";
    fundo.src = etq._fundo;
    canvas.appendChild(fundo);
  }
  const soImagem = Boolean(etq._fundo);
  if (!soImagem) etq.campos.forEach((c, idx) => {
    const el = document.createElement("div");
    el.className = "etq-campo" + (idx === etq.selecionado ? " sel" : "");
    el.dataset.idx = idx;
    el.style.left = (c.x_mm * escalaAtual) + "px";
    el.style.top = (c.y_mm * escalaAtual) + "px";
    el.style.width = Math.max(12, c.largura_mm * escalaAtual) + "px";
    if (c.tipo === "texto") {
      el.style.height = "auto";
      el.style.fontSize = Math.max(7, dotsParaPx(c.tamanho)) + "px";
      el.textContent = c.tag ? "{{" + c.tag + "}}" : (c.conteudo || "(texto)");
    } else if (c.tipo === "barcode") {
      el.style.height = Math.max(14, c.altura_mm * escalaAtual) + "px";
      el.classList.add("etq-barcode");
      el.textContent = (c.subtipo || "code128") + ": " + (c.tag ? "{{" + c.tag + "}}" : (c.conteudo || ""));
    } else if (c.tipo === "qr") {
      el.style.height = Math.max(14, c.altura_mm * escalaAtual) + "px";
      el.classList.add("etq-qr");
      el.textContent = c.tag ? "{{" + c.tag + "}}" : "QR";
    } else if (c.tipo === "linha") {
      el.style.height = Math.max(2, c.tamanho) + "px";
      el.classList.add("etq-linha");
    } else if (c.tipo === "retangulo") {
      el.style.height = Math.max(8, c.altura_mm * escalaAtual) + "px";
      el.classList.add("etq-ret");
    }
    el.addEventListener("mousedown", (ev) => iniciarArrasto(ev, idx));
    canvas.appendChild(el);
  });
  canvas.addEventListener("mousedown", (ev) => {
    if (ev.target === canvas) { etq.selecionado = -1; desenharCanvas(); desenharProps(); }
  });
}

function iniciarArrasto(ev, idx) {
  ev.preventDefault();
  etq.selecionado = idx;
  desenharCanvas();
  desenharProps();
  const canvas = document.getElementById("etq-canvas");
  const inicio = { x: ev.clientX, y: ev.clientY, mx: etq.campos[idx].x_mm, my: etq.campos[idx].y_mm };
  arrastando = idx;
  const mover = (e) => {
    const campo = etq.campos[arrastando];
    campo.x_mm = Math.max(0, Math.round((inicio.mx + (e.clientX - inicio.x) / escalaAtual) * 10) / 10);
    campo.y_mm = Math.max(0, Math.round((inicio.my + (e.clientY - inicio.y) / escalaAtual) * 10) / 10);
    const el = canvas.querySelector('[data-idx="' + arrastando + '"]');
    if (el) { el.style.left = (campo.x_mm * escalaAtual) + "px"; el.style.top = (campo.y_mm * escalaAtual) + "px"; }
  };
  const soltar = () => { document.removeEventListener("mousemove", mover); document.removeEventListener("mouseup", soltar); arrastando = null; desenharProps(); };
  document.addEventListener("mousemove", mover);
  document.addEventListener("mouseup", soltar);
}

function desenharProps() {
  const alvo = document.getElementById("etq-props");
  if (!alvo) return;
  const idx = etq.selecionado;
  if (idx < 0 || !etq.campos[idx]) { alvo.innerHTML = '<p class="fraco">Clique num campo para editar.</p>'; return; }
  const c = etq.campos[idx];
  const num = (id, rotulo, valor, passo) =>
    '<label class="campo">' + rotulo + '<input id="' + id + '" type="number" step="' + (passo || 0.5) + '" value="' + valor + '"></label>';
  let html = '<div class="dupla">' + num("p-x", "X (mm)", c.x_mm) + num("p-y", "Y (mm)", c.y_mm) + "</div>";
  if (c.tipo === "texto") {
    html += '<label class="campo">Conteúdo<input id="p-conteudo" value="' + escapar(c.conteudo) + '"></label>';
    html += '<label class="campo">Tag de dados<input id="p-tag" value="' + escapar(c.tag) + '" placeholder="ex.: produto, preco, codigo"></label>';
    html += '<div class="dupla">' + num("p-tam", "Altura (pontos)", c.tamanho, 1) + num("p-larg", "Largura (mm)", c.largura_mm) + "</div>";
    html += '<label class="campo">Rotação<select id="p-rot">' + opcoes([{ v: 0, t: "0°" }, { v: 90, t: "90°" }, { v: 180, t: "180°" }, { v: 270, t: "270°" }], c.rotacao) + "</select></label>";
  } else if (c.tipo === "barcode") {
    html += '<label class="campo">Conteúdo<input id="p-conteudo" value="' + escapar(c.conteudo) + '"></label>';
    html += '<label class="campo">Tag de dados<input id="p-tag" value="' + escapar(c.tag) + '" placeholder="ex.: produto, preco, codigo"></label>';
    html += '<label class="campo">Tipo<select id="p-sub">' + opcoes([{ v: "code128", t: "Code 128" }, { v: "ean13", t: "EAN-13" }, { v: "code39", t: "Code 39" }], c.subtipo) + "</select></label>";
    html += '<div class="dupla">' + num("p-alt", "Altura (mm)", c.altura_mm) + num("p-larg", "Largura (mm)", c.largura_mm) + "</div>";
  } else if (c.tipo === "qr") {
    html += '<label class="campo">Conteúdo<input id="p-conteudo" value="' + escapar(c.conteudo) + '"></label>';
    html += '<label class="campo">Tag de dados<input id="p-tag" value="' + escapar(c.tag) + '" placeholder="ex.: produto, preco, codigo"></label>';
    html += '<div class="dupla">' + num("p-alt", "Tamanho (mm)", c.altura_mm) + num("p-tam", "Módulo", c.tamanho, 1) + "</div>";
  } else {
    html += '<div class="dupla">' + num("p-larg", "Largura (mm)", c.largura_mm) + num("p-alt", "Altura (mm)", c.altura_mm) + "</div>";
    html += num("p-tam", "Espessura (pontos)", c.tamanho, 1);
  }
  html += '<div class="acoes"><button id="p-aplicar" class="btn">Aplicar</button>' +
    '<button id="p-excluir" class="btn-perigo">Remover campo</button></div>';
  alvo.innerHTML = html;
  document.getElementById("p-aplicar").addEventListener("click", () => {
    const val = (id) => { const el = document.getElementById(id); return el ? el.value : null; };
    c.x_mm = Number(val("p-x")) || 0; c.y_mm = Number(val("p-y")) || 0;
    if (val("p-conteudo") !== null) c.conteudo = val("p-conteudo");
    if (val("p-tag") !== null) c.tag = val("p-tag");
    if (val("p-sub") !== null) c.subtipo = val("p-sub");
    if (val("p-rot") !== null) c.rotacao = Number(val("p-rot"));
    if (val("p-tam") !== null) c.tamanho = Number(val("p-tam")) || 0;
    if (val("p-larg") !== null) c.largura_mm = Number(val("p-larg")) || 0;
    if (val("p-alt") !== null) c.altura_mm = Number(val("p-alt")) || 0;
    desenharCanvas(); desenharProps();
  });
  document.getElementById("p-excluir").addEventListener("click", () => {
    etq.campos.splice(idx, 1); etq.selecionado = -1; desenharCanvas(); desenharProps();
  });
}

function adicionarCampo(tipo) {
  etq.campos.push(campoPadrao(tipo));
  etq.selecionado = etq.campos.length - 1;
  desenharCanvas(); desenharProps();
}

async function salvarEtiqueta() {
  const nome = document.getElementById("e-nome").value;
  const fidelidadeEl = document.getElementById("e-fidelidade");
  const fidelidade = fidelidadeEl ? fidelidadeEl.checked : Boolean(etq.fidelidade);
  const corpo = { nome, descricao: "", largura_mm: etq.largura_mm, altura_mm: etq.altura_mm, dpi: etq.dpi, fidelidade, campos: etq.campos };
  try {
    if (etq.id) await api("/modelos/" + etq.id, { method: "PUT", body: corpo });
    else { const r = await api("/modelos", { method: "POST", body: corpo }); etq.id = r.id; }
    etq.nome = nome;
    alert("Etiqueta salva.");
    renderDesigner();
  } catch (erro) { alert(erro.message); }
}

async function excluirEtiqueta() {
  if (!confirm("Excluir esta etiqueta?")) return;
  try { await api("/modelos/" + etq.id, { method: "DELETE" }); etq = null; renderDesigner(); }
  catch (erro) { alert(erro.message); }
}

async function gerarCodigo(linguagem) {
  const alvo = document.getElementById("etq-codigo");
  alvo.textContent = "Gerando…";
  try {
    const r = await api("/modelos/gerar", {
      method: "POST",
      body: { largura_mm: etq.largura_mm, altura_mm: etq.altura_mm, dpi: etq.dpi, linguagem, campos: etq.campos },
    });
    alvo.textContent = r.codigo;
  } catch (erro) { alvo.textContent = erro.message; }
}

/* ===================== Dados (tags / fontes) ===================== */

async function desenharDados() {
  const alvo = document.getElementById("etq-dados");
  if (!alvo || !etq) return;
  let listaFontes = [];
  try { listaFontes = (await api("/fontes")).fontes || []; } catch (e) { /* sem permissão de fontes */ }
  const usadas = Array.from(new Set(etq.campos.map((c) => (c.tag || "").trim()).filter(Boolean)));
  alvo.innerHTML =
    '<p class="fraco">Tags usadas: ' +
    (usadas.length ? usadas.map((t) => "<code>{{" + escapar(t) + "}}</code>").join(" ") : "nenhuma — defina a tag de um campo abaixo") +
    "</p>" +
    '<div class="dupla"><label class="campo">Fonte de dados<select id="d-fonte"><option value="">Selecione…</option>' +
    listaFontes.map((f) => '<option value="' + f.id + '">' + escapar(f.nome) + " (" + escapar(f.tipo) + ")</option>").join("") +
    '</select></label><label class="campo">Linguagem<select id="d-ling">' +
    opcoes([{ v: "zpl", t: "ZPL (Zebra)" }, { v: "epl", t: "EPL2 (Elgin)" }], "zpl") +
    '</select></label></div>' +
    '<div class="acoes"><button id="d-buscar" class="btn-sec">Buscar valores</button>' +
    '<button id="d-lote" class="btn-sec">Gerar lote</button><span id="d-msg" class="fraco"></span></div>' +
    '<div id="d-resultado"></div>';
  document.getElementById("d-buscar").addEventListener("click", buscarValores);
  document.getElementById("d-lote").addEventListener("click", gerarLote);
}

function linguagemDados() {
  const el = document.getElementById("d-ling");
  return el ? el.value : "zpl";
}

async function gerarComValores(valores, linguagem) {
  if (etq.id) {
    const r = await api("/modelos/" + etq.id + "/preencher", { method: "POST", body: { valores, linguagem } });
    return r.codigo;
  }
  const campos = etq.campos.map((c) => {
    const n = Object.assign({}, c);
    const t = (c.tag || "").trim();
    if (t && Object.prototype.hasOwnProperty.call(valores, t)) n.conteudo = valores[t];
    return n;
  });
  const r = await api("/modelos/gerar", {
    method: "POST",
    body: { largura_mm: etq.largura_mm, altura_mm: etq.altura_mm, dpi: etq.dpi, linguagem, campos },
  });
  return r.codigo;
}

async function buscarValores() {
  const fid = document.getElementById("d-fonte").value;
  const msg = document.getElementById("d-msg");
  const res = document.getElementById("d-resultado");
  res.innerHTML = "";
  if (!fid) { msg.textContent = "Escolha uma fonte de dados."; return; }
  msg.textContent = "Buscando…";
  try {
    const d = await api("/fontes/" + fid + "/valores", { method: "POST", body: { limite: 50 } });
    estado.registros = d.registros || [];
    if (!estado.registros.length) { msg.textContent = "Nenhum registro retornado."; return; }
    msg.textContent = d.total + " registro(s).";
    res.innerHTML =
      '<table class="tabela"><thead><tr>' +
      d.campos.map((c) => "<th>" + escapar(c) + "</th>").join("") + "<th></th></tr></thead><tbody>" +
      estado.registros.map((r, i) =>
        '<tr><td>' + d.campos.map((c) => escapar(r[c] == null ? "" : r[c])).join("</td><td>") +
        '</td><td><button class="btn-sec" data-prev="' + i + '">Ver etiqueta</button></td></tr>').join("") +
      "</tbody></table>";
    res.querySelectorAll("[data-prev]").forEach((b) =>
      b.addEventListener("click", () => preencherRegistro(Number(b.dataset.prev))));
  } catch (erro) { msg.textContent = erro.message; }
}

async function preencherRegistro(i) {
  const registro = estado.registros[i];
  const alvo = document.getElementById("etq-codigo");
  alvo.textContent = "Gerando…";
  try {
    alvo.textContent = await gerarComValores(registro, linguagemDados());
    alvo.scrollIntoView({ block: "center" });
  } catch (erro) { alvo.textContent = erro.message; }
}

async function gerarLote() {
  const fid = document.getElementById("d-fonte").value;
  const msg = document.getElementById("d-msg");
  const alvo = document.getElementById("etq-codigo");
  if (!fid) { msg.textContent = "Escolha uma fonte de dados."; return; }
  msg.textContent = "Gerando lote…";
  try {
    if (etq.id) {
      const r = await api("/modelos/" + etq.id + "/lote", {
        method: "POST", body: { fonte_id: Number(fid), linguagem: linguagemDados(), limite: 200 },
      });
      alvo.textContent = r.codigo_geral || "(sem registros)";
      msg.textContent = r.total + " etiqueta(s) gerada(s) de " + r.fonte + ".";
    } else {
      if (!estado.registros || !estado.registros.length) { msg.textContent = "Busque os valores primeiro."; return; }
      const partes = [];
      for (const reg of estado.registros) partes.push(await gerarComValores(reg, linguagemDados()));
      alvo.textContent = partes.join("\n");
      msg.textContent = partes.length + " etiqueta(s) gerada(s).";
    }
    alvo.scrollIntoView({ block: "center" });
  } catch (erro) { msg.textContent = erro.message; }
}

/* ===================== Importar ===================== */

async function renderImportar() {
  painel(
    '<section class="cartao">' +
      '<div class="cabeca"><h2>Colar ZPL / EPL</h2></div>' +
      '<div class="dupla"><label class="campo">Nome<input id="im-nome" placeholder="Nome da etiqueta"></label>' +
      '<label class="campo">Linguagem<select id="im-ling">' +
      opcoes([{ v: "zpl", t: "ZPL (Zebra)" }, { v: "epl", t: "EPL2 (Elgin)" }], "zpl") + "</select></label></div>" +
      '<label class="campo">Conteúdo<textarea id="im-conteudo" rows="8" placeholder="^XA&#10;^FO48,40^A0N,30,18^FDTexto^FS&#10;^XZ"></textarea></label>' +
      '<div class="acoes"><button id="im-importar" class="btn">Importar</button>' +
      '<button id="im-previa" class="btn-sec">Ver prévia (tamanho real)</button><span id="im-msg" class="fraco"></span></div>' +
      '<div id="im-previa-area"></div>' +
    "</section>" +
    '<section class="cartao" style="margin-top:16px">' +
      '<div class="cabeca"><h2>Enviar arquivo</h2></div>' +
      '<p class="fraco">ZPL/EPL (.zpl, .epl, .prn, .txt) viram etiquetas editáveis. ' +
      "Arquivos BarTender/ZebraDesigner (<code>.btw</code>, <code>.lbl</code>) entram na fila de conversão do agente Windows.</p>" +
      '<label class="campo">Arquivo<input type="file" id="im-arquivo" accept=".btw,.lbl,.zpl,.epl,.prn,.txt"></label>' +
      '<div class="acoes"><button id="im-enviar" class="btn">Enviar arquivo</button><span id="im-msg2" class="fraco"></span></div>' +
    "</section>" +
    '<section class="cartao" style="margin-top:16px"><div class="cabeca"><h2>Conversões (.btw / .lbl)</h2>' +
      '<button id="im-atualizar" class="btn-sec">Atualizar</button></div><div id="im-conversoes"></div></section>'
  );
  document.getElementById("im-importar").addEventListener("click", importarTexto);
  document.getElementById("im-previa").addEventListener("click", previaImportar);
  document.getElementById("im-enviar").addEventListener("click", enviarArquivo);
  document.getElementById("im-arquivo").addEventListener("change", (e) => previaArquivo(e.target.files[0]));
  document.getElementById("im-atualizar").addEventListener("click", carregarConversoes);
  carregarConversoes();
}

async function importarTexto() {
  const msg = document.getElementById("im-msg");
  const corpo = {
    nome: document.getElementById("im-nome").value || "Etiqueta importada",
    linguagem: document.getElementById("im-ling").value,
    conteudo: document.getElementById("im-conteudo").value,
  };
  if (!corpo.conteudo.trim()) { msg.textContent = "Cole o conteúdo."; return; }
  msg.textContent = "Importando…";
  try {
    const r = await api("/importar/texto", { method: "POST", body: corpo });
    msg.textContent = "✔ Importada com " + r.campos + " campo(s).";
    msg.className = "ok";
    setTimeout(() => abrirEtiquetaEIr(r.id), 600);
  } catch (erro) { msg.textContent = erro.message; msg.className = "aviso"; }
}

function previaImportar() {
  const area = document.getElementById("im-previa-area");
  const ling = document.getElementById("im-ling").value;
  const codigo = document.getElementById("im-conteudo").value;
  if (!codigo.trim()) {
    area.innerHTML = '<p class="fraco">Cole o conteúdo ZPL/EPL para ver a prévia.</p>';
    return;
  }
  area.innerHTML = previaHtml(codigo, ling, null, null, 0);
}

async function previaArquivo(arquivo) {
  const area = document.getElementById("im-previa-area");
  if (!arquivo) return;
  const ext = (arquivo.name.split(".").pop() || "").toLowerCase();
  if (["zpl", "epl", "prn", "txt"].indexOf(ext) < 0) {
    area.innerHTML = '<p class="fraco">A prévia está disponível para arquivos ZPL/EPL.</p>';
    return;
  }
  try {
    const buf = new Uint8Array(await arquivo.arrayBuffer());
    let texto = "";
    for (let i = 0; i < buf.length; i++) texto += String.fromCharCode(buf[i]);
    area.innerHTML = previaHtml(texto, ext === "epl" ? "epl" : "zpl", null, null, 0);
  } catch (e) {
    area.innerHTML = '<p class="aviso">Não foi possível ler o arquivo.</p>';
  }
}

async function enviarArquivo() {
  const msg = document.getElementById("im-msg2");
  const campo = document.getElementById("im-arquivo");
  if (!campo.files.length) { msg.textContent = "Escolha um arquivo."; return; }
  msg.textContent = "Enviando…";
  const dados = new FormData();
  dados.append("arquivo", campo.files[0]);
  try {
    const resposta = await fetch(BASE + "/api/importar/arquivo", { method: "POST", body: dados, credentials: "same-origin" });
    const json = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(json.detail || "Falha no envio.");
    if (json.conversao) {
      msg.textContent = "✔ Enviado. Aguardando conversão do agente.";
      carregarConversoes();
    } else {
      msg.textContent = "✔ Importada com " + json.campos + " campo(s).";
      setTimeout(() => abrirEtiquetaEIr(json.id), 600);
    }
    msg.className = "ok";
  } catch (erro) { msg.textContent = erro.message; msg.className = "aviso"; }
}

async function abrirEtiquetaEIr(id) {
  try { await abrirEtiqueta(id); location.hash = "#/designer"; }
  catch (erro) { alert(erro.message); }
}

async function carregarConversoes() {
  const alvo = document.getElementById("im-conversoes");
  if (!alvo) return;
  alvo.innerHTML = '<p class="carregando">Carregando…</p>';
  try {
    const dados = await api("/importar/conversoes");
    const lista = dados.conversoes || [];
    alvo.innerHTML = lista.length
      ? '<table class="tabela"><thead><tr><th>Etiqueta</th><th>Arquivo</th><th>Status</th><th>Mensagem</th><th></th></tr></thead><tbody>' +
        lista.map((c) =>
          "<tr><td>" + escapar(c.nome) + "</td><td>" + escapar(c.arquivo_nome) + "</td><td>" + escapar(c.status) + "</td>" +
          "<td>" + escapar(c.mensagem) + "</td><td>" +
          '<button class="btn-sec" data-abrir="' + c.modelo_id + '">Abrir</button></td></tr>').join("") +
        "</tbody></table>"
      : '<p class="fraco">Nenhuma conversão pendente.</p>';
    alvo.querySelectorAll("[data-abrir]").forEach((b) =>
      b.addEventListener("click", () => abrirEtiquetaEIr(Number(b.dataset.abrir))));
  } catch (erro) { alvo.innerHTML = '<p class="aviso">' + escapar(erro.message) + "</p>"; }
}

/* ===================== Imprimir ===================== */

async function renderImprimir() {
  painel('<p class="carregando">Carregando…</p>');
  let modelos, impressoras, listaFontes;
  try {
    [modelos, impressoras, listaFontes] = await Promise.all([api("/modelos"), api("/impressoras"), api("/fontes")]);
  } catch (erro) {
    painel('<h2>Imprimir</h2><p class="aviso">' + escapar(erro.message) + "</p>");
    return;
  }
  estado.modelos = modelos.modelos || [];
  estado.impressoras = impressoras.impressoras || [];
  estado.fontes = listaFontes.fontes || [];
  if (!estado.modelos.length || !estado.impressoras.length) {
    painel('<h2>Imprimir</h2><p class="aviso">Cadastre ao menos uma etiqueta e uma impressora.</p>');
    return;
  }
  painel(
    '<section class="cartao">' +
      '<div class="cabeca"><h2>Imprimir etiqueta</h2></div>' +
      '<div class="dupla">' +
      '<label class="campo">Etiqueta<select id="pr-modelo">' +
      estado.modelos.map((m) => '<option value="' + m.id + '">' + escapar(m.nome) + "</option>").join("") + "</select></label>" +
      '<label class="campo">Impressora<select id="pr-impressora">' +
      estado.impressoras.map((i) => '<option value="' + i.id + '">' + escapar(i.nome) + " (" + escapar(i.marca) + " · " + escapar(i.linguagem.toUpperCase()) + ")</option>").join("") + "</select></label></div>" +
      '<div class="dupla">' +
      '<label class="campo">Quantidade<input id="pr-qtd" type="number" min="1" value="1"></label>' +
      '<label class="campo">Rotação<select id="pr-rot">' +
      opcoes([{ v: 0, t: "Normal" }, { v: 90, t: "90° (girar)" }, { v: 180, t: "180°" }, { v: 270, t: "270°" }], 0) +
      "</select></label></div>" +
      '<label class="campo">Linguagem<select id="pr-ling">' +
      opcoes([{ v: "zpl", t: "ZPL (Zebra)" }, { v: "epl", t: "EPL2 (Elgin)" }], "zpl") + "</select></label>" +
      '<label class="campo">Fonte de dados (opcional — imprime 1 por registro)<select id="pr-fonte"><option value="">— nenhuma (dados fixos) —</option>' +
      estado.fontes.map((f) => '<option value="' + f.id + '">' + escapar(f.nome) + "</option>").join("") + "</select></label>" +
      '<div class="acoes"><button id="pr-previa" class="btn-sec">Ver prévia</button>' +
      '<button id="pr-imprimir" class="btn">Imprimir</button><span id="pr-msg" class="fraco"></span></div>' +
      '<div id="pr-previa-area"></div>' +
      '<details><summary class="fraco">Ver o código gerado</summary><div id="pr-codigo" class="codigo"></div></details>' +
    "</section>" +
    '<section class="cartao" style="margin-top:16px"><div class="cabeca"><h2>Histórico</h2>' +
      '<button id="pr-atualizar" class="btn-sec">Atualizar</button></div><div id="pr-historico"></div></section>'
  );
  document.getElementById("pr-impressora").addEventListener("change", ajustarLinguagem);
  document.getElementById("pr-previa").addEventListener("click", previaImpressao);
  document.getElementById("pr-imprimir").addEventListener("click", enviarImpressao);
  document.getElementById("pr-atualizar").addEventListener("click", carregarHistorico);
  ajustarLinguagem();
  carregarHistorico();
}

function ajustarLinguagem() {
  const id = Number(document.getElementById("pr-impressora").value);
  const imp = estado.impressoras.find((i) => i.id === id);
  if (imp) document.getElementById("pr-ling").value = imp.linguagem;
}

async function previaImpressao() {
  const alvo = document.getElementById("pr-codigo");
  const area = document.getElementById("pr-previa-area");
  const mid = Number(document.getElementById("pr-modelo").value);
  const ling = document.getElementById("pr-ling").value;
  const fid = document.getElementById("pr-fonte").value;
  area.innerHTML = '<p class="carregando">Gerando…</p>';
  alvo.textContent = "";
  try {
    const modelo = await api("/modelos/" + mid);
    const artefato = ling === "epl" ? modelo.artefato_epl : modelo.artefato_zpl;
    let codigo = "";
    if (modelo.fidelidade && artefato) {
      // Etiqueta importada: imprime o código como veio — a prévia mostra o mesmo.
      codigo = artefato;
    } else if (fid) {
      const r = await api("/modelos/" + mid + "/lote", { method: "POST", body: { fonte_id: Number(fid), linguagem: ling, limite: 1 } });
      codigo = r.etiquetas.length ? r.etiquetas[0].codigo : "";
    } else {
      const r = await api("/modelos/" + mid + "/gerar?linguagem=" + ling, { method: "POST" });
      codigo = r.codigo;
    }
    if (!codigo) { area.innerHTML = '<p class="fraco">Sem conteúdo para pré-visualizar.</p>'; return; }
    area.innerHTML = previaHtml(codigo, ling, modelo.largura_mm, modelo.altura_mm, document.getElementById("pr-rot").value);
    alvo.textContent = codigo;
  } catch (erro) {
    area.innerHTML = '<p class="aviso">' + escapar(erro.message) + "</p>";
  }
}

async function enviarImpressao() {
  const msg = document.getElementById("pr-msg");
  const fid = document.getElementById("pr-fonte").value;
  const corpo = {
    modelo_id: Number(document.getElementById("pr-modelo").value),
    impressora_id: Number(document.getElementById("pr-impressora").value),
    quantidade: Number(document.getElementById("pr-qtd").value) || 1,
    linguagem: document.getElementById("pr-ling").value,
    rotacao: Number(document.getElementById("pr-rot").value) || 0,
    fonte_id: fid ? Number(fid) : null,
  };
  msg.textContent = "Enviando…"; msg.className = "fraco";
  try {
    const r = await api("/imprimir", { method: "POST", body: corpo });
    msg.textContent = (r.status === "ok" ? "✔ " : r.status === "pendente" ? "⏳ " : "✖ ") + r.mensagem + " (" + r.total + " etiqueta(s))";
    msg.className = r.status === "erro" ? "aviso" : "ok";
    carregarHistorico();
  } catch (erro) { msg.textContent = erro.message; msg.className = "aviso"; }
}

async function carregarHistorico() {
  const alvo = document.getElementById("pr-historico");
  if (!alvo) return;
  alvo.innerHTML = '<p class="carregando">Carregando…</p>';
  try {
    const dados = await api("/impressoes");
    const lista = dados.impressoes || [];
    alvo.innerHTML = lista.length
      ? '<table class="tabela"><thead><tr><th>#</th><th>Etiqueta</th><th>Impressora</th><th>Qtd</th><th>Usuário</th><th>Status</th><th>Mensagem</th></tr></thead><tbody>' +
        lista.map((i) =>
          "<tr><td>" + i.id + "</td><td>" + escapar(i.modelo || "") + "</td><td>" + escapar(i.impressora || "") + "</td>" +
          "<td>" + i.quantidade + "</td><td>" + escapar(i.usuario) + "</td><td>" + escapar(i.status) + "</td>" +
          "<td>" + escapar(i.mensagem) + "</td></tr>").join("") + "</tbody></table>"
      : '<p class="fraco">Nenhuma impressão ainda.</p>';
  } catch (erro) { alvo.innerHTML = '<p class="aviso">' + escapar(erro.message) + "</p>"; }
}

/* ===================== Pré-visualização (desenho da etiqueta) ===================== */

const ALT_FONTE_EPL = { "1": 12, "2": 16, "3": 20, "4": 24, "5": 48 };

function paraBytes(texto) {
  const out = new Uint8Array(texto.length);
  for (let i = 0; i < texto.length; i++) out[i] = texto.charCodeAt(i) & 0xff;
  return out;
}

/** Lê o EPL2 e devolve os elementos de desenho (gráficos, textos, caixas). */
function analisarEpl(codigo) {
  const prims = [];
  const meta = { largura: 799, altura: 400 };
  let i = 0;
  const total = codigo.length;
  while (i < total) {
    const inicio = i;
    let fim = codigo.indexOf("\n", i);
    if (fim < 0) fim = total;
    let linha = codigo.slice(inicio, fim);
    i = fim + 1;
    if (linha.endsWith("\r")) linha = linha.slice(0, -1);
    if (!linha) continue;
    const up = linha.toUpperCase();

    if (up.startsWith("ZT")) {
      // O BarTender grava os gráficos rotacionados 180° e com os bits invertidos
      // (o comando ZT diz à impressora para girar/inverter ao imprimir).
      meta.girar = true;
      meta.inverter = true;
    } else if (up.startsWith("Q")) {
      const p = linha.slice(1).split(",");
      meta.altura = Number(p[0]) || meta.altura;
    } else if (up.startsWith("q")) {
      meta.largura = Number(linha.slice(1).split(",")[0]) || meta.largura;
    } else if (up.startsWith("GW")) {
      // Cabeçalho: GW x,y,larguraEmBytes,altura  — o binário pode conter vírgulas,
      // então o cabeçalho vai até a 4ª vírgula (e não até o fim da linha).
      let virgulas = 0, corte = -1;
      for (let k = 2; k < linha.length; k++) {
        if (linha[k] === ",") { virgulas++; if (virgulas === 4) { corte = k; break; } }
      }
      if (corte < 0) continue;
      const cab = linha.slice(2, corte).split(",");
      const x = Number(cab[0]), y = Number(cab[1]), w = Number(cab[2]), h = Number(cab[3]);
      const base = inicio + corte + 1;
      const dados = codigo.substr(base, w * h);
      i = base + w * h;
      if (codigo[i] === "\r") i++;
      if (codigo[i] === "\n") i++;
      prims.push({ tipo: "gw", x, y, w, h, dados });
    } else if (up.startsWith("LO")) {
      const p = linha.slice(2).split(",").map(Number);
      prims.push({ tipo: "linha", x: p[0] || 0, y: p[1] || 0, w: p[2] || 0, h: p[3] || 1 });
    } else if (up.startsWith("X")) {
      // EPL2: X x1,y1,espessura,x2,y2 — as coordenadas são os DOIS CANTOS da caixa.
      const p = linha.slice(1).split(",").map(Number);
      prims.push({ tipo: "ret", x: p[0] || 0, y: p[1] || 0, t: p[2] || 2, x2: p[3] || 0, y2: p[4] || 0 });
    } else if (up.startsWith("A")) {
      const aspas = linha.indexOf('"');
      const fimAspas = linha.lastIndexOf('"');
      const conteudo = aspas >= 0 ? linha.slice(aspas + 1, fimAspas) : "";
      const p = linha.slice(1, aspas >= 0 ? aspas : undefined).replace(/,\s*$/, "").split(",");
      prims.push({
        tipo: "texto", x: Number(p[0]) || 0, y: Number(p[1]) || 0,
        fonte: (p[3] || "1").trim(), hm: Number(p[4]) || 1, vm: Number(p[5]) || 1, conteudo,
      });
    } else if (up.startsWith("B")) {
      const aspas = linha.indexOf('"');
      const fimAspas = linha.lastIndexOf('"');
      const conteudo = aspas >= 0 ? linha.slice(aspas + 1, fimAspas) : "";
      const p = linha.slice(1, aspas >= 0 ? aspas : undefined).replace(/,\s*$/, "").split(",");
      prims.push({
        tipo: "barcode", x: Number(p[0]) || 0, y: Number(p[1]) || 0,
        rot: Number(p[2]) || 0, narrow: Number(p[4]) || 2,
        altura: Number(p[6]) || 60, conteudo,
      });
    }
  }
  return { meta, prims };
}

/** Lê o ZPL2 e devolve os elementos de desenho. */
function analisarZpl(codigo) {
  const prims = [];
  const meta = { largura: 799, altura: 400 };
  let x = 0, y = 0, pendente = null;
  const partes = codigo.replace(/\r/g, "").replace(/\n/g, "").split("^");
  for (const p of partes) {
    if (!p) continue;
    const up = p.toUpperCase();
    if (up.startsWith("PW")) meta.largura = Number(p.slice(2)) || meta.largura;
    else if (up.startsWith("LL")) meta.altura = Number(p.slice(2)) || meta.altura;
    else if (up.startsWith("FO")) { const par = p.slice(2).split(","); x = Number(par[0]) || 0; y = Number(par[1]) || 0; }
    else if (up.startsWith("A0") || up.startsWith("AA")) {
      const par = p.slice(3).split(",");
      pendente = { tipo: "texto", altura: Number(par[0]) || 30 };
    } else if (up.startsWith("GB")) {
      const par = p.slice(2).split(",").map(Number);
      prims.push({ tipo: "ret", x, y, t: par[2] || 2, h: par[1] || 0, w: par[0] || 0 });
    } else if (up.startsWith("BC") || up.startsWith("BE") || up.startsWith("B3")) {
      const par = p.slice(2).split(",");
      const alt = up.startsWith("B3") ? par[2] : par[1];
      pendente = { tipo: "barcode", altura: Number(alt) || 60 };
    } else if (up.startsWith("BQ")) {
      pendente = { tipo: "qr" };
    } else if (up.startsWith("FD")) {
      let conteudo = p.slice(2);
      if (conteudo.toUpperCase().startsWith("QA,")) conteudo = conteudo.slice(3);
      if (pendente) { prims.push(Object.assign({ x, y, conteudo }, pendente)); pendente = null; }
      else prims.push({ tipo: "texto", x, y, conteudo, altura: 30 });
    }
  }
  return { meta, prims };
}

function desenharBarcode(ctx, p) {
  const alt = Math.max(10, p.altura || 60);
  const dados = p.conteudo || "";
  const narrow = Math.max(1, p.narrow || 2);
  const larg = Math.max(30, (11 * dados.length + 35) * narrow);
  const rot = p.rot || 0;
  const paraEsquerda = rot === 2 || rot === 3;
  const x0 = paraEsquerda ? p.x - larg : p.x;
  const y0 = paraEsquerda ? p.y - alt : p.y;
  let semente = 0;
  for (let i = 0; i < dados.length; i++) semente += dados.charCodeAt(i);
  const padrao = [1, 1, 2, 1, 3, 1, 1, 2];
  let k = semente % padrao.length;
  let n = 0;
  for (let cx = x0; cx < x0 + larg; ) {
    const l = padrao[k % padrao.length] * narrow;
    if (n % 2 === 0) ctx.fillRect(cx, y0, Math.max(1, l - 1), alt);
    cx += l; k++; n++;
  }
}

function gwParaCanvas(p, inverter) {
  const larg = p.w * 8, alt = p.h;
  const off = document.createElement("canvas");
  off.width = Math.max(1, larg);
  off.height = Math.max(1, alt);
  const octx = off.getContext("2d");
  const img = octx.createImageData(off.width, off.height);
  const dados = paraBytes(p.dados);
  for (let linha = 0; linha < alt; linha++) {
    for (let col = 0; col < larg; col++) {
      const byte = dados[linha * p.w + (col >> 3)] || 0;
      const bit = (byte >> (7 - (col & 7))) & 1;
      const escuro = inverter ? (bit === 0) : (bit === 1);
      const idx = (linha * larg + col) * 4;
      const v = escuro ? 0 : 255;
      img.data[idx] = v; img.data[idx + 1] = v; img.data[idx + 2] = v; img.data[idx + 3] = 255;
    }
  }
  octx.putImageData(img, 0, 0);
  return off;
}

function desenharPrims(canvas, analise) {
  canvas.width = Math.max(50, analise.meta.largura);
  canvas.height = Math.max(50, analise.meta.altura);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (analise.meta.girar) {
    ctx.setTransform(-1, 0, 0, -1, canvas.width, canvas.height);
  }
  ctx.fillStyle = "#000000";
  ctx.textBaseline = "alphabetic";
  for (const p of analise.prims) {
    if (p.tipo === "gw") {
      if (p.w <= 0 || p.h <= 0) continue;
      ctx.drawImage(gwParaCanvas(p, analise.meta.inverter), p.x, p.y);
    } else if (p.tipo === "texto") {
      const base = ALT_FONTE_EPL[p.fonte] || Number(p.fonte) || 16;
      const alt = (p.altura || base * (p.vm || 1)) * 1;
      ctx.font = alt + "px monospace";
      ctx.fillText(p.conteudo || "", p.x, p.y + alt);
    } else if (p.tipo === "linha") {
      ctx.fillRect(p.x, p.y, Math.max(1, p.w), Math.max(1, p.h));
    } else if (p.tipo === "ret") {
      const t = Math.max(1, p.t);
      const ex2 = p.x2 != null ? p.x2 : p.x + (p.w || 0);
      const ey2 = p.y2 != null ? p.y2 : p.y + (p.h || 0);
      const x1 = Math.min(p.x, ex2), x2 = Math.max(p.x, ex2);
      const y1 = Math.min(p.y, ey2), y2 = Math.max(p.y, ey2);
      const w = Math.max(1, x2 - x1), h = Math.max(1, y2 - y1);
      ctx.fillRect(x1, y1, w, t);
      ctx.fillRect(x1, y2 - t, w, t);
      ctx.fillRect(x1, y1, t, h);
      ctx.fillRect(x2 - t, y1, t, h);
    } else if (p.tipo === "barcode") {
      desenharBarcode(ctx, p);
    } else if (p.tipo === "qr") {
      const lado = 80;
      ctx.strokeRect(p.x, p.y, lado, lado);
      ctx.font = "20px monospace";
      ctx.fillText("QR", p.x + 22, p.y + 46);
    }
  }
}

/** Devolve o HTML com a prévia em tamanho real (mm) da etiqueta. */
function imagemPrevia(codigo, linguagem) {
  try {
    const analise = linguagem === "epl" ? analisarEpl(codigo) : analisarZpl(codigo);
    const canvas = document.createElement("canvas");
    desenharPrims(canvas, analise);
    return { url: canvas.toDataURL("image/png"), canvas, analise };
  } catch (e) {
    return null;
  }
}

function previaHtml(codigo, linguagem, larguraMm, alturaMm, rotacao) {
  const r = imagemPrevia(codigo, linguagem);
  if (!r) return '<p class="aviso">Não foi possível desenhar a prévia.</p>';
  const canvas = r.canvas;
  const analise = r.analise;
  let larg = larguraMm || analise.meta.largura / (203 / 25.4);
  let alt = alturaMm || analise.meta.altura / (203 / 25.4);
  const graus = Number(rotacao || 0) % 360;
  let final = canvas;
  if (graus === 90 || graus === 180 || graus === 270) {
    const rot = document.createElement("canvas");
    const troca = graus === 90 || graus === 270;
    rot.width = troca ? canvas.height : canvas.width;
    rot.height = troca ? canvas.width : canvas.height;
    const rctx = rot.getContext("2d");
    rctx.translate(rot.width / 2, rot.height / 2);
    rctx.rotate((graus * Math.PI) / 180);
    rctx.drawImage(canvas, -canvas.width / 2, -canvas.height / 2);
    final = rot;
    if (troca) { const t = larg; larg = alt; alt = t; }
  }
  const url = final.toDataURL("image/png");
  const largFmt = Math.round(larg * 100) / 100;
  const altFmt = Math.round(alt * 100) / 100;
  return (
    '<div class="previa-real"><img src="' + url + '" style="width:' + largFmt + "mm;height:" + altFmt + 'mm" alt="Prévia da etiqueta"></div>' +
    '<p class="fraco">Tamanho real: ' + largFmt + " × " + altFmt + ' mm (1:1 na tela).</p>'
  );
}

/* ===================== Inicialização ===================== */

async function carregar() {
  try {
    const resposta = await fetch(BASE + "/api/me", { credentials: "same-origin" });
    if (resposta.status === 401) { location.href = "/restrito/login"; return; }
    if (!resposta.ok) throw new Error("falha");
    const dados = await resposta.json();
    estado.usuario = dados.usuario;
    estado.permissoes = dados.permissoes || [];
    estado.admin = Boolean(dados.admin);
    estado.versao = dados.versao || "";
  } catch (erro) {
    painel('<h2>Indisponível</h2><p class="aviso">Não foi possível carregar o projeto Etiquetas.</p>');
    return;
  }
  document.getElementById("versao").textContent = "Etiquetas · v" + estado.versao;
  document.getElementById("usuario").innerHTML =
    "<span>Conectado como</span><strong>" + escapar(estado.usuario.name || estado.usuario.username) + "</strong>";
  montarMenu();
  renderRota();
}

window.addEventListener("hashchange", () => { montarMenu(); renderRota(); });

carregar();
