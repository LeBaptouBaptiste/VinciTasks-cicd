# Rapport de TP – CI/CD M1

Nom(s) : Baptiste Vidal
Dépôt : LeBaptouBaptiste/VinciTasks-cicd

## Jour 1 – Contrôle des changements et premier pipeline
- Règles de protection choisies et justification :

  Ruleset « Base Ruleset » appliqué à la branche par défaut (`main`), en mode *Active*, sans aucun contournement autorisé (*bypass list* vide).

  | Règle | Risque couvert |
  |---|---|
  | Pull request obligatoire avant fusion | Empêche qu'un changement arrive sur `main` sans être visible, relu et validé par la CI. |
  | Suppression de la branche interdite | Évite la perte de `main` et de son historique par erreur ou par malveillance. |
  | Force push interdit (*non fast-forward*) | Empêche de réécrire ou d'effacer l'historique déjà publié de `main`. |
  | Approbations invalidées après un nouveau push | Évite qu'un code modifié après relecture soit fusionné avec une approbation obsolète. |
  | Résolution obligatoire des conversations | Garantit qu'aucune remarque de revue n'est ignorée avant la fusion. |
  | Aucun contournement autorisé | Les règles s'appliquent à tout le monde, administrateur compris, ce qui ferme la porte aux pushs directs « exceptionnels ». |

  Le nombre d'approbations requises est à 0 car je travaille seul sur le dépôt : GitHub n'autorise pas l'auteur à approuver sa propre PR. En équipe, il faudrait passer à au moins 1 et activer la revue obligatoire des CODEOWNERS.

- Preuve du refus de push direct (capture) :

  Un `git push` direct sur `main` est refusé par GitHub (`GH013: Repository rule violations`, « Changes must be made through a pull request ») :

  ![Refus du push direct sur main](<Capture d'écran 2026-11-30 122506.png>)

- Première exécution du pipeline (étape 8) :

  Premier run du workflow `ci.yml` sur la PR `ci/premier-pipeline` (commit `70f70e3`) : **durée totale du job `test` : 10 s**, dont **4 s pour `pip install -r requirements-dev.txt`**, l'étape la plus longue du job.

  ![Détail des étapes du premier pipeline](<Capture d'écran 2026-11-30 142333.png>)

- Test cassé volontairement (étape 9) :

  La ligne qui indique la cause de l'échec dans les logs est `FAILED tests/test_tasks.py::test_health - AssertionError: assert 'ok' == 'ko'` : l'API renvoie bien `"ok"`, c'est le test qui attendait `"ko"`. Le test a ensuite été corrigé et la CI est repassée au vert.

  ![Logs de l'échec de pytest](<Capture d'écran 2026-11-30 142857.png>)

- Délai entre le push et la détection du test en échec :

  Test volontairement cassé dans le commit `7feb1d3` (`test_health` attend `"ko"` au lieu de `"ok"`), poussé sur la branche `ci/premier-pipeline`. Horodatages relevés sur GitHub (heure de Paris) :

  | Étape | Heure | Écart depuis le push |
  |---|---|---|
  | Push du commit | 14:26:53 | 0 s |
  | Déclenchement du pipeline (événement `pull_request`) | 14:27:55 | 62 s |
  | Échec de `pytest` (`1 failed, 8 passed`) | 14:28:06 | 73 s |
  | Pipeline terminé en échec, statut visible sur la PR | 14:28:10 | **77 s** |

  Il s'est donc écoulé **environ 1 min 17 s** entre le push et le moment où j'ai su que le test échouait. Le pipeline lui-même ne dure que 15 s. Le reste vient du fait que le workflow se déclenche sur `pull_request` vers `main` et pas sur un push vers une branche de travail : il ne démarre qu'une fois la PR ouverte ou mise à jour.

- Pourquoi cette durée est importante pour l'équipe :

  Plus le retour est rapide, moins une erreur coûte cher. Tant que le développeur a encore son changement en tête, la correction prend quelques minutes. Si l'alerte arrive une heure plus tard, il est passé à autre chose et doit se replonger dans le contexte. Un retour rapide évite aussi que d'autres membres de l'équipe construisent leur travail sur du code cassé, ou qu'une PR soit relue et fusionnée avant que l'échec soit connu. Un pipeline lent produit l'effet inverse : on n'attend plus son résultat, on regroupe les changements pour moins le lancer, et chaque échec devient plus difficile à attribuer. C'est pour cela qu'on cherche à garder ce délai court, avec le cache des dépendances, la parallélisation et les tests rapides en premier.

- Pipeline industrialisé (étape 10) :

  Le workflow comporte maintenant deux jobs : `lint` (ruff, Python 3.12) puis `test` (`needs: lint`), exécuté en matrice sur Python 3.11 et 3.12. Les permissions sont limitées à `contents: read`. Le rapport JUnit est archivé avec `actions/upload-artifact@v4`.

- Durée du pipeline avant / après cache (étape 11) :

  Durée de l'étape `pip install -r requirements-dev.txt` dans les jobs `test`, relevée sur GitHub Actions :

  | Exécution | État du cache | test (3.11) | test (3.12) | Durée totale du workflow |
  |---|---|---|---|---|
  | Sans cache (commit `66fcf54`) | pas de cache configuré | 6 s | 5 s | – |
  | Avec cache, 1er passage (`7d6042c`, tentative 1) | cache absent, 38 paquets téléchargés puis cache sauvegardé | 4 s | 5 s | 30 s |
  | Avec cache, 2e passage (tentative 2) | cache restauré, 38 paquets « Using cached » | 3 s | 2 s | 42 s |
  | Avec cache, 3e passage (tentative 3) | cache restauré | 4 s | 3 s | 39 s |

  ![1er passage avec cache](<Capture d'écran 2026-11-30 161735.png>)
  ![2e passage avec cache](<Capture d'écran 2026-11-30 161851.png>)
  ![3e passage avec cache](<Capture d'écran 2026-11-30 162115.png>)

  Analyse : les logs confirment que le cache fonctionne. Au premier passage il est absent et les 38 paquets sont téléchargés, ensuite ils sont lus depuis le cache. Le gain reste faible, de l'ordre de 2 à 3 s sur `pip install`. Les dépendances de VinciTasks sont peu nombreuses et légères, et le réseau des runners GitHub est rapide, donc le téléchargement coûtait déjà peu. La restauration du cache a elle-même un coût : l'étape `setup-python` passe de 0-1 s à 1-6 s. La durée totale du workflow varie surtout avec l'attente et le démarrage des runners (le job `lint` a duré 10 s, puis 19 s au second passage, pour un travail identique), et pas avec le cache. Le cache deviendra vraiment rentable quand les dépendances seront plus lourdes ou compilées (outils de sécurité, paquets avec extensions natives).

- Pipeline obligatoire (étape 12) :

  Le ruleset de `main` exige les status checks `lint` et `test`, ainsi qu'une branche à jour avant fusion (*Require branches to be up to date before merging*). Avec un test cassé, la PR ne peut pas être fusionnée : le bouton « Merge pull request » est grisé, `test (3.12)` est en échec et `test (3.11)` est annulé automatiquement (*fail-fast* de la matrice).

  ![Fusion bloquée par un test en échec](<Capture d'écran 2026-11-30 162704.png>)

- Badge et annulation des exécutions obsolètes (étape 13) :

  Le badge CI a été ajouté au README. Le workflow contient un bloc `concurrency` (`group: ci-${{ github.ref }}`, `cancel-in-progress: true`) : un nouveau push sur une branche ou une PR annule l'exécution en cours sur cette même référence, ce qui évite de consommer des minutes de runner sur un commit déjà dépassé.

- Difficultés rencontrées :

  - Plusieurs premières versions du workflow étaient invalides : GitHub créait une exécution en échec de 0 s, sans aucun job. Il a fallu plusieurs commits de correction avant d'obtenir un fichier valide.
  - Archivage du rapport JUnit : `if: always()` avait été placé dans le bloc `with:` de `upload-artifact` au lieu du niveau de l'étape (GitHub l'ignore avec l'avertissement `Unexpected input(s) 'if'`), et le chemin du fichier ne correspondait pas au nom généré par `pytest` (`Input required and not supplied: path`).
  - Le nom des checks obligatoires : avec une matrice, GitHub nomme les jobs `test (3.11)` et `test (3.12)`. Un check obligatoire nommé simplement `test` n'est jamais reporté et reste « Expected — Waiting for status to be reported ».
  - En local, `PyYAML==6.0.2` ne s'installait pas sous Python 3.14 (pas de wheel précompilé, compilation impossible sans Visual C++ Build Tools). La CI tourne sur Python 3.11 et 3.12 et n'est pas concernée.

## Jour 2 – Build, versionnement et déploiement continu

- Dockerfile (étape 1) :

  Image multi-stage sur une branche `feat/conteneurisation` :
  - une étape `build` (`python:3.12-slim`) installe les dépendances dans `/install` ;
  - l'image finale (`python:3.12-slim`) ne copie que `/install`, le dossier `app/` et `wsgi.py` ;
  - `requirements.txt` est copié et installé avant le code, pour que la couche des dépendances reste en cache tant que les dépendances ne changent pas ;
  - l'application tourne avec un utilisateur non root (`appuser`, UID 10001), via gunicorn sur le port 8000 ;
  - l'argument de build `APP_VERSION` est recopié dans la variable d'environnement du même nom, et la base SQLite est écrite dans `/tmp/vincitasks.db` ;
  - un `HEALTHCHECK` appelle `/health`.

  Le `.dockerignore` exclut notamment `.git`, `.github`, `.venv`, `tests`, `*.db`, les fichiers `.env*`, les caches et les captures d'écran : ils sont inutiles dans l'image, et l'exclusion de `.env*` évite d'y embarquer un secret par erreur.

- Test en local (étape 2) :

  Après `docker build --build-arg APP_VERSION=0.0.1-local -t vincitasks:local .` et `docker run`, `/health` renvoie `{"status":"ok","version":"0.0.1-local"}` : l'application démarre et la version passée au build est bien propagée.

  ![Réponse de /health dans le conteneur](<Capture d'écran 2026-12-01 130844.png>)

  Comparaison des tailles (`docker images`) :

  | Image finale | Taille |
  |---|---|
  | `python:3.12-slim` | **195,82 Mo** |
  | `python:3.12` (image complète) | **1,62 Go** |

  ![Taille de l'image slim](<Capture d'écran 2026-12-01 130916.png>)
  ![Taille de l'image complète](<Capture d'écran 2026-12-01 131031.png>)

  L'image complète est environ 8 fois plus lourde. Elle embarque des compilateurs, des en-têtes de développement et de nombreux paquets système dont l'application n'a pas besoin à l'exécution. Une image plus légère se télécharge et se déploie plus vite, coûte moins en stockage, et réduit la surface d'attaque : moins de paquets, donc moins de vulnérabilités potentielles à corriger.

- Difficultés rencontrées :

  J'ai d'abord essayé une image de base Docker Hardened Images (`dhi.io/python:3.12-alpine-dev`) épinglée par digest. Le pull échouait avec `401 Unauthorized` alors que j'étais connecté : le digest épinglé n'existait plus dans le registre, qui répond 401 au lieu de 404 dans ce cas. Je suis revenu à `python:3.12-slim`, l'image demandée par le TP.

## Jour 3 – Sécurité dans le pipeline (secrets, SAST, SCA)

## Jour 4 – DAST, non-régression, performance du pipeline
