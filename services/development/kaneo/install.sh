#!/usr/bin/env bash
set -euo pipefail
umask 077
service=services/development/kaneo
source installation/factories.sh
shopt -s nullglob
for spec in .site/modes/*/configuration/workspace.json;do
factory=${spec%/configuration/workspace.json}
while IFS= read -r board;do
members=$(jq -cs --slurpfile users configuration/users.json --slurpfile access "$factory/configuration/access.json" '
  .[0] | map(. as $s | select(.username as $login|$access[0]|index($login)!=null) |
    . + {name:($users[0][] | select(.login==$s.username)|.name)})' .site/identities.json)
jq -e --argjson b "$board" 'any(.[];.username==$b.owner) and all(.[];(.uid|length)==64)' <<<"$members" >/dev/null
db(){ docker exec -i "${COMPOSE_PROJECT_NAME:-gadsdlc}-kaneo-postgres-1" sh -ec 'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" "$POSTGRES_DB" "$@"' sh "$@"; }
for i in {1..100}; do
  if [[ $(db -c "select to_regclass('public.workspace_member_access')" 2>/dev/null) == workspace_member_access ]];then break;fi
  sleep 2
done
# Kaneo 2.53.0. Only link accounts to the immutable subject emitted by Authentik.
result=$(mktemp .site/kaneo.XXXXXXXX)
trap 'unlink "$result"' EXIT
db -v board="$board" -v members="$members" >"$result" <<'SQL'
BEGIN;
SELECT pg_advisory_xact_lock(hashtext('workspace.kaneo')) \g /dev/null
CREATE TEMP TABLE people ON COMMIT DROP AS SELECT * FROM jsonb_to_recordset(:'members'::jsonb) AS u(username text,email text,name text,uid text);
CREATE TEMP TABLE setup ON COMMIT DROP AS SELECT :'board'::jsonb AS b;
DO $$
DECLARE
  cfg jsonb := (SELECT b FROM setup);
  w text;
BEGIN
  SELECT id INTO STRICT w FROM workspace WHERE slug=cfg->>'slug';
EXCEPTION WHEN no_data_found THEN
  INSERT INTO workspace(id,name,slug,created_at) VALUES(coalesce(cfg->>'workspaceId',gen_random_uuid()::text),cfg->>'workspace' ,cfg->>'slug',now());
END $$;
DO $$
DECLARE
  cfg jsonb := (SELECT b FROM setup);
  w text; p text; u text; person record; col record;
BEGIN
  SELECT id INTO STRICT w FROM workspace WHERE slug=cfg->>'slug' AND archived_at IS NULL;
  IF w IS DISTINCT FROM coalesce(cfg->>'workspaceId',w) THEN
    RAISE EXCEPTION 'Workspace ID mismatch';
  END IF;
  FOR person IN SELECT * FROM people LOOP
    SELECT a.user_id INTO u FROM account a JOIN "user" usr ON usr.id=a.user_id WHERE a.provider_id='custom' AND a.account_id=person.uid AND usr.email=person.email;
    IF u IS NULL THEN
      IF EXISTS(SELECT 1 FROM account WHERE provider_id='custom' AND account_id=person.uid) OR EXISTS(SELECT 1 FROM "user" WHERE email=person.email) THEN
        RAISE EXCEPTION 'Conflicting identity for %', person.username;
      END IF;
      u:=replace(gen_random_uuid()::text,'-','');
      INSERT INTO "user"(id,name,email,role) VALUES(u,person.name,person.email,CASE WHEN person.username=cfg->>'owner' THEN 'admin' ELSE 'user' END);
      INSERT INTO account(id,user_id,account_id,provider_id,updated_at) VALUES(gen_random_uuid(),u,person.uid,'custom',now());
    END IF;
    IF NOT EXISTS(SELECT FROM workspace_member WHERE workspace_id=w AND user_id=u) THEN
      INSERT INTO workspace_member(id,workspace_id,user_id,role,joined_at) VALUES(gen_random_uuid(),w,u,CASE WHEN person.username=cfg->>'owner' THEN 'owner' ELSE 'member' END,now());
    END IF;
  END LOOP;
  SELECT id INTO p FROM project WHERE workspace_id=w AND slug=cfg->>'code';
  IF p IS NULL THEN
    INSERT INTO project(id,workspace_id,name,slug) VALUES(coalesce(cfg->>'projectId',gen_random_uuid()::text),w,cfg->>'project' ,cfg->>'code') RETURNING id INTO p;
  END IF;
  IF p IS DISTINCT FROM coalesce(cfg->>'projectId',p) OR EXISTS(SELECT FROM project WHERE id=p AND archived_at IS NOT NULL) THEN
    RAISE EXCEPTION 'Project ID mismatch or archived';
  END IF;
  INSERT INTO label(id,workspace_id,name,color)
  SELECT gen_random_uuid(),w,tag,'#4263eb' FROM jsonb_array_elements_text(cfg->'labels') AS labels(tag)
  WHERE NOT EXISTS(SELECT FROM label WHERE workspace_id=w AND name=tag AND task_id IS NULL);
  FOR col IN SELECT * FROM jsonb_array_elements(cfg->'columns') WITH ORDINALITY LOOP
    IF NOT EXISTS(SELECT FROM "column" WHERE project_id=p AND slug=col.value->>1) THEN
      INSERT INTO "column"(id,project_id,name,slug,color,position,is_final) VALUES(gen_random_uuid(),p,col.value->>0,col.value->>1,col.value->>2,col.ordinality-1,(col.value->>3)::boolean);
    END IF;
  END LOOP;
END $$;
SELECT json_build_object('workspaceId',w.id,'projectId',p.id) FROM workspace w JOIN project p ON p.workspace_id=w.id CROSS JOIN setup WHERE w.slug=b->>'slug' AND p.slug=b->>'code' AND p.archived_at IS NULL;
COMMIT;
SQL
jq -es 'length==1 and .[0].projectId!=null' "$result" >/dev/null
mv "$result" .site/kaneo.json
trap - EXIT
done < <(jq -c --slurpfile team "$factory/configuration/team.json" '
 . as $w | .boards | to_entries[] | . as $b |
 {workspace:$w.name, workspaceId:$w.id, slug:$w.id, owner:$w.owner, project:$b.value.name,
  projectId:$b.value.id, code:$b.key, labels:([$team[0][].tags[]]|unique),
  columns:[$b.value.columns[] as $col|[$w.columns[$col].title,$col,null,$w.columns[$col].final]]}' "$spec")
done
