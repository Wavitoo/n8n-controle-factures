-- Schéma de l'application. n8n garde ses propres tables dans une autre base.
CREATE TABLE fournisseurs (
  id          serial PRIMARY KEY,
  nom         text NOT NULL,
  siren       char(9) NOT NULL UNIQUE,
  -- Une facture est attendue chaque mois (loyer, télécom, etc.)
  mensuel     boolean NOT NULL DEFAULT false
);

CREATE TABLE factures (
  id                bigserial PRIMARY KEY,
  empreinte         char(64) NOT NULL UNIQUE,   -- sha256 du texte : le même document n'entre qu'une fois
  recue_le          timestamptz NOT NULL DEFAULT now(),
  siren             text,
  fournisseur       text,
  numero            text,
  date_facture      date,
  total_ht          numeric(12,2),
  total_tva         numeric(12,2),
  total_ttc         numeric(12,2),
  statut            text NOT NULL CHECK (statut IN
                      ('a_valider','doublon','a_corriger','envoi_en_cours','comptabilisee','refusee','erreur_envoi')),
  motifs            jsonb NOT NULL DEFAULT '[]',
  doublon_de        bigint REFERENCES factures(id),
  jeton             uuid NOT NULL DEFAULT gen_random_uuid(),
  decidee_le        timestamptz,
  reference_compta  text
);
CREATE INDEX factures_recherche ON factures (siren, numero);

-- Numéro comparable : « FA-2026/041 » et « fa 2026 041 » désignent la même facture.
CREATE FUNCTION numero_normalise(n text) RETURNS text LANGUAGE sql IMMUTABLE AS
$$ SELECT upper(regexp_replace(coalesce(n, ''), '[^a-zA-Z0-9]', '', 'g')) $$;

-- Enregistre une facture lue et décide de son statut.
-- Tout se passe dans une transaction verrouillée par fournisseur : deux envois
-- simultanés de la même facture ne peuvent pas passer tous les deux.
CREATE FUNCTION enregistrer_facture(f jsonb) RETURNS TABLE
  (id bigint, statut text, motifs jsonb, doublon_de bigint, jeton uuid, deja_recue boolean)
LANGUAGE plpgsql AS $$
DECLARE
  v_motifs jsonb := coalesce(f->'motifs', '[]');
  v_statut text;
  v_double bigint;
  v_id     bigint;
  v_siren  text;
  v_nom    text := f->>'fournisseur';
  v_connus int;
BEGIN
  -- Le fournisseur est celui de notre liste dont le SIREN figure dans le document.
  SELECT count(*), min(s.siren), coalesce(min(s.nom), v_nom) INTO v_connus, v_siren, v_nom
    FROM fournisseurs s WHERE s.siren IN (SELECT jsonb_array_elements_text(f->'sirens'));
  IF v_connus > 1 THEN
    v_siren := NULL;
    v_nom := f->>'fournisseur';
    v_motifs := v_motifs || '["plusieurs fournisseurs possibles"]';
  ELSIF v_connus = 0 AND jsonb_array_length(f->'sirens') > 0 THEN
    v_motifs := v_motifs || '["fournisseur inconnu"]';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtext(coalesce(v_siren, 'inconnu')));

  SELECT x.id INTO v_id FROM factures x WHERE x.empreinte = f->>'empreinte';
  IF FOUND THEN
    RETURN QUERY SELECT x.id, x.statut, x.motifs, x.doublon_de, x.jeton, true FROM factures x WHERE x.id = v_id;
    RETURN;
  END IF;

  -- Doublon certain : même fournisseur, même numéro.
  SELECT x.id INTO v_double FROM factures x
   WHERE x.siren = v_siren AND x.statut <> 'refusee'
     AND numero_normalise(x.numero) = numero_normalise(f->>'numero')
     AND numero_normalise(f->>'numero') <> ''
   ORDER BY x.id LIMIT 1;

  IF v_double IS NOT NULL THEN
    v_statut := 'doublon';
    v_motifs := v_motifs || '["même fournisseur et même numéro"]';
  ELSIF jsonb_array_length(v_motifs) > 0 THEN
    v_statut := 'a_corriger';
  ELSE
    v_statut := 'a_valider';
    -- Doublon possible : même montant à moins de 10 jours. On prévient, on ne bloque pas.
    IF EXISTS (SELECT 1 FROM factures x WHERE x.siren = v_siren AND x.statut <> 'refusee'
                 AND x.total_ttc = (f->>'total_ttc')::numeric
                 AND abs(x.date_facture - (f->>'date_facture')::date) < 10) THEN
      v_motifs := v_motifs || '["même montant qu''une facture proche, à vérifier"]';
    END IF;
  END IF;

  RETURN QUERY
  INSERT INTO factures AS n (empreinte, siren, fournisseur, numero, date_facture, total_ht, total_tva, total_ttc,
                        statut, motifs, doublon_de)
  VALUES (f->>'empreinte', v_siren, v_nom, f->>'numero', (f->>'date_facture')::date,
          (f->>'total_ht')::numeric, (f->>'total_tva')::numeric, (f->>'total_ttc')::numeric,
          v_statut, v_motifs, v_double)
  RETURNING n.id, n.statut, n.motifs, n.doublon_de, n.jeton, false;
END $$;

-- Factures mensuelles attendues et absentes pour un mois donné (au format AAAA-MM).
CREATE FUNCTION factures_manquantes(mois text) RETURNS TABLE (fournisseur text, siren text, derniere_facture date)
LANGUAGE sql STABLE AS $$
  SELECT s.nom, s.siren::text,
         (SELECT max(x.date_facture) FROM factures x WHERE x.siren = s.siren AND x.statut <> 'refusee')
    FROM fournisseurs s
   WHERE s.mensuel AND NOT EXISTS (
     SELECT 1 FROM factures x
      WHERE x.siren = s.siren AND x.statut NOT IN ('refusee', 'doublon')
        AND to_char(x.date_facture, 'YYYY-MM') = mois)
   ORDER BY s.nom
$$;

-- Brouillons de relance : ils sont préparés, jamais envoyés par l'automatisation.
CREATE TABLE relances (
  id       bigserial PRIMARY KEY,
  siren    char(9) NOT NULL REFERENCES fournisseurs(siren),
  mois     char(7) NOT NULL CHECK (mois ~ '^\d{4}-(0[1-9]|1[0-2])$'),
  texte    text NOT NULL,
  statut   text NOT NULL DEFAULT 'brouillon' CHECK (statut IN ('brouillon','envoyee','abandonnee')),
  cree_le  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (siren, mois)
);

CREATE FUNCTION preparer_relances(m text) RETURNS TABLE (fournisseur text, siren text, derniere_facture date, texte text)
LANGUAGE sql AS $$
  INSERT INTO relances (siren, mois, texte)
  SELECT a.siren, m, 'Bonjour, nous n''avons pas reçu votre facture pour ' || m ||
         '. Pouvez-vous nous la renvoyer ? Merci, le service comptable.'
    FROM factures_manquantes(m) a
  ON CONFLICT (siren, mois) DO NOTHING;
  SELECT a.fournisseur, a.siren, a.derniere_facture, r.texte
    FROM factures_manquantes(m) a JOIN relances r ON r.siren = a.siren AND r.mois = m
   ORDER BY a.fournisseur;
$$;
