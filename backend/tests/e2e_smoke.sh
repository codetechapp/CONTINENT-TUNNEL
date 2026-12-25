#!/usr/bin/env bash
# E2E smoke test against a live server (run: bash tests/e2e_smoke.sh <port>)
set -uo pipefail
PORT="${1:-8770}"
BASE="http://127.0.0.1:$PORT"
PY="$(dirname "$0")/../../.venv/bin/python"
pass=0; fail=0
check(){ if [ "$1" = "$2" ]; then pass=$((pass+1)); echo "PASS: $3"; else fail=$((fail+1)); echo "FAIL: $3 (got:'$1' want:'$2')"; fi; }

TOKEN=$(curl -s -X POST $BASE/api/auth/login -H 'Content-Type: application/json' -d '{"username":"boss@ct","password":"secret1"}' | $PY -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
H="Authorization: Bearer $TOKEN"

check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/auth/login -H 'Content-Type: application/json' -d '{"username":"boss@ct","password":"wrong"}')" "401" "login wrong -> 401"
check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/users/ -H "$H" -H 'Content-Type: application/json' -d '{"username":"adm@ct","password":"secret1","role":"admin","days":30,"quota_gb":100}')" "200" "create admin"

ATOKEN=$(curl -s -X POST $BASE/api/auth/login -H 'Content-Type: application/json' -d '{"username":"adm@ct","password":"secret1"}' | $PY -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/users/ -H "Authorization: Bearer $ATOKEN" -H 'Content-Type: application/json' -d '{"username":"x@ct","password":"secret1","role":"admin","days":30}')" "403" "admin cannot create admin"
check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/users/ -H "Authorization: Bearer $ATOKEN" -H 'Content-Type: application/json' -d '{"username":"rev@ct","password":"secret1","role":"reseller","days":30,"quota_gb":50}')" "200" "admin creates reseller"

# Super admin assigns the config to the reseller (explicit assignment rule)
CFG=$(curl -s $BASE/api/configs/ -H "$H" | $PY -c "import sys,json;print(json.load(sys.stdin)[0]['id'])")
REVID=$(curl -s "$BASE/api/users/?q=rev@ct" -H "$H" | $PY -c "import sys,json;print(json.load(sys.stdin)['items'][0]['id'])")
check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/configs/$CFG/assign -H "$H" -H 'Content-Type: application/json' -d "{\"user_id\":\"$REVID\"}")" "200" "assign config to reseller"

RTOKEN=$(curl -s -X POST $BASE/api/auth/login -H 'Content-Type: application/json' -d '{"username":"rev@ct","password":"secret1"}' | $PY -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/clients/ -H "Authorization: Bearer $RTOKEN" -H 'Content-Type: application/json' -d "{\"username\":\"c1@x\",\"config_id\":\"$CFG\",\"days\":30,\"quota_gb\":10}")" "200" "reseller creates client"

KEYS=$(curl -s $BASE/api/configs/ -H "Authorization: Bearer $RTOKEN" | $PY -c "import sys,json;print(sorted(json.load(sys.stdin)[0].keys()))")
check "$KEYS" "['id', 'name']" "config confidentiality (name only)"

# Attribution is enforced BEFORE anything else: the admin has no assignment
# on this config yet → 403 (owner rule 2026-12-26, same for all interfaces)
check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/clients/ -H "Authorization: Bearer $ATOKEN" -H 'Content-Type: application/json' -d "{\"username\":\"c2@x\",\"config_id\":\"$CFG\",\"days\":30,\"quota_gb\":1}")" "403" "config attribution enforced for admin"
ADMID=$(curl -s "$BASE/api/users/?q=adm@ct" -H "$H" | $PY -c "import sys,json;print(json.load(sys.stdin)['items'][0]['id'])")
curl -s -o /dev/null -X POST $BASE/api/configs/$CFG/assign -H "$H" -H 'Content-Type: application/json' -d "{\"user_id\":\"$ADMID\"}"
# once assigned, the uniform 7-30 day rule refuses 31 days for EVERY role
check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/clients/ -H "Authorization: Bearer $ATOKEN" -H 'Content-Type: application/json' -d "{\"username\":\"c2@x\",\"config_id\":\"$CFG\",\"days\":31,\"quota_gb\":1}")" "400" "31 days refused for admin"

REM=$(curl -s "$BASE/api/users/?group=creator" -H "$H" | $PY -c "import sys,json;d=json.load(sys.stdin);m=[x for g in d['groups'] for x in g['members'] if x['username']=='rev@ct'][0];print(m['remaining_bytes'])")
check "$REM" "$((40*1024*1024*1024))" "quota breakdown: 50-10=40GB remains"

BAN=$(curl -s "$BASE/api/banner?user=c1@x")
if echo "$BAN" | grep -q "c1@x" && echo "$BAN" | grep -q "GB"; then pass=$((pass+1)); echo "PASS: banner shows real usage"; else fail=$((fail+1)); echo "FAIL: banner ($BAN)"; fi

CID=$(curl -s "$BASE/api/clients/?q=c1@x" -H "$H" | $PY -c "import sys,json;print(json.load(sys.stdin)['items'][0]['id'])")
check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/clients/$CID/suspend -H "$H")" "200" "suspend"
check "$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/clients/$CID/resume -H "$H")" "200" "resume"
check "$(curl -s -o /dev/null -w '%{http_code}' -X PATCH $BASE/api/clients/$CID/quota -H "$H" -H 'Content-Type: application/json' -d '{"quota_gb":20}')" "200" "quota edit"
check "$(curl -s -o /dev/null -w '%{http_code}' $BASE/api/clients/$CID/credentials -H "$H")" "200" "credentials view (audited)"

ADMID=$(curl -s "$BASE/api/users/?q=adm@ct" -H "$H" | $PY -c "import sys,json;print(json.load(sys.stdin)['items'][0]['id'])")
check "$(curl -s -o /dev/null -w '%{http_code}' -X PATCH $BASE/api/users/$ADMID -H "$H" -H 'Content-Type: application/json' -d '{"role":"reseller"}')" "200" "role change by super admin"
check "$(curl -s "$BASE/api/clients/?q=c1@x" -H "$H" | $PY -c "import sys,json;print(json.load(sys.stdin)['total'])")" "1" "client preserved after role change"

check "$(curl -s -o /dev/null -w '%{http_code}' $BASE/api/audit/ -H "Authorization: Bearer $RTOKEN")" "403" "audit forbidden for non-super"

echo "════════ E2E RESULT: $pass passed, $fail failed ════════"
exit $fail
