# Feuille de route — storage

Ce fichier est lu par une machine : `validate-app.sh` refuse de déployer s'il manque ou s'il ne
contient aucun lot au format ci-dessous, et `app-test.sh` lit la commande de test. Garder les titres
tels quels.

L'analyse de l'ergonomie et les décisions du propriétaire (Q1 à Q6, 2026-10-11) sont dans
`to_do_storage.md`, à côté de ce fichier. Ce fichier était à la racine du dépôt du lab jusqu'au
2026-10-31. Son en-tête est périmé : les lots 0 à 2 sont fusionnés et en service, la branche
`ergonomie` n'existe plus, et l'app est hors `DEBUG`.

Les lots ci-dessous reprennent son plan, corrigé selon les décisions, plus les constats de l'analyse
du 2026-10-31 (vue d'ensemble : `to_do_global.md`). **Dix apps et une extension de navigateur consomment l'API, plus l'interface de storage (README § 3) : aucune route
existante ne doit changer de forme.** [C] constaté, [D] déduit.

## Commande de test
python manage.py test --settings=config.settings_test api

## Lot 1 — Lots 0, 1 et 2 de to_do_storage.md : contenu neutralisé, gestes usuels   ·   statut : livré
**Objectif :** contenu actif neutralisé (`api/content_safety.py`) ; sélection, clavier, menu
contextuel, suppression annulable, glisser-déposer, file d'envoi, conflits de nom.
**Tâches :**
- [x] Lot 0 (`39ee305`), lot 1 (`b6015dc`), lot 2 (`9613b2e`) ; refus d'un `kid` inconnu (`c35f0dd`)
**Tests à passer avant de clore le lot :**
- [x] 49 tests backend (route de contenu) ; 81 tests vitest (`logic/`)
- [x] `LAB_ROOT=$PWD bash storage/frontend/e2e/jouer-gestes.sh --deploye` : 25 gestes
**Vérifié le :** 2026-10-11 (gestes rejoués contre le déployé, cloisonnement 3/3) ; relevé le 2026-10-31 : version en service = `c35f0dd`.

## Lot 2 — `?token=` retiré, gabarit front et ports   ·   statut : livré
**Objectif :** un jeton en paramètre d'URL ne permet plus rien (chantier T4, puis chantier failles I4 : le repli est supprimé).
**Constat [C] :** `?token=` est accepté sur toutes les routes et toutes les méthodes, partages
compris (`api/authentication.py:105`). Les trois frontends qui s'en servent (arbre-genealogique,
atelier-3d, craft-lab) n'en ont besoin que pour `GET …/content/`.
**Tâches :**
- [x] N'accepter `?token=` que pour `GET`/`HEAD` sur la route de contenu (`_query_token_allowed`,
  `api/authentication.py` : la vue résolue doit être `FileContentView`, donc indépendant du préfixe
  `SCRIPT_NAME`) ; ailleurs le paramètre est ignoré, l'en-tête Bearer reste lu partout — dépassé le 2026-11-01
- [x] Chantier failles, I4 : `?token=` n'est plus lu nulle part (`_query_token_allowed` et le repli retirés de `api/authentication.py`) ; seul l'en-tête Bearer reste. **À déployer après** arbre-genealogique, atelier-3d et craft-lab (secteur C)
- [x] Gabarit front (I2) : `tokenBases()`, PKCE, `loginRedirectUri` ; specs `token-scope`/`redirect-uri` sous vitest ; ports liés à `${LAB_BIND_ADDR:-127.0.0.1}` (I1)
**Tests à passer avant de clore le lot :**
- [x] `POST`, `DELETE` et `GET /api/shares/` avec `?token=` → refus (403, le refus habituel de
  cette API sans en-tête) ; aussi `POST /api/shares/`, `GET /api/me/`, liste `/api/files/<ns>/`,
  `DELETE …/content/…` ; `GET` et `HEAD …/content/…?token=` acceptés ; mauvais `azp` ou groupe
  refusé en `?token=` ; Bearer accepté sur toutes les routes (`api/tests/test_query_token.py`, 16 tests) — remplacé :
- [x] `?token=` refusé partout, `GET` et `HEAD …/content/…` compris, quel que soit le jeton ; Bearer accepté partout ; un `?token=` à côté d'un Bearer ne change rien (`api/tests/test_query_token.py`, 17 tests)
- [x] Images d'atelier-3d, craft-lab et arbre-genealogique vérifiées en navigateur réel ; Chromium du runner, photo d'un projet jetable, icônes du catalogue, média d'un arbre privé jetable — vérifié le 2026-11-01 (lab-runner, `e2e_member`)
**Vérifié le :** 2026-10-31 — `ESSAI_CMD='python manage.py test --settings=config.settings_test api'
bash chantiers/tests/essai.sh storage` : 65 tests OK (49 existants + 16). Même suite avec la
restriction neutralisée : 8 échecs, tous dans `test_query_token` (l'écart est bien détecté).
Consommateurs revérifiés par grep : les trois `mediaUrl`/`iconUrl` ne visent que
`/api/files/<ns>/content/<chemin>`. Navigateur réel : à faire après déploiement.
2026-11-01 — non déployé. Même commande : 66 tests OK ; avec l'`authentication.py` d'avant, 7 échecs (les refus de `?token=` sur le contenu). `vitest` : 88 tests OK ; image `storage-frontend:candidat` construite ; `docker compose config` : `host_ip: 127.0.0.1`. Grep `dev/` et `dev2/` : plus aucun `?token=` vers storage hors des trois apps du secteur C (corrigées, non déployées).
Statut passé à « livré » le 2026-11-08 (relecture de nuit) : toutes les tâches et tous les tests cochés, images vérifiées en navigateur le 2026-11-01 (commit `2e4e95c`), mis en service le même jour (section « Mise en service » plus bas ; conteneurs `storage-*` créés le 2026-11-01 à 04 h 18).

## Lot 3 — Tests de contrat de l'API existante   ·   statut : livré
**Objectif :** figer ce dont dépendent les consommateurs (dix apps et une extension au 2026-12-05), avant tout changement d'interface.
**Constat [C] :** aucun test pour :
- `POST`/`GET /api/files/<espace>/` et `?prefix=` ;
- `shares/*`, `members/*` ;
- la hiérarchie et son override ;
- `KEYCLOAK_SERVICE_WRITE_PREFIXES`.

Le README le dit lui-même (l. 270).
**Tâches :**
- [x] Tests de liste, de dépôt (201, remplacement au `POST`), de partages et membres, de préfixe de service et de hiérarchie — `backend/api/tests/test_contrat.py`, 47 tests (2026-12-05) : `/api/me/`, liste et `?prefix=`, dépôt (201, forme, remplacement avec nouveau blob, type deviné, 400 fichier absent / chemin invalide / trop gros, 404, 403 lecture seule), suppression 204 puis 404 ; partages (201, forme, minuscules, 400 nom invalide / déjà pris / nom de compte / parent refusé, `owned`/`member_of`/`tree`, suppression en cascade des fichiers, 400 avec enfants, 403 non-propriétaire, 404) ; membres (201, rôle par défaut, mise à jour du rôle en 201, 400, liste, 204 puis 404, perte d'accès) ; hiérarchie (rattacher, détacher, 400 cycle / soi-même / autrui / absent, aucun héritage de droits, ancêtre `accessible: false` sans voisins, `set_share_parent` qui déroge au propriétaire mais garde l'anti-cycle) ; comptes de service à préfixe (création au premier dépôt **et à la simple lecture de liste**, propriétaire `service:<client>`, 403 hors préfixe, partage humain existant sous le préfixe accessible, conteneur + rattachement + membres, suppression, pas de gestion des partages d'autrui) et à partage exact (lecture/écriture, 403 ailleurs, **partage non créé** : le fichier est alors déposé sans partage rattaché)
- [x] Vérifier le 500 annoncé sur un nom de partage en doublon (README l. 93) : probablement un 400 désormais [D] — **400** `{"name": […]}` [C], figé par `test_nom_deja_pris_400` ; README corrigé
- [x] README : section « stable » corrigée (`GET /api/shares/` clé `owned` et `PATCH /api/shares/<nom>/` sont utilisés par les apps à conteneur, pas par le seul frontend) ; longueur des noms de partage : **1** à 64 caractères [C], alors que le message d'erreur de `validators.py` et le README disaient 2 (README corrigé ; message laissé tel quel, ce lot ne change pas le code) ; section Tests à jour
**Tests à passer avant de clore le lot :**
- [x] `bash chantiers/tests/essai.sh storage` vert ; une mutation provoquée dans une vue fait rougir la suite
**Vérifié le :** 2026-12-05 — `essai.sh` est un script du dépôt du lab, absent de cet espace (pas de Docker non plus) : lancé à sa place la même commande, celle de « Commande de test », dans un venv Python 3.12 installé depuis `backend/requirements.txt` : `python manage.py test --settings=config.settings_test api` → **113 tests OK** (66 existants + 47). Mutations, une à la fois, code restauré par `git checkout` après chacune : dépôt en 200 au lieu de 201 (10 échecs), pas de remplacement au même chemin (1 erreur), `?prefix=` ignoré (1), rôle de membre non mis à jour (1), suppression d'un partage qui a des enfants (1 erreur), membre existant en 200 (1), mauvais propriétaire du partage auto-créé (3 + 1 erreur), préfixe non vérifié (`permissions.py`, 6), `tree` vide (2) : **9 mutations sur 9 détectées**. Remarques hors périmètre, pour un lot futur : un compte de service peut créer par `POST /api/shares/` un partage de n'importe quel nom libre, hors de son préfixe (il ne peut pas y écrire de fichier) ; la docstring de `discovery._access_of` dit qu'aucune app n'appelle `GET /api/shares/` avec un compte de service, ce qui est faux depuis les conteneurs.
Déployé au commit `429faee` (job `37aaa57bc7fcdac8`, succès) — le moteur indique de nouveau « tests backend : non lancés », signalé au lab (Sacha37420/lab-admin#10). `run_tests` après déploiement : cloisonnement 3/3 (job `0ba4293d51c7a4ea`).

## Lot 4 — Documentation pour les consommateurs   ·   statut : livré
**Objectif :** une app consommatrice trouve tout dans le README ; l'exemple de `.env` est juste.
**Tâches :**
- [x] README : retirer le renvoi vers `/api/schema/` et `/api/docs/` (404 hors DEBUG, l. 27) ; « runserver » → gunicorn (l. 283) ; tests (l. 270) ; §7 (sélection et gestes livrés) — fait le 2026-11-08 (travail de nuit, documentation seule)
- [x] Tableau des consommateurs : voie (jeton transmis, compte de service, préfixe), partage ou préfixe, routes utilisées — README § 3, « Les apps qui consomment l'API » (2026-12-05). Recompte : **huit apps** ont un `storage_client.py` ; le « neuf » de 2026-10-11 comptait l'interface de storage elle-même. Complété le 2026-12-05 d'après sso-lab#32 : `bilan-thermique`, `coffre-navigateur` (extension, hors du lab), `pro-domicile`, et les lectures du navigateur de conciergerie et tdfc — code de chacun relu
- [x] 2026-12-05 : y ajouter **pro-domicile** — réglage posé par l'administration du lab le même jour (préfixe `pro-domicile-` et conteneur `pro-domicile` dans `SHARES`), ligne du tableau et `.env.example` à jour — compte de service `pro-domicile-admin`, préfixe `pro-domicile-` (un partage par professionnel + un pour l'aide), demandé dans sso-lab#32. Aucun code à changer côté storage ; la variable gérée `KEYCLOAK_SERVICE_WRITE_PREFIXES` est posée par l'administration du lab. Reste, une fois le réglage posé : ajouter la paire à `.env.example`, retirer la mention « réglage demandé » du tableau
- [x] `.env.example` : `KEYCLOAK_TRUSTED_CLIENTS` ; tdfc, arbre et atelier passés de `SERVICE_WRITE_SHARES` à `SERVICE_WRITE_PREFIXES` ; `KEYCLOAK_REALM` et `KEYCLOAK_REQUIRED_GROUPS` ajoutés (présents en service, absents de l'exemple) — 2026-12-05. Valeurs déduites du code des apps [D] : la liste de confiance de l'exemple en compte 6 contre 8 relevés en service le 2026-10-31 ; les valeurs en service (variables gérées) ne sont pas lisibles depuis l'espace, l'écart reste à confirmer par l'administration du lab. Confirmé le 2026-12-05 (sso-lab#32) : 10 clients en service, tous encore utilisés ; `.env.example` reprend les valeurs réelles des trois listes
- [x] Mettre à jour l'en-tête de `to_do_storage.md`, et le texte de son lot 3 : corbeille et refus dans les partages d'app sont abandonnés (Q1, Q2) — 2026-11-08 : une ligne d'en-tête datée ajoutée (renvoi ici) ; le texte du lot 3 n'est pas réécrit (archive) ; 2026-12-05 : note datée en tête de ce lot 3 (Q1, Q2, renvoi au lot 5 ici)
**Tests à passer avant de clore le lot :**
- [x] Les clés Keycloak de `.env` et de `.env.example` sont les mêmes (valeurs mises à part) ; relecture du tableau des consommateurs contre leur code
**Vérifié le :** 2026-12-05 — clés : liste `env_list` du `.env` déployé (outil `lab`) comparée par `diff` aux clés `KEYCLOAK_*` de `.env.example` : 9 et 9, identiques (avant correction : `KEYCLOAK_REALM` et `KEYCLOAK_REQUIRED_GROUPS` manquaient). Tableau : relu contre le `backend/api/storage_client.py` de chacune des neuf apps (récupéré par `gh api`, appels `requests.*` relevés un par un) et contre le lot 2 pour les lectures du navigateur. Valeurs du `.env` en service non comparées (variables gérées, illisibles). Lot non clos : la tâche pro-domicile attend le réglage (sso-lab#32).
Repris le 2026-12-05 après la réponse de sso-lab#32 : les trois listes de `.env.example` comparées à celles relevées en service par l'administration (commentaire du ticket) — identiques ; clés : de nouveau 9 et 9 par `diff` avec `env_list`. Clients ajoutés au tableau relus contre leur code (`bilan-thermique/backend/api/storage_client.py`, `coffre-navigateur/src/lib/storage-client.js` et `src/background.js`). Déployé par le moteur du lab au commit `5913527` (job `7e6e708521038367`, succès, 09 h 55 UTC) ; le moteur indique « tests backend : non lancés » — rien à tester ici, ce lot ne touche que la documentation, mais l'écart est à signaler au lab. `run_tests` après déploiement : cloisonnement 3/3 (job `f47de9f4722cb53c`).

## Lot 5 — Déplacer, renommer, copier ; dossiers vides   ·   statut : à faire
**Objectif :** lot 3 de `to_do_storage.md`, sans corbeille (Q1) et sans refus dans les partages d'app (Q2).
⚙ Régime chantier : nouvelle interface consommée par plusieurs parties. Prérequis : lot 3 ci-dessus.
**Tâches :**
- [ ] `POST /api/files/<espace>/ops/` (move, copy, rename) ; objet `Folder` pour les dossiers vides
**Tests à passer avant de clore le lot :**
- [ ] Ceux de `to_do_storage.md` § Lot 3 ; les tests de contrat du lot 3 restent verts
**Vérifié le :**

## Lot 6 — Archive, informations, lien, espace occupé   ·   statut : livré
**Objectif :** lot 4 de `to_do_storage.md` (frontend seul) : archive zip côté client, panneau
« Informations », « Copier le lien », espace occupé par dossier.
Décidé le 2026-12-05 par le propriétaire : mené ici en **régime linéaire** (frontend seul, aucune route ni aucun backend touchés).
**Tâches :**
- [x] `logic/zip.ts` : écriture d'une archive zip sans compression (stockage), noms UTF-8, CRC-32, sans dépendance ajoutée (budget du bundle)
- [x] `logic/archive.ts` : chemins dans l'archive relatifs au dossier courant, normalisés NFC, doublons (même nom à la casse ou à la forme Unicode près) renommés « nom (2).ext » ; plafond annoncé de 2 Go, vérifié avant le premier octet téléchargé ; nom de l'archive
- [x] « Télécharger » : un seul fichier → téléchargement avec progression ; plusieurs éléments ou un dossier → archive avec progression et annulation
- [x] Panneau « Informations » (fichier : chemin, type, taille, créé, modifié, déposé par ; dossier : chemin, nombre de fichiers, taille, dernière modification)
- [x] « Copier le lien » : adresse de l'interface vers le dossier (et, pour un fichier, le dossier avec le fichier sélectionné) ; exige une connexion et un droit (Q4) ; l'ouverture du lien sélectionne le fichier
- [x] Espace occupé : par espace (existant) et par dossier courant
- [x] `e2e/gestes.spec.ts` : le geste « téléchargement groupé » (deux téléchargements séparés) remplacé par trois gestes — fichier seul tel quel ; archive de 3 fichiers et d'un sous-dossier relue par un lecteur zip propre au test et comparée aux octets servis par l'API ; panneau, « Copier le lien », réouverture du lien avec le fichier sélectionné
**Tests à passer avant de clore le lot :**
- [x] vitest : `zip.spec.ts` (archive relue par un lecteur indépendant du code : en-têtes, CRC, noms UTF-8, contenu octet par octet) ; `archive.spec.ts` (noms en double, accents NFC/NFD, casse, dossier courant, plafond) ; `info.spec.ts` (lignes du panneau, lien) ; `actions.spec.ts` à jour ; toute la suite verte
- [x] Archive produite par `zip.ts` relue par un outil tiers (`python3 -m zipfile -t` / `unzip -t`) : contenu identique octet par octet
- [x] `ng build` sans erreur, bundle initial sous le budget d'erreur (1 Mo)
- [x] Navigateur réel : archive de 3 fichiers et d'un sous-dossier, rouverte et comparée octet par octet ; le lien copié rouvre le bon dossier
**Vérifié le :** 2026-12-05 — `npx vitest run` : **116 tests OK** (88 existants, dont `actions.spec.ts` mis à jour, + 28 : `zip.spec.ts` 7, `archive.spec.ts` 11, `info.spec.ts` 7, `actions.spec.ts` +3) ; le lecteur de `zip.spec.ts` est écrit à part et vérifie le CRC par `zlib.crc32` de Node. Outil tiers : archive de 4 fichiers (dont 300 Ko binaires et un chemin accentué en sous-dossier) écrite par `zip.ts` sous Node, puis `python3 -m zipfile -t` et `unzip -t` sans erreur, contenus comparés aux originaux : identiques octet par octet, noms marqués UTF-8. `npx ng build` : sans erreur, bundle initial 567 ko (546 ko avant ; au-dessus de l'avertissement de 500 ko comme avant, sous l'erreur de 1 Mo) ; `tsc -p tsconfig.app.json` sans erreur ; `e2e/gestes.spec.ts` transpilé sans erreur de syntaxe. **Non lancé** : le navigateur réel — `jouer-gestes.sh` exige Docker et le conteneur `lab-runner`, absents de cet espace ; les trois gestes écrits pour ce test n'ont donc jamais tourné. Lot non clos tant qu'ils n'ont pas été joués (`LAB_ROOT=… bash storage/frontend/e2e/jouer-gestes.sh` depuis le lab, build local, puis `--deploye` après déploiement) ou que le développeur n'a pas vérifié ces deux gestes à la main sur l'adresse d'essai.
L'adresse d'essai refuse storage (contrôle de sûreté : volume externe `infra_storage-media`), refus non contourné. Déployé sur décision du propriétaire au commit `ad34939` (job `d803a9e375d2b0a0`, succès ; « tests backend : non lancés », cf. lab-admin#10). `run_tests` : cloisonnement 3/3 (job `bb7e585479f832e0`). Navigateur réel, 2026-12-05 : les deux gestes vérifiés **à la main par le développeur** sur la version en service (`ad34939`) — archive de 3 fichiers et d'un sous-dossier, rouverte et conforme ; lien copié qui rouvre le bon dossier avec le fichier sélectionné ; panneau « Informations », barre de progression et ligne « dont … dans ce dossier » constatés fonctionnels. Les trois gestes automatisés de `e2e/gestes.spec.ts` n'ont toujours pas tourné (`jouer-gestes.sh` exige Docker, absent de cet espace) : à rejouer au lot 9 avec les autres gestes.

## Lot 7 — Lecture partielle, vignettes, aperçu, grille   ·   statut : à faire
**Objectif :** lot 5 de `to_do_storage.md`. Le passage à gunicorn qu'il prévoyait est déjà fait.
**Tâches :**
- [ ] `Range` sur la route de contenu ; vignettes `…/thumb/` ; aperçu (jamais de HTML ni de SVG rendu) ; vue grille ; images par `fetch` + `Blob`
**Tests à passer avant de clore le lot :**
- [ ] Ceux de `to_do_storage.md` § Lot 5 ; bundle initial sous le budget de 500 ko (546 ko aujourd'hui)
**Vérifié le :**

## Lot 8 — Partager un dossier   ·   statut : à faire
**Objectif :** lot 6 de `to_do_storage.md` : « Partager ce dossier… » (déplacer vers un partage, Q3),
liste des membres lisible par les membres.
**Tâches :**
- [ ] Selon `to_do_storage.md` § Lot 6 ; reconnaître les partages d'app créés au nom d'un humain (carto-lab, code-route, craft-lab : un champ côté backend)
**Tests à passer avant de clore le lot :**
- [ ] Ceux de `to_do_storage.md` § Lot 6
**Vérifié le :**

## Lot 9 — Front et parcours restants   ·   statut : à faire
**Objectif :** gabarit front aligné (T3), parcours jamais vérifiés.
**Tâches :**
- [ ] ~~`tokenBases()` ; PKCE~~ (doublon : faits au lot 2, en service le 2026-11-01) ; un seul volet latéral (fusion avec la nav Foyer)
- [ ] Ⓟ Parcours réels : glisser depuis le bureau, comportement dans un partage (lecture, écriture, groupe), tactile, lecteur d'écran
- [ ] Lot 7 de `to_do_storage.md` (recherche, archive serveur, pagination) seulement si un besoin apparaît
**Tests à passer avant de clore le lot :**
- [ ] Cloisonnement 3/3 ; 25 gestes rejoués contre le déployé
**Vérifié le :**

## Mise en service — chantier « failles » (2026-11-01)
Les mentions « non déployé » ci-dessus datent d'avant cette mise en service. Image construite pendant
que l'ancienne tournait, `scripts/app-test.sh` : 66 tests OK, puis `up -d --no-build` ; ports
publiés sur `127.0.0.1` ; client Keycloak passé en PKCE S256 exigé, URI de retour réduites à celles de
l'app (`create-app-client.sh --pkce --prune-uris`) ; cloisonnement `lab-runner` 3/3 avant et après le durcissement du client, puis de nouveau 3/3 sur Keycloak 26.8.1.
Restent les vérifications en navigateur réel notées dans les lots (images, coffres de clés, envois).
