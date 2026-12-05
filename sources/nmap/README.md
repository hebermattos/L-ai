# Base de conhecimento Nmap

A lista [official-urls.txt](official-urls.txt) reúne 150 páginas HTML da
[documentação oficial](https://nmap.org/book/man.html): comandos, descoberta
de hosts, portas, serviços, sistema operacional, desempenho, saída e NSE.
Inclui instalação em Linux, Windows e macOS, TCP/UDP, IPv6, DNS, fingerprints,
XML, CPE, Ndiff, Zenmap, desenvolvimento NSE, a biblioteca HTTP e referências
de scripts para serviços web. Inclui também HTTP, TLS, SSH, DNS e SMB,
além das bibliotecas `httpspider`, `url` e auxiliares para desenvolver NSE.
A lista não contém URLs duplicadas após normalização (incluindo remoção
de fragmentos). O script divide a lista em lotes sequenciais de até 100 URLs,
preservando o limite do importador. Os 50 novos links ampliam fundamentos,
instalação, algoritmos, fingerprints, NSE, Zenmap e arquivos de dados/XML.
O conteúdo original está em inglês; o chat pode responder em português.

## Importar por web scraping

Execute na raiz do projeto, com o ambiente preparado por
`bash scripts/start-local.sh`. Para importar, mantenha o Ollama disponível
com `nomic-embed-text` instalado.

```bash
# Validar as URLs e a extração HTML, sem gerar embeddings
bash scripts/import-nmap.sh --dry-run

# Criar a coleção Nmap se necessário, extrair e indexar as 150 páginas em lotes
bash scripts/import-nmap.sh
```

Selecione **Nmap** no painel da aplicação após a importação. O script pode
ser executado novamente: URLs já importadas nesta coleção são puladas antes
do download, usando seu hash SHA-256 salvo em `knowledge/.web-ingest.sqlite3`.
Para baixar novamente e regenerar os embeddings, use:

```bash
bash scripts/import-nmap.sh --force
```

Falhas ou documentos removidos do índice são tentados novamente. O histórico
existente é migrado automaticamente. `--dry-run` sempre baixa e extrai as
páginas para validação, sem consultar ou modificar esse histórico.
Falhas parciais são exibidas no
terminal e produzem código de saída diferente de zero.

## Desempenho

Downloads HTML são antecipados enquanto a página atual é indexada. O padrão
`--prefetch 2` mantém uma pequena fila em memória e um único trabalhador
de rede, sem paralelizar embeddings ou aumentar a frequência das requisições.
O ganho depende da proporção entre tempo de rede e tempo de embeddings.

```bash
bash scripts/import-nmap.sh --prefetch 2
# Desativar a antecipação e executar em sequência
bash scripts/import-nmap.sh --prefetch 0
```

Evite conversar com o modelo durante importações grandes nesta máquina:
chat e embeddings disputam CPU e podem alternar modelos na memória do Ollama.
O prefetch vale para URLs explícitas e descobertas por sitemap; crawling e
PDFs continuam em sequência. URLs em cache continuam sendo puladas antes
de entrar na fila.

## Descobrir mais páginas

```bash
bash scripts/import-nmap.sh --crawl --dry-run
bash scripts/import-nmap.sh --crawl
```

Este modo complementa a lista: parte do manual oficial e segue links HTML
em `nmap.org/book/`, com profundidade 1 e até 40 tentativas de páginas.
Não substitui a lista curada nem garante cobertura completa do site.
O crawler também pode encontrar páginas já presentes na coleção.
Páginas já importadas e seus links não são revisitados por padrão; use
`bash scripts/import-nmap.sh --crawl --force` para redescobrir seus links.

A coleta usa o extrator HTML existente, sem executar JavaScript, e conserva
a URL original para citações. Respeita `robots.txt`, usa intervalo mínimo
de dois segundos entre requisições e limita cada resposta a 2 MiB.
Não baixa executáveis, PDFs ou arquivos de scripts, nem executa o Nmap.
O sitemap oficial é comprimido (`.xml.gz`), formato que o importador atual
não suporta; por isso esta base usa URLs explícitas e crawling HTML.

## Conferir no chat

- Qual é a diferença entre portas abertas, fechadas e filtradas?
- Como salvar resultados em XML e interpretar a saída?
- Como o NSE recebe argumentos de scripts?
- O que fazem http-title e http-headers? Cite as fontes.

O perfil de chat `lai` pode continuar baseado em `qwen3:1.7b`. Embeddings
usam `nomic-embed-text`, separadamente do modelo de conversa.
