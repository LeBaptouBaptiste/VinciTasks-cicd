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

  Le ruleset de `main` exige les status checks `lint`, `test (3.11)` et `test (3.12)`, ainsi qu'une branche à jour avant fusion (*Require branches to be up to date before merging*). Avec un test cassé, la PR ne peut pas être fusionnée : le bouton « Merge pull request » est grisé, `test (3.12)` est en échec et `test (3.11)` est annulé automatiquement (*fail-fast* de la matrice).

  ![Fusion bloquée par un test en échec](<Capture d'écran 2026-11-30 162704.png>)

- Badge et annulation des exécutions obsolètes (étape 13) :

  Le badge CI a été ajouté au README. Le workflow contient un bloc `concurrency` (`group: ci-${{ github.ref }}`, `cancel-in-progress: true`) : un nouveau push sur une branche ou une PR annule l'exécution en cours sur cette même référence, ce qui évite de consommer des minutes de runner sur un commit déjà dépassé.

- Difficultés rencontrées :

  - Plusieurs premières versions du workflow étaient invalides : GitHub créait une exécution en échec de 0 s, sans aucun job. Il a fallu plusieurs commits de correction avant d'obtenir un fichier valide.
  - Archivage du rapport JUnit : `if: always()` avait été placé dans le bloc `with:` de `upload-artifact` au lieu du niveau de l'étape (GitHub l'ignore avec l'avertissement `Unexpected input(s) 'if'`), et le chemin du fichier ne correspondait pas au nom généré par `pytest` (`Input required and not supplied: path`). Avec une matrice, il faut aussi un nom d'artefact distinct par version de Python. Corrigé en nommant le fichier et l'artefact `rapport-tests-<version>`, avec `if: always()` au niveau de l'étape.
  - Le nom des checks obligatoires : avec une matrice, GitHub nomme les jobs `test (3.11)` et `test (3.12)`. Un check obligatoire nommé simplement `test` n'est jamais reporté et reste « Expected — Waiting for status to be reported » : la PR restait bloquée alors que tous les jobs étaient verts. Corrigé en exigeant les deux jobs de la matrice.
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

  L'utilisateur est bien non root : `docker exec <conteneur> id` renvoie `uid=10001(appuser) gid=10001(appuser)`.

- Publication de l'image depuis le pipeline (étape 3) :

  Le workflow `.github/workflows/cd.yml` se déclenche sur un push dans `main` et sur les tags `v*.*.*`. Son job `image` :
  - n'a que les permissions `contents: read` et `packages: write` ;
  - installe Buildx (`docker/setup-buildx-action@v3`) et se connecte à `ghcr.io` avec le `GITHUB_TOKEN` éphémère du run, sans aucun secret stocké dans le dépôt ;
  - calcule les tags avec `docker/metadata-action@v5` : `type=sha` (`sha-<commit>`) et `type=semver,pattern={{version}}` (`1.0.0`) ;
  - construit et pousse l'image avec `docker/build-push-action@v6`, en passant `APP_VERSION=${{ steps.meta.outputs.version }}` en argument de build ;
  - utilise le cache de build GitHub Actions (`cache-from: type=gha`, `cache-to: type=gha,mode=max`), qui réutilise les couches inchangées d'un run à l'autre.

- Première version (étape 4) :

  Le tag annoté `v1.0.0` (« Première version livrable ») a déclenché le run CD qui a publié l'image avec trois tags : `1.0.0`, `sha-c14db36` et `latest`, ce dernier étant ajouté automatiquement par `metadata-action` sur un tag semver.

  **Digest de l'image 1.0.0 :** `sha256:d9a4fa2afccfb3adf51dd1b3c2178051c2a9c3e5a33c044c03c71cfcbfb2833e`

  Référence immuable : `ghcr.io/lebaptoubaptiste/vincitasks-cicd@sha256:d9a4fa2afccfb3adf51dd1b3c2178051c2a9c3e5a33c044c03c71cfcbfb2833e`

  **Tag ou digest ?** Un tag (`1.0.0`, `latest`) est une étiquette lisible et mobile : on peut la repousser sur une autre image, donc deux pulls du même tag peuvent donner deux contenus différents. Un digest est l'empreinte SHA-256 du contenu de l'image : il est immuable et garantit qu'on déploie exactement l'image qui a été construite et testée, octet pour octet.

  Défaut constaté sur cette première version : dans le premier `cd.yml`, l'argument `APP_VERSION` n'était pas transmis au build. L'image `1.0.0` publiée répond donc `{"status":"ok","version":"dev"}`, et son build n'utilisait pas non plus le cache. Le workflow a été corrigé (`build-args` et `cache-from`/`cache-to`) : sans cette correction, le test de fumée de l'étape 6, qui vérifie la version, aurait échoué.

- Environnements (étape 5) :

  | Environnement | Protection | Branches autorisées |
  |---|---|---|
  | `recette` | aucune, déploiement automatique | `main` et tags `v*` |
  | `production` | approbation obligatoire (reviewer : moi-même, car je suis seul sur le dépôt ; *Prevent self-review* désactivé pour la même raison) | `main` et tags `v*` |

  Restreindre les branches empêche de déployer depuis une branche de travail non relue. L'approbation obligatoire impose une décision humaine explicite avant toute mise en production.

- Jobs de déploiement (étape 6) :

  - `.gitattributes` force les fins de ligne LF sur les `*.sh` (`*.sh text eol=lf`). Sinon, un script commité depuis Windows partirait en CRLF et échouerait sur le runner Linux.
  - `scripts/deploy.sh` (re)lance le conteneur de l'environnement, et `scripts/smoke-test.sh` interroge `/health` jusqu'à 20 fois et échoue si la version renvoyée n'est pas celle attendue. Ils sont appelés avec `bash scripts/...`, car Git sous Windows ne conserve pas le droit d'exécution.
  - Le job `image` expose deux sorties : `version` et `image`, la référence immuable `ghcr.io/<dépôt en minuscules>@<digest>`.
  - `deploy-recette` (`needs: image`, `environment: recette`, permissions `contents: read` et `packages: read`) se connecte à GHCR, déploie par digest puis lance le test de fumée.
  - `deploy-production` (`needs: [image, deploy-recette]`, `environment: production`) fait de même après approbation, puis écrit un résumé dans `$GITHUB_STEP_SUMMARY` : image, version, commit, auteur.

  Déployer par digest garantit que la production reçoit exactement l'image validée en recette, même si un tag a été déplacé entre-temps. Le test de fumée vérifie la version, et pas seulement que l'application répond : on détecte aussi le déploiement d'une mauvaise image.

- Déroulement complet (étape 7) :

  Après la fusion d'une PR dans `main`, le run CD construit et publie l'image puis la déploie en recette. Le job `Déployer en production` s'arrête alors sur « Waiting for review: production needs approval to start deploying changes » :

  ![Production en attente d'approbation](<Capture d'écran 2026-12-02 111136.png>)

  L'approbation se fait dans « Review pending deployments ». Seul le reviewer désigné de l'environnement `production` peut approuver ou rejeter le déploiement :

  ![Fenêtre d'approbation du déploiement](<Capture d'écran 2026-12-02 114150.png>)

  Une fois approuvé, le déploiement en production s'exécute et la chaîne complète passe au vert :

  ![Pipeline complet image, recette, production](<Capture d'écran 2026-12-02 114247.png>)

  L'onglet Summary du run regroupe les résumés des jobs. Celui du build montre que le cache GitHub Actions fonctionne : 40 % des étapes viennent du cache et le build ne prend que 10 s.

  ![Résumé du build Docker](<Capture d'écran 2026-12-02 143413.png>)

- Release automatique (étape 8) :

  Le job `release` ne s'exécute que sur les tags (`if: startsWith(github.ref, 'refs/tags/v')`), après la production, avec la seule permission `contents: write`. Il crée la release GitHub avec des notes générées à partir des PR fusionnées (`gh release create --generate-notes --verify-tag`).

  Le tag `v1.1.0` a déclenché la chaîne complète : image `1.1.0`, recette, approbation de la production, puis release. Le test de fumée a validé `{"status":"ok","version":"1.1.0"}` en recette et en production, et la release est publiée : https://github.com/LeBaptouBaptiste/VinciTasks-cicd/releases/tag/v1.1.0

  **Pourquoi v1.1.0 est un incrément mineur :** en versionnement sémantique (MAJEUR.MINEUR.CORRECTIF), on incrémente le MINEUR quand on ajoute une fonctionnalité rétrocompatible. Le champ `priority` est une nouvelle fonctionnalité, mais il est optionnel et a une valeur par défaut (`normale`) : un client existant qui crée des tâches sans ce champ continue de fonctionner, et la réponse ne fait qu'ajouter une clé. Ce n'est pas un correctif, puisque c'est une nouvelle capacité, ni une version majeure, puisque rien ne casse.

  Remarque : dans mon dépôt, le champ priorité avait déjà été fusionné (PR #2) avant le tag `v1.0.0`, il est donc déjà présent dans la 1.0.0. Entre 1.0.0 et 1.1.0, les changements portent surtout sur le pipeline de déploiement et sur la correction de `APP_VERSION`.

- Retour arrière (étape 9) :

  Le workflow `.github/workflows/rollback.yml` se lance à la main (`workflow_dispatch`) et prend un paramètre `version` (ex. `1.0.0`). Son job unique :
  - cible l'environnement `production`, donc la même approbation obligatoire que pour un déploiement normal, avec les seules permissions `contents: read` et `packages: read` ;
  - partage le groupe `concurrency: production` (`cancel-in-progress: false`) pour ne jamais exécuter deux déploiements en production en même temps ;
  - vérifie que la version est au format `X.Y.Z` puis que l'image `ghcr.io/<dépôt>:<version>` existe. Si elle n'existe pas, le run échoue avec un message clair, sans rien toucher à la production ;
  - résout le tag en digest (`docker inspect … RepoDigests`) et déploie par digest avec le même `scripts/deploy.sh`, puis lance le même `scripts/smoke-test.sh` avec la version demandée ;
  - écrit un résumé dans `$GITHUB_STEP_SUMMARY` : version restaurée, image, auteur du déclenchement et heure du test de fumée réussi.

  Le retour arrière ne reconstruit rien : il redéploie une image déjà publiée et testée. C'est ce qui le rend rapide et sûr.

- Exercice d'incident (étape 10) :

  Scénario : la version 1.1.0 en production est jugée défectueuse et je décide de revenir à 1.0.0. Run `Rollback production` n° 46889598465, heures locales (UTC+1) :

  | Moment | Heure |
  |---|---|
  | Décision du retour arrière | ~14:15 (noté « 14h16 », arrondi : le run a été lancé avant) |
  | Run lancé (Run workflow, version `1.0.0`) | 14:15:43 |
  | Approbation de la production, début du job | 14:16:11 |
  | Image vérifiée et déployée | 14:16:20 |
  | Test de fumée réussi : `{"status":"ok","version":"1.0.0"}` | 14:16:22 |

  ![Résumé du retour arrière](<Capture d'écran 2026-12-02 143300.png>)

  **Temps de restauration mesuré : environ 1 minute** entre la décision et le service restauré, dont 39 s entre le lancement du run et le test de fumée réussi. Sur ces 39 s, 28 s sont de l'attente : l'approbation humaine et le démarrage du runner. Le job lui-même ne dure que 11 s.

  Deux idées pour réduire ce temps :
  1. **Garder l'image précédente prête à servir** : un déploiement bleu/vert où l'ancienne version reste en mémoire. Le retour arrière se réduit alors à basculer le trafic, sans pull ni redémarrage. Le workflow peut aussi proposer automatiquement la dernière version déployée avec succès, pour ne pas perdre de temps à la chercher.
  2. **Accélérer la décision et l'approbation**, qui pèsent plus que le déploiement lui-même. Une alerte sur `/health` ou sur le taux d'erreurs détecte l'incident plus tôt, et une procédure écrite indique qui décide et qui approuve, avec un approbateur d'astreinte désigné. Pour aller plus loin, on peut déclencher le retour arrière automatiquement quand le test de fumée de production échoue juste après un déploiement.

  Remarque sur l'image 1.0.0 : à cause du défaut de l'étape 4, l'image `1.0.0` d'origine répondait `"version":"dev"` et aurait fait échouer le test de fumée du retour arrière. Je l'ai reconstruite à partir des sources exactes du tag `v1.0.0` (`git archive v1.0.0`) avec `APP_VERSION=1.0.0`, puis repoussée sur le tag `1.0.0`. Nouveau digest : `sha256:4c764ef3b7ce4f0fe42487b3a3f4f5694614610ed9de24641072c6bca67111f0`. L'ancien `d9a4fa2a…` reste dans le registre, sans tag. **Écraser un tag déjà publié est normalement une mauvaise pratique** : quelqu'un qui a déployé `1.0.0` ne tourne plus sur la même image que celle derrière le tag, et la traçabilité est rompue. C'est justement ce que le déploiement par digest protège. En situation réelle, il aurait fallu publier une version corrective `1.0.1` et revenir sur celle-ci. Je l'ai fait ici uniquement pour que l'exercice puisse restaurer la « 1.0.0 », en documentant l'écrasement.

- Difficultés rencontrées :

  - J'ai d'abord essayé une image de base Docker Hardened Images (`dhi.io/python:3.12-alpine-dev`) épinglée par digest. Le pull échouait avec `401 Unauthorized` alors que j'étais connecté : le digest épinglé n'existait plus dans le registre, qui répond 401 au lieu de 404 dans ce cas. Je suis revenu à `python:3.12-slim`, l'image demandée par le TP.
  - Les trois premiers runs du workflow CD ont échoué à cause d'une erreur dans le fichier workflow lui-même (« This run likely failed because of a workflow file issue »), avant tout build.
  - La version `1.0.0` a été publiée sans `APP_VERSION` (voir l'étape 4), défaut repéré en vérifiant `/health` sur l'image publiée.

## Jour 3 – Sécurité dans le pipeline (secrets, SAST, SCA)

- Inventaire des secrets (étape 1) :

  `gitleaks git -v` (v8.30.1, lancé via Docker) parcourt les 31 commits de l'historique et trouve **1 fuite** :

  | Fichier et ligne | Règle gitleaks | Vrai secret ou faux positif ? | Justification |
  |---|---|---|---|
  | `app/config.py:10` (commit `92c1d2b`) | `generic-api-key` | **Vrai secret** | `STORAGE_SECRET_ACCESS_KEY` : chaîne aléatoire de 40 caractères à forte entropie (5,13), au format d'une clé secrète d'accès au stockage (type AWS). Associée à l'identifiant de la ligne 9, elle donne un accès complet au stockage. |

  Le même fichier contient deux autres valeurs sensibles que gitleaks **ne détecte pas** :
  - `SECRET_KEY` (ligne 8) : c'est un vrai secret, la clé Flask qui signe les sessions. Mais sa valeur est une phrase lisible, d'entropie trop faible pour la règle générique, et aucune règle ne cible le nom `SECRET_KEY`.
  - `STORAGE_ACCESS_KEY_ID` (ligne 9, valeur `AKIA…` masquée ici) : un identifiant de clé, sensible car il forme une paire avec la clé secrète. **La détection dépend de la version de gitleaks.** Depuis les versions récentes (ici 8.30.1), la règle `aws-access-token` attend `AKIA` suivi de 16 caractères en base32 (`A-Z` et `2-7`). La valeur se termine par les chiffres `0` et `1`, qui sortent de cet alphabet, donc la règle ne correspond pas. La version 8.24.3, embarquée par `gitleaks-action@v2`, accepte `[A-Z0-9]{16}` et **la détecte** (voir l'étape 4).

  > Remarque : on ne recopie jamais la valeur d'un secret dans un rapport ou un ticket, même révoqué. Une première version de ce rapport citait l'identifiant en entier, et le job gitleaks de la PR l'a bloquée (voir les difficultés).

  `bandit -r app wsgi.py` remonte 5 alertes, dont deux **B105** (`hardcoded_password_string`) : `app/config.py:8` (`SECRET_KEY`) et `app/config.py:10` (`STORAGE_SECRET_ACCESS_KEY`). Les autres alertes concernent la partie B : B608 injection SQL dans `routes.py:73`, B506 `yaml.load` dans `routes.py:81`, B104 écoute sur `0.0.0.0` dans `wsgi.py`.

  **Les deux outils ne trouvent pas les mêmes choses, car ils ne cherchent pas de la même façon :**
  - **gitleaks** cherche des motifs (expressions régulières de jetons connus) et de l'entropie dans **tout l'historique Git** et dans tous les types de fichiers. Il trouve la clé aléatoire, mais rate la phrase lisible `SECRET_KEY`.
  - **bandit** analyse l'arbre syntaxique du code **Python actuel** et lève B105 quand une chaîne littérale est affectée à une variable au nom évocateur (`secret`, `password`, `token`…), quelle que soit la valeur. Il trouve donc `SECRET_KEY` malgré sa faible entropie, mais pas `STORAGE_ACCESS_KEY_ID`, dont le nom ne contient aucun de ces mots. Il ignore aussi l'historique et les fichiers non Python.

  Ces outils sont complémentaires : aucun ne trouve à lui seul les trois valeurs. Il faut donc combiner plusieurs détecteurs, en plus de la revue humaine.

- Procédure de remédiation (étape 2), si ces secrets étaient réels :

  1. **D'abord révoquer et remplacer, immédiatement.** Un secret poussé sur GitHub doit être considéré comme compromis : des robots parcourent les dépôts publics en quelques minutes. Les étapes, dans l'ordre :
     - désactiver la paire de clés de stockage et en générer une nouvelle ;
     - générer une nouvelle `SECRET_KEY`, ce qui invalide toutes les sessions signées avec l'ancienne ;
     - ranger les nouvelles valeurs dans le gestionnaire de secrets (secrets d'environnement GitHub, coffre) ;
     - redéployer.

     La PSSI (R1) impose la révocation sous 24 h. La révocation passe avant tout nettoyage du code : supprimer la ligne ne retire pas le secret des copies déjà faites.
  2. **Prévenir** le RSSI et l'équipe sécurité (déclaration d'incident), le responsable du service concerné (stockage), puis l'équipe de développement, pour qu'elle mette à jour ses environnements. Si des données personnelles ont pu être lues, le DPO doit évaluer la notification à la CNIL sous 72 h (RGPD).
  3. **Vérifier l'absence d'usage frauduleux**, sur toute la période où le secret était exposé, depuis le commit `92c1d2b` :
     - consulter les journaux d'accès du fournisseur de stockage (CloudTrail ou équivalent) : appels faits avec cet identifiant de clé, adresses IP inconnues, volumes de téléchargement anormaux, objets créés ou supprimés ;
     - consulter les journaux applicatifs pour des sessions forgées ;
     - vérifier les alertes de *secret scanning* de GitHub ;
     - vérifier qui a cloné ou forké le dépôt.
  4. **Corriger le code** (étape 3) et empêcher la récidive : gitleaks en CI et en pre-commit, *push protection* (étape 4).
  5. **Réécrire l'historique Git ?** On peut le faire avec `git filter-repo` ou BFG, mais seulement après la révocation, et ce n'est pas obligatoire.
     - *Avantages* : le secret disparaît des futurs clones, et gitleaks ne le signale plus sans qu'il faille une liste d'exceptions.
     - *Risques* :
       - tous les SHA de commits changent, donc il faut un push forcé sur `main`, ce qui oblige à lever temporairement la protection de branche ;
       - chaque membre de l'équipe doit recloner ;
       - les PR ouvertes, les tags, les releases et les références d'images `sha-xxxx` pointent vers des commits qui n'existent plus ;
       - la traçabilité exigée pour l'audit est perdue.
     - *Ce que cela ne résout pas* :
       - le secret reste dans tous les clones et forks existants, dans les caches de GitHub (les anciens commits restent accessibles par leur SHA tant que le support ne les purge pas) et dans les journaux de CI ;
       - quiconque l'a déjà copié le garde.

     **Seule la révocation neutralise le secret.** Ici, je choisis de ne pas réécrire l'historique : les secrets sont révoqués, et leurs empreintes sont listées dans `.gitleaksignore` avec la date de révocation (étape 4).

- Externalisation des secrets (étape 3) :

  - Dans `app/config.py`, les trois valeurs en dur sont remplacées par `os.environ.get("SECRET_KEY", "")`, `os.environ.get("STORAGE_ACCESS_KEY_ID", "")` et `os.environ.get("STORAGE_SECRET_ACCESS_KEY", "")`.
  - Un secret d'environnement `SECRET_KEY` est créé dans l'environnement `production` (Settings › Environments › production › Add secret). Il est lisible uniquement par les jobs qui ciblent cet environnement, donc après approbation.
  - Les jobs de déploiement en production (`cd.yml` et `rollback.yml`) le reçoivent via `env: SECRET_KEY: ${{ secrets.SECRET_KEY }}`. `scripts/deploy.sh` le transmet au conteneur avec `-e SECRET_KEY` sans valeur : Docker reprend la variable de l'environnement du job, si bien que la valeur n'apparaît ni dans la ligne de commande ni dans les journaux, où GitHub la masquerait de toute façon.
  - Les tests passent toujours (9 réussis), `ruff` ne signale rien et bandit ne lève plus d'alerte B105.

- gitleaks en CI et en pre-commit (étape 4) :

  - `.github/workflows/security.yml` contient un job `secrets` qui lance `gitleaks/gitleaks-action@v2` après un `checkout` avec `fetch-depth: 0`, c'est-à-dire avec tout l'historique. Il se déclenche sur les PR, sur les push dans `main` et à la main (`workflow_dispatch`).

  - **Le job échoue-t-il alors que les secrets ont été retirés ? Oui, sans exception déclarée.** Retirer la valeur dans un nouveau commit ne l'efface pas de l'historique : le commit `92c1d2b` contient toujours la clé, et `fetch-depth: 0` donne à gitleaks tous les commits à analyser. C'est exactement ce que fait le scan local `gitleaks git`, qui trouve encore 1 fuite après la correction de `config.py`.

    Ce comportement est voulu : quiconque clone le dépôt récupère le secret. Pour que le contrôle repasse au vert sans réécrire l'historique (voir l'étape 2), le fichier `.gitleaksignore` liste l'empreinte du secret **révoqué**, accompagnée de la date de révocation :
    ```
    # Paire de clés de stockage, app/config.py, commit 92c1d2b — révoquée le 2026-12-02
    92c1d2b93a26f7c640960a9fb887be697af3d214:app/config.py:generic-api-key:10
    92c1d2b93a26f7c640960a9fb887be697af3d214:app/config.py:aws-access-token:9
    # Même identifiant de clé (révoqué) recopié par erreur dans RAPPORT.md, commit 3ec8490 …
    3ec8490f3b309ac38c4b615dc1c1c35990d25ff4:RAPPORT.md:aws-access-token:250
    ```
    L'empreinte `aws-access-token:9` n'apparaît qu'avec gitleaks 8.24.3, la version utilisée par la CI. Avec ce fichier, le scan complet de l'historique donne `no leaks found` en 8.24.3 comme en 8.30.1. L'empreinte inclut le commit, le fichier, la règle et la ligne : seule cette occurrence est ignorée, et toute nouvelle fuite reste bloquante.

  - `.pre-commit-config.yaml` déclare le hook `gitleaks` (v8.30.1), installé avec `pre-commit install`. Le hook analyse les fichiers indexés à chaque `git commit`. Une tentative de commit d'un faux jeton `ghp_` suivi de 36 caractères est refusée : règle `github-pat`, « leaks found: 1 ».

    ![Commit refusé par le hook gitleaks](<Capture d'écran 2026-12-02 154718.png>)

    Le pre-commit arrête la fuite avant même qu'elle n'entre dans l'historique local. La CI reste le filet de sécurité, car un hook local peut être contourné (`--no-verify`) ou simplement pas installé.

  - Le secret scanning et la push protection de GitHub sont activés (Settings › Code security). GitHub analyse le dépôt avec les motifs de ses partenaires et refuse un push contenant un jeton connu, même si l'auteur n'a pas installé le hook.

    ![Secret Protection et Push protection activés](<Capture d'écran 2026-12-02 165734.png>)

- Durcissement des workflows (étape 5) :

  Les quatre workflows (`ci.yml`, `cd.yml`, `rollback.yml`, `security.yml`) ont été modifiés ainsi :
  - **`permissions: {}` au niveau du workflow**, puis les droits strictement nécessaires job par job (PSSI R7, moindre privilège) :

    | Job | Droits |
    |---|---|
    | `lint`, `test`, `secrets` | `contents: read` |
    | `image` | `contents: read`, `packages: write` (pousser sur GHCR) |
    | `deploy-recette`, `deploy-production`, `rollback` | `contents: read`, `packages: read` (tirer l'image) |
    | `release` | `contents: write` (créer la release) |

    Si une action compromise s'exécute dans un job, le `GITHUB_TOKEN` qu'elle peut voler ne permet que ce que ce job déclare.
  - **`persist-credentials: false`** sur tous les `actions/checkout`. Aucun job ne pousse dans le dépôt : il est donc inutile de laisser le jeton dans `.git/config`, où n'importe quelle étape suivante, ou un artefact, pourrait le lire.
  - **Toutes les actions épinglées par SHA de commit complet**, version en commentaire, par exemple `actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0`. Cela va au-delà du minimum demandé (checkout et setup-python) : upload-artifact, les actions Docker et gitleaks-action sont épinglées aussi. Un tag comme `v4` peut être déplacé par le mainteneur ou par un attaquant qui a compromis son dépôt, comme lors de l'attaque de `tj-actions/changed-files` en 2025. Un SHA est immuable, comme un digest d'image. Les SHA viennent des releases officielles (`gh api repos/<action>/commits/<tag>`).
  - **Aucune expression `${{ github.event… }}` dans un `run:`.** La saisie utilisateur du rollback (`inputs.version`) et les sorties de jobs passent par `env:` et sont lues comme variables shell (`"$VERSION"`, `"$IMAGE"`). Une valeur malveillante, par exemple un titre de PR contenant `"; curl … | sh`, reste alors une simple chaîne et n'est jamais injectée dans le script.

  Vérification : `actionlint` (avec shellcheck) ne remonte aucune erreur, `grep github.event .github/workflows/*.yml` ne trouve rien et aucune action n'est plus référencée par un tag `@vX`.

- Dependabot (étape 6) :

  `.github/dependabot.yml` surveille chaque semaine trois écosystèmes :
  - `pip` (`requirements*.txt`) ;
  - `github-actions` : Dependabot met à jour les SHA épinglés à l'étape 5 et leur commentaire de version, ce qui évite que l'épinglage fige des versions vulnérables ;
  - `docker` (image de base du `Dockerfile`).

  Chaque mise à jour arrive sous forme de PR, qui passe donc par la CI obligatoire et la revue avant fusion.

  Dans la minute qui suit la fusion sur `main`, Dependabot a ouvert **12 PR**, non fusionnées comme demandé :

  | Écosystème | PR |
  |---|---|
  | pip | pytest 8.3.3 → 9.2.0, flask 3.0.3 → 3.1.3, pyyaml 6.0.2 → 6.0.4, werkzeug 3.0.3 → 3.1.9, gunicorn 22.0.0 → 27.0.1, requests 2.31.0 → 2.34.2 |
  | github-actions | gitleaks-action 2.3.9 → 3.0.0, docker/login-action 3.7.0 → 4.8.0, docker/setup-buildx-action 3.12.0 → 4.4.1, docker/metadata-action 5.10.0 → 6.2.0, actions/checkout 4.4.0 → 7.0.1 |
  | docker | python 3.12-slim → 3.15-slim |

  ![PR ouvertes par Dependabot](<Capture d'écran 2026-12-02 164307.png>)

  Observations :
  - Chaque PR passe par la CI obligatoire (`lint`, `test (3.11)`, `test (3.12)`, `Secrets (gitleaks)`) : une mise à jour qui casse quelque chose est bloquée avant la fusion.
  - **La PR Flask (#27) échoue** : `pip` refuse d'installer Flask 3.1.3 avec `Werkzeug==3.0.3`, toujours épinglé dans `requirements.txt` (`ResolutionImpossible`), car Flask 3.1 exige Werkzeug 3.1 ou plus. Dependabot met à jour un paquet à la fois, alors que ces deux-là doivent évoluer ensemble. Il faut les fusionner ensemble, par exemple Werkzeug (#25) puis Flask rebasée, ou les regrouper avec la clé `groups:` de `dependabot.yml`.
  - Plusieurs PR sont des **versions majeures** : checkout v7, actions Docker v4 et v6, gitleaks-action v3, pytest 9, gunicorn 27, Python 3.15. Elles demandent de lire les notes de version, parce qu'un changement non rétrocompatible est possible. Python 3.15 est aussi en dehors de la matrice de tests (3.11 et 3.12). Pour les actions, Dependabot met bien à jour le SHA **et** le commentaire de version : l'épinglage de l'étape 5 ne fige donc pas les versions.
  - Les mises à jour de `werkzeug` et de `requests` corrigent probablement des vulnérabilités connues. On le vérifiera avec l'analyse des dépendances (SCA) de la partie suivante.

  Enfin, le premier déploiement en production après la fusion (run 46916641467) a reçu `SECRET_KEY` depuis le secret d'environnement : la valeur apparaît masquée (`SECRET_KEY: ***`) dans les journaux, et le test de fumée est passé.

- Pipeline de sécurité (étape 7) :

  `security.yml` se déclenche sur les push dans `main`, les PR vers `main`, chaque lundi à 6 h UTC (`schedule`, pour détecter les CVE publiées depuis le dernier changement de code) et à la main. Ses cinq jobs tournent **en parallèle**, sans `needs:` :

  | Job | Outil | Configuration | Bloquant ? | Droits |
  |---|---|---|---|---|
  | `secrets` | gitleaks | historique complet (`fetch-depth: 0`) | Oui | `contents: read` |
  | `sast` | Semgrep (conteneur `semgrep/semgrep` épinglé par digest) | `semgrep scan --config p/python --config p/owasp-top-ten --sarif --output semgrep.sarif`, puis `github/codeql-action/upload-sarif@v3` | Non (rapport) : sans `--error`, semgrep renvoie 0 | `contents: read`, `security-events: write` |
  | `bandit` | Bandit 1.9.4 | `bandit -r app wsgi.py --severity-level medium` | Oui | `contents: read` |
  | `sca` | pip-audit 2.10.1 + Trivy | `pip-audit -r requirements.txt`, puis `trivy-action` en `scan-type: fs`, `severity: HIGH,CRITICAL`, `ignore-unfixed: true`, `exit-code: "1"` | Oui | `contents: read` |
  | `image` | Trivy | `docker build`, scan de l'image avec les mêmes seuils, SBOM `format: cyclonedx` archivé par `upload-artifact` (`retention-days: 90`) | Oui | `contents: read` |

  Choix de mise en œuvre :
  - Les outils sont figés à une version précise : actions par SHA, image Semgrep par digest, `bandit==1.9.4`, `pip-audit==2.10.1`. Le résultat d'un contrôle ne doit pas changer parce qu'un outil a été mis à jour en silence, comme gitleaks à l'étape 4. Dependabot se charge de proposer les mises à jour.
  - Dans `sca`, Trivy s'exécute même si pip-audit a échoué (`if: success() || failure()`) : les deux avis apparaissent dans le même run.
  - Dans `image`, le SBOM est produit et archivé **même si le scan échoue**. C'est l'inventaire de ce qui a été construit, utile justement quand il y a un problème à analyser.
  - Le SARIF de Semgrep est envoyé même si l'étape précédente échoue (`if: always()`). Les résultats apparaissent dans Security › Code scanning, avec la ligne de code et l'historique de chaque alerte.
  - Le run affiche l'avertissement « CodeQL Action v3 will be deprecated in December 2026 ». Le TP demande `upload-sarif@v3`, mais il faudra passer en v4 rapidement. Dependabot (`github-actions`) le proposera.

- Contrôles obligatoires et problèmes détectés (étape 8) :

  Les checks `Secrets (gitleaks)`, `bandit`, `sca` et `image` sont ajoutés aux status checks requis du ruleset de `main`, en plus de `lint`, `test (3.11)` et `test (3.12)`. `sast` reste non bloquant, comme prévu.

  ![Status checks requis sur main](<Capture d'écran 2026-12-02 184939.png>)

  Sur le code actuel, le workflow **échoue** comme attendu, sur la PR #30 (run 46932957564) comme sur `main` après la fusion (run 46934629141) : `secrets` ✅, `sast` ✅ (non bloquant, 6 problèmes signalés), `bandit` ❌, `sca` ❌, `image` ❌.

  | Outil | Règle ou CVE | Fichier | Sévérité | Commentaire |
  |---|---|---|---|---|
  | Bandit | B608 `hardcoded_sql_expressions` | `app/routes.py:73` | Moyenne | Requête SQL construite par concaténation de `q` : **injection SQL** dans la recherche |
  | Bandit | B506 `yaml_load` | `app/routes.py:81` | Moyenne | `yaml.load(..., Loader=yaml.Loader)` sur le corps de la requête : **exécution de code arbitraire** à l'import YAML |
  | Bandit | B104 `hardcoded_bind_all_interfaces` | `wsgi.py:6` | Moyenne | Serveur de développement à l'écoute sur `0.0.0.0` (avec `debug=True` sur la même ligne) |
  | Semgrep | `tainted-sql-string` (alerte #4) | `app/routes.py:73` | Error | Même injection SQL. Semgrep suit la donnée de `request.args` jusqu'à la requête |
  | Semgrep | `avoid-pyyaml-load` (alerte #5) | `app/routes.py:81` | Error | Même désérialisation non sûre, avec une correction automatique proposée (`safe_load`) |
  | Semgrep | `avoid_app_run_with_bad_host` (alerte #6) | `wsgi.py:6` | Warning | Même écoute sur `0.0.0.0` |
  | Semgrep | `dependabot-missing-cooldown` (alertes #1 à #3) | `.github/dependabot.yml:4`, `:10` et `:16` | Warning | Pas de délai avant de proposer une version tout juste publiée, alors qu'une version malveillante est souvent retirée en quelques jours |
  | pip-audit | CVE-2026-27205 | `requirements.txt` : Flask 3.0.3 | non fournie par pip-audit | Corrigée en 3.1.3 |
  | pip-audit | CVE-2024-49766, CVE-2024-49767, CVE-2025-66221, CVE-2026-21860, CVE-2026-27199, CVE-2026-102598 | `requirements.txt` : Werkzeug 3.0.3 | non fournie | Corrigées entre 3.0.6 et 3.1.9 |
  | pip-audit | CVE-2024-56201, CVE-2024-56326, CVE-2025-27516 | `requirements.txt` : Jinja2 3.1.4 | non fournie | Corrigées en 3.1.5 et 3.1.6 (contournements du bac à sable) |
  | pip-audit | CVE-2024-35195, CVE-2024-47081, CVE-2026-25645 | `requirements.txt` : Requests 2.31.0 | non fournie | Corrigées entre 2.32.0 et 2.33.0 |
  | Trivy (image) | CVE-2026-124851 | `libzstd1` 1.5.7+dfsg-1 dans l'image de base Debian 13 | **HIGH** | Fuite d'information. Corrigée en `1.5.7+dfsg-1+deb13u1` |

  pip-audit affiche « 25 known vulnerabilities in 4 packages », mais il compte certaines vulnérabilités plusieurs fois, sous leurs différents identifiants (PYSEC, GHSA). Une fois dédoublonnées, il reste **14 CVE distinctes**.

  Les 6 alertes Semgrep apparaissent dans **Security › Code scanning**, sur la branche `main`, avec leur sévérité et la ligne concernée :

  ![Alertes Semgrep dans Code scanning](<Capture d'écran 2026-12-02 193334.png>)

  Analyse :
  - **Bandit et Semgrep trouvent les trois mêmes failles de code.** Semgrep les classe plus haut, parce qu'il suit le flux de données depuis l'entrée utilisateur (*taint analysis*), alors que Bandit se contente de repérer un motif. Semgrep voit en plus la configuration (`dependabot.yml`), puisqu'il analyse aussi le YAML et le Dockerfile.
  - **pip-audit est bloquant pour toute vulnérabilité connue, quelle que soit sa sévérité.** Trivy, avec ses seuils HIGH/CRITICAL, ne bloque sur aucune dépendance Python : les CVE de Flask, Werkzeug, Jinja2 et Requests y sont de sévérité moyenne ou basse. C'est pip-audit qui fait échouer `sca`. Il est plus strict que ce qu'exige la PSSI (R3 ne vise que les vulnérabilités hautes et critiques), mais c'est un choix assumé, parce que les correctifs existent.
  - **Le scan d'image trouve ce que l'analyse du dépôt ne peut pas voir** : une bibliothèque système de l'image de base. Le code peut être sain et l'image livrée vulnérable. D'où l'exigence R5 : analyser l'image elle-même avant de la publier.
  - Le premier envoi SARIF est resté « pending » au-delà du délai d'attente de l'action (« Timed out waiting for analysis to finish processing »). Les alertes sont apparues quelques minutes plus tard. L'action ne fait pas échouer le job dans ce cas.

- Correction du code, avec des tests écrits d'abord (étape 9) :

  Le travail est fait sur la branche `fix/securite`. Les tests de non-régression sont dans `tests/test_security.py`.

  **1. Écriture des tests, avant toute correction.** Sur l'ancien code, on obtient `8 failed, 2 passed` :

  | Test | Faille | Résultat sur l'ancien code |
  |---|---|---|
  | `test_recherche_injection_sql_ne_renvoie_rien` : `?q=' OR '1'='1` doit renvoyer `[]` | Injection SQL | ❌ renvoie **toutes** les tâches (la requête devient `LIKE '%' OR '1'='1%'`) |
  | `test_recherche_caracteres_joker_traites_litteralement` : `?q=%` ne doit rien renvoyer | Injection SQL (joker `LIKE`) | ❌ renvoie toutes les tâches |
  | `test_import_yaml_objet_python_refuse` : `!!python/object/apply:os.system [...]` → 400, et un espion vérifie que `os.system` **n'est pas appelé** | Désérialisation YAML | ❌ `201` : le document est accepté et la commande exécutée |
  | `test_import_yaml_mal_forme_refuse` : YAML invalide → 400 | Robustesse de l'import | ❌ exception `yaml.parser.ParserError`, donc erreur 500 |
  | `test_serveur_dev_sans_debug` : exécute `wsgi.py` comme script, avec `Flask.run` intercepté | `debug=True` | ❌ `{'debug': True, 'host': '0.0.0.0', 'port': 8000}` |
  | `test_serveur_dev_pas_sur_toutes_les_interfaces` | Écoute sur `0.0.0.0` | ❌ `host='0.0.0.0'` |
  | `test_serveur_dev_ignore_flask_debug[1]` et `[true]` : même avec `FLASK_DEBUG` exporté | `debug=True` | ❌ |
  | `test_recherche_normale_fonctionne_toujours`, `test_import_yaml_valide_fonctionne_toujours` | Comportement nominal | ✅ ils protègent la fonctionnalité pendant la correction |

  **2. Corrections :**
  - **Recherche** (`app/routes.py`) : la requête est paramétrée, `WHERE title LIKE ? ESCAPE '\'`. `q` est transmis comme une donnée, jamais concaténé au SQL. Les caractères `%` et `_` sont échappés pour être cherchés littéralement.
  - **Import YAML** : `yaml.safe_load` remplace `yaml.load(..., Loader=yaml.Loader)`. Il ne construit que des types simples et rejette les balises `!!python/...`. Un document invalide ou qui n'est pas une liste renvoie 400 au lieu d'une erreur 500.
  - **`wsgi.py`** : `app.run(host="127.0.0.1", port=8000, debug=False)`. Ce point d'entrée ne sert qu'au développement local. En conteneur, gunicorn sert l'application et l'écoute sur `0.0.0.0` est alors voulue (Dockerfile).
  - **`dependabot.yml`** : ajout de `cooldown: default-days: 7` sur les trois écosystèmes. C'est l'alerte Semgrep non bloquante : on laisse une semaine avant de proposer une version tout juste publiée, le temps qu'une éventuelle version piégée soit retirée.

  **3. Après correction :** `19 passed` (10 tests de sécurité et 9 tests existants), `ruff` ne signale rien, `bandit --severity-level medium` sort avec le code 0 et Semgrep trouve **0 problème**. Une vérification de bout en bout sur l'image construite confirme le résultat : l'injection SQL renvoie `[]`, la recherche `secr` trouve la tâche, et le YAML malveillant reçoit un `400 Document YAML invalide`.

  **4. Preuve dans le pipeline (PR #31).** Les tests ont été poussés seuls dans un premier commit (`da044ea`). La CI a échoué avec `8 failed, 11 passed` (run 47064153733), et `bandit`, `sca` et `image` étaient eux aussi en échec : la fusion était bloquée par les checks requis.

  ![PR bloquée : tests de non-régression rouges avant correction](<Capture d'écran 2026-12-03 091126.png>)

  Le commit de correction (`299ca6e`) a fait passer les 7 checks requis au vert (run CI 47064383443), ainsi que `sast`. Après la fusion, les 6 alertes Semgrep de Security › Code scanning sont passées automatiquement à l'état **fixed**. Les PR Dependabot devenues inutiles (Flask, Werkzeug, Requests, PyYAML, gunicorn) ont été fermées par Dependabot. Restent ouvertes celles qui ne sont pas couvertes par ce travail : pytest et les actions.

  Le test YAML ne se contente pas de vérifier le code HTTP. Il remplace `os.system` par un espion et vérifie qu'il n'est jamais appelé : on teste ainsi l'absence d'exécution de code, qui est le vrai risque, et pas seulement la réponse.

- Mise à jour des dépendances (étape 10) :

  | Paquet | Avant | Après | CVE corrigées |
  |---|---|---|---|
  | Flask | 3.0.3 | 3.1.3 | CVE-2026-27205 |
  | Werkzeug | 3.0.3 | 3.1.9 | 6 CVE (dont CVE-2024-49766 et CVE-2024-49767) |
  | Jinja2 | 3.1.4 | 3.1.6 | CVE-2024-56201, CVE-2024-56326, CVE-2025-27516 |
  | Requests | 2.31.0 | 2.34.2 | CVE-2024-35195, CVE-2024-47081, CVE-2026-25645 |
  | PyYAML | 6.0.2 | 6.0.4 | — (version proposée par Dependabot) |
  | gunicorn | 22.0.0 | 27.0.1 | — (version proposée par Dependabot) |

  Les versions sont celles des PR Dependabot. Flask et Werkzeug sont mis à jour **ensemble**, ce qui règle le conflit qui faisait échouer la PR Dependabot #27 seule. gunicorn change de version majeure (22 → 27). J'ai donc vérifié que le conteneur démarre et répond (`Starting gunicorn 27.0.1`, `/health` 200, toujours sous l'uid 10001).

  Vérifications :
  - les 19 tests passent ;
  - `pip-audit -r requirements.txt` affiche **No known vulnerabilities found** ;
  - Trivy en mode `fs` sort avec le code 0.

  **Image** : la CVE-2026-124851 (`libzstd1`) n'est pas encore corrigée dans l'image officielle `python:3.12-slim` du jour, qui contient toujours `1.5.7+dfsg-1`. Le Dockerfile ajoute donc `apt-get update && apt-get upgrade -y` dans l'étape finale, pour appliquer les correctifs de sécurité Debian publiés après l'image de base. Le Trivy sur la nouvelle image donne **0 vulnérabilité HIGH ou CRITICAL**, avec le code de sortie 0.

  Contrepartie de ce choix : le build n'est plus parfaitement reproductible, puisque le contenu dépend du jour du build. Il faudra revenir à une image de base sans `upgrade` quand l'image officielle intégrera le correctif. Dependabot (`docker`) et le scan hebdomadaire le signaleront.

- Exception documentée (étape 11) :

  Après les étapes 9 et 10, aucune vulnérabilité HIGH ou CRITICAL ne reste sans correctif. `.trivyignore` contient donc une exception **fictive**, au format exigé par la PSSI (R8) :
  ```
  # Identifiant   : CVE-2099-00001 (fictive)
  # Composant     : libexemple1 1.2.3-1 (paquet système Debian de l'image de base)
  # Justification : aucun correctif publié ; fonction vulnérable jamais appelée par VinciTasks ;
  #                 risque compensé par l'exécution non root et le scan hebdomadaire
  # Validé par    : RSSI VinciTasks (fictif), ticket SEC-0042
  # Date          : 2026-12-03
  # Expiration    : 2027-01-02 (30 jours)
  CVE-2099-00001 exp:2027-01-02
  ```
  Le suffixe `exp:` est compris par Trivy : à la date d'expiration, l'alerte **réapparaît d'elle-même** et refait échouer le pipeline. La limite des 30 jours est donc appliquée techniquement, sans dépendre de la mémoire de quelqu'un. Trivy lit bien le fichier (« Found an ignore file »).

- Matrice de conformité PSSI (étape 12) :

  | Règle | Contrôle automatisé | Où dans le pipeline | Preuve produite | Limite ou risque résiduel |
  |---|---|---|---|---|
  | **R1** Aucun secret dans le code ni l'historique ; révocation sous 24 h | gitleaks sur l'historique complet, hook pre-commit gitleaks, *secret scanning* et *push protection* GitHub | `security.yml` › `secrets` (check requis), poste du développeur, plateforme GitHub | Run et SARIF gitleaks (artefact), refus du commit ou du push, alertes Secret scanning, `.gitleaksignore` daté | La détection repose sur des motifs : une phrase peu aléatoire (`SECRET_KEY`) n'a pas été vue, et les résultats varient selon la version (étape 4). Le hook local se contourne (`--no-verify`, encodage UTF-16). **La révocation sous 24 h n'est pas automatisée** : c'est la procédure de l'étape 2. Proposition : une alerte Secret scanning crée un ticket d'incident avec un délai de traitement. |
  | **R2** Revue par une personne distincte de l'auteur ; approbation tracée avant déploiement | Ruleset : PR obligatoire avec checks requis. Environnement `production` : approbation obligatoire | Ruleset `main`, environnement `production` (`cd.yml`, `rollback.yml`) | Historique des PR et des approbations de déploiement (« Review deployments ») | **Partiellement couverte.** L'approbation est bien tracée, mais je suis seul sur le dépôt : 0 relecture requise et *Prevent self-review* désactivé. L'auteur approuve donc son propre déploiement. Proposition : imposer au moins 1 relecture, un `CODEOWNERS` et *Prevent self-review* dès qu'une deuxième personne rejoint l'équipe. |
  | **R3** Aucune vulnérabilité haute ou critique corrigeable dans un composant livré | pip-audit (toute sévérité), Trivy fs et image (HIGH/CRITICAL avec correctif) | `security.yml` › `sca` et `image` (checks requis), et chaque lundi | Logs pip-audit et Trivy, run en échec qui bloque la PR | Une CVE publiée **après** la fusion ne bloque rien de façon rétroactive : le scan du lundi la signale, mais l'image en production reste en place. `ignore-unfixed` laisse passer les vulnérabilités sans correctif, ce qui est conforme à la lettre de R3. Le CD publie au push sur `main` sans attendre `security.yml`. Proposition : faire dépendre le CD du résultat des scans (`workflow_run` ou un job de scan dans `cd.yml`). |
  | **R4** Analyse de sécurité du code à chaque modification ; sévérité moyenne ou plus bloquante | Bandit `--severity-level medium` (bloquant), Semgrep `p/python` et `p/owasp-top-ten` (rapport) | `security.yml` › `bandit` (check requis) et `sast` | Logs Bandit, alertes dans Security › Code scanning (SARIF) | Les alertes moyennes **de Semgrep** ne bloquent pas, à la demande du TP. Seul Bandit applique strictement R4, et Bandit voit moins de choses (il ignore la configuration et ne suit pas le flux des données). Proposition : `semgrep --error --severity ERROR --severity WARNING` en bloquant, une fois les faux positifs triés. |
  | **R5** Image de base minimale et maintenue, sans root, analysée avant publication | Trivy sur l'image construite. Dockerfile : `python:3.12-slim`, multi-stage, `USER appuser` (uid 10001) | `security.yml` › `image` (check requis), `Dockerfile` | Logs Trivy, `docker exec … id` → `uid=10001` (jour 2) | Le scan porte sur une image **reconstruite** dans `security.yml`, pas sur l'image exacte publiée par `cd.yml`, même si la source est identique. Aucun contrôle automatique ne vérifie l'absence de root. `apt-get upgrade` rend le build moins reproductible. Proposition : scanner l'image publiée par son digest dans `cd.yml` avant de la déployer en recette, et ajouter un test sur `docker inspect --format '{{.Config.User}}'`. |
  | **R6** SBOM produit et conservé pour chaque version livrée | Trivy `format: cyclonedx` | `security.yml` › `image`, à chaque push et à chaque PR | Artefact `sbom-<sha>` (CycloneDX JSON), conservé 90 jours | Le SBOM est lié au **commit**, pas à la release ni au digest publié, et il **disparaît au bout de 90 jours**, alors qu'une version livrée peut rester en production bien plus longtemps. Proposition : générer le SBOM dans `cd.yml`, l'attacher à la release GitHub (conservée sans limite) et l'attester sur l'image (`actions/attest-sbom`). |
  | **R7** Moindre privilège des pipelines ; secrets dans un gestionnaire dédié | `permissions: {}` puis droits par job, `persist-credentials: false`, actions épinglées par SHA, secrets d'environnement GitHub | Les quatre workflows, environnement `production` | Fichiers de workflow (revus en PR), `actionlint`, valeurs masquées `***` dans les logs | Les secrets d'environnement GitHub sont un gestionnaire **de la plateforme CI**, pas un coffre dédié (pas de rotation automatique, pas de jetons à durée de vie courte). Aucun contrôle automatique n'empêche d'élargir `permissions:` dans une PR. Proposition : un coffre (Vault ou cloud) accessible via OIDC, et une règle Semgrep ou actionlint qui refuse `permissions: write-all`. |
  | **R8** Dérogation justifiée, validée par le RSSI, 30 jours maximum | Expiration `exp:` dans `.trivyignore`. Empreintes datées dans `.gitleaksignore` | `.trivyignore` (lu par Trivy dans `sca` et `image`), `.gitleaksignore` | Fichiers versionnés et commentés, alerte qui revient d'elle-même à l'expiration | La **validation par le RSSI n'est pas contrôlée** : n'importe qui peut modifier ces fichiers dans une PR. `.gitleaksignore` n'a pas d'expiration, ce qui est acceptable pour un secret déjà révoqué. Proposition : un `CODEOWNERS` qui impose la revue du RSSI sur `.trivyignore` et `.gitleaksignore`. |
  | **R9** Tests de sécurité dynamiques en recette avant la production | **Non couverte** | — | — | Aucun DAST : seul le test de fumée tourne en recette. Proposition : un scan OWASP ZAP *baseline* (ou *API scan*) contre l'application en recette dans `cd.yml`, entre `deploy-recette` et `deploy-production`, bloquant sur les alertes hautes. C'est l'objet du jour 4. |
  | **R10** Logs des pipelines et preuves conservés au moins 90 jours | Durée de conservation GitHub : 90 jours pour les logs, `retention-days: 90` pour le SBOM | Réglages du dépôt, `upload-artifact` | Runs, artefacts, alertes Code scanning et Secret scanning, historique des PR | **90 jours tout juste** : la règle est respectée sans aucune marge, et un dépôt public ne peut pas dépasser 90 jours. Logs et artefacts disparaissent ensuite automatiquement. Proposition : exporter chaque jour les logs et les preuves vers un stockage externe immuable (bucket avec verrouillage des objets), et attacher le SBOM et les rapports aux releases. |

- Difficultés rencontrées (jour 3) :

  - Premier essai du hook pre-commit : le commit du faux jeton **est passé** (« Detect hardcoded secrets… Passed »). Sous Windows PowerShell 5.1, `echo '…' > fichier` écrit en **UTF-16**. Git a traité le fichier comme binaire (`Bin 0 -> 120 bytes`), et gitleaks n'a pas reconnu le motif `ghp_…` dans ce texte encodé. Le commit local a été annulé (il n'avait pas été poussé) et le test refait avec `Set-Content -Encoding ascii` : cette fois, refus. Leçon : un contrôle local se contourne, même involontairement. Le scan gitleaks en CI et la push protection de GitHub restent indispensables.

    ![Commit du jeton en UTF-16 non détecté](<Capture d'écran 2026-12-02 154259.png>)

  - Le premier passage du job `Secrets (gitleaks)` sur la PR a échoué avec `aws-access-token` dans `RAPPORT.md` ligne 250. J'avais recopié l'identifiant de clé `AKIA…` dans le rapport pour expliquer pourquoi gitleaks ne le détectait pas… Or la CI utilise gitleaks 8.24.3, via `gitleaks-action@v2`, dont la règle AWS est plus large que celle de la 8.30.1 installée en local : elle détectait donc la valeur, dans le rapport comme dans l'historique de `config.py`. Corrections :
    - valeur masquée dans le rapport ;
    - les deux empreintes ajoutées à `.gitleaksignore` (secret déjà révoqué) ;
    - vérification locale avec les deux versions.

    Leçons : un document peut fuiter un secret autant que le code, et l'outil local doit être à la même version que celui de la CI, sinon les résultats divergent.

## Jour 4 – DAST, non-régression, performance du pipeline

### Étape 1 – DAST avec OWASP ZAP

**Intégration** (`.github/workflows/dast.yml`) :

- **Déclenchement :** le workflow démarre après le workflow CD (`workflow_run`, `types: [completed]`) ou à la main (`workflow_dispatch`).
- **Condition :** le job ne tourne que si le CD a réussi après un push sur `main` ou un tag. C'est l'application de la PSSI R9 : un test dynamique sur la version déployée en recette avant la mise en production.
- **Recette simulée :** comme au jour 2, le job construit l'image et la démarre sur le runner (port 8000). Il attend `/health`, puis crée une tâche de test pour que `/tasks` renvoie des données.
- **Scan :** `zap-baseline.py` cible `http://localhost:8000/tasks` avec les règles de `zap-rules.tsv` et l'option `-I`. Avec `-I`, seuls les FAIL bloquent, les WARN n'échouent pas le job.
- **Archivage :** `zap-rapport.html` et `zap-rapport.json` sont archivés en artefact `zap-rapport-<sha>` (30 jours), même en cas d'échec (`if: always()`).
- **Durcissement, comme au jour 3 :**
  - `permissions: {}`, puis `contents: read` seulement ;
  - `persist-credentials: false` et actions épinglées par SHA ;
  - image ZAP épinglée par digest (ZAP 2.17.1) ;
  - `timeout-minutes: 15`.

**Alerte de sécurité sur le workflow lui-même :** sur la PR #35, Semgrep (pipeline du jour 3) a signalé `workflow-run-target-code-checkout`.

- **Le problème :** la première version extrayait `github.event.workflow_run.head_sha`. Or un job `workflow_run` s'exécute dans le contexte privilégié du dépôt (secrets, jeton). Extraire puis construire le code désigné par l'événement déclencheur ouvre la porte à une « pwn request », si ce code venait un jour d'une source externe (PR d'un fork).
- **Le risque réel restait faible :** le CD ne se déclenche que sur `main` et les tags, et le job n'a aucun secret. Mais cette protection dépendait d'un autre fichier.
- **Correction :** le checkout extrait la branche par défaut et la condition exige `workflow_run.event == 'push'`. J'ai vérifié en relançant Semgrep avec la même image que la CI : l'alerte apparaît sur l'ancienne version et plus sur la nouvelle.
- **Leçon :** le SAST protège aussi le pipeline, pas seulement l'application.

**Premier scan** (run [47088148366](https://github.com/LeBaptouBaptiste/VinciTasks-cicd/actions/runs/47088148366), commit `008ce28`) : **échec**, 63 règles PASS, 1 FAIL, 3 WARN, 1 IGNORE.

![Run DAST en échec sur la règle 10021](<Capture d'écran 2026-12-03 120347.png>)

ZAP a aussi exploré `/`, `/robots.txt` et `/sitemap.xml`. Ce sont des pages 404 que Flask renvoie **en HTML** : les en-têtes visant le navigateur (CSP) y comptent donc aussi.

| Règle | Alerte (risque ZAP) | URL | Décision | Justification (PSSI) |
|---|---|---|---|---|
| 10021 | X-Content-Type-Options Header Missing (Low) | `/tasks` | **FAIL** | Sans `nosniff`, un navigateur peut interpréter une réponse JSON contenant des données utilisateur comme du HTML ou du script (XSS par MIME sniffing). Correction triviale et sans effet de bord : aucune raison de tolérer l'écart en production (R9). |
| 10038 | CSP Header Not Set (Medium) | `/`, `/robots.txt`, `/sitemap.xml` | **WARN → FAIL** | C'est le risque le plus élevé du rapport, et les pages d'erreur sont du HTML. Une API qui ne sert aucun contenu actif peut imposer `default-src 'none'`. La règle passe en FAIL une fois corrigée : toute régression bloquera le pipeline. |
| 10063 | Permissions Policy Header Not Set (Low) | `/`, `/robots.txt`, `/sitemap.xml` | **WARN** | Limite l'accès aux API du navigateur (caméra, géolocalisation…). VinciTasks n'est pas consommée comme page web : risque faible, laissé visible dans le rapport sans bloquer. |
| 90004 | Cross-Origin-Resource-Policy Missing (Low) | `/tasks` | **WARN** | Défense en profondeur contre les fuites inter-origines (type Spectre). Risque faible pour une API JSON : suivi, non bloquant. |
| 10049 | Storable and Cacheable Content (Informational) | toutes | **IGNORE** | Alerte informative, pas une vulnérabilité. Le vrai risque (données de tâches gardées par un cache partagé) est traité par `Cache-Control: no-store` (étape 2), vérifié par un test unitaire, plus fiable qu'une alerte ZAP. |

Règle générale retenue :

- **FAIL :** ce que la PSSI interdit en production et qui se corrige sans risque.
- **WARN :** les durcissements de faible risque, visibles dans le rapport.
- **IGNORE :** l'informatif, à condition qu'un autre contrôle couvre le risque.

### Étape 2 – Corriger et protéger (en-têtes de sécurité)

**Démarche TDD**, comme au jour 3.

1. **Test d'abord.** `tests/test_en_tetes.py` vérifie 5 en-têtes sur 7 requêtes : `/health`, `/tasks` en GET et POST, une tâche introuvable (404 de l'API), `/` et `/robots.txt` (404 HTML de Flask, les pages que ZAP a scannées) et une création invalide (400). Il couvre ainsi succès, erreurs applicatives et erreurs du framework. Sur le code de départ : **35 échecs sur 35** (7 requêtes × 5 en-têtes).
2. **Correction ensuite.** Une fonction `@app.after_request` dans `app/__init__.py` ajoute les en-têtes à **toutes** les réponses, y compris les 404 et 405 générées par Flask :

| En-tête | Valeur | Alerte ZAP |
|---|---|---|
| `X-Content-Type-Options` | `nosniff` | 10021 |
| `Content-Security-Policy` | `default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'` | 10038, 10055 |
| `Cache-Control` | `no-store` | 10049 (données de tâches jamais gardées en cache) |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | 10063 |
| `Cross-Origin-Resource-Policy` | `same-origin` | 90004 |

Les WARN 10063 et 90004 ont aussi été corrigées : deux lignes de plus suffisaient pour supprimer le bruit du rapport.

3. **Résultat :** 57 tests au vert, dont les 35 nouveaux.

**Scan local avant la PR**, même image ZAP épinglée, application démarrée sur un réseau Docker dédié :

- **Premier passage :** 0 FAIL, mais une nouvelle alerte WARN 10055 « CSP: Failure to Define Directive with No Fallback ». Les directives `frame-ancestors`, `base-uri` et `form-action` n'héritent pas de `default-src` : une CSP limitée à `default-src 'none'` laisse donc ces trois portes ouvertes.
- **Correction :** CSP complétée et test mis à jour. La règle 10055 a été ajoutée en **FAIL** dans `zap-rules.tsv`.
- **Second passage :** **0 FAIL, 0 WARN**, 67 règles PASS. Seule reste l'alerte 10049, ignorée et justifiée à l'étape 1.

**Scan relancé après fusion** (PR #36, run [47091416764](https://github.com/LeBaptouBaptiste/VinciTasks-cicd/actions/runs/47091416764), commit `40d1511`).

- Le run se déclenche automatiquement après le CD (recette puis production approuvée).
- **Résultat : succès en 1 min 21 s**, avec **0 FAIL, 0 WARN, 67 règles PASS**. Seule reste l'alerte 10049, ignorée et justifiée.
- Le rapport est archivé dans l'artefact `zap-rapport-40d1511…`.

![Run DAST au vert après correction](<Capture d'écran 2026-12-03 120115.png>)

**Le test de non-régression du DAST** est `tests/test_en_tetes.py`.

- **Il est exécuté par la CI** (jobs `test (3.11)` et `test (3.12)`, obligatoires pour fusionner).
- **Il détecte la suppression d'un en-tête dès la PR,** en quelques secondes. Sans lui, il faudrait attendre le scan ZAP après le déploiement en recette.
- **ZAP reste le contrôle de bout en bout :** il voit la réponse réelle du serveur, après gunicorn et un éventuel proxy.

### Étape 3 – IAST pédagogique

- Comment `tests/test_iast.py` détecte une injection :
  - **Puits instrumenté** : `monkeypatch` remplace `routes.get_db` par une `SondeConnexion` qui intercepte chaque appel à `execute()` avant de le transmettre à SQLite.
  - **Marqueur** : les tests fonctionnels envoient la valeur `ZZTAINTZZ` dans le corps JSON, la chaîne de requête et le YAML importé.
  - **Flux** : si le marqueur apparaît dans le **texte SQL** lui-même, l'entrée a traversé la route jusqu'à la base sans paramétrage, et la sonde lève une alerte. Dans les paramètres liés (`?`), le marqueur reste une valeur et n'est pas signalé.
  - C'est de l'IAST : la sonde observe l'application **pendant son exécution réelle**, au lieu de lire le code (SAST) ou d'attaquer de l'extérieur (DAST).

- Preuve d'échec sur le code de départ (commit `92c1d2b`, `git switch --detach 92c1d2b` puis copie du test) : la recherche concatène la saisie dans le SQL, et la sonde la voit.
  ```
  tests/test_iast.py::...[post-/tasks-corps0] PASSED
  tests/test_iast.py::...[get-/tasks/search?q=ZZTAINTZZ-None] FAILED
  tests/test_iast.py::...[post-/tasks/import-- ZZTAINTZZ\n] PASSED

  E       AssertionError: Entrée non paramétrée détectée dans : ["SELECT * FROM tasks WHERE title LIKE '%ZZTAINTZZ%'"]
  ======================== 1 failed, 2 passed in 0.66s ========================
  ```

- Preuve de succès sur le code corrigé du jour 3 (`main`, requête paramétrée `LIKE ?`) :

  ![Test IAST au vert sur le code corrigé](<Capture d'écran 2026-12-03 iast-succes.png>)

- Failles de VinciTasks que ce test **ne peut pas** détecter :
  - **Désérialisation YAML dangereuse** (`yaml.load(..., Loader=yaml.Loader)` dans le code de départ). Sur ce code, le cas `/tasks/import` **passe** alors que la faille est présente. La sonde ne surveille qu'un seul puits, `execute()`, et pas `yaml.load`, `eval` ou `subprocess`.
  - **Secrets dans le code et configuration dangereuse** (`SECRET_KEY` en dur, serveur de développement, mode debug). Ce sont des valeurs statiques, pas un flux de données entrant : aucun marqueur ne peut les traverser.
  - **En-têtes de sécurité absents** et autres problèmes de la réponse HTTP. Le test regarde ce que l'application envoie à la base, pas ce qu'elle renvoie au client : c'est le rôle du DAST (étapes 1 et 2).
  - **Contrôle d'accès** : l'API n'a pas d'authentification, et n'importe qui peut lire ou terminer n'importe quelle tâche. Ce n'est pas une donnée qui atteint un puits, c'est une vérification qui manque : rien à intercepter.
  - **Dépendances et image vulnérables** (CVE de Flask, Werkzeug, PyYAML, image de base). Elles relèvent de la SCA (pip-audit, Trivy).
  - **Routes ou chemins non exercés**. L'IAST ne voit que le code exécuté par les tests : une nouvelle route vulnérable, absente de la liste `parametrize`, passerait inaperçue. Il en va de même pour une saisie transformée avant d'arriver au SQL (encodée, tronquée…), car le marqueur n'y apparaîtrait plus tel quel.

### Étape 4 – Performance du pipeline

**Mesure avant** : dernières exécutions réussies du 3 décembre, avant la PR #40. Pour le CD, je compte la durée des jobs sans l'attente de l'approbation de production.

| Workflow | Durée avant | Étape la plus longue |
|---|---|---|
| CI | 26 s (25 à 35 s) | `test` ~12 s (lint 6 s puis tests) |
| Sécurité | ~42 s (39 à 49 s) | job `image` 45 s, dont `docker build` 17 s |
| CD | ~1 min 4 s de jobs (image 29 à 38 s, recette 13 s, production 13 s) | construction et publication de l'image |
| DAST | 81 s | scan ZAP 48 s (dont le téléchargement de l'image ZAP), `docker build` 14 s |

**Constat principal :** le pipeline n'est pas lent par ses jobs, mais parce qu'il tourne **pour rien**.

- Avant la PR #40, chaque fusion sur `main` déclenchait toute la chaîne, même pour une simple modification du rapport :
  - CI et Sécurité ;
  - CD : build, push, recette, puis **demande d'approbation de production** ;
  - DAST.
- Le 3 décembre, au moins **5 exécutions du CD** sont restées en attente d'approbation pour des PR de documentation, et il a fallu les annuler à la main.

`concurrency` était déjà en place sur la CI et la Sécurité (jour 3), il n'est donc pas compté ici.

**Optimisations appliquées** (PR #40)

1. **`paths-ignore` sur `push`** (`**.md`, `**.png`, `docs/**`), dans CI, Sécurité et CD.
   - Un commit de documentation ne déclenche plus ni build, ni déploiement, ni approbation, ni DAST, puisque le DAST suit le CD.
   - Le filtre n'est **volontairement pas** appliqué à `pull_request` : les 7 checks sont obligatoires dans le ruleset. Une PR qui ne touche que la documentation n'obtiendrait jamais ses checks et resterait bloquée en « Expected ».
   - GitHub n'applique pas les filtres de chemins aux tags : une release part toujours.
   - Si un commit mélange code et documentation, tout le pipeline tourne.
2. **Cache des couches Docker** (`cache-from` / `cache-to: type=gha`) dans le job `image` de la Sécurité et dans le DAST, comme dans le CD depuis le jour 2.
   - Chaque workflow a son propre `scope`.
   - **Le scan planifié du lundi construit sans cache** (`no-cache`). Sinon il réutiliserait une couche `apt-get upgrade` ancienne et ne verrait pas les nouveaux correctifs Debian, ce qui est précisément son rôle.
3. **`timeout-minutes` sur chaque job** : 5 à 15 min, au lieu de 6 h par défaut, rollback compris.
   - Aucun gain de vitesse en fonctionnement normal.
   - Un job bloqué (registre injoignable, conteneur qui ne démarre pas) échoue vite au lieu d'occuper un runner pendant 6 h.
   - En production, le délai ne court qu'après l'approbation.

**Mesure après** : runs 47107196217 (Sécurité) et 47107202515 (DAST), lancés à la main sur `main` une fois le cache rempli.

- **Pourquoi lancer à la main :** le cache d'une PR n'est lisible que par cette PR.
- **Pourquoi un deuxième run :** le premier run du DAST avec cache (47104254066) devait remplir le cache. Il a duré 17 s pour la construction, plus lent qu'avant à cause de l'export du cache.

| Workflow | Durée avant | Optimisation | Durée après |
|---|---|---|---|
| CI | 26 s | `paths-ignore` (push), `timeout-minutes` | 30 s sur un commit de code (inchangé, écart de runner) ; **aucune exécution** sur un commit de documentation |
| Sécurité | ~42 s (`docker build` 17 s) | cache des couches `type=gha`, `paths-ignore` (push), `timeout-minutes` | 46 s ; **`docker build` 5 s** (−70 %) ; aucune exécution sur un commit de documentation |
| CD | ~1 min 4 s de jobs + approbation manuelle | `paths-ignore` (push), `timeout-minutes` | 1 min 4 s sur un commit de code ; **aucune exécution ni approbation** sur un commit de documentation |
| DAST | 81 s (`docker build` 14 s) | cache des couches `type=gha`, `timeout-minutes` | 86 s ; **construction 6 s** (−57 %) ; aucune exécution sur un commit de documentation, puisque le CD ne tourne pas |

**Analyse honnête :**

- **Le cache Docker est réel mais limité.** Il fait gagner 8 à 12 s de construction par workflow. La durée totale ne baisse presque pas, pour deux raisons :
  - les jobs tournent en parallèle et le plus long fixe la durée (Semgrep 36 s, qui démarre un conteneur) ;
  - la durée d'un même job varie de ±10 s d'un runner à l'autre (bandit 8 s puis 21 s).
- **L'optimisation qui compte est `paths-ignore`.** Pour une fusion de documentation, on passe d'environ 4 min de runner (CI 26 s + Sécurité 42 s + CD 64 s + DAST 81 s) et d'une intervention humaine (l'approbation) à **zéro**.
- **Prochaines étapes :**
  - **Mettre en cache l'image ZAP.** Son téléchargement (~1,5 Go) occupe l'essentiel des ~50 s du scan.
  - **Déplacer les couches `apt-get upgrade` et `useradd` avant les `COPY` dans le `Dockerfile`.** Elles seraient alors mises en cache entre deux commits de code. Il faut garder le `no-cache` planifié pour ne pas figer des paquets vulnérables.

### Étape 5 – Indicateurs DORA et SLO

**Script fourni**, lancé le 03/12/2026 (`python scripts/dora.py --jours 7`) :

```
=== Indicateurs DORA sur 7 jours ===
Fréquence de déploiement : 10, soit 1.43 par jour
Délai de mise en production : médiane 4.25 min
Taux d'échec des changements : 50 % (1 rollback(s))
Temps de restauration (rollback) : médiane 0.7 min

=== Performance de la CI (76 exécutions) ===
Durée médiane : 0.5 min, p95 : 0.7 min
Taux de succès : 76 %
SLO 95 % des CI < 10 min : respecté
```

**Hypothèses du script fourni et limites**

| Indicateur | Ce que le script compte | Problème |
|---|---|---|
| Déploiement | Un run `cd.yml` réussi | Un run réussi n'est pas forcément un déploiement en production, et `cd.yml` part sur `main` et sur les tags : un même commit peut compter deux fois. Résultat : 10 au lieu de 8 déploiements réels. |
| Échec de changement | Un run `cd.yml` en échec, plus chaque rollback | Les 8 runs en échec se répartissent en 4 approbations de production refusées et 4 échecs en build ou en recette. Aucun n'a touché la production : c'est le contrôle qui a fonctionné. Le seul vrai échec est la version annulée par le rollback. Les rollbacks s'ajoutent au numérateur sans figurer au dénominateur, et un hotfix sans rollback n'est pas vu. |
| Délai | Date du commiter du `headSha` → fin du run CD | La date du commiter change à chaque rebase. Sur un merge, c'est l'heure de fusion : le temps de revue disparaît. |
| Restauration | Durée du workflow `rollback.yml` | 42 s de machine. La version fautive est pourtant restée en ligne 2,6 h : la détection et la décision ne sont pas comptées. |
| CI, SLO | `updatedAt - createdAt` | Inclut l'attente d'un runner, et un re-run allonge la durée. Le seuil de 10 min est 20 fois la médiane : il ne détecterait aucune dégradation réaliste. |

**Script revu** (`scripts/dora.py`, même commande, option `--json` pour l'archivage) :

- déploiement = déploiement réussi sur l'environnement GitHub `production` (API Deployments), une fois par commit ;
- changement en échec = déploiement en production en échec ou annulé par un rollback ; les approbations refusées (`waiting` → `failure` sans démarrage) et les échecs avant production sont comptés à part ;
- délai = premier commit de la PR → mise en production, découpé en revue, livraison et attente d'approbation ;
- restauration = mise en ligne de la version fautive → fin du déploiement qui rétablit le service ;
- CI = durée de la dernière tentative sans la file d'attente, SLO avec budget d'erreur, niveau DORA de chaque indicateur (repères State of DevOps 2023), durée de chaque workflow.

```
Période : 2026-11-26T11:06+00:00 -> 2026-12-03T11:06+00:00 (7 jours)

INDICATEURS DORA                                  niveau
Fréquence de déploiement              1.14/jour   élite    8 déploiement(s) en production
Délai de mise en production             9.0 min   élite    médiane, p90 59.6 min
  revue (1er commit -> fusion)          3.8 min
  livraison (fusion -> prod)            3.4 min
  dont attente d'approbation            2.1 min
Taux d'échec des changements               12 %   moyen    1/8 changement(s), 1 rollback(s)
Temps de restauration                     2.6 h   élevé    médiane, job de rollback seul 42 s

CD
Exécutions                                   19
Échecs interceptés avant prod                 4   build ou recette en échec, production intacte
Approbations refusées                         4   production non modifiée

CI
Exécutions                                   76   1 relancée(s)
Taux de succès                             84 %
Durée                                      29 s   médiane, p95 44 s
SLO 95 % des CI < 10 min               respecté   0 run(s) hors seuil, budget 3

DURÉE PAR WORKFLOW                    runs   succès   médiane       p95
CD                                      19     58 %   2.7 min    16.4 h
CI                                      76     84 %      29 s      44 s
DAST                                     2     50 %   1.3 min   1.4 min
Rollback production                      1    100 %      42 s      42 s
Sécurité                                43     79 %      40 s   3.5 min
Durée de la dernière tentative ; le CD inclut l'attente d'approbation.
```

| Indicateur | Script fourni | Script revu |
|---|---|---|
| Déploiements | 10 | 8 |
| Délai médian | 4,25 min | 9 min (revue 3,8, livraison 3,4) |
| Taux d'échec | 50 % | 12 % (1 sur 8) |
| Restauration | 42 s | 2,6 h |

Le script fourni donnait un taux d'échec quatre fois trop élevé et un temps de restauration 200 fois trop court. Le p95 du CD (16,4 h) vient d'une approbation restée en attente pendant la nuit, pas d'un pipeline lent.

**Limites restantes et suite pour une vraie équipe**

- Sur 7 jours et 8 changements, un seul incident fait passer le taux d'échec de « élite » à « moyen » : il faut une fenêtre de 30 à 90 jours.
- Un incident corrigé par un nouveau commit, sans rollback, n'est toujours pas détecté. Il faudrait relier les déploiements à des tickets d'incident.
- La restauration part de la mise en ligne, faute d'alerte. Avec une supervision, elle partirait de l'alerte.
- SLO de CI à resserrer : 95 % des CI en moins de 2 min, et un SLO sur le CD hors attente d'approbation.

### Étape 6 – Analyse de cause d'un échec

Échec choisi : **la PR #16 (sécurité du pipeline, jour 3A) bloquée par gitleaks** le 2 décembre.

1. **Symptôme**
   - Workflow `Sécurité`, job `Secrets (gitleaks)`, étape `gitleaks/gitleaks-action`, sur la PR #16, après le commit `3ec8490`.
   - Message dans le log : `🛑 Leaks detected, see job summary for details`. Le résumé du job indique la règle `aws-access-token`, le commit `3ec8490`, le fichier `RAPPORT.md` et la ligne `250`. Le job est requis par le ruleset de `main`, donc la fusion est bloquée.

   ![Résumé du job gitleaks en échec sur la PR #16](<Capture d'écran 2026-12-03 gitleaks-echec-pr16.png>)

2. **Composant défaillant** : l'**outil**, et plus précisément sa **configuration**. Le code de l'application n'est pas en cause. Le même outil, gitleaks, tourne à deux endroits (hook pre-commit en local, `gitleaks-action` en CI) avec deux versions différentes, donc deux jeux de règles différents.

3. **Cinq pourquoi**
   1. *Pourquoi la PR est-elle bloquée ?* Le job requis `Secrets (gitleaks)` a trouvé un identifiant de clé AWS (`AKIA…`) dans `RAPPORT.md`.
   2. *Pourquoi cet identifiant était-il dans le rapport ?* Il y avait été recopié pour expliquer que gitleaks **ne le détectait pas** dans `app/config.py`.
   3. *Pourquoi pensait-on que gitleaks ne le détectait pas ?* Le gitleaks local, 8.30.1 via le pre-commit, ne le signalait pas. Le hook a donc laissé passer le commit sans alerte.
   4. *Pourquoi la CI le détecte-t-elle alors ?* `gitleaks-action` v2.3.9 télécharge **sa propre version par défaut, 8.24.3**. Sa règle `aws-access-token` accepte `[A-Z0-9]{16}` après `AKIA`, alors que la 8.30.1 n'accepte que l'alphabet base32 (`A-Z`, `2-7`). La valeur, qui se termine par `0001`, n'est détectée que par la 8.24.3.
   5. *Pourquoi les deux versions ont-elles pu diverger sans que personne ne le voie ?* La version de gitleaks est définie à deux endroits indépendants : `rev:` dans `.pre-commit-config.yaml`, et la version implicite de l'action dans `security.yml`. **Aucune source unique ni aucune vérification ne les relie.**

   **Cause principale** : une configuration d'outillage non alignée entre le poste du développeur et la CI. Le contrôle local donnait une fausse assurance (« pas détecté »), et on a pris une décision sur cette base. Cause secondaire : une mauvaise pratique, citer une valeur sensible dans la documentation, même révoquée.

4. **Correction et contrôle ajouté**
   - *Correction appliquée* (commit `f5d15c4`) : valeur masquée dans le rapport (`AKIA…`), empreintes du secret révoqué ajoutées à `.gitleaksignore`, puis scan complet de l'historique vérifié en 8.24.3 et en 8.30.1 (`no leaks found`).
   - *Contrôle ajouté* (cette branche), pour que la cause principale ne se reproduise pas :
     - `security.yml` fixe la version de la CI (`GITLEAKS_VERSION: "8.30.1"`, variable lue par `gitleaks-action`). La CI et le pre-commit appliquent donc les **mêmes règles**.
     - Une étape du job `Secrets (gitleaks)` vérifie que le `rev:` de `.pre-commit-config.yaml` est égal à `GITLEAKS_VERSION`. Si une mise à jour (Dependabot, ou une modification manuelle) change l'un sans l'autre, le job échoue tout de suite avec un message explicite, **avant** que la divergence produise un faux sentiment de sécurité. Vérifié en local : `v8.30.1` → OK, `v8.24.3` → échec.
     - Bonne pratique, à respecter par la relecture plutôt que par un outil : ne jamais recopier une valeur de secret dans un document, même révoquée ou partielle. Seul son emplacement (fichier, ligne, commit) est cité.
   - *Choix de la 8.30.1 plutôt que de la 8.24.3* : la règle base32 de la version récente correspond au vrai format des identifiants AWS. Elle ne perd donc aucune vraie clé, et elle évite les faux positifs sur des valeurs qui n'en sont pas, comme notre identifiant fictif.
