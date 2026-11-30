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
- Durée du pipeline avant / après cache :
- Difficultés rencontrées :

## Jour 2 – Build, versionnement et déploiement continu

## Jour 3 – Sécurité dans le pipeline (secrets, SAST, SCA)

## Jour 4 – DAST, non-régression, performance du pipeline
