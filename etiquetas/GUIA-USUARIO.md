# Guia do usuário — Módulo Etiquetas

Guia rápido para treinar quem vai usar o sistema no dia a dia.

---

## 1. Entrar no sistema

1. Acesse **https://fin.apinil.com/restrito/login**.
2. Entre com **usuário** e **senha**.
3. Aparece o **menu de módulos**. Clique em **Etiquetas**.
   - Se o cartão "Etiquetas" não aparecer, o usuário ainda **não tem permissão** — peça ao
     administrador (veja a seção 7).

> O sistema Etiquetas fica em `https://fin.apinil.com/etiquetas/`.

---

## 2. Painel inicial (tela "Etiquetas")

É a primeira tela do módulo. Mostra:

- **Contadores**: etiquetas cadastradas, impressoras ativas, fontes de dados e impressões de hoje.
- **Etiquetas recentes** (clique para abrir no Designer).
- **Últimas impressões** (etiqueta, impressora, quantidade e status).
- Atalhos: **Nova etiqueta**, **Importar**, **Imprimir**.

---

## 3. Imprimir uma etiqueta (uso mais comum)

1. No menu, clique em **Imprimir**.
2. Escolha a **Etiqueta** e a **Impressora**.
   - A **Linguagem** se ajusta sozinha pela impressora (EPL para Elgin, ZPL para Zebra).
3. Informe a **Quantidade**.
4. Opcional: escolha uma **Fonte de dados** para imprimir **uma etiqueta por registro**
   (ex.: uma lista de produtos).
5. Clique em **Ver prévia** (opcional) e depois em **Imprimir**.
6. O resultado aparece no **Histórico**:
   - **ok** — impresso;
   - **pendente** — aguardando o agente local (impressora USB);
   - **erro** — ver a mensagem.

---

## 4. Criar uma etiqueta (Designer)

1. No menu, clique em **Designer** → **+ Nova** (ou **+ Padrão** para começar de um modelo).
2. Na barra, adicione objetos: **Texto**, **Código de barras**, **QR**, **Linha**, **Retângulo**.
3. **Arraste** o objeto na etiqueta branca para posicionar.
4. No painel **Propriedades**, ajuste conteúdo, tamanho, posição e, se quiser,
   a **Tag de dados** (ex.: `produto`, `preco`) — veja a seção 6.
5. Use **Ver ZPL** / **Ver EPL** para conferir o código gerado.
6. Clique em **Salvar**.

---

## 5. Importar etiquetas

### a) ZPL/EPL (texto)
1. **Importar** → cole o conteúdo ou envie um arquivo (`.zpl`, `.epl`, `.prn`, `.txt`).
2. O sistema interpreta os campos e a etiqueta abre no **Designer**.

### b) Etiquetas do BarTender (`.btw`) e ZebraDesigner (`.lbl`)
O BarTender precisa **converter** a etiqueta uma vez (o sistema não lê o `.btw` direto):

1. No computador que tem o BarTender, abra a etiqueta e imprima na impressora
   **`ETQ-Arquivo`** (Ctrl+P → `ETQ-Arquivo` → Enter). Isso **não gasta etiqueta** —
   gera um arquivo `.epl`.
2. Importe esse arquivo em **Importar → Enviar arquivo**.
3. A etiqueta entra com **fidelidade total** (imprime exatamente como no BarTender).
   No Designer há a opção **"Imprimir o código importado como veio"** — deixe marcada.

> Há um script de apoio: `agente\coletor-btw.ps1` fica rodando e **importa a etiqueta
> automaticamente** no sistema assim que você a imprime no BarTender — sem precisar
> enviar o arquivo à mão. Se a etiqueta já existir (mesmo nome), ela é **atualizada**.

---

## 6. Etiqueta padrão com dados (tags e fontes)

Para a **mesma etiqueta** imprimir vários produtos:

1. **Fontes de dados** → **+ Nova**: escolha o tipo (**Manual**, **CSV**, **Consulta** ou **HTTP**)
   e preencha a configuração.
2. No **Designer**, em cada campo de texto/código, preencha a **Tag de dados**
   com o nome da coluna (ex.: `produto`, `preco`, `codigo`).
3. Em **Imprimir**, escolha a fonte — o sistema imprime **uma etiqueta por linha**.

---

## 7. Administração (perfil administrador)

- **Impressoras** → **+ Nova**: nome, marca (**Zebra/Elgin**), linguagem (**ZPL/EPL**),
  conexão (**Rede** com IP/porta ou **USB** com o nome local no Windows), DPI, tamanho e
  **gap entre etiquetas (mm)**. Use **Testar** para conferir a conexão.
- **Fontes de dados**: cadastro das origens de dados.
- **Grupos e permissões**: crie um **grupo** (ex.: "Produção"), inclua **usuários** e marque
  as permissões:
  - `etiquetas.ver` — ver as etiquetas;
  - `etiquetas.criar` — criar/editar;
  - `etiquetas.importar` — importar;
  - `etiquetas.imprimir` — imprimir;
  - `etiquetas.impressoras`, `etiquetas.fontes`, `etiquetas.grupos` — administração.

  Também é possível liberar permissões **direto para um usuário** (sem grupo).

---

## 8. Perguntas frequentes

| Situação | O que fazer |
|---|---|
| Não vejo o cartão "Etiquetas" | Sem permissão — peça ao administrador |
| Impressão ficou **pendente** | A impressora é USB: o **agente local** precisa estar rodando no computador |
| Deu **erro** ao imprimir | Veja a mensagem no Histórico (IP da impressora, agente, etc.) |
| A etiqueta saiu desalinhada na Elgin | Confira o **gap (mm)** no cadastro da impressora e dê um **FEED** antes de imprimir |
| Preciso mudar o tamanho da etiqueta | **Designer** → Largura/Altura (mm) |

---

## 9. Roteiro sugerido de treinamento (30 min)

1. **Entrar** e conhecer o **menu de módulos** (5 min).
2. **Painel** — o que cada número significa (3 min).
3. **Imprimir** uma etiqueta de exemplo, mudando quantidade e vendo o Histórico (7 min).
4. **Designer** — criar uma etiqueta simples com texto + código de barras (10 min).
5. **Importar** um ZPL colado e depois um `.btw` convertido (5 min).
6. **Dúvidas** (5 min).
