# MAROC NOWCAST HYDRO

Application de veille hydrométéorologique du Maroc.

## Module pySTEPS / H-SAF

Le dépôt contient un backend Python FastAPI qui exécute pySTEPS/STEPS et un
adaptateur d'ingestion du produit satellitaire H-SAF H40B (MTG FCI), à 10 min.
H40B est une estimation satellitaire des précipitations, pas une observation
radar. Il constitue une source de pluie quantitative disponible sur l'Afrique
du Nord et doit être validé localement avant tout usage opérationnel.

### Démarrage Windows

1. Installer et démarrer Docker Desktop.
2. S'inscrire au portail H-SAF et demander l'accès au FTP H40B :
   https://hsaf.meteoam.it/
3. Lancer \`START_MAROC_NOWCAST.bat\`. Au premier lancement, le script crée
   \`.env\` depuis \`.env.example\`.
4. Renseigner \`HSAF_FTP_USER\` et \`HSAF_FTP_PASSWORD\` dans \`.env\`.
5. Relancer \`START_MAROC_NOWCAST.bat\`.

Le tableau pySTEPS s'ouvre dans le navigateur avec une couche WGS84 géoréférencée
sur la carte du Maroc. L'API locale est sur le port 8000 et l'interface locale
sur le port 5500.

### API

- \`GET /api/nowcast/pysteps/health\`
- \`POST /api/nowcast/pysteps\` — champs quantitatifs mm/h fournis par le client
- \`POST /api/nowcast/hsaf/morocco\` — récupère trois champs H40B successifs et
  calcule l'ensemble STEPS à 10 minutes.

Documentation détaillée : [docs/PYSTEPS_MAROC.md](docs/PYSTEPS_MAROC.md).

## Avertissement

Les sorties pySTEPS sont des prévisions de précipitation, pas des prévisions
directes de débit, de crue ou d'inondation. Les estimations H40B peuvent avoir
une qualité variable et ne remplacent pas les radars locaux, les mesures au sol,
les bulletins officiels ni une validation hydrologique.
