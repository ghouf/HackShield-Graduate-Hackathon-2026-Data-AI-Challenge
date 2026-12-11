# VeriClaim Hackathon

VeriClaim est un prototype de tri et d'arbitrage de sinistres d'assurance. Le systeme recoit un dossier de sinistre automobile et produit une decision traceable, un score de risque de fraude et un projet de lettre.

Ce depot est le kit de depart des equipes. Il contient le sujet, le perimetre recommande, les contrats d'echange, un dossier de demonstration et la grille d'evaluation.

## Quick start

Run from the repository root with Python 3.10 or later. These PowerShell commands create an isolated environment, install the dependencies, and run the complete synthetic claim.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m vericlaim data/CLM-SYN-057 --output results/demo-report.json
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m vericlaim.ui
```

On macOS or Linux, create the environment with `python3 -m venv .venv` and use `.venv/bin/python` for the remaining commands. The [complete sample dossier](data/CLM-SYN-057/) includes a JSON claim, PDF estimate, policy, contract and two damage photos. The expected output is `covered`, routed `automatic`, with an eligible amount of **€626** and five resolvable citations. The document pipeline works without model weights or an API key.

Open the [local demo](http://127.0.0.1:8765/). **Decision** shows the current result and reference-suite accuracy. **Evaluation** reruns the four cases. **Models** shows paired VehiDE classification and latency metrics. **Photo tests** compares saved predictions with annotations. Use **Run photo example** to open the execution graph and inspect the photo node. Local photo inference requires Ollama and `qwen3-vl:2b-instruct`.

The [benchmark snapshot](results/vision-benchmark.json) contains the saved metrics and predictions for the showcased photos. The gallery reads the images from the notebook's local staged test directory for that run. If those files are absent, the gallery still displays the saved annotations and predictions. Follow the [VehiDE setup](data/vehide/README.md) to prepare the full dataset locally.

### EvidenceStore contract

The [JSON Schema](contracts/evidence-store.schema.json) defines `claim_id`, `domain`, `evidences`, `fraud` and `consistency`, with optional photo comparisons. The [EvidenceStore validator](vericlaim/evidence.py) checks the schema, indexes unique evidence IDs and policy clauses, and rejects unresolved citations. The arbiter consumes this validated structure. See the [sample EvidenceStore](data/sample-claim/expected-evidence-store.json) for a concrete record.

## Exécuter le MVP local

Depuis la racine du dépôt, dans un environnement Python 3.10 ou plus récent, lancez les quatre dossiers synthétiques et les tests avec les commandes suivantes.

```powershell
python -m pip install -r requirements.txt
python -m vericlaim --output results/run.json
python -m pytest -q
```

Le rapport contient la décision et l’EvidenceStore de chaque dossier. Sans `--output`, la commande écrit le JSON complet dans le terminal. Le traitement fonctionne en local, sans clé API. Seuls les tests lisent `expected-results.json`.

### Tester dans le navigateur

Sous Windows, double-cliquez sur **Start VeriClaim.cmd**. Le lanceur utilise le dossier `.venv`, choisit un port disponible et ouvre le navigateur. Gardez la fenêtre du serveur ouverte pendant le test. Si vous devez créer l’environnement, exécutez ces deux commandes à la racine du dépôt.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Pour démarrer sur une adresse fixe avec votre environnement Python actif, lancez `python -m vericlaim.ui` puis ouvrez [l’inspecteur local](http://127.0.0.1:8765/). Utilisez `Ctrl+C` pour arrêter le serveur.

1. Le dossier de démonstration [CLM-SYN-057](data/CLM-SYN-057/) s’ouvre avec un montant éligible de 626 €. **Sample cases** lance aussi les quatre scénarios fournis avec leurs pièces jointes situées dans le dossier voisin.
2. Glissez un dossier dans la page ou utilisez **Upload folder**. Incluez le formulaire JSON et toutes les pièces jointes dans ce dossier ou ses sous-dossiers. Chaque sélection relance l’analyse.
3. Dans **File routing**, cliquez sur une ligne pour examiner l’extracteur et les champs obtenus. **EvidenceStore** affiche les preuves validées. Les citations de **Final decision** ouvrent directement les preuves concernées.
4. **Export JSON** télécharge le rapport du sinistre sélectionné. Pour tester un écart, copiez le dossier de démonstration et remplacez `estimated_amount_eur` par `1500` dans la copie de `claim.json`. Avec le devis de 876 €, la nouvelle analyse doit produire `fraud_review`.

Le serveur écoute uniquement sur la machine locale. Utilisez des données synthétiques. L’interface accepte jusqu’à 150 fichiers et 64 Mio par envoi, liste de fichiers comprise. Elle ignore les noms commençant par un point, refuse les pièces jointes hors du dossier et supprime sa copie temporaire après chaque analyse.

### Analyser les photos avec Ollama

L’interface analyse automatiquement les photos JPG, PNG et WebP quand Ollama fonctionne sur `127.0.0.1:11434` avec [Qwen3-VL 2B Instruct](https://ollama.com/library/qwen3-vl:2b-instruct) (Apache 2.0, environ 1,9 Go). Démarrez Ollama, puis téléchargez le modèle une fois.

```powershell
ollama pull qwen3-vl:2b-instruct
```

Avec Ollama ouvert, sélectionnez de nouveau le dossier dans l’interface. Dans **File routing**, ouvrez une photo pour voir la pièce et la gravité détectées. **Photo comparison** compare ces observations avec la déclaration et le devis. En ligne de commande, utilisez la même analyse avec `--vision`.

```powershell
.\.venv\Scripts\python.exe -m vericlaim data/CLM-SYN-057 --vision --output results/vision.json
```

Le modèle ne reçoit que les images retraitées. Le code valide les réponses et ajoute une preuve `ev-photo-…` par photo analysée ainsi qu’un bilan `damage_comparison` à l’EvidenceStore. Les comparaisons utilisent un vocabulaire français et anglais de pièces et de gravité. Une pièce générique, un angle ambigu ou une gravité absente peuvent donner un résultat partiel ou indéterminé. Le bilan visuel sert à la vérification humaine. Les règles de couverture et le score de fraude utilisent leurs données habituelles. En cas d’indisponibilité du modèle, l’interface affiche la cause et poursuit l’analyse documentaire. Les SVG et les fichiers audio fournissent des métadonnées.

### Fournir un dossier ou un fichier JSON

```powershell
python -m vericlaim data/sample-claim
python -m vericlaim data/synthetic-dataset --output results/lot.json
python -m vericlaim data/synthetic-dataset/claims.json
```

En mode dossier, le programme parcourt les sous-dossiers et attend un seul fichier de déclarations. Il identifie chaque document par son contenu, son nom et son format. Le tableau `documents` du rapport indique le chemin, le rôle, le format et l’état de traitement. Les fichiers de référence `expected-*.json` fournis sont exclus du raisonnement.

| Rôle | Formats | Traitement |
| --- | --- | --- |
| `claim_form` | JSON | Déclaration individuelle ou tableau, avec `claim_id` et `incident` |
| `insurance_policy` | JSON | Police ou tableau de polices, recherche par `policy_id` |
| `contract` | MD, TXT, PDF texte | Indexation des sections titrées `Clause C-xx` |
| `repair_estimate` | TXT, PDF texte | Référence, zone, montant total TTC en euros et date du devis |
| `damage_photo` | JPG, JPEG, PNG, WebP, SVG | Dimensions et, avec Ollama, analyse des photos raster |
| `audio_statement` | WAV, MP3, FLAC, OGG, M4A | Durée de l’enregistrement |

Pour une déclaration unique, le dossier peut contenir un devis sans que le formulaire le référence. Pour plusieurs déclarations, chacune utilise uniquement ses propres pièces jointes. Les chemins de `attachments` sont relatifs au formulaire. Chaque entrée peut être un chemin ou un objet tel que `{"role": "repair_estimate", "path": "pieces/devis.pdf"}`. Deux devis distincts déclenchent une revue humaine pour une collision.

Les options `--policies` et `--contract` permettent de choisir explicitement les fichiers de référence. En l’absence de contrat local, le programme utilise le contrat synthétique fourni. Le mode fichier conserve le format du rapport initial et utilise les pièces jointes déclarées. Le formulaire autonome `data/sample-claim/claim.json` contient une police intégrée. Le type d’incident et les dates de validité manquent, ce qui déclenche une revue humaine.

### Périmètre et règles

- Le devis suit les libellés français du [fichier exemple](data/sample-claim/repair-estimate.txt). Un devis absent, illisible, scanné sans texte ou incomplet déclenche une revue pour les collisions. Le schéma fourni classe les preuves documentaires sous `pdf`, y compris le devis TXT. Le rapport présente les métadonnées des photos et de l’audio, ainsi que le bilan visuel si activé.
- L’arbitre lit uniquement l’EvidenceStore validé. Les identifiants `ev-…` renvoient aux faits et les identifiants `C-…` aux clauses extraites du [contrat synthétique](data/synthetic-dataset/contracts/auto-policy-synthetic.md). Une citation inconnue invalide la décision. Un dossier rejeté apparaît dans le rapport avec son erreur et la commande renvoie un code de sortie non nul.
- Pour les collisions, un devis antérieur au sinistre et un écart absolu d’au moins 25 % du montant du devis valent chacun 0,5 point. Dès 0,5 point, le dossier part en revue fraude. La panne mécanique sans collision relève de l’exclusion C-02. Les écarts du devis restent visibles dans `consistency.issues`.
- Ces seuils sont des choix de prototype. Le score compte les signaux observés. Un risque `unknown` indique des informations insuffisantes, même avec un score nul. La confiance de couverture vaut 1 pour une règle concluante et 0 pour une abstention. Ces valeurs ne sont pas des probabilités calibrées.

## Demarrage rapide

1. Lire [BRIEF.md](BRIEF.md), puis choisir un niveau d'ambition.
2. Prendre connaissance du contrat [contracts/evidence-store.schema.json](contracts/evidence-store.schema.json).
3. Executer la chaine sur [data/sample-claim](data/sample-claim/).
4. Mesurer le resultat avec [EVALUATION.md](EVALUATION.md).
5. Pour noter les equipes, suivre [EVALUATOR_GUIDE.md](EVALUATOR_GUIDE.md).
6. Completer [SUBMISSION.md](SUBMISSION.md) avant la soutenance.
7. Pour le workflow des branches et les acces directs, suivre [COLLABORATION.md](COLLABORATION.md).
8. Pour les resultats et metriques a fournir, suivre [RESULTS_EXPECTATIONS.md](RESULTS_EXPECTATIONS.md).

## Travail demande aux equipes

Construire un prototype qui transforme un dossier de sinistre automobile en decision exploitable et verifiable.

Le prototype doit au minimum :

- recevoir et valider un dossier de sinistre ;
- analyser au moins deux modalites, par exemple formulaire + image ou formulaire + document ;
- produire des conclusions structurees dans l'EvidenceStore ;
- rechercher les clauses pertinentes du contrat et citer les preuves utilisees ;
- calculer un score de risque de fraude avec des signaux explicables ;
- prendre une decision ou orienter le dossier vers une revue humaine ;
- gerer au moins un fichier manquant, une information contradictoire ou une sortie invalide ;
- fournir une demonstration, des tests et des mesures ;
- documenter les choix techniques, les limites, la latence et le cout estime.

Les equipes peuvent choisir le niveau de base, intermediaire ou avance decrit dans [BRIEF.md](BRIEF.md). Elles doivent privilegier une chaine complete et mesuree plutot qu'une couverture superficielle de toutes les modalites.

## Dataset principal recommande

Le projet recommande **VehiDE** pour l'analyse des dommages automobiles. Il contient environ 13 945 photos haute resolution et plus de 32 000 instances annotees. La page du dataset indique une licence Apache 2.0. Les instructions de telechargement reproductibles sont dans [data/vehide/README.md](data/vehide/README.md).

Les images ne sont pas incluses dans GitHub en raison de leur taille ; chaque equipe les telecharge localement.

Le pack de cas synthetiques inclut aussi des declarations, polices, clauses de contrat et resultats attendus pour tester le flux complet : [data/synthetic-dataset/README.md](data/synthetic-dataset/README.md).



## Principes non negociables

- Les donnees de demonstration sont synthetiques : ne jamais deposer de donnees personnelles reelles.
- L'arbitre ne lit que l'EvidenceStore, jamais les pieces brutes.
- Toute affirmation de decision doit citer un `evidence_id` existant.
- Une sortie invalide doit etre rejetee explicitement et rester observable.
- Les secrets restent dans un fichier `.env` local et ne sont jamais commites.

## Structure

```text
BRIEF.md                 Sujet et objectifs
ARCHITECTURE.md          Architecture cible et flux de demo
DATASETS.md              Donnees autorisees et regles de confidentialite
EVALUATION.md            Mesures et grille de notation
SUBMISSION.md            Checklist de rendu des equipes
EVALUATOR_GUIDE.md       Procedure de notation commune
contracts/               Contrats JSON de l'interface entre agents
data/sample-claim/       Dossier synthetique de demonstration
data/synthetic-dataset/  Cas, polices et contrat synthetiques
data/vehide/             Instructions pour le dataset image principal
```

## Services optionnels

Une implementation locale est acceptable. Les services suivants sont facultatifs : un fournisseur LLM, Supabase pour la persistance et Langfuse pour la tracabilite. Les equipes doivent documenter leurs choix et les limites de leur prototype.

## Licence des donnees

Chaque equipe doit verifier la licence des jeux de donnees externes utilises et l'indiquer dans sa presentation. Le dossier `data/sample-claim` est synthetique et fourni uniquement pour la demonstration.
