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

const FASE = "Fase 0 — fundação (estrutura, Docker, versionamento e sessão compartilhada)";

let estado = { usuario: null, permissoes: [], admin: false, versao: "" };

function pode(chave) {
  return estado.admin || estado.permissoes.includes(chave);
}

function escapar(texto) {
  return String(texto == null ? "" : texto)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function rotaAtual() {
  const bruto = location.hash.replace(/^#\/?/, "").trim();
  return bruto || "etiquetas";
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

function painel(html) {
  document.getElementById("painel").innerHTML = html;
}

function renderRota() {
  const rota = rotaAtual();
  const item = MENU.find((m) => m.rota === rota);
  document.getElementById("titulo").textContent = item ? item.rotulo : "Etiquetas";
  if (item && !pode(item.chave)) {
    painel('<h2>Sem acesso</h2><p class="aviso">Você não tem permissão para este menu.</p>');
    return;
  }
  if (rota === "etiquetas") {
    painel(
      '<h2>Projeto Etiquetas</h2>' +
        "<p>Base do projeto criada e conectada à área restrita (sessão compartilhada).</p>" +
        '<ul>' +
        "<li>Serviço próprio em <code>/etiquetas</code> (FastAPI + Docker).</li>" +
        "<li>Login compartilhado com a área restrita.</li>" +
        "<li>Controle de versão no rodapé.</li>" +
        "</ul>" +
        '<p style="margin-top:14px">' + escapar(FASE) + "</p>"
    );
    return;
  }
  painel(
    "<h2>" + escapar(item ? item.rotulo : "Etiquetas") + "</h2>" +
      '<p>Esta tela será construída nas próximas fases do plano.</p>' +
      '<p>' + escapar(FASE) + "</p>"
  );
}

async function carregar() {
  try {
    const resposta = await fetch(BASE + "/api/me", { credentials: "same-origin" });
    if (resposta.status === 401) {
      location.href = "/restrito/login";
      return;
    }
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

window.addEventListener("hashchange", () => {
  montarMenu();
  renderRota();
});

carregar();
