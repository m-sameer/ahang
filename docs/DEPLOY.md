# Deploying the web app and the MCP server

The server holds a plain copy of the files, not a git checkout, in
`~/apps/ahang/current`, with its own `.venv` there and a systemd user service,
`ahang.service`. The service starts the CLI through Python:

```sh
.venv/bin/python -c "from aruuz.adapters.cli import main; main()" \
    serve --host 0.0.0.0 --port PORT --public-host HOSTNAME
```

The MCP server is a second service, `ahang-mcp.service`, from the same folder and
`.venv`. The web server sends the path `/mcp` of the same hostname to its port:

```sh
.venv/bin/python -c "from aruuz.adapters.cli import main; main()" \
    mcp --http --host 0.0.0.0 --port MCP_PORT --public-host HOSTNAME
uberspace web backend add HOSTNAME/mcp PORT MCP_PORT     # once
```

It needs no sign-in, like the web app and its JSON API. To add it to an assistant:
`claude mcp add --transport http ahang https://HOSTNAME/mcp`.

`--public-host` names the public hostname to admit; requests for any other host
are refused. `ARUUZ_DATA_DIR` points at `current/data`.

## Updating

A push to `main` deploys. `.github/workflows/deploy.yml` runs every check, uploads the
files and starts the new version; a push that changes only documents is left out. To
deploy by hand: `gh workflow run deploy.yml`. Runs are listed on GitHub under Actions,
and the version in service under Deployments.

The server's side is `scripts/server_deploy.sh`, installed there as `~/bin/ahang-deploy`:

1. It unpacks the new version as `next`, with the poems, which are not in git, and its own
   copy of the packages, brought up to date if `uv.lock` changed.
2. It tries `next`: if a line does not scan or the site does not build, nothing changes.
3. It switches, keeping the version before as `previous`, and waits for both services to
   answer. If they do not, the version before comes back, and the new one is kept as
   `failed`.

The script does not update itself. After a change to it:

```sh
ssh SERVER 'cat > ~/bin/ahang-deploy.new && chmod 700 ~/bin/ahang-deploy.new && mv ~/bin/ahang-deploy.new ~/bin/ahang-deploy' < scripts/server_deploy.sh
```

GitHub signs in with a key of its own, which `~/.ssh/authorized_keys` on the server allows
to run that script and nothing else. The key, the address and the host keys are secrets of
the GitHub environment `production`, which only `main` may use. The code that is deployed
does run on the account, so whoever can push to `main` can act there. To shut GitHub out,
delete the line with `ahang-deploy` from `authorized_keys`.

From this computer, without GitHub:

```sh
git archive main AGENTS.md LICENSE README.md pyproject.toml uv.lock data docs src tests/golden \
  | ssh SERVER bin/ahang-deploy
```

The analysis pages need a few minutes to work out their figures after every start.

To go back by hand, stop both services, rename `current` to `failed` and `previous` to
`current`, and start them again. Then revert on `main`, or the next push brings it back.

# Publishing the package

The version stands in `pyproject.toml`, `src/aruuz/__init__.py` and `server.json`; a test
keeps them the same. A version can be published only once.

**PyPI.** `.github/workflows/publish-pypi.yml` runs when a tag is pushed, and publishes only
if every check passes. PyPI has to trust it first, once: at
https://pypi.org/manage/account/publishing/ add a GitHub publisher with project `ahang`,
owner `m-sameer`, repository `ahang`, workflow `publish-pypi.yml`, environment `pypi`. Then:

```sh
git tag -m "ahang 0.2.0" v0.2.0 && git push origin v0.2.0
```

**MCP Registry.** After a change of `server.json`: `gh workflow run publish-mcp.yml`.
