# Implantação no servidor (custo zero)

O servidor roda **um único processo**: o backend (FastAPI), que também serve o
site do frontend, protegido por senha. O **Cloudflare Quick Tunnel** publica esse
processo na internet com HTTPS, sem domínio, sem conta e sem abrir portas no
roteador.

```
Navegador ──HTTPS──> Cloudflare ──túnel──> servidor 127.0.0.1:8000
                                           ├─ /api/*  -> API
                                           └─ resto   -> site (frontend/out)
```

Limitações do Quick Tunnel:
- O endereço (`https://algo-aleatorio.trycloudflare.com`) **muda a cada vez
  que o túnel é reiniciado**. O endereço atual fica em `logs\endereco.txt`;
  repasse-o à equipe quando mudar.
- A Cloudflare não oferece garantia de disponibilidade para ele.

Para um **link que nunca muda**, veja "Link fixo com porteiro" mais abaixo.

## Pré-requisitos no servidor

- Git, Python 3, Node.js (LTS) e **Google Chrome**.
- cloudflared: `winget install --id Cloudflare.cloudflared`

## 1. Instalar o projeto

```powershell
git clone <url-do-repositorio> C:\transcript
cd C:\transcript

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

cd frontend
npm ci
npm run build      # gera o site em frontend\out
cd ..
```

## 2. Cadastrar os usuários

Crie `C:\transcript\usuarios.txt` com **uma linha por pessoa**, no formato
`usuario:senha` (senha com no mínimo 12 caracteres). Linhas começando com `#`
são comentários. O arquivo não vai para o Git.

```
# usuario:senha
pedro:UmaSenhaBemLonga123
maria:OutraSenhaForte456
```

Ao abrir o site, o navegador pede usuário e senha. O usuário não diferencia
maiúsculas de minúsculas; a senha, sim. Após 10 tentativas erradas, o IP fica
bloqueado por 15 minutos.

**Adicionar, remover ou trocar senha:** basta editar e salvar o arquivo. O
extrator percebe a mudança sozinho, **sem reiniciar** (o endereço não muda).
Se alguém sair da empresa, apague a linha dessa pessoa.

## 3. Login no tl;dv (primeira vez)

No próprio servidor (na tela ou por acesso remoto):

```powershell
.\.venv\Scripts\python.exe browser.py
```

Faça o login no tl;dv e **feche a janela do Chrome**. Quando a sessão expirar,
a própria extração abre o Chrome **na tela do servidor** pedindo login, e alguém
precisa entrar no servidor por acesso remoto para concluir.

## 4. Ligar o extrator e instalar os atalhos

```powershell
powershell -ExecutionPolicy Bypass -File C:\transcript\start-server.ps1
powershell -ExecutionPolicy Bypass -File C:\transcript\instalar-atalhos.ps1
```

O primeiro liga o extrator e mostra o endereço público. O segundo, rodado
**uma vez** pelo usuário que fez o login no tl;dv, instala:

| Na área de trabalho | O que faz |
|---|---|
| **Atualizar extrator** | Baixa a versão nova do GitHub e reinicia só o backend (o endereço **não** muda). Espera terminar uma extração em andamento. |
| **Reiniciar extrator** | Desliga e liga tudo (backend e túnel). Sem o porteiro, o endereço do Quick Tunnel muda. |
| **Ver endereço do extrator** | Mostra o endereço atual, copia para a área de transferência e diz se está no ar. |

Além disso:
- **Início automático** ao entrar no Windows.
- **Atualização automática a cada 30 minutos**: se houver versão nova na
  `main`, aplica sozinha (sem interromper extrações); se o backend tiver caído,
  liga de novo. Histórico em `logs\atualizacao.log`.

> Não rode como serviço do Windows: serviços não têm tela, e a janela de login
> do tl;dv não apareceria. Mantenha esse usuário logado no servidor (no acesso
> remoto, **desconecte** em vez de sair).

> Atenção: com a atualização automática, tudo que entrar na `main` do GitHub
> passa a rodar no servidor em até 30 minutos. Só aceite PRs revisados.

## Link fixo com porteiro (Cloudflare Worker, sem domínio) — recomendado

Um Cloudflare Worker gratuito ganha um endereço que **nunca muda**
(`https://extrator.<conta>.workers.dev`) e repassa cada acesso para o Quick
Tunnel da vez. Quando o túnel muda, o servidor avisa o Worker sozinho; a cada
30 minutos a atualização automática também confere se o túnel está no ar e,
se não estiver, liga outro e avisa o Worker.

**No servidor não fica nenhum login, senha ou chave de API da Cloudflare** —
só uma *chave de aviso* (`porteiro.txt`), que permite apenas trocar o destino
do link, e somente para endereços `*.trycloudflare.com`. Se vazar, basta gerar
outra no painel.

**Na Cloudflare (dono do projeto, ~10 min).** Recomendado: uma conta separada,
com um e-mail criado só para o extrator.
1. **Workers & Pages → Create → Worker** ("Hello World"), nome `extrator` →
   **Deploy**. Na primeira vez a Cloudflare pede para escolher o subdomínio
   `workers.dev` da conta.
2. **Edit code**: apagar tudo, colar o conteúdo de `porteiro/worker.js` →
   **Deploy**.
3. **Storage & Databases → KV → Create namespace**, nome `extrator-endereco`.
4. No Worker: **Settings → Bindings → Add → KV namespace**: nome da variável
   `ENDERECO`, namespace `extrator-endereco` → salvar.
5. No Worker: **Settings → Variables and Secrets → Add**: tipo **Secret**, nome
   `CHAVE`, valor = uma chave longa e aleatória. Para gerar uma, no PowerShell:
   ```powershell
   $b = New-Object byte[] 30; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b) -replace '[+/=]', ''
   ```
   Salvar e **Deploy**.
6. Passar, por mensagem privada, o endereço do Worker e a chave para quem vai
   configurar o servidor.

**No servidor (uma vez):** criar `C:\transcript\porteiro.txt` com duas linhas —
o endereço do Worker e a chave — e usar o atalho **Reiniciar extrator**:
```
https://extrator.suaconta.workers.dev
a-chave-gerada-no-passo-5
```
O atalho **Ver endereço do extrator** passa a mostrar o link fixo. Para voltar
ao endereço que muda, apague o `porteiro.txt` e reinicie.

## Alternativa: endereço fixo com Tailscale Funnel (gratuito)

Publica o extrator em um endereço **fixo** (`https://extrator.<rede>.ts.net`),
sem domínio, como serviço do Windows. Com ele ativo, o `start-server.ps1`
detecta o Funnel e **não** sobe mais o Quick Tunnel.

**Na conta Tailscale (dono do projeto):**
1. Criar conta gratuita em https://tailscale.com (plano Personal).

**No servidor, uma única vez:**
1. Instalar: `winget install --id tailscale.tailscale -e`
2. Abrir o Tailscale (ícone perto do relógio) → **Log in** com a conta do dono.
   No menu do ícone, ativar **Run unattended** (mantém conectado mesmo sem
   usuário logado).
3. No painel https://login.tailscale.com/admin/machines, renomear a máquina
   para `extrator` (define o início do endereço).
4. Em um PowerShell:
   ```powershell
   tailscale funnel --bg 8000
   ```
   Na primeira vez ele mostra um link para **habilitar HTTPS/Funnel** na conta:
   abra o link logado na conta do dono, aprove e rode o comando de novo.
5. Conferir: `tailscale funnel status` mostra o endereço `https://...ts.net`
   com **Funnel on**.
6. Usar o atalho **Reiniciar extrator**: ele detecta o Funnel, não sobe mais o
   Quick Tunnel e grava o endereço fixo em `logs\endereco.txt`.

Para desligar o Funnel: `tailscale funnel reset` (o script volta a usar
o Quick Tunnel no próximo início).

## Endereço fixo com domínio eu.org (gratuito)

Endereço permanente (ex.: `https://extrator.suaempresa.eu.org`) por um túnel
nomeado da Cloudflare, que roda como **serviço do Windows** e liga sozinho.

1. **Cloudflare** (conta do dono): *Add a domain* → `suaempresa.eu.org` →
   plano **Free** → anotar os **2 nameservers** informados.
2. **eu.org**: criar conta em https://nic.eu.org, pedir o domínio
   (*New domain*) informando os 2 nameservers da Cloudflare e aguardar a
   aprovação por e-mail (dias a semanas). Depois, a Cloudflare marca o
   domínio como **Active**.
3. **Túnel** (Cloudflare → Zero Trust → Networks → Tunnels → *Create a tunnel*
   → Cloudflared, nome `extrator`): rodar no servidor, em PowerShell **como
   administrador**, o comando `cloudflared.exe service install <token>`
   mostrado no painel. Em *Public Hostname*: subdomínio `extrator`, domínio
   `suaempresa.eu.org`, serviço **HTTP** → `localhost:8000`.
4. **No servidor**: criar `C:\transcript\endereco-fixo.txt` contendo só o
   endereço (ex.: `https://extrator.suaempresa.eu.org`) e usar o atalho
   **Reiniciar extrator**. A partir daí o script não sobe mais o Quick Tunnel.

Para voltar ao Quick Tunnel, apague o `endereco-fixo.txt` e reinicie.
