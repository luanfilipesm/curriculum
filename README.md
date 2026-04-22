# MatchCV AI

Aplicacao em Python com IA para comparar seu curriculo com vagas reais e ranquear as melhores oportunidades.

## O que o projeto faz

- recebe seu curriculo por texto ou PDF
- busca vagas em multiplas fontes publicas
- calcula compatibilidade com heuristica local
- opcionalmente usa OpenAI para resumir o encaixe e explicar pontos fortes e lacunas
- reconhece vagas dos portais Greenhouse e Lever
- tenta se candidatar automaticamente em vagas suportadas
- exibe as melhores vagas em uma interface web simples

## Stack

- Python
- Streamlit
- Requests
- OpenAI API opcional

## Como rodar

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
streamlit run app.py
```

Para habilitar a automacao de candidatura no navegador:

```bash
playwright install chromium
```

## Configuracao

Preencha `OPENAI_API_KEY` no `.env` se quiser usar a analise de IA.

Preencha tambem o arquivo `candidate_profile.json` com seus dados. Use `candidate_profile.example.json` como base.

Sem chave de API, o sistema continua funcionando com um ranking local baseado em palavras-chave, habilidades e senioridade.

### Fontes brasileiras autenticadas

O projeto possui conectores opcionais para Gupy e Catho.

Gupy:

- configure `GUPY_API_TOKEN` no `.env`
- o conector usa o endpoint oficial `https://api.gupy.io/api/v1/jobs`
- sem token, a fonte fica desativada automaticamente

Catho:

- configure `CATHO_API_TOKEN` e `CATHO_API_URL` no `.env`
- a Catho exige autenticacao e a URL depende do acesso/contrato da integracao
- sem token ou URL, a fonte fica desativada automaticamente

## Candidatura automatica

O projeto envia automaticamente formularios reconhecidos dos portais:

- Greenhouse
- Lever

Limitacoes atuais:

- pode falhar em vagas com captcha, login obrigatorio ou perguntas customizadas muito especificas
- sempre confira a qualidade do arquivo `candidate_profile.json`
- algumas empresas pedem perguntas fora do padrao e nesses casos o fluxo pode interromper

## Fontes de vagas

Atualmente o projeto usa:

- Remotive API publica
- Arbeitnow Job Board API publica
- RemoteOK API publica
- Gupy API oficial, quando `GUPY_API_TOKEN` estiver configurado
- Catho API, quando `CATHO_API_TOKEN` e `CATHO_API_URL` estiverem configurados

Observacoes importantes:

- a documentacao publica da Remotive informa que as vagas da API podem ter atraso de 24 horas e recomenda limitar consultas a poucas vezes por dia
- a Arbeitnow informa que a API publica e gratuita nao exige chave e agrega vagas de multiplas fontes ATS
- a RemoteOK exige link direto para a vaga/listagem quando seus dados forem usados
- a Gupy documenta o endpoint de listar vagas, mas exige credencial Bearer
- a Catho documenta APIs REST/JSON com autenticacao para integracoes de empresas

## Melhorias futuras

- adicionar mais portais de vagas
- autenticar em fontes privadas
- guardar historico de vagas
- enviar alertas por email ou WhatsApp
- adaptar busca para vagas presenciais no Brasil
- ampliar suporte para Workday, Ashby e outros ATS
