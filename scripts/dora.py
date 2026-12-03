#!/usr/bin/env python3
"""Indicateurs DORA et performance d'un pipeline GitHub Actions.

Prérequis : Python 3.10+, GitHub CLI authentifiée (gh auth login).
Sans --depot, le dépôt est celui du répertoire courant (remote GitHub).

Exemples :
  python dora.py
  python dora.py --depot org/projet --jours 30 --html dora.html
  python dora.py --cd deploy.yml --rollback "" --environnement prod --exclure "^(test|exp)/"

Le script s'appuie sur les déploiements GitHub : le job qui déploie doit
déclarer « environment: <nom> ». Les définitions retenues sont affichées
dans la fiche HTML et dans l'aide (--help).
"""

import argparse
import html
import json
import math
import re
import statistics
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

RUN_ID = re.compile(r"/actions/runs/(\d+)")
ETATS_FINAUX = {"success", "failure", "error"}

# Repères DORA (State of DevOps 2023), du meilleur niveau au moins bon.
# Fréquence : déploiements par jour, minimum. Autres : maximum (minutes ou %).
JOUR, SEMAINE, MOIS = 1440, 7 * 1440, 30 * 1440
NIVEAUX = {
    "frequence": [(1, "élite"), (1 / 7, "élevé"), (1 / 30, "moyen")],
    "delai": [(JOUR, "élite"), (SEMAINE, "élevé"), (MOIS, "moyen")],
    "taux_echec": [(5, "élite"), (10, "élevé"), (15, "moyen")],
    "restauration": [(60, "élite"), (JOUR, "élevé"), (SEMAINE, "moyen")],
}


@dataclass
class Config:
    depot: str
    environnement: str
    ci: str
    cd: str
    rollback: str
    exclure: str
    jours: int
    seuil_ci: float
    cible_slo: float

    def chemin(self, suite=""):
        return f"repos/{self.depot}{suite}"


def definitions(cfg):
    env = cfg.environnement
    lignes = [
        f"Déploiement : déploiement réussi sur l'environnement « {env} », compté une fois"
        " par commit (un push et un tag qui déploient le même commit ne comptent qu'une fois).",
    ]
    if cfg.rollback:
        lignes.append(f"Rollback : déploiement sur « {env} » lancé par {cfg.rollback}.")
    lignes += [
        f"Changement en échec : déploiement sur « {env} » en échec ou annulé par un rollback."
        " Une approbation refusée n'en est pas un : le déploiement n'a jamais démarré.",
        "Restauration : de la mise en ligne de la version fautive à la fin du déploiement"
        " réussi suivant.",
        "Délai de mise en production : du premier commit de la PR à la fin du déploiement,"
        " découpé en revue (jusqu'à la fusion) et livraison. Sans PR, depuis la date d'auteur"
        " du commit déployé.",
        f"Échec intercepté : exécution de {cfg.cd} en échec sans aucun déploiement"
        f" sur « {env} ».",
    ]
    exclus = "exécutions annulées"
    if cfg.exclure:
        exclus += f", branches correspondant à {cfg.exclure}"
    lignes.append(f"Exclus : {exclus}.")
    return lignes


class ErreurApi(Exception):
    pass


def api(chemin, jq=".[]", paginer=True, **params):
    cmd = ["gh", "api", "-X", "GET", chemin, "--jq", f"{jq} | tojson"]
    if paginer:
        cmd.append("--paginate")
    for cle, valeur in params.items():
        cmd += ["-f", f"{cle}={valeur}"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode:
        raise ErreurApi(f"gh api {chemin} : {res.stderr.strip()}")
    return [json.loads(ligne) for ligne in res.stdout.splitlines() if ligne.strip()]


def date(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def minutes(debut, fin):
    return (fin - debut).total_seconds() / 60


def mediane(valeurs):
    return statistics.median(valeurs) if valeurs else None


def centile(valeurs, p):
    """Rang le plus proche : renvoie une valeur réellement observée."""
    v = sorted(valeurs)
    return v[max(0, math.ceil(p / 100 * len(v)) - 1)] if v else None


def arrondi(valeur, chiffres=1):
    return None if valeur is None else round(valeur, chiffres)


def pourcentage(partie, total):
    return round(partie / total * 100) if total else None


def duree(m):
    if m is None:
        return "-"
    if m < 1:
        return f"{m * 60:.0f} s"
    if m < 120:
        texte = f"{m:.1f} min"
    elif m < 2 * JOUR:
        texte = f"{m / 60:.1f} h"
    else:
        texte = f"{m / JOUR:.1f} j"
    return texte.replace(".", ",")


def niveau(indicateur, valeur):
    if valeur is None:
        return "-"
    for seuil, nom in NIVEAUX[indicateur]:
        atteint = valeur >= seuil if indicateur == "frequence" else valeur <= seuil
        if atteint:
            return nom
    return "faible"


def executions(cfg, workflow, debut):
    """Exécutions terminées du workflow ; liste vide s'il n'existe pas dans le dépôt."""
    if not workflow:
        return []
    try:
        runs = api(
            cfg.chemin(f"/actions/workflows/{workflow}/runs"),
            ".workflow_runs[]",
            created=f">={debut:%Y-%m-%d}",
            per_page=100,
        )
    except ErreurApi as e:
        if "HTTP 404" in str(e):
            return []
        raise
    exclure = re.compile(cfg.exclure) if cfg.exclure else None
    return [
        r
        for r in runs
        if r["status"] == "completed"
        and r["conclusion"] not in ("cancelled", "skipped")
        and date(r["created_at"]) >= debut
        and not (exclure and exclure.search(r["head_branch"] or ""))
    ]


def duree_run(run):
    """Durée de la dernière tentative, sans la file d'attente avant son démarrage."""
    return minutes(date(run["run_started_at"]), date(run["updated_at"]))


def lire_deploiement(cfg, d, ids_rollback):
    # L'API renvoie les statuts du plus récent au plus ancien.
    statuts = api(cfg.chemin(f"/deployments/{d['id']}/statuses"), per_page=100)[::-1]
    etats = {s["state"] for s in statuts}
    finaux = [s for s in statuts if s["state"] in ETATS_FINAUX]
    attente = [s for s in statuts if s["state"] == "waiting"]
    demarre = [s for s in statuts if s["state"] in ("queued", "in_progress")]
    liens = (RUN_ID.search(s.get("log_url") or s.get("target_url") or "") for s in statuts)
    run = next((int(m.group(1)) for m in liens if m), None)
    # Un succès passe à « inactive » quand un déploiement plus récent réussit.
    if "success" in etats:
        etat = "succes"
    elif etats & ETATS_FINAUX:
        # waiting puis failure sans démarrage : approbation refusée ou expirée.
        etat = "echec" if demarre else "refuse"
    else:
        etat = "en cours"
    approbation = None
    if attente and demarre:
        approbation = minutes(date(attente[0]["created_at"]), date(demarre[-1]["created_at"]))
    return {
        "sha": d["sha"],
        "run": run,
        "rollback": run in ids_rollback,
        "etat": etat,
        "debut": date(d["created_at"]),
        "fin": date(finaux[0]["created_at"]) if finaux else None,
        "approbation": approbation,
    }


def deploiements(cfg, debut, runs_rollback):
    ids_rollback = {r["id"] for r in runs_rollback}
    tous = api(cfg.chemin("/deployments"), environment=cfg.environnement, per_page=100)
    recents = [d for d in tous if date(d["created_at"]) >= debut]
    lus = (lire_deploiement(cfg, d, ids_rollback) for d in recents)
    return sorted(lus, key=lambda d: d["debut"])


def delai_livraison(cfg, sha, fin):
    """(total, revue, livraison) en minutes ; revue et livraison à None sans PR."""
    prs = [p for p in api(cfg.chemin(f"/commits/{sha}/pulls")) if p.get("merged_at")]
    if not prs:
        commit = api(cfg.chemin(f"/commits/{sha}"), jq=".", paginer=False)[0]
        return minutes(date(commit["commit"]["author"]["date"]), fin), None, None
    pr = prs[0]
    commits = api(cfg.chemin(f"/pulls/{pr['number']}/commits"), per_page=100)
    premier = min(date(c["commit"]["author"]["date"]) for c in commits)
    fusion = date(pr["merged_at"])
    return minutes(premier, fin), minutes(premier, fusion), minutes(fusion, fin)


def regrouper_changements(deps):
    """Un changement par commit ; un rollback réussi annule le dernier changement livré."""
    changements = {}
    dernier_livre = None
    for d in deps:
        if d["rollback"]:
            if d["etat"] == "succes" and dernier_livre:
                changements[dernier_livre]["annule_par"] = d
                dernier_livre = None
            continue
        if d["etat"] not in ("succes", "echec"):
            continue
        c = changements.setdefault(d["sha"], {"tentatives": [], "annule_par": None})
        c["tentatives"].append(d)
        if d["etat"] == "succes":
            dernier_livre = d["sha"]
    return changements


def analyser_changements(changements, deps):
    livres, echoues, restaurations = [], [], []
    for sha, c in changements.items():
        succes = [t for t in c["tentatives"] if t["etat"] == "succes"]
        echecs = [t for t in c["tentatives"] if t["etat"] == "echec"]
        if succes:
            livres.append((sha, succes[0]["fin"]))
        if not (echecs or c["annule_par"]):
            continue
        echoues.append(sha)
        fautif = echecs[0] if echecs else succes[0]
        # Service rétabli par un rollback, ou par le déploiement réussi d'un autre commit.
        retablissements = (
            d
            for d in deps
            if d["etat"] == "succes"
            and d["fin"]
            and d["debut"] > fautif["debut"]
            and (d["rollback"] or d["sha"] != sha)
        )
        retour = next(retablissements, None)
        if retour and fautif["fin"]:
            restaurations.append(minutes(fautif["fin"], retour["fin"]))
    return livres, echoues, restaurations


def stats_workflows(cfg, debut):
    resultat = {}
    for wf in api(cfg.chemin("/actions/workflows"), ".workflows[]", per_page=100):
        runs = executions(cfg, wf["path"].rsplit("/", 1)[-1], debut)
        if not runs:
            continue
        durees = [duree_run(r) for r in runs]
        resultat[wf["name"]] = {
            "executions": len(runs),
            "succes_pct": pourcentage(sum(r["conclusion"] == "success" for r in runs), len(runs)),
            "mediane_min": arrondi(mediane(durees), 2),
            "p95_min": arrondi(centile(durees, 95), 2),
        }
    return resultat


def calculer(cfg):
    fin = datetime.now(timezone.utc)
    debut = fin - timedelta(days=cfg.jours)

    runs_ci = executions(cfg, cfg.ci, debut)
    runs_cd = executions(cfg, cfg.cd, debut)
    runs_rollback = executions(cfg, cfg.rollback, debut)
    deps = deploiements(cfg, debut, runs_rollback)

    changements = regrouper_changements(deps)
    livres, echoues, restaurations = analyser_changements(changements, deps)
    delais = [delai_livraison(cfg, sha, f) for sha, f in livres if f]
    totaux = [t for t, _, _ in delais]
    revues = [r for _, r, _ in delais if r is not None]
    livraisons = [li for _, _, li in delais if li is not None]
    approbations = [d["approbation"] for d in deps if d["approbation"] is not None]

    runs_deployes = {d["run"] for d in deps}
    interceptes = [
        r for r in runs_cd if r["conclusion"] == "failure" and r["id"] not in runs_deployes
    ]
    rollbacks_ok = [r for r in runs_rollback if r["conclusion"] == "success"]

    durees_ci = [duree_run(r) for r in runs_ci]
    hors_seuil = sum(m > cfg.seuil_ci for m in durees_ci)
    budget = math.floor((100 - cfg.cible_slo) / 100 * len(durees_ci))

    frequence = len(livres) / cfg.jours
    taux = len(echoues) / len(changements) * 100 if changements else None
    delai_med = mediane(totaux)
    resto_med = mediane(restaurations)

    return {
        "depot": api(cfg.chemin(), jq=".full_name", paginer=False)[0],
        "environnement": cfg.environnement,
        "periode": {
            "jours": cfg.jours,
            "debut": debut.isoformat(timespec="minutes"),
            "fin": fin.isoformat(timespec="minutes"),
        },
        "dora": {
            "deploiements": len(livres),
            "frequence_par_jour": round(frequence, 2),
            "frequence_niveau": niveau("frequence", frequence),
            "delai_mediane_min": arrondi(delai_med),
            "delai_p90_min": arrondi(centile(totaux, 90)),
            "delai_revue_mediane_min": arrondi(mediane(revues)),
            "delai_livraison_mediane_min": arrondi(mediane(livraisons)),
            "delai_niveau": niveau("delai", delai_med),
            "changements": len(changements),
            "changements_en_echec": len(echoues),
            "taux_echec_pct": arrondi(taux),
            "taux_echec_niveau": niveau("taux_echec", taux),
            "rollbacks": len(rollbacks_ok),
            "restauration_mediane_min": arrondi(resto_med),
            "restauration_niveau": niveau("restauration", resto_med),
            "rollback_job_mediane_min": arrondi(mediane([duree_run(r) for r in rollbacks_ok]), 2),
        },
        "cd": {
            "executions": len(runs_cd),
            "echecs_interceptes": len(interceptes),
            "approbations_refusees": sum(d["etat"] == "refuse" for d in deps),
            "attente_approbation_mediane_min": arrondi(mediane(approbations)),
        },
        "ci": {
            "executions": len(runs_ci),
            "succes_pct": pourcentage(
                sum(r["conclusion"] == "success" for r in runs_ci), len(runs_ci)
            ),
            "relances": sum(r["run_attempt"] > 1 for r in runs_ci),
            "mediane_min": arrondi(mediane(durees_ci), 2),
            "p95_min": arrondi(centile(durees_ci, 95), 2),
            "slo": f"{cfg.cible_slo:g} % des CI < {cfg.seuil_ci:g} min",
            "slo_respecte": hors_seuil <= budget if durees_ci else None,
            "hors_seuil": hors_seuil,
            "budget_erreur": budget,
        },
        "workflows": stats_workflows(cfg, debut),
        "definitions": definitions(cfg),
    }


def taux_texte(valeur):
    return "-" if valeur is None else f"{valeur:.0f} %"


def frequence_texte(valeur):
    return f"{valeur:.2f} / jour".replace(".", ",")


def ligne(libelle, valeur, detail=""):
    print(f"{libelle:<36}{valeur:>12}   {detail}".rstrip())


def afficher(r):
    d, cd, ci, p = r["dora"], r["cd"], r["ci"], r["periode"]
    print(f"{r['depot']}, du {p['debut'][:10]} au {p['fin'][:10]} ({p['jours']} jours)\n")

    print(f"{'Indicateurs DORA':<51}Niveau")
    ligne(
        "Fréquence de déploiement",
        frequence_texte(d["frequence_par_jour"]),
        f"{d['frequence_niveau']:<8} {d['deploiements']} déploiements",
    )
    ligne(
        "Délai de mise en production",
        duree(d["delai_mediane_min"]),
        f"{d['delai_niveau']:<8} médiane ; p90 {duree(d['delai_p90_min'])}",
    )
    ligne("  revue", duree(d["delai_revue_mediane_min"]))
    ligne("  livraison", duree(d["delai_livraison_mediane_min"]))
    ligne(
        "Taux d'échec des changements",
        taux_texte(d["taux_echec_pct"]),
        f"{d['taux_echec_niveau']:<8} {d['changements_en_echec']} sur {d['changements']}",
    )
    ligne(
        "Temps de restauration",
        duree(d["restauration_mediane_min"]),
        f"{d['restauration_niveau']:<8} rollbacks : {d['rollbacks']},"
        f" job seul {duree(d['rollback_job_mediane_min'])}",
    )

    print("\nDéploiement")
    ligne("Exécutions", str(cd["executions"]))
    ligne("Échecs avant la production", str(cd["echecs_interceptes"]))
    ligne("Approbations refusées", str(cd["approbations_refusees"]))
    ligne("Attente d'approbation", duree(cd["attente_approbation_mediane_min"]), "médiane")

    print("\nIntégration continue")
    ligne("Exécutions", str(ci["executions"]), f"relancées : {ci['relances']}")
    ligne("Succès", taux_texte(ci["succes_pct"]))
    ligne("Durée", duree(ci["mediane_min"]), f"médiane ; p95 {duree(ci['p95_min'])}")
    if ci["slo_respecte"] is not None:
        ligne(
            f"SLO {ci['slo']}",
            "respecté" if ci["slo_respecte"] else "non respecté",
            f"hors seuil : {ci['hors_seuil']}, budget : {ci['budget_erreur']}",
        )

    if r["workflows"]:
        print(f"\n{'Workflow':<36}{'Exéc.':>6}{'Succès':>9}{'Médiane':>10}{'p95':>10}")
        for nom, w in sorted(r["workflows"].items()):
            print(
                f"{nom[:35]:<36}{w['executions']:>6}{taux_texte(w['succes_pct']):>9}"
                f"{duree(w['mediane_min']):>10}{duree(w['p95_min']):>10}"
            )


CSS = """
body { margin: 0; background: #fff; color: #111;
  font: 16px/1.55 Charter, "Bitstream Charter", "Sitka Text", Cambria, Georgia, serif; }
main { max-width: 46rem; margin: 3rem auto; padding: 0 1.5rem; }
h1 { font-size: 1.6rem; font-weight: normal; margin: 0 0 .25rem; }
h2 { font-size: 1.1rem; margin: 2.5rem 0 .5rem; }
p { margin: .5rem 0; }
.source { margin-bottom: 2rem; }
table { width: 100%; border-collapse: collapse; margin: .75rem 0;
  border-top: 2px solid #111; border-bottom: 2px solid #111;
  font-variant-numeric: tabular-nums; }
th, td { text-align: left; vertical-align: top; padding: .35rem .6rem .35rem 0; }
thead th { border-bottom: 1px solid #111; font-weight: normal; font-style: italic; }
td.n, th.n { text-align: right; white-space: nowrap; }
.ecart { color: #a01c0f; }
ol { padding-left: 1.4rem; }
li { margin: .2rem 0; }
@media print { main { margin: 0 auto; } }
"""


def lignes_html(rangs):
    """Une ligne de tableau par tuple ; la deuxième colonne est numérique."""
    cellule = '<td class="n">{}</td>', "<td>{}</td>"
    return "".join(
        "<tr>"
        + "".join(cellule[i != 1].format(html.escape(str(c))) for i, c in enumerate(rang))
        + "</tr>"
        for rang in rangs
    )


def fiche_html(r):
    e = html.escape
    d, cd, ci, p = r["dora"], r["cd"], r["ci"], r["periode"]

    dora = lignes_html(
        [
            (
                "Fréquence de déploiement",
                frequence_texte(d["frequence_par_jour"]),
                d["frequence_niveau"],
                f"{d['deploiements']} déploiements sur « {r['environnement']} »",
            ),
            (
                "Délai de mise en production",
                duree(d["delai_mediane_min"]),
                d["delai_niveau"],
                f"p90 {duree(d['delai_p90_min'])} ; revue {duree(d['delai_revue_mediane_min'])},"
                f" livraison {duree(d['delai_livraison_mediane_min'])}",
            ),
            (
                "Taux d'échec des changements",
                taux_texte(d["taux_echec_pct"]),
                d["taux_echec_niveau"],
                f"{d['changements_en_echec']} sur {d['changements']}",
            ),
            (
                "Temps de restauration",
                duree(d["restauration_mediane_min"]),
                d["restauration_niveau"],
                f"rollbacks : {d['rollbacks']} ; job seul :"
                f" {duree(d['rollback_job_mediane_min'])}",
            ),
        ]
    )

    pipeline = lignes_html(
        [
            ("Exécutions du déploiement", cd["executions"], ""),
            ("Échecs avant la production", cd["echecs_interceptes"], "production intacte"),
            ("Approbations refusées", cd["approbations_refusees"], "production intacte"),
            ("Attente d'approbation", duree(cd["attente_approbation_mediane_min"]), "médiane"),
            ("Exécutions de la CI", ci["executions"], f"relancées : {ci['relances']}"),
            ("Succès de la CI", taux_texte(ci["succes_pct"]), ""),
            ("Durée de la CI", duree(ci["mediane_min"]), f"médiane ; p95 {duree(ci['p95_min'])}"),
        ]
    )

    if ci["slo_respecte"] is None:
        slo = ""
    else:
        verdict = "respecté" if ci["slo_respecte"] else '<span class="ecart">non respecté</span>'
        slo = (
            f"<p>SLO de la CI ({e(ci['slo'])}) : {verdict}, {ci['hors_seuil']} exécution(s)"
            f" au-dessus du seuil pour un budget de {ci['budget_erreur']}.</p>"
        )

    workflows = "".join(
        f"<tr><td>{e(nom)}</td><td class='n'>{w['executions']}</td>"
        f"<td class='n'>{taux_texte(w['succes_pct'])}</td>"
        f"<td class='n'>{e(duree(w['mediane_min']))}</td>"
        f"<td class='n'>{e(duree(w['p95_min']))}</td></tr>"
        for nom, w in sorted(r["workflows"].items())
    )
    liste = "".join(f"<li>{e(x)}</li>" for x in r["definitions"])

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Indicateurs DORA, {e(r['depot'])}</title>
<style>{CSS}</style>
</head>
<body>
<main>
<h1>Indicateurs DORA du pipeline</h1>
<p class="source">{e(r['depot'])}, du {e(p['debut'][:10])} au {e(p['fin'][:10])}
({p['jours']} jours).</p>

<h2>1. Indicateurs DORA</h2>
<table>
<thead><tr><th>Indicateur</th><th class="n">Valeur</th><th>Niveau</th><th>Détail</th></tr></thead>
<tbody>{dora}</tbody>
</table>
<p>Niveaux selon les repères du rapport State of DevOps 2023.</p>

<h2>2. Pipeline</h2>
<table><tbody>{pipeline}</tbody></table>
{slo}

<h2>3. Durée par workflow</h2>
<table>
<thead><tr><th>Workflow</th><th class="n">Exécutions</th><th class="n">Succès</th>
<th class="n">Médiane</th><th class="n">p95</th></tr></thead>
<tbody>{workflows}</tbody>
</table>
<p>Durée de la dernière tentative, file d'attente exclue. Quand l'environnement exige
une approbation, la durée du workflow de déploiement inclut l'attente.</p>

<h2>4. Définitions</h2>
<ol>{liste}</ol>
</main>
</body>
</html>
"""


def lire_arguments():
    parser = argparse.ArgumentParser(
        description="Indicateurs DORA et performance d'un pipeline GitHub Actions.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--depot",
        default="{owner}/{repo}",
        help="propriétaire/dépôt ; {owner}/{repo} = dépôt du dossier courant",
    )
    parser.add_argument("--environnement", default="production", help="environnement GitHub")
    parser.add_argument("--ci", default="ci.yml", help="fichier du workflow d'intégration")
    parser.add_argument("--cd", default="cd.yml", help="fichier du workflow de déploiement")
    parser.add_argument("--rollback", default="rollback.yml", help="workflow de rollback, ou ''")
    parser.add_argument("--exclure", default="^test/", help="regex de branches ignorées, ou ''")
    parser.add_argument("--jours", type=int, default=7, help="période analysée")
    parser.add_argument("--seuil-ci", type=float, default=10, help="seuil du SLO, en minutes")
    parser.add_argument("--cible-slo", type=float, default=95, help="part des CI sous le seuil")
    parser.add_argument("--json", action="store_true", help="sortie JSON au lieu du texte")
    parser.add_argument("--html", metavar="FICHIER", help="écrit aussi une fiche HTML")
    args = parser.parse_args()
    if args.jours < 1:
        parser.error("--jours doit être au moins 1")
    sortie = {"json": args.json, "html": args.html}
    del args.json, args.html
    return Config(**vars(args)), sortie


def main():
    cfg, sortie = lire_arguments()
    try:
        resultat = calculer(cfg)
    except ErreurApi as e:
        sys.exit(str(e))
    if sortie["json"]:
        print(json.dumps(resultat, ensure_ascii=False, indent=2))
    else:
        afficher(resultat)
    if sortie["html"]:
        with open(sortie["html"], "w", encoding="utf-8") as f:
            f.write(fiche_html(resultat))
        print(f"\nFiche écrite : {sortie['html']}", file=sys.stderr)


if __name__ == "__main__":
    main()
