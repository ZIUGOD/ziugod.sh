# ziugod.sh

Sistema pessoal de notas com visual de terminal, feito em Django. Qualquer pessoa pode ler as notas; apenas usuários autenticados criam notas, e só o autor edita ou apaga a própria nota.

## Stack

- Python 3.12+ (testado com 3.13)
- Django 6.1
- SQLite
- WhiteNoise (arquivos estáticos em produção)
- Gunicorn

## Estrutura

```
ziugod/
├── manage.py
├── core/                 # settings (base, development, production), urls, wsgi/asgi
├── features/notes/       # app de notas (models, views, forms, urls, admin, tests/, management/)
├── static/               # fontes de CSS/JS/imagens (versionado)
│   ├── core/             # compartilhado: base.css, base.js, imagens
│   ├── notes/            # CSS/JS das páginas do app notes
│   └── registration/     # CSS do login
├── staticfiles/          # saída do collectstatic (NÃO versionado)
└── templates/            # TODOS os templates do projeto (nenhum dentro dos apps)
    ├── base.html         # layout base
    ├── components/       # partes compartilhadas (header, footer)
    ├── notes/            # páginas e parciais do app notes
    ├── registration/     # login
    └── 403.html, 404.html, 500.html
```

### Convenções para código novo

- Templates ficam só em `ziugod/templates/<app>/`; as views usam o nome com prefixo do app (`"notes/index.html"`) e estendem `"base.html"`.
- Static compartilhado vai em `static/core/`; o específico de um app em `static/<app>/{css,js}/`.
- Novos apps entram em `features/<app>/` com `tests/` (um módulo `test_*.py` por assunto), sem pasta `templates` ou `static` própria.

## Desenvolvimento local

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt

cd ziugod
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Por padrão o `manage.py` usa `core.settings.development`, que tem uma `SECRET_KEY` insegura de fallback e `ALLOWED_HOSTS` para localhost. Não há cadastro público: contas são criadas via `createsuperuser` ou pelo admin.

### Alternar entre dev e prd (`run_dev` / `run_prd`)

Duas funções no `~/.bash_aliases` sobem o projeto na sua máquina, de qualquer pasta (a ativação do venv já está incluída):

```bash
run_dev   # settings de desenvolvimento: DEBUG ligado, recarrega ao editar
run_prd   # settings de produção: DEBUG desligado, WhiteNoise, páginas 404/500 próprias
```

Argumentos extras vão para o `runserver`, por exemplo `run_dev 0.0.0.0:8000`. Em um terminal já aberto, rode `source ~/.bash_aliases` uma vez.

O `run_prd` roda `collectstatic` antes de subir e define `ALLOWED_HOSTS=localhost,127.0.0.1` e `SSL_REDIRECT=false` só para aquele processo (sem tocar no seu `.env`), porque as settings de produção forçam HTTPS e o `runserver` não serve HTTPS. Ele precisa de `SECRET_KEY` no `.env`. `SSL_REDIRECT=false` serve só para testar localmente; nunca use em um deploy real.

## Paginação e volume de dados

A listagem da home mostra 25 notas por página por padrão (`NOTES_PER_PAGE` em `core/config.py`; os testes derivam desse valor). Página inexistente ou inválida retorna 404. A ordenação é `-created_at, -pk` (o `-pk` desempata notas com o mesmo horário, evitando duplicar ou pular notas entre páginas), e há um índice em `created_at`. A listagem não carrega o campo `content`.

Para popular um banco de desenvolvimento com notas variadas (só roda com `DEBUG=True`, a menos que use `--force`):

```bash
cd ziugod
python manage.py seed_notes                      # 10.000 notas, autor "seed"
python manage.py seed_notes --count 500 --clear  # apaga as notas "[seed]" anteriores e recria
```

Medição local (SQLite, in-process, sem gunicorn nem rede), feita quando a página ainda tinha 50 notas (não repetida com 25): o seed de 10.000 notas levou cerca de 1,2 s, e cada página respondeu em 12–24 ms com 2 queries, tanto na página 1 quanto na 100 e na 200. Isso serve para comparar páginas entre si, não como tempo de produção.

Os testes de volume estão em `features/notes/tests/test_pagination.py` (10.000 notas, 400 páginas com 25 por página).

## Perfil de usuário

Cada usuário tem um perfil público em `/u/<username>/`, no mesmo estilo de terminal da home (`finger <username>`). Mostra login, data de entrada, total de notas, data da última nota e a lista paginada (mesmo `NOTES_PER_PAGE` da home) com as notas dele. O e-mail e outros dados privados nunca são exibidos. Usuário inexistente ou inativo retorna 404, e usuário sem notas mostra o estado vazio. O nome do autor na home e na página da nota, e o nome do usuário logado no header, levam ao perfil. O perfil em si não tem model próprio; o status (abaixo) usa o model `Profile`.

Os testes estão em `features/notes/tests/test_profile.py`.

### Status do perfil

Cada usuário pode definir um status/descrição curto (até 160 caracteres, uma linha) e atualizá-lo quando quiser em `/status/`. Não existe valor padrão: quem nunca definiu um status não tem registro nenhum (model `Profile`, com uma linha só enquanto há status), e o perfil simplesmente não mostra a linha `status:`. Enviar o campo vazio remove o status. O botão `[+] set_status` / `[~] update_status` aparece apenas no próprio perfil. A rota `/status/` não recebe username e sempre age sobre o usuário logado, então ninguém altera o status de outro (requer login). O status é público, escapado no HTML e não gera query extra no perfil.

Os testes estão em `features/notes/tests/test_status.py`.

## Configuração

Todos os valores ajustáveis do projeto ficam em um só lugar: `ziugod/core/config.py`. Para mudar um valor, edite o padrão nesse arquivo **ou** defina a variável de ambiente de mesmo nome (no ambiente do processo ou em `ziugod/.env`); a variável sempre vence. Valores inválidos (ex.: `NOTES_PER_PAGE=0`) fazem o servidor recusar a subir com uma mensagem clara.

Copie `.env.example` para `ziugod/.env`; ele lista todas as opções comentadas, com o padrão de cada uma.

| Grupo | Variáveis |
| --- | --- |
| Deploy | `SECRET_KEY` (obrigatória em produção), `ALLOWED_HOSTS` (obrigatória em produção), `CSRF_TRUSTED_ORIGINS`, `USE_X_FORWARDED_PROTO`, `SSL_REDIRECT`, `HSTS_SECONDS`, `DATABASE_PATH`, `LOG_LEVEL`, `LANGUAGE_CODE`, `TIME_ZONE`, `PASSWORD_RESET_TIMEOUT` |
| Textos do site | `SITE_NAME`, `SITE_TAGLINE`, `SITE_DESCRIPTION`, `SITE_AUTHOR`, `SITE_HOSTNAME` (o `@localhost` dos prompts), `SITE_LANGUAGE`, `SITE_THEME_COLOR`, `SOURCE_URL`, `AUTHOR_URL`, `AUTHOR_LINK_LABEL` |
| Notas | `NOTES_PER_PAGE`, `PAGINATION_ON_EACH_SIDE`, `PAGINATION_ON_ENDS`, `NOTE_SUMMARY_LENGTH`, `NOTE_RECENT_DAYS`, `NOTE_EDITOR_ROWS`, `NOTE_TITLE_MAX_LENGTH`*, `STATUS_MAX_LENGTH`* |
| Interface | `DELETE_CONFIRM_DELAY_MS` |
| Seed | `SEED_COUNT`, `SEED_USERNAME` |

\* Fazem parte do schema do banco: depois de mudar, rode `python manage.py makemigrations && python manage.py migrate`.

**Cores:** todas as cores do site são tokens CSS no `:root` de `ziugod/static/core/css/base.css` (`--terminal-green`, `--terminal-purple`, `--terminal-red` etc., com a versão `-rgb` para transparências). Mude lá e o site inteiro acompanha. O `500.html` é uma página autônoma (não passa pelo Django) e tem cores e textos próprios dentro do arquivo.

**Textos nos templates:** use `{{ site.name }}`, `{{ site.hostname }}` etc. (vêm de `core/context_processors.py`). Para expor um valor novo, adicione-o em `config.py` e no dicionário do context processor.

`DJANGO_SETTINGS_MODULE` **não** funciona dentro do `.env` (é lido antes dele). Defina no ambiente do processo. O `wsgi.py` usa `core.settings.production` por padrão.

## Testes e verificações

```bash
cd ziugod
python manage.py test
python manage.py check
python manage.py makemigrations --check --dry-run
djlint templates --check
```

Verificação de produção:

```bash
DJANGO_SETTINGS_MODULE=core.settings.production \
SECRET_KEY=... ALLOWED_HOSTS=example.com \
python manage.py check --deploy --fail-level WARNING
```

O CI (`.github/workflows/django.yml`) roda esses passos em Python 3.12 e 3.13, mais `check --deploy` e `collectstatic` com as settings de produção.

## Deploy

```bash
pip install -r requirements.txt
cd ziugod
export DJANGO_SETTINGS_MODULE=core.settings.production
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn core.wsgi:application --bind 0.0.0.0:8000
```

Em produção o Django força HTTPS (`SECURE_SSL_REDIRECT`), HSTS de 1 ano e cookies seguros. Atrás de um proxy que termina TLS, defina `USE_X_FORWARDED_PROTO=true`, senão haverá loop de redirecionamento.

### Backup

O banco é um único arquivo SQLite. Faça backup regular, por exemplo:

```bash
sqlite3 db.sqlite3 ".backup 'backup-$(date +%F).sqlite3'"
```

## Licença

Veja [LICENSE](LICENSE).
