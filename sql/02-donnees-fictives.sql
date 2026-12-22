-- Entreprises inventées. Les SIREN passent le contrôle de clé mais commencent par 000 : ils ne sont pas attribués.
INSERT INTO fournisseurs (nom, siren, mensuel) VALUES
  ('Papeterie des Tilleuls', '000000018', false),
  ('Telecom Rivage',         '000000026', true),
  ('Bureaux du Canal',       '000000034', true),
  ('Atelier Morvane',        '000000042', false),
  ('Énergie Clairval',       '000000059', true);
