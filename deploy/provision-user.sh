#!/usr/bin/env bash
# Map a Keycloak identity to a DokuWiki user and store that user's DokuWiki API token
# for wiki-mcp. Run on the wiki host as a sudo-capable user.
#
#   provision-user.sh <dokuwiki-user> <identity>
#     identity = the user's e-mail in Keycloak, or the preferred_username of a
#                service account (e.g. service-account-aiagent)
#
# Re-running for the same user re-uses the user's existing token (DokuWiki keeps one
# token per user; regenerating it in the user's profile invalidates the old one).
set -euo pipefail
WIKI_USER=${1:?dokuwiki user}
IDENTITY=${2:?identity (e-mail or service-account username)}
CONTAINER=${DOKUWIKI_CONTAINER:-dokuwiki}
CONF=${DOKUWIKI_CONF:-/opt/dokuwiki/dokuwiki/dokuwiki/conf/local.php}
USERS_JSON=${USERS_JSON:-/opt/dokuwiki/wiki-mcp/users.json}
MCP_UID=${MCP_UID:-10001}

# 1. user must exist in DokuWiki
sudo docker exec -u 1000:1000 -e WU="$WIKI_USER" "$CONTAINER" php -r '
define("DOKU_INC","/app/www/public/"); define("NOSESSION",1);
require DOKU_INC."inc/init.php";
global $auth, $conf; $auth = plugin_load("auth", $conf["authtype"]);
if (!$auth->getUserData(getenv("WU"))) { fwrite(STDERR, "no such DokuWiki user\n"); exit(1); }' >/dev/null

# 2. token (existing one is reused)
TOKEN=$(sudo docker exec -u 1000:1000 -e WU="$WIKI_USER" "$CONTAINER" php -r '
define("DOKU_INC","/app/www/public/"); define("NOSESSION",1);
require DOKU_INC."inc/init.php";
echo \dokuwiki\JWT::fromUser(getenv("WU"))->getToken();')

# 3. users.json
sudo install -d -m 700 -o "$MCP_UID" "$(dirname "$USERS_JSON")"
sudo env TOKEN="$TOKEN" IDENTITY="$IDENTITY" WU="$WIKI_USER" F="$USERS_JSON" python3 - <<'PY'
import json, os
f = os.environ["F"]
data = json.load(open(f)) if os.path.exists(f) else {}
data[os.environ["IDENTITY"].lower()] = {"user": os.environ["WU"], "token": os.environ["TOKEN"]}
tmp = f + ".tmp"
with open(tmp, "w") as fh:
    json.dump(data, fh, indent=2, sort_keys=True)
os.chmod(tmp, 0o600)
os.replace(tmp, f)
PY
sudo chown "$MCP_UID" "$USERS_JSON"

# 4. allow the user on the remote API
if ! sudo grep -q "^\$conf\['remoteuser'\]" "$CONF"; then
  echo "\$conf['remoteuser'] = '$WIKI_USER';" | sudo tee -a "$CONF" >/dev/null
elif ! sudo grep "^\$conf\['remoteuser'\]" "$CONF" | grep -qw -- "$WIKI_USER"; then
  sudo sed -i -E "s/^(\\\$conf\['remoteuser'\] = ')(.*)(';)/\1\2,$WIKI_USER\3/; s/= ',/= '/" "$CONF"
fi
sudo docker exec "$CONTAINER" php -l /config/dokuwiki/conf/local.php >/dev/null
echo "provisioned $IDENTITY -> $WIKI_USER"
