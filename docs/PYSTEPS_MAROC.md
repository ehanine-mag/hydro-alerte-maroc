# Intégration pySTEPS — MAROC NOWCAST HYDRO

## État
Cette branche ajoute un moteur Python pySTEPS/STEPS et une API FastAPI.
L'application actuellement présente dans le dépôt est une interface HTML/JS
statique : le moteur Python doit tourner comme service backend séparé, pas dans
le navigateur.

## Déploiement Docker (recommandé)
Depuis la racine du dépôt, avec Docker Desktop démarré :

~~~bash
docker compose -f docker-compose.nowcast.yml up --build -d
docker compose -f docker-compose.nowcast.yml logs -f
~~~

Le service écoute uniquement sur `127.0.0.1:8000` par défaut. Vérification :
`http://localhost:8000/api/nowcast/pysteps/health` et documentation interactive :
`http://localhost:8000/docs`. Arrêt :
`docker compose -f docker-compose.nowcast.yml down`.

Pour une interface hébergée ailleurs, définir `NOWCAST_ALLOWED_ORIGINS` avec ses origines exactes ; ne pas utiliser le joker `*` en production.

## Installation locale
Python 3.12 recommandé :

~~~bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS/Linux : source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements-nowcast.txt
~~~

Démarrer depuis la racine du dépôt :

~~~bash
cd backend
uvicorn nowcast_api:app --host 0.0.0.0 --port 8000
~~~

Contrôle : \`http://localhost:8000/api/nowcast/pysteps/health\`
Documentation API : \`http://localhost:8000/docs\`

## Données attendues
Au moins 3 grilles radar successives, ordonnées de la plus ancienne à la plus
récente. Chaque grille doit contenir des taux de pluie en **mm/h**, sur une
grille cartésienne régulière, de même projection, emprise et résolution.
Cadence : 5, 10 ou 15 minutes. Le produit OPERA NIMBUS de taux de pluie est annoncé à 15 minutes ; utiliser cette cadence lorsqu'il est la source retenue, sans interpoler artificiellement des champs 5 minutes.

Paramètres API :
- \`timestep_minutes\` : 5 ou 10 ;
- \`lead_minutes\` : échéance de 5 à 120 minutes ;
- \`ensemble_members\` : 5 à 30 scénarios ;
- \`km_per_pixel\` : résolution spatiale réelle du radar ;
- \`exceedance_threshold_mm_h\` : seuil de pluie pour la probabilité de dépassement.

Pour chaque échéance, la réponse contient la pluie moyenne de l'ensemble et la
probabilité (en %) de dépasser le seuil, pixel par pixel.

## Source de précipitation disponible pour le Maroc : H-SAF H40B

Une voie concrète pour faire fonctionner un nowcast sur le Maroc est le produit
satellitaire **EUMETSAT H-SAF H40B / P-IN-FCI**. Ce n'est pas du radar : c'est
un taux de pluie estimé à partir de l'imagerie MTG FCI, soutenu par des
observations micro-ondes. Le produit couvre l'Europe, le bassin méditerranéen,
l'Afrique et l'Atlantique sud, sur une grille native de 5568 × 5568 pixels,
avec un cycle de 10 minutes et une résolution d'environ 2 km au nadir.
L'algorithme NRT peut être un premier jet, car certaines données micro-ondes
peuvent arriver avec plusieurs heures de retard.

L'adaptateur `backend/nowcasting/hsaf_h40b.py` :
- se connecte au FTP officiel H-SAF ;
- récupère les trois derniers champs H40B consécutifs à 10 minutes ;
- décompresse et lit le NetCDF, applique le facteur d'échelle CF ;
- découpe l'emprise du Maroc dans la projection géostationnaire ;
- contrôle la fraction de pixels valides et lit l'indice qualité ;
- transmet les champs de pluie en mm/h à pySTEPS.

Le nouvel endpoint `POST /api/nowcast/hsaf/morocco` effectue cette chaîne puis
retourne les prévisions STEPS. Lorsque les identifiants sont configurés, le
backend lance un calcul au démarrage puis relance automatiquement l'ingestion
et le nowcast toutes les 10 minutes. Les résultats sont mis en cache en mémoire
et exposés via `GET /api/nowcast/hsaf/latest` et `GET /api/nowcast/hsaf/status`.
L'interface consulte le cache chaque minute. Le résultat est explicitement
étiqueté comme nowcast expérimental basé sur précipitations satellitaires, pas radar.
L'endpoint `GET /api/nowcast/hsaf/latest.png?lead_minutes=60&field=probability`
reprojette la grille native géostationnaire en PNG WGS84 pour l'affichage comme
couche Leaflet sur la carte du Maroc. `field` accepte `probability` ou `rain`.
Le tableau `pysteps-nowcast.html` affiche désormais cette couche géoréférencée.

### Activer l'accès H-SAF (une seule intervention nécessaire)

1. Créer un compte et demander l'accès au téléchargement H40B sur
   https://hsaf.meteoam.it/ .
2. Les fichiers des 60 derniers jours sont servis sur le FTP H-SAF avec un
   identifiant et un mot de passe fournis après inscription.
3. Copier `.env.example` vers `.env` à la racine du dépôt, puis renseigner
   `HSAF_FTP_USER` et `HSAF_FTP_PASSWORD`. Ne jamais envoyer ces secrets à GitHub.
4. Démarrer le service avec Docker Compose.

Sous Windows PowerShell, si tu ne souhaites pas créer le fichier `.env` :
```powershell
$env:HSAF_FTP_USER="ton_identifiant"
$env:HSAF_FTP_PASSWORD="ton_mot_de_passe"
docker compose -f docker-compose.nowcast.yml up --build -d
```

Vérifier ensuite :
- `GET /api/nowcast/pysteps/health` : état du moteur ;
- `POST /api/nowcast/hsaf/morocco` : ingestion H40B + nowcast 10 min ;
- ouvrir `pysteps-nowcast.html` depuis GitHub Pages ou servir le dépôt en local sur le port 5500, puis tester la connexion et lancer le calcul. Le bouton de nowcast affiche la pluie moyenne et les probabilités de dépassement sous forme de grilles matricielles ; ce premier écran n'est pas encore une couche géoréférencée sur la carte SIG.

H-SAF demande une inscription pour le FTP des données récentes ; ce compte
ne peut pas être créé ni accepté par le dépôt à la place de l'utilisateur.
Le produit H40B est gratuit sous réserve des conditions H-SAF et doit porter
l'attribution « Copyright EUMETSAT ».

Références officielles :
- Manuel H40B : https://hsaf.meteoam.it/service/pdf/SAF_HSAF_PUM_H40B_1_3f.pdf
- Portail H-SAF : https://hsaf.meteoam.it/
- Guide EUMETNET OPERA : https://eumetnet.github.io/openradardata-documentation/

## Source de données radar : état et couverture

Le moteur attend des grilles quantitatives de pluie en mm/h, pas une capture d'écran, une tuile de carte ou des réflectivités dBZ non converties. Le service ne télécharge pas encore automatiquement de données radar.

EUMETNET OPERA met à disposition une API ouverte et des composites radar en ODIM HDF5 / GeoTIFF. La documentation OPERA indique un composite de réflectivité maximale à 5 minutes et 1 km, tandis que les composites de taux de pluie et d'accumulation horaire sont à 15 minutes et 2 km. Le présent moteur est configuré pour des champs de pluie à 5 ou 10 minutes : le produit de taux de pluie OPERA à 15 minutes ne peut donc pas être branché tel quel. Il faudrait soit adapter et valider le moteur pour 15 minutes, soit obtenir des champs à 5/10 minutes, soit convertir la réflectivité avec une relation Z–R calibrée localement. Cette dernière option ne doit pas utiliser une relation générique sans validation.

Documentation officielle ORD : https://eumetnet.github.io/openradardata-documentation/2-ORD-API-discovering-and-accessing-data/ . Pour les zones non couvertes par un radar terrestre, prévoir un produit satellitaire de précipitation distinct, avec ses propres incertitudes et sa cadence réelle ; ne pas le présenter comme une observation radar.

## Limites à lever avant exploitation
Ce commit installe le moteur, mais **ne connecte pas encore de flux radar**.
Aucune disponibilité d'un flux radar DGM marocain n'est présumée. Il faut intégrer
une source radar autorisée couvrant le Maroc, puis vérifier sa cadence, sa
calibration en mm/h, sa projection, sa résolution et ses valeurs manquantes.
Une tuile radar affichée dans Leaflet ou une image satellite ne constitue pas
automatiquement une grille quantitative utilisable par pySTEPS.

Les probabilités STEPS concernent les précipitations, pas directement les crues
ou les inondations. Le couplage hydrologique/hydraulique et la validation sur des
événements marocains restent à réaliser.

## Références
- https://github.com/pySTEPS/pysteps
- https://pysteps.readthedocs.io/en/stable/auto_examples/plot_steps_nowcast.html
- https://pysteps.readthedocs.io/en/stable/user_guide/install_pysteps.html
