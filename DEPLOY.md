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

Para endereço fixo, veja "Futuro: endereço fixo" no fim deste guia.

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

## 4. Ligar o extrator

```powershell
powershell -ExecutionPolicy Bypass -File C:\transcript\start-server.ps1
```

O script mostra o endereço público e o salva em `logs\endereco.txt`. Os logs
ficam na pasta `logs`.

**Iniciar junto com o Windows:** no Agendador de Tarefas, crie uma tarefa que
execute o comando acima com o gatilho **"Ao fazer logon"** do usuário que fez o
login no tl;dv.

> Não rode como serviço do Windows: serviços não têm tela, e a janela de login
> do tl;dv não apareceria. Mantenha esse usuário logado no servidor (no acesso
> remoto, **desconecte** em vez de sair).

## Parar / reiniciar

Encerre os processos `python.exe` (uvicorn) e `cloudflared.exe` iniciados pelo
script (Gerenciador de Tarefas) e rode `start-server.ps1` de novo. **O endereço
público muda.**

## Atualizar a aplicação

```powershell
cd C:\transcript
git pull
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd frontend; npm ci; npm run build; cd ..
```

Depois reinicie o extrator.

## Futuro: endereço fixo (ainda gratuito)

1. Obter um domínio gratuito aceito pela Cloudflare (ex.: `eu.org`; a aprovação
   pode levar semanas) e adicioná-lo a uma conta Cloudflare gratuita.
2. Zero Trust → Networks → Tunnels → criar um túnel nomeado apontando o
   hostname para `http://localhost:8000` e instalar o serviço `cloudflared`
   com o comando que o painel mostra.
3. Opcional: Zero Trust → Access → aplicação Self-hosted com política por
   e-mail, para login por código enviado ao e-mail.
4. Em `start-server.ps1`, remover o trecho do Quick Tunnel.
