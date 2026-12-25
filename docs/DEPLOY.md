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

`SERVER` is the SSH name of the server. Run the gates first, and push `main`.

1. If `previous` is still there from the last update, remove it.
2. Upload the new version beside the running one, with the poems, which are not
   in git:

   ```sh
   git archive main AGENTS.md LICENSE README.md pyproject.toml uv.lock data docs src tests/golden \
     | ssh SERVER 'cd ~/apps/ahang && mkdir next && tar -xf - -C next && cp -R current/data/corpus next/data/'
   ```

3. Try it there before switching:

   ```sh
   ssh SERVER 'cd ~/apps/ahang/next && echo "کون جیتا ہے تری زلف کے سر ہونے تک" \
     | PYTHONPATH=src ARUUZ_DATA_DIR=data ../current/.venv/bin/python \
       -c "from aruuz.adapters.cli import main; main()" poem -'
   ```

4. If `uv.lock` changed, the `.venv` needs the new packages as well: after the
   switch, `uv sync --frozen --no-dev --extra mcp` in `current`, then restart both.
5. Switch. The `.venv` moves along, since its paths name `current`:

   ```sh
   ssh SERVER 'cd ~/apps/ahang && systemctl --user stop ahang ahang-mcp && mv current previous \
     && mv next current && mv previous/.venv current/.venv && systemctl --user start ahang ahang-mcp'
   ```

6. Open the site. The analysis pages need a few minutes to work out their figures
   after every start.

To go back, stop both services, move `.venv` back to `previous`, swap the two
folders and start them again.

# Publishing the package

The version stands in `pyproject.toml`, `src/aruuz/__init__.py` and `server.json`; a test
keeps them the same. A version can be published only once.

**PyPI.** `.github/workflows/publish-pypi.yml` runs when a tag is pushed, and publishes only
if every check passes. PyPI has to trust it first, once: at
https://pypi.org/manage/account/publishing/ add a GitHub publisher with project `ahang`,
owner `m-sameer`, repository `ahang`, workflow `publish-pypi.yml`, environment `pypi`. Then:

```sh
git tag v0.2.0 && git push origin v0.2.0
```

**MCP Registry.** After a change of `server.json`: `gh workflow run publish-mcp.yml`.
