# ============================================================
# CONFIGURAÇÕES DO LINKEDIN SCRAPER — copie para config.py e preencha
# ============================================================

# --- LOGIN ---
LINKEDIN_EMAIL = ""
LINKEDIN_SENHA = ""

# --- IA (Claude) ---
ANTHROPIC_API_KEY = ""

# --- FILTROS DE BUSCA ---
PALAVRAS_CHAVE = [
    "FIDC",
    "fundo de recebíveis",
    # adicione mais keywords aqui
]

# --- LIMITES ---
MAX_EMPRESAS = 50
PAUSA_MINIMA = 2
PAUSA_MAXIMA = 5

# --- ARQUIVO DE SAÍDA ---
NOME_ARQUIVO = "resultados/empresas_linkedin.xlsx"
