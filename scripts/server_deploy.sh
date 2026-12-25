#!/usr/bin/env bash
# Puts a new version of ahang into service.  It runs on the server, as ~/bin/ahang-deploy,
# and is all that the deploy key of GitHub Actions may run (docs/DEPLOY.md).  It reads a
# tar archive of the repository from standard input.
#
# The new version is tried beside the running one.  If it fails there, nothing changes;
# if it fails once in service, the version before comes back.
set -euo pipefail
umask 022

app="$HOME/apps/ahang"
services=(ahang ahang-mcp)
web=http://127.0.0.1:8191/
mcp=http://127.0.0.1:8193/mcp

cd "$app"
exec 9>"$app/.deploy.lock"
flock -n 9 || { echo "another deployment is running" >&2; exit 1; }

answers() { # address, code wanted ("any" for whatever answer)
  local code
  for _ in $(seq 60); do
    code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$1" || true)
    if [[ $code == "$2" || ( $2 == any && $code != 000 ) ]]; then return 0; fi
    sleep 1
  done
  echo "$1 does not answer (last code: $code)" >&2
  return 1
}

in_service() {
  systemctl --user is-active --quiet "${services[@]}" && answers "$web" 200 && answers "$mcp" any
}

rm -rf next
mkdir next
tar -xf - --no-same-owner -C next
for needed in src/aruuz data/aruuz_nigar.db uv.lock pyproject.toml; do
  [[ -e next/$needed ]] || { echo "the archive has no $needed" >&2; exit 1; }
done
mkdir -p next/data/corpus
cp -R current/data/corpus/. next/data/corpus/ # the poems are not in git

# Each version has its own packages, so that going back is only a change of names.
cp -a current/.venv next/.venv
if ! cmp -s current/uv.lock next/uv.lock; then
  (cd next && uv sync --frozen --no-dev --extra mcp --no-install-project)
fi
for site in next/.venv/lib/python3*/site-packages; do
  echo "$app/current/src" >"$site/_editable_impl_ahang.pth"
done

echo "trying the new version"
(
  cd next
  PYTHONPATH=src ARUUZ_DATA_DIR=data .venv/bin/python - <<'PY'
from pathlib import Path

import aruuz
from aruuz.adapters.bootstrap import build_services
from aruuz.adapters.corpus import Corpus
from aruuz.adapters.mcp import create_mcp
from aruuz.adapters.web.app import create_app

assert Path(aruuz.__file__).is_relative_to(Path.cwd()), aruuz.__file__
services = build_services(Path("data"))
found = services.engine.scan("کون جیتا ہے تری زلف کے سر ہونے تک", services.config).dominant
assert found is not None and found.meter.slug == "ramal_musamman_makhbun_mahzuf"
create_app(services, Corpus(books=()))
create_mcp(services)
PY
)

echo "switching"
rm -rf previous
systemctl --user stop "${services[@]}"
mv current previous
mv next current
systemctl --user start "${services[@]}" || true
if in_service; then
  echo "in service"
  exit 0
fi

echo "the new version does not work; going back" >&2
systemctl --user stop "${services[@]}" || true
rm -rf failed
mv current failed
mv previous current
systemctl --user start "${services[@]}"
in_service && echo "the version before is in service again" >&2
exit 1
