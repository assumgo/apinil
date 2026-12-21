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
  if (rota === "etiquetas") {
    painel(
      "<h2>Projeto Etiquetas</h2><p>Fundação e controle de acesso prontos; cadastros em andamento.</p>" +
        "<ul><li>Serviço próprio em <code>/etiquetas</code> (FastAPI + Docker).</li>" +
        "<li>Login compartilhado e permissões por grupo/usuário.</li>" +
        "<li>Cadastro de impressoras (Zebra/Elgin) e fontes de dados.</li></ul>"
    );
    return;
  }
  painel("<h2>" + escapar(item ? item.rotulo : "Etiquetas") + "</h2><p>Esta tela será construída nas próximas fases do plano.</p>");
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
  const i = item || { nome: "", marca: "zebra", modelo: "", linguagem: "zpl", conexao: "rede", endereco: "", porta: 9100, nome_local: "", dpi: 203, largura_mm: 100, altura_mm: 50, ativo: true };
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
