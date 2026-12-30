# COCHelper

[English](../README.md) · [简体中文](README.zh-CN.md) · **Français**

**[Première installation sur un VPS Linux](#vps-quickstart)** · [Migrer depuis la version complète 1.0.5 ou 1.0.6](docker-hub.md#stack-migration)

COCHelper permet de modifier des plans de village et de tester des attaques hors ligne sur Mac ou sur ton propre VPS Linux. Cette branche cible le **village principal de la version internationale 19.32.21**. La documentation d’origine ci-dessous traite séparément de la version 19.32.4.

**Passage à la version 19.32.21**. La compilation `190032022` contient les données `19.32.20`. Utilise ensemble sa base de données, ses images, ses bibliothèques x86-64 et son adaptateur. Garde les dossiers de la version 19.32.18 et sauvegarde tes armées. La compétence `nathannt-apk-port` du dépôt importe les versions candidates sans changer la version active. Consulte les [résultats des tests locaux](../macos/国际服19.32.21验证.md).

En combat natif, la barre de déploiement affiche les équipements de chaque héros. La hache du blizzard commence avec trois charges. Chaque activation confirmée en retire une. Les équipements épuisés grisent, les équipements passifs restent visibles.

**[Ressources 19.32.21 sur GHCR](https://github.com/users/sundxfansky/packages/container/coc_helper/1871357194)**. Le déploiement Compose complet peut changer de version du jeu. Le service indépendant `compose.updater.yaml` reste limité au programme pour une même version du jeu. Sur Mac, [extrais le ZIP vérifié de l’image](docker-hub.md#mac-runtime).

| Mode | Commande à la racine du dépôt | Prérequis |
| --- | --- | --- |
| [Aperçu hors ligne](http://127.0.0.1:8788/?lang=fr) | `python3 tools/village-viewer/preview.py` | Python 3.11 ou plus récent, sans APK ni Docker |
| [Combat natif](http://127.0.0.1:8795/?lang=fr) | `./启动国际服原生战斗.command` | Données locales, moteur et Docker ; [notes de configuration](../macos/Docker国际服验证.md) |
| [Mode données](http://127.0.0.1:8796/?lang=fr) | `./启动国际服数据版.command` | Données locales ; les estimations HDV 18 ne proviennent pas du moteur natif |

Dans **Réglages → Langue**, choisis **Français**, **English** ou **简体中文**, puis applique le changement. Le navigateur retient ce choix pour le jeu et les deux éditeurs. Le paramètre `?lang=fr`, `?lang=en` ou `?lang=zh-CN` a priorité pour la page ouverte. Termine le combat avant de changer de langue : la page sera rechargée.

Après un combat natif sur le port 8795, ouvre **Studio de replay** pour parcourir la chronologie, comparer deux attaques ou modifier une copie des ordres. Utilise l’adaptateur du paquet 19.32.21 ou recompile-le avec le NDK 28.2.13676358.

En combat natif et en mode données, les **Réglages** indiquent les deux versions. COCHelper commence à `1.0.0`. Le dernier nombre augmente à chaque commit de la lignée principale de `master` (premier parent). La version des ressources suit celle de l’APK officiel, actuellement `19.32.21`. La route `/health` fournit `appVersion`, `resourceVersion` et la révision Git `revision`.

Avant de réutiliser un serveur, les lanceurs vérifient la version de l’application, le commit, les ressources du jeu, le chinois simplifié, les liens de plan et les nouvelles commandes. Le lanceur natif vérifie aussi la page de lecture du Studio et les commandes des héros. Si le port est occupé, attends la fin du démarrage. Si une ancienne version de COCHelper tourne encore, enregistre ton travail, appuie sur **Ctrl+C** dans son terminal et relance le serveur. Actualiser la page ne suffit pas.

**Héros en combat direct sur le port 8795.** Touche un portrait marqué d’un éclair pour activer le pouvoir. Un héros en vie garde sa barre de santé après utilisation. Si le portrait devient gris, sélectionne le [sort de réanimation](https://supercell.com/en/games/clashofclans/blog/release-notes/august-update-3/) et touche le portrait qui clignote. La [hache du roi des barbares](https://supercell.com/en/games/clashofclans/blog/news/fire-up-the-forge-its-time-for-the-craft-event/) permet de déclencher jusqu’à trois blizzards par combat. Le compte à rebours inclut la durée du blizzard et deux secondes de recharge.

<a id="vps-quickstart"></a>

## Première installation sur un VPS Linux avec mises à jour automatiques

Le fichier [compose.all.yaml](../compose.all.yaml) suffit pour installer le site, les ressources du jeu et le service de mise à jour. Docker télécharge les images publiques depuis GHCR sans compte. Sur un nouveau serveur, inutile de cloner le dépôt, de transférer un APK ou un ZIP ou d’exécuter `migrate`.

### 1. Vérifier le serveur

Utilise un serveur Linux de confiance compatible `linux/amd64` avec le port 8795 libre, `curl`, le moteur Docker local et le [module Compose](https://docs.docker.com/compose/install/linux/) prenant en charge `--wait` et [`!override`](https://docs.docker.com/reference/compose-file/merge/#replace-value). Exécute les commandes avec un compte administrateur. Seul le service de mise à jour a besoin de [contrôler le démon Docker](https://docs.docker.com/engine/security/#docker-daemon-attack-surface).

```sh
docker version
docker compose version
docker compose ls -a
docker volume ls --filter name=cochelper
```

Si un projet ou des volumes COCHelper existent déjà, consulte les [consignes de migration](docker-hub.md#一份-compose-启动网站和自动更新). Conserve les fichiers et les volumes existants. Garde un seul service de mise à jour par site.

### 2. Installer sur un nouveau serveur

Colle le bloc entier dans le terminal du VPS. Il s’arrête si le dossier existe déjà. Le premier démarrage télécharge et vérifie les ressources du jeu.

```sh
(
  set -eu
  mkdir -m 700 /opt/cochelper-all
  cd /opt/cochelper-all
  curl -fsSL https://raw.githubusercontent.com/sundxfansky/coc_helper/master/compose.all.yaml -o compose.yaml
  docker compose up -d --wait --wait-timeout 600
  docker compose ps -a
  curl --noproxy '*' -fsS http://127.0.0.1:8795/health
)
```

### 3. Vérifier le démarrage et ouvrir le site

- Après l’importation, `prepare` doit afficher `Exited (0)`. Les services `viewer` et `updater` doivent afficher `healthy`.
- Dans la réponse de `/health`, vérifie que `"live": true` et `"engine": "libg"` sont présents. Les champs `appVersion` et `resourceVersion` indiquent les versions du programme et des ressources.
- Le site écoute uniquement sur l’adresse de bouclage du VPS. Si Lucky utilise le réseau de l’hôte sur le même serveur, configure le proxy inverse pour relayer les requêtes vers `http://127.0.0.1:8795`. Active HTTPS et le contrôle d’accès. Garde le port 8795 privé.
- Pour un accès direct, remplace `user@vps` dans `ssh -N -L 127.0.0.1:18795:127.0.0.1:8795 user@vps` et lance la commande sur ton ordinateur. Laisse le tunnel ouvert et [ouvre le site](http://127.0.0.1:18795/?lang=fr).

### Suivre les mises à jour et consulter les journaux

```sh
cd /opt/cochelper-all
docker compose logs --tail 50 prepare viewer updater
docker compose run --rm --no-deps updater status
```

Au démarrage puis toutes les dix minutes, `updater` consulte `stack-stable` sur GHCR pour mettre à jour le programme, les graphismes, les icônes d’équipement, la base de données, `libg.so` et le service de mise à jour lui-même. Il vérifie les ressources dans un volume distinct, conserve les armées et attend la fin des combats et de la file d’attente. En cas d’échec, il tente de rétablir la version précédente. Un conteneur temporaire assure le remplacement du service de mise à jour.

Conserve `compose.yaml`, `compose.override.yaml` et `.cochelper-stack.json`. Pour redémarrer, exécute `docker compose up -d --wait --wait-timeout 600` dans `/opt/cochelper-all`. Évite `down -v` pour conserver les volumes. Consulte les [instructions de migration et de restauration](docker-hub.md#stack-migration).

## Utiliser les deux images Docker en local

Télécharge [compose.hub.yaml](../compose.hub.yaml) dans un dossier vide ou utilise le fichier de cette branche. Docker Compose récupère [les deux images publiques de GHCR](https://github.com/sundxfansky/coc_helper/pkgs/container/coc_helper) du programme et des ressources. Il suffit d’un environnement Docker compatible `linux/amd64`. Aucun compte, APK ou ZIP local n’est nécessaire.

```sh
docker compose -f compose.hub.yaml up -d --wait --wait-timeout 300
```

Si tu as déjà l’archive vérifiée `COCHelper-Runtime-19.32.21.zip`, place-la à côté du fichier de configuration avec [compose.zip.yaml](../compose.zip.yaml), puis ajoute `-f compose.zip.yaml` avant `up`. Le [guide de publication](docker-hub.md) explique comment utiliser une image locale, changer de dépôt et mettre à jour le programme.

Ouvre [le village](http://127.0.0.1:8795/?lang=fr). Si le port est occupé, exécute `export COCHELPER_PORT=18795` avant de démarrer. L’importateur vérifie les ressources, puis s’arrête. Le programme lit le volume en lecture seule et conserve les armées séparément. Depuis les sources, ajoute `-f compose.dev.yaml` après les autres fichiers Compose pour monter le code local. Actualise la page pour les changements web et redémarre `viewer` pour Python.

Après validation des tests sur `master`, GitHub Actions publie le programme sur GHCR. Les mises à jour réutilisent les ressources vérifiées, qui ont leur propre étiquette. Les publications sur Docker Hub sont suspendues. Pour migrer une première fois depuis une installation hors ligne sur un VPS, `python3 hub_vps.py migrate --repository ghcr.io/sundxfansky/coc_helper --use-installed-runtime` conserve le ZIP, le volume et la passerelle.

Pour ajouter un [service de mise à jour indépendant](docker-hub.md#docker-容器自动更新), installe le [fichier Compose](../compose.updater.yaml) et le [script](../tools/deploy/hub_vps.py) dans le dossier du déploiement Linux existant, puis exécute `docker compose -f compose.updater.yaml up -d --build` depuis ce dossier. Ce conteneur distinct vérifie GHCR au démarrage puis toutes les dix minutes. Il attend la fin des combats en direct et de la file d’attente et conserve les deux volumes. Le changement de version interrompt brièvement le service. Le conteneur a accès au démon Docker. Réserve-le à un hôte de confiance et désactive d’abord l’ancien service systemd s’il est actif.

### Partager le serveur Docker

Chaque profil de navigateur reçoit une identité d’invité dès la première visite. Ses onglets partagent le même invité. Son identifiant apparaît dans **Réglages**. Le volume du serveur conserve ses armées privées. Les plans, les brouillons et les dix derniers combats de **Mes replays récents** restent dans ce navigateur. Exporte les fichiers importants avant de changer de navigateur ou d’effacer les cookies. Un nouvel invité ne retrouve pas les sauvegardes du précédent. L’administrateur peut attribuer les anciens fichiers d’armées partagés, conservés sur le disque.

Deux invités peuvent combattre en direct par défaut. Chacun dispose d’une place en combat ou dans la file d’attente. La préparation commence automatiquement dès qu’une place se libère. **Quitter la file** annule la demande. Pour régler la capacité, définis `COCHELPER_LIVE_SLOTS` entre 1 et 8 dans l’environnement du fichier `compose.hub.yaml` à jour et recrée `viewer`. Un processus supplémentaire reste disponible pour les attaques planifiées et les replays. Garde le contrôle d’accès du proxy inverse. L’identité d’invité ne permet pas d’authentifier une personne. Les lanceurs Mac individuels conservent leur fonctionnement.

## Déploiement privé sur un VPS avec Docker

Le VPS héberge le moteur natif sur le port 8795 avec les deux éditeurs, les attaques planifiées et en direct et les replays. Utilise un VPS Linux x86-64 de confiance, Docker Engine (version 28 ou ultérieure recommandée) et Compose avec `up --wait`. Le compte SSH doit pouvoir lancer Docker et le port 8795 doit être libre. Prévois environ deux cœurs, 2 Gio de mémoire disponible et 4 Gio d’espace disque libre.

1. Sur le Mac, place l’archive privée `COCHelper-VPS-19.32.21-amd64.tar` à côté de [部署到VPS.command](../部署到VPS.command). Double-clique sur le lanceur ou exécute `./部署到VPS.command utilisateur@vps 22`. Tu peux aussi utiliser un alias SSH et omettre le port. Une nouvelle connexion avec le même fichier évite un second transfert. Si un tunnel est déjà ouvert, lance `./部署到VPS.command --no-tunnel utilisateur@vps 22` pour déployer et vérifier le service sans ouvrir un second tunnel.
2. Garde le terminal ouvert et ouvre [le visualiseur](http://127.0.0.1:18795/?lang=fr). Ctrl+C ferme le tunnel et laisse le service actif. Pour te reconnecter, lance `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18795:127.0.0.1:8795 utilisateur@vps`. Le visualiseur ne demande pas de mot de passe. Limite [le port publié](https://docs.docker.com/engine/network/port-publishing/) à l’adresse de bouclage et utilise [le tunnel SSH](https://man.openbsd.org/ssh.1#L).
3. Dans `~/COCHelper-VPS-19.32.21-amd64` sur le VPS, utilise `docker compose ps -a`, `docker compose logs --tail 50` ou `docker compose stop`. Le service `prepare` doit se terminer avec succès, puis `viewer` et `gateway` doivent indiquer `healthy`. Le volume `cochelper_armies` conserve les armées. Évite `down -v` pour garder les volumes. Les plans et le cache dépendent du navigateur et du port. Exporte séparément tes plans et replays.

Pour créer l’archive, exporte le ZIP privé depuis le panneau Mac ci-dessous et garde-le à la racine du dépôt. Exécute `python3 -B tools/deploy/pack_vps.py` sur une machine avec Docker Compose capable de construire des images linux/amd64. La première construction télécharge les images de base et les dépendances Python. Si les sources et le ZIP sont déjà sur le VPS, lance `docker compose build` puis `docker compose up -d --wait`. Pour une installation manuelle hors ligne, extrais uniquement l’archive tar sur le VPS et exécute `./start.sh` dans son dossier. Garde l’archive privée, hors de Git et des registres.

## Rechercher un plan

Sur 8795 ou 8796, ouvre **Lien de plan**, colle un lien officiel `OpenLayout`, un lien d’application ou un identifiant et clique sur **Rechercher**. Exemple : `TH19:HV:AAAAVwAAAAH9ssxtQwLJs4UGBw1hyx6N`. **Exporter en JSON** dans ce panneau conserve le plan source, sans les niveaux générés. Le lien identifie le plan mais ne contient pas les positions. Aucun compte ni serveur de jeu n’est utilisé.

La **Bibliothèque locale** est sélectionnée par défaut. **Exemples GitHub · NathanNT** ne récupère que les exemples publiés, par clé de fichier. Pour **Service HTTPS personnalisé**, indique un service de confiance que tu es autorisé à utiliser, sans paramètres dans l’adresse. **Charger** envoie `GET <service>?id=<identifiant encodé>` sans identifiants ni redirection. Le service doit autoriser l’origine du navigateur via CORS et renvoyer directement le plan ou les coordonnées en JSON (2 Mo, 12 s), ou une erreur 404. L’API locale reste hors ligne. Le cache privilégie les fichiers importés manuellement par rapport aux téléchargements.

Si le plan manque, **Ajouter le JSON correspondant** accepte un plan résolu, un JCL avec `source_resolution` ou un fichier de coordonnées (2 Mo maximum). Le cache du navigateur est propre à chaque port. Pour partager le plan entre les deux ports, place le fichier exporté sans le renommer dans `extracts/derived/layout-resolution-catalog/layouts/`. L’API locale `POST /api/layout-link` accepte `{"link":"…"}` et un objet `snapshot` facultatif. Elle renvoie `document` en cas de succès ou HTTP 404 avec `status: unresolved` si les positions manquent.

Format : `{"layoutId":"TH…","objects":[{"global_id":1000001,"x":20,"y":20}]}`. Utilise l’identifiant exact et la case supérieure gauche de chaque objet sur le terrain de 50×50 (cases constructibles de 3 à 46), avec un seul hôtel de ville. L’identifiant ne garantit pas l’origine du fichier.

**Brouillon à partir d’une capture (bêta, port 8795 uniquement).** Si le plan manque, clique sur **Ouvrir dans le jeu** ou ouvre le lien sur ton téléphone. Prends une capture nette de toute la zone constructible en vue isométrique dans l’éditeur. Sur la page d’accueil, choisis **Importer une capture · Bêta**. Clique sur les pointes haute, droite puis basse du losange constructible de 44×44 cases, sans la bordure. Vérifie la grille et le niveau de l’hôtel de ville, puis clique sur **Analyser**. Un seuil plus bas augmente le risque d’erreur. Si nécessaire, place l’hôtel de ville en cliquant au centre de sa base. Corrige le brouillon dans l’éditeur ou exporte son JSON.

La reconnaissance utilise les images locales de l’APK, sans envoyer ta capture ni lire de session de jeu. Les objets masqués, les pièges cachés, les niveaux similaires et les animations peuvent fausser le résultat. Le brouillon n’entre pas dans le cache des liens et ne fournit pas de coordonnées officielles. `node tools/village-viewer/check-photo-layout.cjs` teste une capture du visualiseur, pas la précision sur des captures du jeu.

## Déploiement sur Mac Apple Silicon

* Sur le Mac configuré, ouvre `一键部署.command`, puis **Transférer → Exporter le ZIP**. Garde `COCHelper-Runtime-19.32.21.zip` privé. Exporte les plans, les armées et les replays séparément.
* Sur le nouveau Mac, prépare les mêmes sources, Homebrew et Python 3.9+ (celui des outils en ligne de commande Apple convient). Place ton ZIP de confiance **sans le décompresser** à côté de `一键部署.command`. Ouvre ce lanceur et choisis **Installer sur ce Mac → Déployer**. Le premier lancement peut utiliser Internet pour installer Python 3.12, Docker CLI, Colima et Lima via Homebrew, jsonschema via pip et initialiser la machine virtuelle. Les dossiers existants sont conservés. En cas de données incomplètes, utilise un nouveau dossier de sources.
* Clique sur **Ouvrir le jeu** et laisse le terminal ouvert. Ctrl+C arrête le panneau et uniquement le serveur qu’il a démarré. Les journaux téléchargeables sont dans `.tools/deploy/logs/`. Le ZIP contient le pont x86-64 vérifié par empreinte pour lancer le port 8795 sans NDK. La compilation et la vérification Docker complète exigent toujours le NDK 28.2.13676358.

## Mettre à jour l’APK international avec Codex

La [compétence du projet](../.agents/skills/nathannt-apk-port/SKILL.md) est incluse dans le dépôt. Aucune archive ZIP ni installation globale n’est nécessaire. Ouvre le dépôt dans Codex, indique le chemin de ton APK et demande :

> Utilise `$nathannt-apk-port` pour migrer l’APK international fourni. Conserve la version précédente et vérifie séparément les données, les graphismes et la compatibilité du moteur de combat natif.

Prépare les [dépendances locales](../.agents/skills/nathannt-apk-port/references/porting.md). Le dépôt ne contient ni APK, ni ressources extraites, ni bases de données, ni environnements Python ou Docker. Un import réussi ne garantit pas que le moteur est compatible. Voir [AGENTS.md](../AGENTS.md).

## Documentation d’origine · 19.32.4

<h1 align="center">
  <img src="../tools/village-viewer/web/playground-logo.svg" width="56" height="56" align="absmiddle" alt="">
  Clash Battle Engine
</h1>

<p align="center">
  <picture>
    <source media="(max-width: 720px)" srcset="images/clash-playground-attack-mobile.gif">
    <img src="images/clash-playground-attack.gif" width="100%" alt="Clash Playground rejoue une attaque RC Walk Root Riders à trois étoiles sur un village HDV 17">
  </picture>
</p>

<p align="center">
  <a href="media/clash-playground-v1-demo.gif"><strong>Démo (GIF)</strong></a>
  · <a href="media/clash-playground-v1-en.mp4" title="Démo complète en anglais avec son, 1 min, 21 Mo">MP4 1080p</a>
  · <a href="#lancer-lapplication">Démarrer</a>
  · <a href="#contribuer">Contribuer</a>
  · <a href="../README.md">English</a>
  · <a href="README.zh-CN.md">简体中文</a>
</p>

Crée ta base dans l’[éditeur de villages](../tools/village-viewer/README.fr.md#créer-et-tester-un-village) de **Clash Playground**, teste-la en direct ou en mode planifié, puis regarde le [rejeu animé](../tools/village-viewer/README.fr.md#animations-de-combat) pour repérer les failles de tes défenses. Les trois modes utilisent le moteur natif du jeu avec le pont 19.32.4 à jour. La [Maison des ouvriers](../tools/village-viewer/README.fr.md#maison-des-ouvriers) et la [Capitale de clan](../tools/village-viewer/README.fr.md#capitale-de-clan) restent expérimentales.

## Lancer l’application

### Aperçu hors ligne

Depuis la racine du dépôt, lance l’aperçu avec Python 3.11 ou plus récent. Sous Windows, remplace `python3` par `py -3`.

```sh
python3 tools/village-viewer/preview.py
```

Une fois le serveur lancé, ouvre [l’HDV 17 Guerre n° 132 en vue isométrique](http://127.0.0.1:8788/?layout=th17-76f4e8ad7e7993e8&lang=fr) ou [l’HDV 19 Défense n° 10 en vue de haut](http://127.0.0.1:8788/?layout=th19-2f03efe41b696c5f&view=plan&lang=fr). Clique sur un bâtiment pour l’inspecter. Ajoute la page à tes favoris pour retrouver le même village sous le même angle.

L’[aperçu](../tools/village-viewer/README.fr.md#ouvrir-laperçu) présente 15 villages principaux, de l’HDV 7 à l’HDV 19, avec des repères géométriques. La [démo complète](media/clash-playground-v1-demo.gif) montre les combats avec les graphismes locaux facultatifs.

### Éditeurs et combats

1. Choisis ton [environnement d’exécution](../tools/village-viewer/README.fr.md#lancer-le-mode-complet) et vérifie la version de l’APK compatible. Utilise Docker avec une archive système Android locale sous Linux ou WSL2, ou connecte une VM Android x86-64 hors ligne via ADB.
2. Suis le [guide du moteur](../tools/clash-replay/README.fr.md#premier-combat) pour compiler le pont avec le NDK Android r30 et préparer la base de données du jeu. Le [combat de référence](../examples/reference-19.32.4/result.json) doit donner **3 étoiles, 100 % de destruction et un dernier tick à 1316** trois fois de suite.
3. Si l’aperçu tourne encore, arrête-le avec `Ctrl+C` pour libérer le port 8788.

**Éditeurs seuls.** Une fois la base de données prête, exécute ces deux commandes dans le même environnement Python.

```sh
python3 -m pip install jsonschema==4.25.1
python3 tools/village-viewer/serve.py
```

**Éditeurs et combats.** Utilise l’une des commandes Linux ci-dessous ou suis les [instructions pour Windows](../tools/village-viewer/README.fr.md#vm-android-x86-64). Le lanceur Linux installe `jsonschema` si nécessaire.

```sh
# Linux x86-64 ou WSL2 avec Docker et une archive système Android locale
bash tools/village-viewer/run_linux.sh --resident-runtime /chemin/vers/android-api34-x86_64.tar

# Exécuter le moteur dans une VM Android x86-64 hors ligne via ADB
bash tools/village-viewer/run_linux.sh --android-serial emulator-5554
```

Ouvre [Clash Playground](http://127.0.0.1:8788/?lang=fr). La galerie hors ligne comprend [15 villages principaux](../examples/villages/), 15 plans de la Maison des ouvriers et 30 plans de la capitale de clan répartis entre les neuf districts. Tu peux filtrer les plans par district et par niveau. Les deux dernières séries ont été reconstituées à partir d’images publiques. Le terrain, les pièges, les remparts et les niveaux des bâtiments sont estimés. Les ressources et les tables extraites du jeu restent sur ta machine.

## Simulation et rejeux

Pour le village principal, le worker charge le moteur natif une fois et avance chaque combat tick par tick. Les modes direct et planifié partagent la même simulation. Tu peux exporter un combat terminé pour retrouver son village et rejouer ses ordres. Les interfaces Python et C pilotent aussi des simulations par lots, l’avancement pas à pas et la collecte d’état pour la recherche de stratégies. [Guide du moteur résident](../tools/clash-replay/README.fr.md)

Le dépôt contient les sources du pont et l’exécutable du worker. Le mode complet utilise des copies locales de `libclash_sim.so` et de `libg.so`, les bibliothèques Android et les données de jeu correspondantes.

L’[exemple de rejeu](catalog-replay.fr.md) part d’un plan du catalogue, lance le combat par API et produit un fichier à ouvrir dans le Playground. Les [mesures de performance](performance.fr.md) indiquent le temps de démarrage, la latence à chaud, le débit et la mémoire des workers.

<details>
<summary>Projets internes et historique</summary>

| Projet | Rôle |
| --- | --- |
| Clash Layout DB | Notre catalogue compte environ 5 000 plans, classés par HDV et par type de base. Les [15 plans du village principal](../examples/villages/) fournis avec Clash Playground en sont issus. |
| Clash Layout Resolver | Cet outil interne utilise une session de jeu authentifiée pour récupérer des plans à partir de liens de partage. Le résolveur connecté fonctionne séparément du simulateur. Seuls les [outils de traitement hors ligne des plans enregistrés](../tools/share-link-resolver/) figurent dans ce dépôt. |
| Visual Layout Resolver | La vision par ordinateur permet de reconstituer des villages à partir de captures d’écran sans se connecter au jeu. C’est ainsi que nous avons obtenu les [15 plans de la Maison des ouvriers et les 30 plans de la capitale de clan](../tools/village-viewer/web/public-plans.json). |
| Scripts de stratégie | Nos scripts s’exécutent uniquement dans des simulations hors ligne. Nous développons des stratégies pour environ 80 compositions d’armée afin de tester où déployer les troupes et quand lancer les sorts. Retrouve l’attaque RC Walk Root Riders à l’HDV 17 en [vue isométrique](images/clash-playground-attack.gif) ou en [vue de haut](images/clash-playground-top-down.png). |
| Clash of Clans | Notre projet de recherche documente les mécaniques de combat, les formats de fichiers et les ressources du jeu. Les données de référence sont conservées par version du client. |
| Clash RL | Nous entraînons un modèle d’apprentissage par renforcement sur des combats simulés pour explorer le coaching assisté par IA. La chaîne d’entraînement complète et les poids du modèle restent privés. |

Le projet a commencé avec un simulateur C++ déterministe. Chaque nouvelle unité ou défense demandait de réimplémenter et de vérifier ses règles, et des écarts de timing pouvaient changer l’issue du combat. Le moteur C++, son visualiseur et sa capture sont disponibles dans la [branche archive](https://github.com/NathanNT/clash-battle-engine/tree/archive).

</details>

## Contribuer

Tu peux signaler un bug, proposer une traduction, corriger la documentation ou améliorer le simulateur et le Playground.

1. **Signaler un bug ou proposer une idée.** Consulte les [issues existantes](https://github.com/NathanNT/clash-battle-engine/issues) ou [ouvre une issue](https://github.com/NathanNT/clash-battle-engine/issues/new). Pour un bug, précise ton système d’exploitation, le mode utilisé, les étapes pour reproduire le problème, le résultat attendu et celui que tu obtiens.
2. **Proposer une modification.** [Crée un fork](https://github.com/NathanNT/clash-battle-engine/fork), crée une branche dans ta copie et pousse tes modifications sur cette branche. Sur GitHub, clique sur **Compare & pull request** et choisis `NathanNT/clash-battle-engine:main` comme cible. Explique ce que tu as changé et ajoute un lien vers l’issue si elle existe.
3. **Indiquer tes vérifications.** Pour la documentation, vérifie les liens dans les langues modifiées. Pour le code, lance les [tests du Playground](../tools/village-viewer/README.fr.md#tests) ou le [combat de référence](../tools/clash-replay/README.fr.md#premier-combat) selon le changement. Précise ce que tu n’as pas pu tester.

Ne joins pas d’APK, de bibliothèques propriétaires du jeu, de ressources extraites ou de données personnelles aux issues et aux pull requests. Pour signaler un écart de simulation, privilégie un exemple minimal sur un [village fourni](../examples/villages/).

---

Ce contenu n’est pas officiel et n’a pas reçu le soutien de Supercell. Pour en savoir plus, consulte le [règlement de Supercell sur les contenus créés par les fans](https://supercell.com/en/fan-content-policy/fr/).

[Avertissement complet](DISCLAIMER.fr.md) · [Licence MIT du code original](../LICENSE)
