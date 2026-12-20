# Retrothèque

Gestionnaire moderne de **gamelists et de médias pour Batocera** : voir d'un coup d'œil l'état de chaque système, savoir quels jeux vous possédez et lesquels manquent, compléter les fiches en un clic, nettoyer sans risque.

> Interface en français. Aucun jeu ni BIOS n'est fourni ou téléchargé : Retrothèque gère les fichiers que vous possédez. Projet indépendant, non affilié à Batocera ni aux sources citées.

![Tableau de bord : tous les systèmes et leur avancement](docs/captures/tableau.jpg)

| Collection d'un système | Fiche d'un jeu |
|---|---|
| ![Collection Super Nintendo en grille](docs/captures/collection.jpg) | ![Fiche de Super Metroid](docs/captures/fiche.jpg) |

<details>
<summary>Voir aussi : la liste des jeux manquants</summary>

![Jeux manquants, filtrables par région](docs/captures/manquants.jpg)

</details>

---

## Démarrage

1. **Python 3.10 ou plus récent** est le seul prérequis : aucune bibliothèque à installer.
2. Téléchargez le projet (**Code → Download ZIP**) et décompressez-le. Sous Windows, double-cliquez sur **`Retrotheque.bat`** ; sous Linux ou macOS, lancez `sh retrotheque.sh`. L'interface s'ouvre dans votre navigateur (`http://127.0.0.1:8765`).
3. Au premier lancement, indiquez le dossier `roms` de votre Batocera (par exemple `\\BATOCERA\share\roms`), d'un NAS ou d'un disque : les emplacements habituels sont proposés automatiquement.
4. Facultatif : renseignez vos comptes (ScreenScraper, EmuMovies, DeepL, RetroAchievements…) dans **Réglages**. Ils sont enregistrés en clair dans `config.json`, sur votre ordinateur : **ne partagez jamais ce fichier**.

Pour quitter, fermez la fenêtre noire.

```powershell
python retrotheque.py --port 9000 --no-browser    # options disponibles
python retrotheque.py --roms D:\copie\roms        # travailler sur un autre dossier, sans toucher aux réglages
```

## Ce que fait Retrothèque

| | |
|---|---|
| **Tableau de bord** | Tous vos systèmes avec leur vrai nom, constructeur et année, le nombre de jeux, la part décrite, la complétude du catalogue. |
| **Identification** | La machine est reconnue d'après le nom du dossier (catalogue officiel Batocera, 270 systèmes). Les jeux sont identifiés par **CRC** (lu dans l'en-tête des ZIP, donc instantané) ou par nom, à partir des listes No-Intro, Redump, FBNeo et MAME. |
| **Jeux manquants** | Liste complète du système en mode « 1G1R » : variantes régionales regroupées, bêtas, prototypes et hacks masqués, filtres par région, export CSV. |
| **Fiche jeu** | Fichier, nom officiel, description, tous les médias. Édition directe, glisser-déposer d'images, navigation au clavier (`Alt+←/→`, `Ctrl+S`, `Échap`). |
| **Scraping comparatif** | Un clic interroge toutes les sources : les propositions apparaissent côte à côte et vous choisissez champ par champ, image par image. |
| **Compléter automatiquement** | Remplit en tâche de fond tous les jeux incomplets (ou votre sélection) selon vos priorités. Seuls les champs vides sont remplis, sauf réglage contraire. |
| **Nettoyage** | Entrées sans fichier, entrées en double (**fusionnées** sans perte), liens cassés, jeux absents de la gamelist, médias orphelins, restes d'ARRM, copies `(1)` au contenu identique (vérifié fichier par fichier dans les ZIP), dossiers d'autres logiciels. Tout est présenté avant d'être appliqué. |
| **Rangement des médias** | Tous les dossiers sont rangés de la même manière, selon la convention de Batocera : `images/<jeu>-image.png`, `-thumb`, `-marquee`, `-boxart`…, `videos/<jeu>-video.mp4`, `manuals/<jeu>-manual.pdf`. Les médias rangés ailleurs (`media/videos/<set>.mp4`, `media/box3d`, dossiers LaunchBox `Box - 3D/Europe/<Titre>-01.png`…) sont retrouvés, liés, puis déplacés au bon endroit. |
| **Variantes** | Les versions d'un même jeu (régions, révisions, clones arcade, copies) sont regroupées ; la meilleure selon vos régions préférées devient la version principale. Vous pouvez n'afficher qu'une carte par jeu, **masquer** les autres dans Batocera (réversible) ou écarter hacks, bêtas, prototypes et mauvais dumps (vers la corbeille). Les traductions françaises ne sont jamais écartées. |
| **Romsets arcade** | Vérifie chaque ZIP contre le romset exact attendu par l'émulateur (FBNeo 1.0.0.03 : DAT fourni par Batocera dans `bios/fbneo` ; MAME 0.285 : DAT à indiquer), puis **reconstruit** les sets incomplets ou mal nommés à partir de toutes les ROM que vous possédez déjà, au format non fusionné ou séparé. |
| **Collections** | Regroupe des jeux de plusieurs systèmes dans un menu de Batocera : CPS-1/2/3 (carte arcade lue dans le DAT), Neo Geo, tous les Mario, un genre… Les règles sont mémorisées : « Tout mettre à jour » intègre les nouveaux jeux. |
| **Français** | ScreenScraper fournit les descriptions en français ; les autres sont traduites par DeepL (offre gratuite), à la demande, automatiquement pendant le scraping, ou en lot pour tout un système. |
| **Supprimer un jeu** | Depuis sa fiche (icône corbeille) ou pour une sélection : fichier(s) du jeu (y compris pistes `.bin` et disques d'un `.m3u`), médias, décor et entrée de gamelist. Un parent ou un BIOS arcade nécessaire à un autre jeu est protégé. |
| **Décors (bezels)** | Onglet « Décors » : installe les décors de The Bezel Project pour vos jeux, au format des décorations Batocera, en les nommant exactement comme vos fichiers. Retire les décors sans jeu. Dans Batocera : Paramètres des jeux → Décoration → « thebezelproject ». |
| **Jeux introuvables** | Une fiche dont le fichier n'est plus dans le dossier est signalée « Jeu introuvable » (ses images restent visibles). Le nettoyage « Rattacher les fiches aux fichiers renommés » reporte la fiche sur le fichier actuel quand le jeu a été renommé, converti (.iso → .rvz/.chd) ou regroupé dans un .m3u. |
| **Incontournables** | Onglet par système : classe vos jeux selon leur notoriété (votes de la communauté LaunchBox pondérés par la note) et garde les 25, 50, 100, 250… premiers (et vos favoris) ; les autres sont masqués dans Batocera (réversible) ou supprimés. |
| **Favoris** | Cœur sur chaque jaquette et dans la liste ; filtre « Favoris ». |
| **Systèmes masqués** | Bouton « Masquer » sur la page d'un système ; filtre « Masqués » dans la barre latérale pour les retrouver. |
| **Page Batocera** | Nouveautés de chaque version (notes officielles) avec la liste exacte des nouveaux systèmes ; vérification des BIOS selon la liste officielle de votre version de Batocera (mise à jour avec elle) et import depuis un dossier. |
| **Recherche globale** | `Ctrl+K` (ou Entrée dans le champ du haut) : cherche un jeu dans tous les systèmes et l'ouvre directement. |
| **À identifier** | Onglet par système : jeux sans fiche, sans description ou non reconnus, avec la meilleure correspondance LaunchBox et un indice de confiance ; les propositions sûres sont pré-cochées et se valident en un clic. |
| **RetroAchievements** | Avec votre identifiant et votre clé d'API web : badge 🏆 sur les jeux qui ont des succès, votre progression, filtre « Avec succès ». |
| **Logos** | Logos des systèmes lus dans votre thème Batocera (dossier `themes` voisin de `roms`). Vous pouvez aussi déposer les vôtres dans `web/logos/<système>.svg` ; sans logo, un badge est affiché. |
| **Recharger Batocera** | Demande à EmulationStation de relire les gamelists (API web de Batocera, port 1234). |

## Sources de données

| Source | Compte | Apporte |
|---|---|---|
| **Wikipédia (FR)** | aucun | Descriptions **en français** (introduction de l'article du jeu, licence CC BY-SA) |
| **EmuMovies** | compte membre (vidéos : membres « supporters ») | Vidéos de jeu et manuels, via le FTP membres (comme EmuMoviesSync) |
| **LaunchBox** | aucun (base téléchargée une fois, ~110 Mo) | Médias de grande qualité : boîtes 2D et 3D, dos, logos, fanarts, supports ; descriptions (anglais) |
| **Libretro** | aucun | Jaquettes, captures, écrans-titres, logos ; genre, développeur, éditeur, année, joueurs |
| **ArcadeDB** | aucun | Arcade : historique, captures, marquees, flyers, vidéos |
| **ScreenScraper** | identifiants **développeur** + compte utilisateur | La source la plus riche : textes **en français**, plus de 20 types de médias |
| **TheGamesDB** | clé API gratuite | Descriptions (anglais), jaquettes recto et verso, fanarts |
| **IGDB** | Client ID et secret Twitch gratuits | Résumés (anglais), couvertures HD, artworks |

**ScreenScraper** exige, en plus de votre compte, des identifiants « développeur » propres au logiciel. Ils sont gratuits : demandez-les sur le forum de screenscraper.fr (rubrique API). Saisissez-les ensuite dans **Réglages → Sources**, puis cliquez sur **Tester**.

**Sans identifiants développeur ScreenScraper**, l'ordre conseillé pour les textes est : Wikipédia (français) → LaunchBox traduit par DeepL. Autre possibilité pour profiter de ScreenScraper : lancer le scraper intégré de Batocera (Menu → Scraper), qui possède ses propres identifiants, puis gérer le résultat dans Retrothèque.

**DeepL** (traduction) : créez un compte « DeepL API Free » sur deepl.com/pro-api (500 000 caractères gratuits par mois, environ 800 descriptions), puis collez la clé dans **Réglages → Descriptions en français**.

## Arcade : FBNeo, MAME et romsets

- **FBNeo** couvre l'essentiel de l'arcade 2D (CPS-1/2/3, Neo Geo, Toaplan, Cave, Sega System 16/18, Taito…) et c'est le cœur à privilégier pour ces jeux. **MAME** reste indispensable pour ce que FBNeo n'émule pas : jeux au pistolet (Area 51, CarnEvil…), cartes 3D, Konami GX, Sony ZN, etc.
- Chaque version d'émulateur attend un romset précis. Pour Batocera v43 : **FBNeo 1.0.0.03** et **MAME 0.285**. L'onglet *Romset* vérifie chaque ZIP et indique : correct, incomplet, mauvaise version, copie, inconnu de cette version, parent ou BIOS absent.
- **Reconstruire** recrée les sets fautifs à partir des ROM trouvées dans tous vos dossiers arcade (et dans les dossiers sources que vous ajoutez). Les anciens ZIP partent dans la corbeille. Une ROM que vous ne possédez nulle part ne peut pas être recréée : ces sets sont listés.
- **DAT MAME 0.285** : générez-le avec `mame.exe -listxml > mame0285.xml` (MAME 0.285 pour Windows, sur mamedev.org), puis indiquez le fichier dans l'onglet *Romset* du dossier `mame`.

## Sécurité de vos données

- **Rien n'est jamais perdu** : toutes les balises et tous les attributs de la gamelist sont conservés, y compris ceux que Retrothèque ne connaît pas.
- **Sauvegarde automatique** de la gamelist avant chaque écriture, dans `sauvegardes/<système>/`. Restauration en un clic (onglet *Sauvegardes*).
- **Écriture atomique** : la gamelist n'est jamais à moitié écrite.
- **Aucune suppression directe** : si vos jeux sont sur un NAS avec corbeille réseau (`#recycle` : Synology, UGREEN…), les fichiers supprimés y partent et se restaurent depuis le NAS. Sans corbeille réseau, Retrothèque utilise sa propre corbeille (`corbeille/<date>/`), purgée au bout de 30 jours (réglable) et restaurable depuis les réglages.
- Le serveur n'écoute que sur votre ordinateur (`127.0.0.1`).

> ⚠️ EmulationStation réécrit les gamelists quand il s'arrête (temps de jeu, favoris…). Faites vos modifications pendant qu'il tourne, puis cliquez sur **Recharger Batocera**, plutôt que d'éteindre la console juste après une grosse modification.

## Fichiers

```
retrotheque/
├─ Retrotheque.bat          lanceur Windows
├─ retrotheque.sh           lanceur Linux / macOS
├─ retrotheque.py           point d'entrée
├─ config.json              vos réglages (créé au premier enregistrement ; contient vos identifiants)
├─ app/
│  ├─ server.py             serveur local et API
│  ├─ library.py            logique : systèmes, fiches, scraping
│  ├─ gamelist.py           lecture et écriture des gamelist.xml (sans perte)
│  ├─ scanner.py            inventaire des fichiers, empreintes CRC
│  ├─ dats.py               listes complètes (DAT libretro, MAME, Batocera), 1G1R
│  ├─ media.py              conventions de nommage des médias
│  ├─ cleaner.py            analyse, nettoyage, rangement, variantes
│  ├─ arcade.py             romsets arcade : vérification et reconstruction
│  ├─ launchbox.py          base LaunchBox locale
│  ├─ collections_es.py     collections personnalisées d'EmulationStation
│  ├─ translate.py          traduction DeepL
│  ├─ scrapers/             une source = un fichier
│  └─ data/                 catalogue des systèmes, correspondances DAT
├─ web/                     interface (HTML, CSS, JavaScript natif)
├─ tools/build_catalog.py   régénère le catalogue des systèmes
├─ sauvegardes/             copies des gamelists
└─ corbeille/               fichiers retirés
```

Le cache (listes DAT téléchargées, empreintes CRC, aperçus) est rangé sur le disque local : `%LOCALAPPDATA%\Retrotheque\cache`. Il peut être supprimé à tout moment.

## Entretien

- **Nouveau système Batocera** : `python tools/build_catalog.py` (nécessite `pip install pyyaml`) relit la liste officielle des systèmes de Batocera.
- **Associer une liste DAT à un système** : ajoutez une ligne dans `app/data/libretro_map.json`, puis relancez `build_catalog.py`. Les chemins `mame:…` (code et listes de logiciels de MAME) et `batocera:_info.txt` sont aussi acceptés.
- **Mettre à jour une liste de jeux** : bouton *Mettre à jour* dans l'onglet *Manquants*.
- **Ajouter une source** : créez une classe dans `app/scrapers/` (méthode `search` qui renvoie des `Candidate`), puis déclarez-la dans `app/scrapers/__init__.py`.

## Licence et crédits

Code sous licence [MIT](LICENSE). Le catalogue des systèmes est établi à partir des listes publiques de [Batocera](https://github.com/batocera-linux/batocera.linux) ; les listes de jeux viennent de [libretro-database](https://github.com/libretro/libretro-database). Les textes et images récupérés restent soumis aux conditions de chaque source. Les marques citées appartiennent à leurs propriétaires.
