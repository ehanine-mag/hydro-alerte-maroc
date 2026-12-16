# Intégration pySTEPS — MAROC NOWCAST HYDRO

## État
Cette branche ajoute un moteur Python pySTEPS/STEPS et une API FastAPI.
L'application actuellement présente dans le dépôt est une interface HTML/JS
statique : le moteur Python doit tourner comme service backend séparé, pas dans
le navigateur.

## Installation locale
Python 3.10–3.12 recommandé :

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
Cadence : 5 ou 10 minutes.

Paramètres API :
- \`timestep_minutes\` : 5 ou 10 ;
- \`lead_minutes\` : échéance de 5 à 120 minutes ;
- \`ensemble_members\` : 5 à 30 scénarios ;
- \`km_per_pixel\` : résolution spatiale réelle du radar ;
- \`exceedance_threshold_mm_h\` : seuil de pluie pour la probabilité de dépassement.

Pour chaque échéance, la réponse contient la pluie moyenne de l'ensemble et la
probabilité (en %) de dépasser le seuil, pixel par pixel.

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
