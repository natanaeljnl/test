import os
import random
import time
import pandas as pd
import anthropic
from playwright.sync_api import sync_playwright
from config import (
    PALAVRAS_CHAVE, MAX_EMPRESAS,
    PAUSA_MINIMA, PAUSA_MAXIMA, NOME_ARQUIVO,
    ANTHROPIC_API_KEY
)

ai_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

HISTORICO_FILE = "resultados/historico_urls.txt"

CONTEXTO_TARGA = """
A Targa é uma fintech de locação de veículos para motoristas de aplicativo (Uber, 99).
Está captando dívida via FIDC — busca FIDCs, gestoras, family offices e fundos de crédito privado
que possam financiar sua carteira de recebíveis (contratos de locação como direitos creditórios).
Garantia: alienação fiduciária da frota. Mercado: R$ 61,7Bi, +16,6% ao ano.
"""


def pausa():
    time.sleep(random.uniform(PAUSA_MINIMA, PAUSA_MAXIMA))


SESSION_FILE = "resultados/session.json"


def fazer_login(browser):
    if os.path.exists(SESSION_FILE):
        print("🔑 Carregando sessão salva...")
        context = browser.new_context(
            storage_state=SESSION_FILE,
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=30000)
        time.sleep(3)
        if "feed" in page.url or "mynetwork" in page.url:
            print("✅ Sessão válida — já logado")
            return page
        print("⚠️  Sessão expirada, abrindo login manual...")
        page.close()
        context.close()

    context = browser.new_context(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
    page = context.new_page()
    page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=60000)

    print("\n" + "="*50)
    print("👤 Faça login no LinkedIn que abriu no navegador.")
    print("   Pressione ENTER aqui quando estiver no feed.")
    print("="*50)
    input()

    context.storage_state(path=SESSION_FILE)
    print("✅ Sessão salva para próximas rodadas")
    return page


GRANDES_IGNORAR = {
    "linkedin.com/company/xp-investimentos",
    "linkedin.com/company/btgpactual",
    "linkedin.com/company/credit-suisse",
    "linkedin.com/company/inter",
    "linkedin.com/company/itau",
    "linkedin.com/company/bradesco",
    "linkedin.com/company/santander-brasil",
    "linkedin.com/company/nubank",
    "linkedin.com/company/b3sa",
}


def extrair_empresas_da_pagina(page, origem):
    empresas = []
    links = page.query_selector_all("a[href*='/company/']")
    for link in links:
        try:
            href = link.get_attribute("href") or ""
            if "/company/" not in href:
                continue
            url_empresa = href.split("?")[0].rstrip("/")
            if any(g in url_empresa for g in GRANDES_IGNORAR):
                continue
            nome_el = link.query_selector("span[aria-hidden='true']")
            nome = (nome_el.inner_text() if nome_el else link.inner_text()).strip()
            nome = nome.split("\n")[0].strip()
            if nome and len(nome) > 2:
                empresas.append({"nome_empresa": nome, "url_empresa": url_empresa, "origem": origem})
        except Exception:
            continue
    return empresas


def buscar_por_keyword(page, keyword):
    from urllib.parse import quote
    todas = []
    vistos = set()

    for pagina in range(1, 5):  # páginas 1 a 4
        url = (
            f"https://www.linkedin.com/search/results/companies/"
            f"?keywords={quote(keyword)}&page={pagina}"
        )
        page.goto(url, wait_until="domcontentloaded")
        time.sleep(4)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(2)

        encontradas = extrair_empresas_da_pagina(page, keyword)
        novas = 0
        for e in encontradas:
            if e["url_empresa"] not in vistos:
                vistos.add(e["url_empresa"])
                todas.append(e)
                novas += 1

        if novas == 0:
            break  # sem novidades nessa página, para

    return todas


def buscar_similares(page, url_empresa):
    try:
        slug = url_empresa.rstrip("/").split("/")[-1]
        page.goto(
            f"https://www.linkedin.com/company/{slug}/",
            wait_until="domcontentloaded"
        )
        time.sleep(3)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(2)
        return extrair_empresas_da_pagina(page, f"similar:{slug}")
    except Exception:
        return []


def buscar_empresas(page):
    keywords = PALAVRAS_CHAVE if isinstance(PALAVRAS_CHAVE, list) else [PALAVRAS_CHAVE]
    historico = carregar_historico()
    print(f"📋 Histórico: {len(historico)} empresas já vistas")

    todas = {}

    # 1. Busca por keywords
    for kw in keywords:
        print(f"🔍 '{kw}'...")
        for e in buscar_por_keyword(page, kw):
            url = e["url_empresa"]
            if url not in historico and url not in todas:
                todas[url] = e
        print(f"   total: {len(todas)}")
        if len(todas) >= MAX_EMPRESAS * 3:
            break

    # 2. Expande via páginas similares das já encontradas
    seeds = list(todas.keys())[:15]
    print(f"🔗 Buscando similares de {len(seeds)} empresas...")
    for url in seeds:
        for e in buscar_similares(page, url):
            u = e["url_empresa"]
            if u not in historico and u not in todas:
                todas[u] = e

    resultado = list(todas.values())[:MAX_EMPRESAS]
    print(f"📊 {len(resultado)} empresas para analisar")
    return resultado


def obter_descricao_empresa(page, url_empresa):
    try:
        slug = url_empresa.rstrip("/").split("/")[-1]
        page.goto(
            f"https://www.linkedin.com/company/{slug}/about/",
            wait_until="domcontentloaded"
        )
        time.sleep(2)
        for seletor in [
            "p.break-words",
            "[data-test-id='about-us__description']",
            ".org-about-us-organization-description__text",
            "section.artdeco-card p",
        ]:
            el = page.query_selector(seletor)
            if el:
                texto = el.inner_text().strip()
                if len(texto) > 30:
                    return texto
        return ""
    except Exception:
        return ""


def verificar_aderencia_ia(nome, descricao):
    if not descricao:
        return True, "sem descrição — mantido"
    try:
        resposta = ai_client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=100,
            messages=[{
                "role": "user",
                "content": f"""Contexto: {CONTEXTO_TARGA}

Empresa: {nome}
Descrição: {descricao[:600]}

É um potencial investidor para a Targa? Responda APENAS:
RELEVANTE: motivo
ou
IRRELEVANTE: motivo"""
            }]
        )
        texto = resposta.content[0].text.strip()
        return texto.upper().startswith("RELEVANTE"), texto
    except Exception as e:
        return True, f"erro IA: {e}"


def carregar_historico():
    import glob
    urls = set()

    # histórico de URLs
    try:
        with open(HISTORICO_FILE, "r") as f:
            urls.update(line.strip() for line in f if line.strip())
    except FileNotFoundError:
        pass

    # todos os Excel já gerados
    for arquivo in glob.glob("resultados/*.xlsx"):
        if arquivo.startswith("resultados/~"):
            continue
        try:
            df = pd.read_excel(arquivo)
            if "url_empresa" in df.columns:
                urls.update(df["url_empresa"].dropna().astype(str).tolist())
        except Exception:
            pass

    return urls


def salvar_historico(urls):
    with open(HISTORICO_FILE, "a") as f:
        for url in urls:
            f.write(url + "\n")


def salvar_excel(dados):
    df_novo = pd.DataFrame(dados)
    if os.path.exists(NOME_ARQUIVO):
        df_existente = pd.read_excel(NOME_ARQUIVO)
        df_final = pd.concat([df_existente, df_novo], ignore_index=True)
        df_final = df_final.drop_duplicates(subset=["url_empresa"], keep="first")
    else:
        df_final = df_novo
    df_final.to_excel(NOME_ARQUIVO, index=False)
    print(f"💾 {NOME_ARQUIVO} — {len(df_final)} total ({len(df_novo)} novas)")


def main():
    resultados = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)

        try:
            page = fazer_login(browser)
            candidatas = buscar_empresas(page)

            if not candidatas:
                print("⚠️ Nenhuma empresa encontrada.")
            else:
                print(f"\n🤖 Verificando aderência ({len(candidatas)} empresas)...")
                for i, empresa in enumerate(candidatas, 1):
                    try:
                        descricao = obter_descricao_empresa(page, empresa["url_empresa"])
                        relevante, motivo = verificar_aderencia_ia(empresa["nome_empresa"], descricao)
                        icone = "✅" if relevante else "❌"
                        print(f"  [{i}/{len(candidatas)}] {icone} {empresa['nome_empresa']}")

                        if relevante:
                            empresa["descricao"] = descricao[:300]
                            empresa["motivo_ia"] = motivo
                            resultados.append(empresa)

                        if len(resultados) >= MAX_EMPRESAS:
                            break
                        pausa()
                    except Exception as e:
                        print(f"  ⚠️ {empresa.get('nome_empresa', '?')}: {e}")
                        continue

                print(f"\n✅ {len(resultados)} aprovadas")

        except Exception as e:
            print(f"❌ {e}")
            import traceback; traceback.print_exc()
        finally:
            if resultados:
                salvar_historico([r["url_empresa"] for r in resultados])
                salvar_excel(resultados)
            browser.close()

    if not resultados:
        print("⚠️ Nenhum resultado salvo.")


if __name__ == "__main__":
    main()
