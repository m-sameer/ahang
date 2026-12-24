# Deploying the web app

The server holds a plain copy of the files, not a git checkout, in
`~/apps/ahang/current`, with its own `.venv` there and a systemd user service,
`ahang.service`. The service starts the CLI through Python:

```sh
.venv/bin/python -c "from aruuz.adapters.cli import main; main()" \
    serve --host 0.0.0.0 --port PORT --public-host HOSTNAME
```

`--public-host` names the public hostname to admit; requests for any other host
are refused. `ARUUZ_DATA_DIR` points at `current/data`.

## Updating

`SERVER` is the SSH name of the server. Run the gates first, and push `main`.

1. If `previous` is still there from the last update, remove it.
2. Upload the new version beside the running one, with the poems, which are not
   in git:

   ```sh
   git archive main AGENTS.md README.md pyproject.toml uv.lock data docs src tests/golden \
     | ssh SERVER 'cd ~/apps/ahang && mkdir next && tar -xf - -C next && cp -R current/data/corpus next/data/'
   ```

3. Try it there before switching:

   ```sh
   ssh SERVER 'cd ~/apps/ahang/next && echo "کون جیتا ہے تری زلف کے سر ہونے تک" \
     | PYTHONPATH=src ARUUZ_DATA_DIR=data ../current/.venv/bin/python \
       -c "from aruuz.adapters.cli import main; main()" poem -'
   ```

4. If `uv.lock` changed, the `.venv` needs the new packages as well.
5. Switch. The `.venv` moves along, since its paths name `current`:

   ```sh
   ssh SERVER 'cd ~/apps/ahang && systemctl --user stop ahang && mv current previous \
     && mv next current && mv previous/.venv current/.venv && systemctl --user start ahang'
   ```

6. Open the site. The analysis pages need a few minutes to work out their figures
   after every start.

To go back, stop the service, move `.venv` back to `previous`, swap the two
folders and start it again.
