#!/bin/sh
# Base et compte séparés pour n8n : il n'a aucun droit sur ses voisins.
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -v mdp="$N8N_DB_PASSWORD" <<'SQL'
CREATE ROLE n8n LOGIN PASSWORD :'mdp';
CREATE DATABASE n8n OWNER n8n;
SQL
