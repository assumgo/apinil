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

let estado = { usuario: null, permissoes: [], admin: false, versao: "", permissoesDisponiveis: [] };

function pode(chave) {
  return estado.admin || estado.permissoes.includes(chave);
}

function escapar(texto) {
  return String(texto == null ? "" : texto)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function api(caminho, opcoes) {
  const cfg = Object.assign({ credentials: "same-origin" }, opcoes || {});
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

function rotaAtual() {
  return location.hash.replace(/^#\/?/, "").trim() || "etiquetas";
}

function painel(html) {
  document.getElementById("painel").innerHTML = html;
}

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
  if (rota === "grupos") { renderGrupos(); return; }
  if (rota === "etiquetas") {
    painel(
      '<h2>Projeto Etiquetas</h2>' +
        "<p>Base do projeto e controle de acesso prontos.</p>" +
        "<ul>" +
        "<li>Serviço próprio em <code>/etiquetas</code> (FastAPI + Docker).</li>" +
        "<li>Login compartilhado com a área restrita.</li>" +
        "<li>Grupos e permissões por menu/ação.</li>" +
        "</ul>"
    );
    return;
  }
  painel("<h2>" + escapar(item ? item.rotulo : "Etiquetas") + "</h2><p>Esta tela será construída nas próximas fases do plano.</p>");
}

/* ---------------- Grupos e permissões ---------------- */

let grupoSelecionado = null;

function caixasPermissoes(selecionadas, prefixo) {
  return estado.permissoesDisponiveis
    .map(
      (p) =>
        '<label class="caixa"><input type="checkbox" data-perm="' + prefixo + '" value="' + escapar(p.chave) + '"' +
        (selecionadas.includes(p.chave) ? " checked" : "") + "> " +
        escapar(p.descricao) + ' <code>' + escapar(p.chave) + "</code></label>"
    )
    .join("");
}

async function renderGrupos() {
  painel('<p class="carregando">Carregando…</p>');
  try {
    const [grupos, usuarios, permissoes] = await Promise.all([
      api("/grupos"),
      api("/usuarios"),
      api("/permissoes"),
    ]);
    estado.permissoesDisponiveis = permissoes.disponiveis || [];
    estado._usuarios = usuarios.usuarios || [];

    const lista = grupos.grupos.length
      ? grupos.grupos
          .map(
            (g) =>
              '<li class="item' + (g.id === grupoSelecionado ? " ativo" : "") + '" data-grupo="' + g.id + '">' +
              "<strong>" + escapar(g.nome) + "</strong>" +
              '<span class="fraco">' + g.membros + " usuário(s) · " + g.permissoes + " permissão(ões)</span></li>"
          )
          .join("")
      : '<li class="fraco">Nenhum grupo ainda.</li>';

    const usuariosHtml = estado._usuarios
      .map((u) => '<option value="' + u.id + '">' + escapar(u.nome || u.login) + (u.ativo ? "" : " (inativo)") + "</option>")
      .join("");

    painel(
      '<div class="colunas">' +
        '<section class="cartao">' +
        '<div class="cabeca"><h2>Grupos</h2><button id="novo-grupo" class="btn">+ Novo grupo</button></div>' +
        '<ul class="lista" id="lista-grupos">' + lista + "</ul>" +
        "</section>" +
        '<section class="cartao" id="detalhe-grupo"><p class="fraco">Selecione um grupo para editar.</p></section>' +
        "</div>" +
        '<section class="cartao" style="margin-top:16px">' +
        "<h2>Permissões por usuário</h2>" +
        '<p class="fraco">Além dos grupos, dá para liberar permissões direto para um usuário.</p>' +
        '<label class="campo">Usuário<select id="sel-usuario">' +
        '<option value="">Selecione…</option>' + usuariosHtml + "</select></label>" +
        '<div id="perm-usuario" class="perm-lista"></div>' +
        "</section>"
    );

    document.getElementById("novo-grupo").addEventListener("click", novoGrupo);
    document.querySelectorAll("#lista-grupos .item[data-grupo]").forEach((el) =>
      el.addEventListener("click", () => abrirGrupo(Number(el.dataset.grupo)))
    );
    document.getElementById("sel-usuario").addEventListener("change", (e) => {
      const valor = e.target.value;
      if (valor) abrirPermissoesUsuario(Number(valor));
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
  try {
    const r = await api("/grupos", { method: "POST", body: { nome } });
    grupoSelecionado = r.id;
    renderGrupos();
  } catch (erro) {
    alert(erro.message);
  }
}

async function abrirGrupo(id) {
  grupoSelecionado = id;
  document.querySelectorAll("#lista-grupos .item").forEach((el) =>
    el.classList.toggle("ativo", Number(el.dataset.grupo) === id)
  );
  const alvo = document.getElementById("detalhe-grupo");
  alvo.innerHTML = '<p class="carregando">Carregando…</p>';
  try {
    const g = await api("/grupos/" + id);
    const membros = estado._usuarios
      .map(
        (u) =>
          '<label class="caixa"><input type="checkbox" data-membro value="' + u.id + '"' +
          (g.usuarios.includes(u.id) ? " checked" : "") + "> " + escapar(u.nome || u.login) + "</label>"
      )
      .join("");
    alvo.innerHTML =
      '<div class="cabeca"><h2>Grupo</h2>' +
      '<button id="excluir-grupo" class="btn-perigo">Excluir grupo</button></div>' +
      '<label class="campo">Nome<input id="g-nome" value="' + escapar(g.nome) + '"></label>' +
      '<label class="campo">Descrição<input id="g-desc" value="' + escapar(g.descricao) + '"></label>' +
      '<div class="bloco"><h3>Usuários do grupo</h3>' + (membros || '<span class="fraco">Sem usuários cadastrados.</span>') + "</div>" +
      '<div class="bloco"><h3>Permissões do grupo</h3>' + caixasPermissoes(g.chaves, "g") + "</div>" +
      '<div class="acoes">' +
      '<button id="salvar-grupo" class="btn">Salvar grupo</button>' +
      '<button id="salvar-membros" class="btn-sec">Salvar usuários</button>' +
      '<button id="salvar-perm-grupo" class="btn-sec">Salvar permissões</button>' +
      "</div>";

    document.getElementById("excluir-grupo").addEventListener("click", excluirGrupo);
    document.getElementById("salvar-grupo").addEventListener("click", async () => {
      try {
        await api("/grupos/" + id, {
          method: "PUT",
          body: { nome: document.getElementById("g-nome").value, descricao: document.getElementById("g-desc").value },
        });
        renderGrupos();
      } catch (erro) { alert(erro.message); }
    });
    document.getElementById("salvar-membros").addEventListener("click", async () => {
      const ids = Array.from(alvo.querySelectorAll("[data-membro]:checked")).map((c) => Number(c.value));
      try { await api("/grupos/" + id + "/usuarios", { method: "POST", body: { ids } }); renderGrupos(); }
      catch (erro) { alert(erro.message); }
    });
    document.getElementById("salvar-perm-grupo").addEventListener("click", async () => {
      const chaves = Array.from(alvo.querySelectorAll("[data-perm=g]:checked")).map((c) => c.value);
      try { await api("/grupos/" + id + "/permissoes", { method: "POST", body: { chaves } }); renderGrupos(); }
      catch (erro) { alert(erro.message); }
    });
  } catch (erro) {
    alvo.innerHTML = '<p class="aviso">' + escapar(erro.message) + "</p>";
  }
}

async function excluirGrupo() {
  if (!confirm("Excluir este grupo?")) return;
  try {
    await api("/grupos/" + grupoSelecionado, { method: "DELETE" });
    grupoSelecionado = null;
    renderGrupos();
  } catch (erro) { alert(erro.message); }
}

async function abrirPermissoesUsuario(id) {
  const alvo = document.getElementById("perm-usuario");
  alvo.innerHTML = '<p class="carregando">Carregando…</p>';
  try {
    const dados = await api("/usuarios/" + id + "/permissoes");
    alvo.innerHTML =
      caixasPermissoes(dados.chaves, "u") +
      '<div class="acoes"><button id="salvar-perm-user" class="btn">Salvar permissões do usuário</button></div>';
    document.getElementById("salvar-perm-user").addEventListener("click", async () => {
      const chaves = Array.from(alvo.querySelectorAll("[data-perm=u]:checked")).map((c) => c.value);
      try {
        await api("/usuarios/" + id + "/permissoes", { method: "POST", body: { chaves } });
        alert("Permissões do usuário salvas.");
      } catch (erro) { alert(erro.message); }
    });
  } catch (erro) {
    alvo.innerHTML = '<p class="aviso">' + escapar(erro.message) + "</p>";
  }
}

/* ---------------- Inicialização ---------------- */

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
