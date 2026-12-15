# Drone Swarm Survivor Search Simulator

Projet de simulation multi-agents mettant en scène un **essaim de drones autonomes chargé de rechercher des survivants dans une zone sinistrée**.

Le projet repose principalement sur **Mesa**, un framework Python de modélisation multi-agents, ainsi que **Solara** pour la visualisation et l'interface interactive de la simulation.

## Collaborateurs

- **Alex Marchetto**
- **Alexis Rebelo**

---

## Objectifs du projet

L'objectif du projet est de développer une simulation dans laquelle plusieurs drones coopèrent afin d'explorer un environnement et de localiser des survivants.

La simulation doit permettre d'étudier différents comportements liés aux **systèmes complexes** et aux **systèmes multi-agents**, notamment :

- la coordination entre plusieurs agents ;
- l'exploration distribuée d'un environnement ;
- la recherche de survivants ;
- la communication ou le partage d'informations entre drones ;
- l'évitement des zones déjà explorées ;
- l'optimisation de la couverture de la zone ;
- l'observation de comportements émergents à l'échelle de l'essaim.

Le projet pourra évoluer afin d'intégrer différentes stratégies de déplacement, contraintes ou méthodes de coordination.

---

# Technologies utilisées

Le projet est développé en **Python**.

Principales bibliothèques utilisées :

| Technologie | Utilisation |
|---|---|
| Python | Langage principal |
| Mesa | Simulation multi-agents |
| Solara | Interface et visualisation interactive |
| Pandas | Manipulation et analyse des données |
| Git | Gestion de versions |

Version de Mesa actuellement utilisée :

```text
Mesa 3.5.1
```

---

# Structure du projet

```text
drone-swarm-survivor-search-simulator/
│
├── drone_swarm/              # Le simulateur (package Python)
│   ├── config.py             # Paramètres (classe Params) et conversions mètres/minutes -> cases/ticks
│   ├── environment.py        # Génération de la ville : ruines, survivants, distances à la base (BFS)
│   ├── agents.py             # Agents : DroneAgent (décision par subsomption) et SurvivorAgent
│   ├── messages.py           # Contenu d'un message radio (cases explorées, survivants, cible)
│   ├── comms.py              # Réseau radio : diffusion aux drones à portée
│   ├── async_runtime.py      # Boucle asyncio dédiée (un thread) qui exécute les drones-coroutines
│   ├── model.py              # Modèle Mesa : tick en deux phases, anti-collision, détection, DataCollector
│   ├── visualization.py      # Carte matplotlib et tableau de bord de l'interface
│   └── experiments.py        # Échelles de simulation, batch_run et analyse des résultats
│
├── tests/                    # Tests automatisés (pytest), un fichier par partie du simulateur
│
├── docs/
│   └── IA_Projet.md          # Sujet et scénario du projet
│
├── app.py                    # Interface web Solara (solara run app.py)
├── run_experiments.py        # Expériences et graphiques (python run_experiments.py)
├── results/                  # Résultats des expériences (créé par run_experiments.py, ignoré par git)
├── scripts/                  # Scripts personnels d'essai (ignoré par git)
│
├── requirements.txt          # Dépendances Python
├── pytest.ini                # Configuration de pytest
├── README.md
└── .gitignore
```

---

# Installation

## 1. Cloner le dépôt

Avec Git :

```powershell
git clone <URL_DU_DEPOT>
```

Puis accéder au projet :

```powershell
cd drone-swarm-survivor-search-simulator
```

---

## 2. Créer un environnement virtuel Python

Il est recommandé d'utiliser un environnement virtuel afin d'isoler les dépendances du projet.

Sous Windows PowerShell :

```powershell
python -m venv .venv
```

---

## 3. Activer l'environnement virtuel

Sous Windows PowerShell :

```powershell
.\.venv\Scripts\Activate.ps1
```

Une fois activé, le terminal doit afficher quelque chose de similaire à :

```text
(.venv) PS C:\...\drone-swarm-survivor-search-simulator>
```

### Problème d'autorisation PowerShell

Si PowerShell refuse l'exécution du script d'activation, utiliser :

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

Puis réessayer :

```powershell
.\.venv\Scripts\Activate.ps1
```

---

# Installation des dépendances

## Méthode recommandée

Si le projet contient un fichier `requirements.txt` :

```powershell
pip install -r requirements.txt
```

---

## Installation manuelle

Les principales dépendances peuvent également être installées manuellement :

```powershell
pip install mesa==3.5.1 solara pandas
```

---

## Vérifier l'installation

Pour vérifier que les dépendances principales sont correctement installées :

```powershell
python -c "import mesa, solara, pandas; print(mesa.__version__)"
```

La version actuellement utilisée dans le projet doit afficher :

```text
3.5.1
```

---

# Générer le fichier requirements.txt

Après installation ou ajout de nouvelles dépendances, il est possible de sauvegarder les versions utilisées :

```powershell
pip freeze > requirements.txt
```

Cela permet aux autres collaborateurs de reproduire le même environnement avec :

```powershell
pip install -r requirements.txt
```

---

# Lancer les simulations

Toutes les commandes se lancent **depuis la racine du dépôt, avec l'environnement virtuel activé** :

```powershell
.\.venv\Scripts\Activate.ps1
```

> Sans le `.venv` activé, `solara` ou `python` peuvent utiliser le Python global, avec d'autres versions de Mesa et de Solara que celles du projet.

## 1. L'interface graphique (Solara)

```powershell
solara run app.py
```

Ouvrir ensuite http://localhost:8765 dans un navigateur.

- Si le terminal affiche `error while attempting to bind on address ... 8765`, une autre instance tourne déjà : l'arrêter, ou lancer sur un autre port avec `solara run app.py --port 8766`.
- Si l'application plante après la modification d'un fichier pendant que le serveur tourne (`ImportError: cannot load module more than once`), arrêter le serveur (`Ctrl + C`) et le relancer : le rechargement automatique de Solara ne supporte pas numpy.

## 2. Une simulation en Python

Le modèle s'utilise sans interface, par exemple dans un script ou un notebook :

```python
from drone_swarm.model import SwarmModel

model = SwarmModel(width=30, height=30, n_drones=5, comm_enabled=True, seed=42)
while model.running:          # s'arrête dès que tous les survivants sont trouvés
    model.step()

print("Mission terminée en", model.finished_at, "ticks")
print(model.datacollector.get_model_vars_dataframe().tail())   # indicateurs tick par tick
```

Tous les paramètres décrits plus bas peuvent être passés de cette façon. On peut aussi créer un objet `Params` (`drone_swarm/config.py`) : `SwarmModel(Params(n_drones=3))`.

## 3. Les expériences (comparaison des scénarios)

```powershell
python run_experiments.py
```

Ce script lance environ 1 850 simulations avec `mesa.batch_run`, sur tous les cœurs du processeur (environ 20 min). Il compare :

- les **3 configurations de communication** (sans, locale, étendue), aux **2 échelles** du projet ;
- la **portée radio** (de 1 à 161 cases) ;
- le **nombre de drones** (1 à 12), avec et sans communication.

Les résultats sont écrits dans `results/` (dossier ignoré par git) :

| Fichier | Contenu |
|---|---|
| `found_vs_time.png` | % de survivants trouvés au cours du temps |
| `missions_completed.png` | % de missions terminées au cours du temps |
| `comm_range.png` | durée de la mission selon la portée radio |
| `n_drones.png` | durée de la mission selon le nombre de drones |
| `resultats.txt` | tableaux de résultats |
| `*.csv.gz` | données brutes, une ligne par tick et par simulation |

Options utiles :

```powershell
python run_experiments.py --quick
```

Essai rapide : 10 cartes par configuration (quelques minutes).

```powershell
python run_experiments.py --plots-only
```

Refait les graphiques et les tableaux à partir de `results/*.csv.gz`, sans resimuler.

```powershell
python run_experiments.py --seeds 200 --processes 4
```

Plus de cartes par configuration, sur 4 processus.

**Les deux échelles.** La grille fait toujours 30 × 30 cases, mais on peut l'interpréter de deux façons :

| | Simulation 1 (sujet) | Simulation 2 |
|---|---|---|
| Une case | 5 m (secteur de 150 m × 150 m) | 30 m (secteur de 900 m × 900 m) |
| Un tick | 1 s | 30 s |
| Batterie (28 min) | 1 680 ticks : ne contraint jamais | 56 ticks : retours fréquents à la base |
| Détection (15 m) | 3 cases | 0 case (seulement la case survolée) |
| Communication locale / étendue (805 m) | 5 / 161 cases | 4 / 26 cases |

**Mesure.** Une simulation tourne jusqu'à ce que tous les survivants soient trouvés : on compare la **durée de la mission** (médiane et quartiles) et la courbe des survivants trouvés au cours du temps. La tempête du scénario n'est que le contexte : la recherche a lieu après.

## 4. Les tests

```powershell
pytest
```

Plus de 130 tests vérifient notamment la génération des cartes, la sécurité de la batterie (aucun drone ne tombe en panne), la communication, l'égalité exacte des modes séquentiel et asyncio, l'analyse des expériences et l'interface.

---

# L'interface

L'interface est organisée en deux zones.

**Le panneau de gauche :**

- *Controls* : **▶** lance ou met en pause la simulation, **Step** avance d'un tick, **Reset** recrée une simulation avec les paramètres choisis. *Play Interval* règle la vitesse d'animation.
- *Model Parameters* : les paramètres décrits dans la section suivante.
  - Un nouveau réglage n'est pris en compte qu'après **Reset**.
  - Solara n'affiche pas la valeur d'un curseur : les valeurs choisies sont rappelées en bas du tableau de bord.

**La zone principale, onglet Page 0 :**

- **La carte de la ville** :

| Symbole | Signification |
|---|---|
| Case gris foncé | ruines : vol interdit |
| Case gris clair | zone encore inconnue de tous les drones |
| Case bleu clair | zone explorée par au moins un drone |
| Carré vert | la base (zone de survie, recharge) |
| Triangle bleu / orange / vert | drone en exploration / en retour à la base / en recharge |
| Croix rouge | survivant pas encore trouvé |
| Rond jaune | survivant trouvé par un drone |
| Rond vert | survivant rapporté à la base |
| Trait violet | lien radio entre deux drones à portée |
| Pointillés bleus | case inexplorée visée par un drone |
| « ×5 » près de la base | nombre de drones posés à la base |

- **Les courbes** : % de survivants trouvés, % rapportés à la base, % de la carte explorée.
- **Le tableau de bord** : nombre de survivants trouvés, état des drones, messages reçus, déplacements bloqués, puis rappel des paramètres. Quand la mission est terminée, il affiche sa durée.

**L'onglet Page 1 :** le nombre cumulé de messages reçus et de déplacements bloqués par l'anti-collision.

> L'interface utilise l'échelle 2 (case de 30 m, tick de 30 s, batterie de 56 ticks), sur une grille de 30 × 30 cases.

---

# Les paramètres

Ils sont définis dans `drone_swarm/config.py` (classe `Params`). La colonne « Interface » indique ceux qui ont un curseur dans Solara. Les effets chiffrés viennent de `run_experiments.py`.

## Environnement

| Paramètre | Interface | Défaut | Ce qu'il change | Effet |
|---|---|---|---|---|
| `width`, `height` | fixé à 30 | 10 (30 dans l'interface) | taille de la grille, en cases | Plus grand : plus de cases à explorer et des trajets plus longs. Avec une petite batterie, les cases trop éloignées de la base deviennent inaccessibles. |
| `base` | non | centre | position de la base | Au centre, un drone de 56 ticks de batterie atteint 99 % de la carte ; depuis un coin, seulement 45 %. |
| `obstacle_ratio` | Ruines | 0,15 | proportion de cases en ruines | Plus de ruines : plus de détours. Le générateur garantit que toutes les cases libres restent atteignables depuis la base. |
| `n_survivors` | Survivants | 10 | nombre de survivants immobiles | La mission dure jusqu'au dernier survivant trouvé : plus il y en a, plus il est probable que l'un d'eux soit dans un recoin éloigné de la base. |
| `seed` | Graine | aucune (42 dans l'interface) | graine aléatoire : carte, survivants et décisions | Même graine = même carte **et** même déroulement, ce qui permet de comparer deux réglages sur la même ville. |
| `max_ticks` | non | 5 000 | limite de sécurité | La simulation s'arrête avant, dès que tout est trouvé. La limite ne sert que si un survivant est hors de portée de la batterie (environ 8 % des cartes à l'échelle 2). |

## Drones

| Paramètre | Interface | Défaut | Ce qu'il change | Effet |
|---|---|---|---|---|
| `n_drones` | Drones | 5 | taille de l'essaim | Plus de drones : mission plus courte, avec un rendement décroissant (échelle 1, communication locale : 260 s avec 1 drone, 65 s avec 5, 36 s avec 12). Plus de drones donne aussi plus de risques de se gêner. |
| `battery_ticks` | non | 56 (28 min de vol) | autonomie | Un drone rentre quand `batterie < distance à la base + 2`. Il ne peut donc s'éloigner qu'à environ la moitié de son autonomie : avec 56 ticks, 28 cases. |
| `recharge_ticks` | non | 10 (5 min) | durée d'une recharge complète | Un drone reste à la base jusqu'à être plein. Plus long : moins de drones en vol en même temps. |
| `detection_radius` | Détection | 0 | rayon de détection, en cases (distance de Manhattan) | Un survivant est repéré dès qu'il est dans ce rayon. Toutes les cases du rayon comptent comme explorées : avec un rayon de 3, un drone balaie 25 cases à chaque passage au lieu d'une. |
| `strategy` | Stratégie | `frontier` | règle d'exploration | `frontier` : chaque drone vise la case inconnue la plus proche (chemin le plus court en évitant les ruines), et évite les cibles annoncées par les autres. `random` : déplacement au hasard. Les mêmes cases sont sans cesse revisitées : sur 10 cartes (échelle 2), aucune n'est entièrement fouillée en 5 000 ticks, alors que `frontier` termine en 490 ticks environ. |

## Communication

| Paramètre | Interface | Défaut | Ce qu'il change | Effet |
|---|---|---|---|---|
| `comm_enabled` | Communication | activée | partage d'informations entre drones | Les drones à portée échangent à chaque tick les cases explorées, les survivants repérés et leur cible. Sans communication, chaque drone doit explorer toute la carte seul : la mission est **2,6 fois plus longue** à l'échelle 2 (10 h 44 contre 4 h 07 de recherche) et 1,3 fois plus longue à l'échelle 1 (86 s contre 68 s). Les drones se gênent aussi davantage (2,5 fois plus de déplacements bloqués à l'échelle 2). |
| `comm_range` | Portée radio | 4 | portée radio, en cases (distance à vol d'oiseau) | Plus de portée : l'information circule plus vite, avec un rendement décroissant (échelle 1 : 86 s sans communication, 68 s à 5 cases, 60 s à 13 cases, puis plus de gain jusqu'à 161). Avec 0, seuls les drones sur la même case, donc à la base, échangent. Les informations se propagent de proche en proche : un drone retransmet ce qu'il a appris. |

## Exécution

| Paramètre | Interface | Défaut | Ce qu'il change | Effet |
|---|---|---|---|---|
| `async_mode` | Asyncio | activé | chaque drone est une coroutine asyncio, avec sa boîte aux lettres (`asyncio.Queue`) | **Aucun effet sur les résultats** : les tests vérifient que les modes asyncio et séquentiel donnent exactement la même simulation. Ce paramètre ne sert qu'à montrer le fonctionnement concurrent. |

## Règles fixes du modèle (non réglables)

- **Déplacement** : une case par tick, horizontalement ou verticalement, jamais sur une ruine.
- **Tick en deux phases** :
  - chaque drone lit ses messages, décide et envoie, sans que personne ne bouge ;
  - puis tous les déplacements sont appliqués ensemble.
- **Priorité des comportements (subsomption)** : recharge > retour à la base > exploration.
- **Anti-collision** : un drone en exploration n'entre pas dans une case occupée ou déjà réservée par un autre drone ; il s'écarte sur une case voisine libre. La base et les drones qui rentrent sont exemptés, pour qu'un retour ne soit jamais retardé.
- **Rapport** : un survivant est « rapporté » quand un drone qui le connaît se pose à la base.

---

# Arrêter la simulation

Dans le terminal :

```text
Ctrl + C
```

---

# Désactiver l'environnement virtuel

Lorsque le développement est terminé :

```powershell
deactivate
```

---

# Workflow de développement

Avant de commencer à travailler :

```powershell
git pull
```

Activer ensuite l'environnement :

```powershell
.\.venv\Scripts\Activate.ps1
```

Installer les éventuelles nouvelles dépendances :

```powershell
pip install -r requirements.txt
```

Après modification du projet :

```powershell
git status
```

Puis :

```powershell
git add .
```

Créer un commit :

```powershell
git commit -m "Description des modifications"
```

Et envoyer les modifications :

```powershell
git push
```

---

# Gestion des branches Git

Afin d'éviter de travailler directement sur la branche principale, il est possible de créer une branche pour chaque fonctionnalité.

Exemple :

```powershell
git checkout -b feature/drone-movement
```

Après les modifications :

```powershell
git add .
git commit -m "Ajout du déplacement des drones"
git push -u origin feature/drone-movement
```

Quelques exemples de noms de branches :

```text
feature/drone-movement
feature/survivor-detection
feature/map-generation
feature/drone-communication
feature/visualization
fix/collision
```

---

# Mise à jour des dépendances

Lorsqu'une nouvelle bibliothèque est ajoutée au projet :

```powershell
pip install nom_de_la_bibliotheque
```

Puis mettre à jour :

```powershell
pip freeze > requirements.txt
```

Le fichier `requirements.txt` doit ensuite être ajouté au prochain commit.

---

# Configuration Git recommandée

Le dossier `.venv` ne doit pas être envoyé sur Git.

Le fichier `.gitignore` devrait notamment contenir :

```gitignore
# Virtual environment
.venv/
venv/

# Python
__pycache__/
*.py[cod]
*.pyd

# IDE
.vscode/
.idea/

# OS
.DS_Store
Thumbs.db

# Pytest
.pytest_cache/

# Environment variables
.env
```

---

# Concepts principaux

## Agent

Un agent représente une entité autonome de la simulation.

Dans notre cas, les principaux agents pourront être :

- des drones ;
- des survivants ;
- éventuellement des obstacles ou d'autres éléments dynamiques.

Chaque drone pourra disposer de son propre état et de ses propres règles de comportement.

---

## Modèle

Le modèle représente l'environnement global de la simulation.

Il est notamment responsable :

- de la création des agents ;
- de la gestion de l'environnement ;
- de l'évolution temporelle de la simulation ;
- de la collecte des statistiques ;
- de la gestion des conditions de début et de fin de simulation.

---

## Simulation multi-agents

Contrairement à un programme centralisé classique, chaque drone peut prendre des décisions en fonction :

- de son environnement local ;
- de ses connaissances ;
- des informations reçues d'autres agents ;
- des règles définies dans son comportement.

Des comportements complexes peuvent alors émerger à partir de règles individuelles relativement simples.

---

# Indicateurs possibles

Afin d'évaluer les performances des différentes stratégies, plusieurs métriques pourront être utilisées :

- nombre de survivants trouvés ;
- temps nécessaire pour trouver tous les survivants ;
- pourcentage de la carte explorée ;
- nombre de déplacements effectués ;
- zones explorées plusieurs fois ;
- distance parcourue par chaque drone ;
- nombre de communications entre drones ;
- efficacité globale de l'essaim.

Ces informations pourront notamment être enregistrées et analysées à l'aide de **Pandas** et des outils de collecte de données proposés par **Mesa**.

---

# Évolutions possibles

Plusieurs fonctionnalités pourront être ajoutées progressivement :

- génération aléatoire de cartes ;
- obstacles ;
- différents types de terrains ;
- batteries limitées pour les drones ;
- stations de recharge ;
- communication limitée en distance ;
- perte de communication ;
- partage d'une carte commune ;
- algorithmes de recherche différents ;
- comparaison entre stratégies ;
- intelligence collective ;
- apprentissage automatique ;
- optimisation de la répartition des drones ;
- apparition aléatoire de survivants ;
- interface permettant de modifier les paramètres de la simulation ;
- visualisation de statistiques en temps réel.

---

# Commandes utiles

Créer l'environnement :

```powershell
python -m venv .venv
```

Activer l'environnement :

```powershell
.\.venv\Scripts\Activate.ps1
```

Installer les dépendances :

```powershell
pip install -r requirements.txt
```

Vérifier Mesa :

```powershell
python -c "import mesa; print(mesa.__version__)"
```

Vérifier les principales bibliothèques :

```powershell
python -c "import mesa, solara, pandas; print(mesa.__version__)"
```

Sauvegarder les dépendances :

```powershell
pip freeze > requirements.txt
```

Lancer les expériences :

```powershell
python run_experiments.py
```

Lancer les tests :

```powershell
pytest
```

Lancer une application Solara :

```powershell
solara run app.py
```

Désactiver l'environnement :

```powershell
deactivate
```

---

# État actuel

Le simulateur est complet et testé (plus de 130 tests, tous au vert) :

- **Environnement** : grille de 30 × 30 cases, ruines générées aléatoirement, toutes les cases libres atteignables depuis la base, 10 survivants immobiles.
- **Drones** :
  - batterie limitée, retour et recharge à la base ;
  - exploration par frontière ;
  - réservation de cibles pour se répartir la carte ;
  - anti-collision avec esquive.
- **Communication** : partage, entre drones à portée, des cases explorées, des survivants repérés et des cibles. Les informations se propagent de proche en proche. La communication s'active et se désactive, et sa portée est réglable.
- **Exécution concurrente** : chaque drone est une coroutine asyncio. Le résultat est identique à la version séquentielle de référence, ce que vérifient les tests.
- **Interface** : visualisation Solara de la carte, des courbes et des paramètres.
- **Expériences** : comparaison des configurations de communication, de la portée radio et du nombre de drones, aux deux échelles du projet.

**Résultat principal** : le partage d'information raccourcit nettement la recherche.

- Durée médiane de la mission à l'échelle 1 : 86 s sans communication, 68 s avec communication locale.
- Durée médiane à l'échelle 2 : 10 h 44 sans communication, 4 h 07 avec communication locale.
- 5 drones qui communiquent vont plus vite que 8 drones qui ne communiquent pas.

Pistes d'extension : communication imparfaite (pertes, retards), autres stratégies d'exploration, recharge partielle, base servant de relais d'information.

---

# Auteurs

**Alex Marchetto**  
**Alexis Rebelo**

Projet réalisé dans le cadre d'un travail sur l'**Intelligence Artificielle et les Systèmes Complexes**.