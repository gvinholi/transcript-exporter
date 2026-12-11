// Porteiro do extrator (Cloudflare Worker).
//
// Dá ao extrator um endereço fixo (https://<nome>.<conta>.workers.dev)
// e repassa cada acesso para o endereço atual do Quick Tunnel
// (https://....trycloudflare.com), que muda quando o servidor reinicia.
//
// O servidor avisa o endereço novo com:
//   POST /__endereco   cabeçalho "x-chave: <CHAVE>"   corpo: o endereço
//
// Configuração no painel do Worker:
//   - KV namespace vinculado com o nome ENDERECO
//   - Secret (variável secreta) chamada CHAVE
//
// A CHAVE só permite trocar o endereço de destino, e só para
// endereços *.trycloudflare.com. Não dá acesso à conta Cloudflare.

const TUNEL_VALIDO = /^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/;

function texto(mensagem, status) {
  return new Response(mensagem, {
    status,
    headers: { "content-type": "text/plain; charset=utf-8" },
  });
}

// Comparação em tempo constante, para não revelar a chave
// pelo tempo de resposta.
function iguais(a, b) {
  const x = new TextEncoder().encode(a);
  const y = new TextEncoder().encode(b);
  let diferenca = x.length ^ y.length;

  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    diferenca |= (x[i] ?? 0) ^ (y[i] ?? 0);
  }

  return diferenca === 0;
}

async function atualizarEndereco(request, env) {
  const chave = request.headers.get("x-chave") || "";

  if (!env.CHAVE || !iguais(chave, env.CHAVE)) {
    return texto("Não autorizado.", 401);
  }

  const novo = (await request.text()).trim().replace(/\/+$/, "");

  if (!TUNEL_VALIDO.test(novo)) {
    return texto("Endereço inválido: só *.trycloudflare.com.", 400);
  }

  await env.ENDERECO.put("atual", novo);

  return texto("ok", 200);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/__endereco") {
      return request.method === "POST"
        ? atualizarEndereco(request, env)
        : texto("Método não permitido.", 405);
    }

    const destino = await env.ENDERECO.get("atual");

    if (!destino) {
      return texto("O extrator está fora do ar no momento.", 503);
    }

    const alvo = new URL(url.pathname + url.search, destino);

    let resposta;

    try {
      resposta = await fetch(new Request(alvo, request), {
        redirect: "manual",
      });
    } catch {
      return texto(
        "O extrator não está respondendo. Tente de novo em instantes.",
        502
      );
    }

    // Manter redirecionamentos no endereço fixo.
    const local = resposta.headers.get("location");

    if (local && local.startsWith(destino)) {
      resposta = new Response(resposta.body, resposta);
      resposta.headers.set(
        "location",
        url.origin + local.slice(destino.length)
      );
    }

    return resposta;
  },
};
