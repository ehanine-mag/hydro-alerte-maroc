@echo off
setlocal
cd /d "%~dp0"
title MAROC NOWCAST HYDRO - Demarrage pySTEPS

echo ================================================
echo   MAROC NOWCAST HYDRO - pySTEPS / H-SAF H40B
echo ================================================
echo.

where docker >nul 2>nul
if errorlevel 1 (
  echo ERREUR : Docker Desktop n'est pas installe.
  echo Installe Docker Desktop pour Windows, lance-le, puis relance ce fichier.
  pause
  exit /b 1
)

docker info >nul 2>nul
if errorlevel 1 (
  echo ERREUR : Docker Desktop n'est pas demarre.
  echo Lance Docker Desktop et attends qu'il indique que le moteur fonctionne.
  pause
  exit /b 1
)

if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Le fichier .env a ete cree.
  echo Ouvre .env et renseigne HSAF_FTP_USER et HSAF_FTP_PASSWORD.
  echo Obtiens ces identifiants apres inscription gratuite sur https://hsaf.meteoam.it/
  echo Puis relance START_MAROC_NOWCAST.bat.
  pause
  exit /b 0
)

echo Demarrage du moteur pySTEPS...
docker compose -f docker-compose.nowcast.yml up --build -d
if errorlevel 1 (
  echo Echec du demarrage Docker. Consulte les messages ci-dessus.
  pause
  exit /b 1
)

echo Demarrage de l'interface web...
start "MAROC NOWCAST - Interface" cmd /k "python -m http.server 5500"
timeout /t 3 >nul
start "" "http://localhost:5500/pysteps-nowcast.html"
echo.
echo Le moteur tourne sur http://localhost:8000
echo L'interface est ouverte dans le navigateur.
echo Pour arreter le moteur : docker compose -f docker-compose.nowcast.yml down
pause
