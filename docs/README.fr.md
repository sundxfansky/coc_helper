# COCHelper

[English](../README.md) · [简体中文](README.zh-CN.md) · **Français**

COCHelper permet de modifier des plans de village et de tester des attaques hors ligne sur Mac ou sur ton propre VPS Linux. Cette branche cible le **village principal de la version internationale 19.32.18**. La documentation d’origine ci-dessous traite séparément de la version 19.32.4.

| Mode | Commande à la racine du dépôt | Prérequis |
| --- | --- | --- |
| [Aperçu hors ligne](http://127.0.0.1:8788/?lang=fr) | `python3 tools/village-viewer/preview.py` | Python 3.11 ou plus récent, sans APK ni Docker |
| [Combat natif](http://127.0.0.1:8795/?lang=fr) | `./启动国际服原生战斗.command` | Données locales, moteur et Docker ; [notes de configuration](../macos/Docker国际服验证.md) |
| [Mode données](http://127.0.0.1:8796/?lang=fr) | `./启动国际服数据版.command` | Données locales ; les estimations HDV 18 ne proviennent pas du moteur natif |

Dans **Réglages → Langue**, choisis **Français**, **English** ou **简体中文**, puis applique le changement. Le navigateur retient ce choix pour le jeu et les deux éditeurs. Le paramètre `?lang=fr`, `?lang=en` ou `?lang=zh-CN` a priorité pour la page ouverte. Termine le combat avant de changer de langue : la page sera rechargée.

Les lanceurs réutilisent le serveur uniquement si la version du jeu correspond et si le serveur prend en charge le chinois simplifié et les liens de plan. Si le port est occupé, attends la fin du démarrage. Si une ancienne version de COCHelper tourne encore, enregistre ton travail, appuie sur **Ctrl+C** dans son terminal et relance le serveur. Actualiser la page ne suffit pas.

## Utiliser les deux images Docker en local

Place [compose.hub.yaml](../compose.hub.yaml) et [compose.zip.yaml](../compose.zip.yaml) à côté de ton archive vérifiée `COCHelper-Runtime-19.32.18.zip`. Tu peux télécharger [l’image publique du programme](https://hub.docker.com/r/dddddongyang/cochelper) sans te connecter. Docker doit prendre en charge `linux/amd64`.

```sh
export COCHELPER_REPOSITORY=dddddongyang/cochelper
docker compose -f compose.hub.yaml -f compose.zip.yaml up -d --wait --wait-timeout 300
```

Si tu as déjà l’image hors ligne, exécute `docker load -i runtime-19.32.18-40f9ae7c7bb4.tar.gz`, puis `export COCHELPER_RUNTIME_REPOSITORY=local/cochelper COCHELPER_RUNTIME_PULL_POLICY=never` et retire `-f compose.zip.yaml`. Tu peux aussi retirer cette option si ton dépôt propose les ressources correspondantes. Pour un dépôt privé, utilise `docker login`. Voir le [guide de publication](docker-hub.md).

Ouvre [le village](http://127.0.0.1:8795/?lang=fr). Si le port est occupé, exécute `export COCHELPER_PORT=18795` avant de démarrer. L’importateur vérifie les ressources, puis s’arrête. Le programme lit le volume en lecture seule et conserve les armées séparément. Depuis les sources, ajoute `-f compose.dev.yaml` après les autres fichiers Compose pour monter le code local. Actualise la page pour les changements web et redémarre `viewer` pour Python.

Une fois le dépôt et le jeton configurés, chaque envoi sur `master` teste et publie uniquement le programme. Respecte les autorisations de redistribution des ressources. Sur un VPS déjà installé, `python3 hub_vps.py migrate --repository dddddongyang/cochelper --use-installed-runtime` conserve le ZIP, le volume vérifié et la passerelle.

## Déploiement privé sur un VPS avec Docker

Le VPS héberge le moteur natif sur le port 8795 avec les deux éditeurs, les attaques planifiées et en direct et les replays. Utilise un VPS Linux x86-64 de confiance, Docker Engine (version 28 ou ultérieure recommandée) et Compose avec `up --wait`. Le compte SSH doit pouvoir lancer Docker et le port 8795 doit être libre. Prévois environ deux cœurs, 2 Gio de mémoire disponible et 4 Gio d’espace disque libre.

1. Sur le Mac, place l’archive privée `COCHelper-VPS-19.32.18-amd64.tar` à côté de [部署到VPS.command](../部署到VPS.command). Double-clique sur le lanceur ou exécute `./部署到VPS.command utilisateur@vps 22`. Tu peux aussi utiliser un alias SSH et omettre le port. Le premier transfert fait environ 861 Mio. Une nouvelle connexion avec le même fichier évite un second transfert. Si un tunnel est déjà ouvert, lance `./部署到VPS.command --no-tunnel utilisateur@vps 22` pour déployer et vérifier le service sans ouvrir un second tunnel.
2. Garde le terminal ouvert et ouvre [le visualiseur](http://127.0.0.1:18795/?lang=fr). Ctrl+C ferme le tunnel et laisse le service actif. Pour te reconnecter, lance `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18795:127.0.0.1:8795 utilisateur@vps`. Le visualiseur ne demande pas de mot de passe. Limite [le port publié](https://docs.docker.com/engine/network/port-publishing/) à l’adresse de bouclage et utilise [le tunnel SSH](https://man.openbsd.org/ssh.1#L).
3. Dans `~/COCHelper-VPS-19.32.18-amd64` sur le VPS, utilise `docker compose ps -a`, `docker compose logs --tail 50` ou `docker compose stop`. Le service `prepare` doit se terminer avec succès, puis `viewer` et `gateway` doivent indiquer `healthy`. Le volume `cochelper_armies` conserve les armées. Évite `down -v` pour garder les volumes. Les plans et le cache dépendent du navigateur et du port. Exporte séparément tes plans et replays.

Pour créer l’archive, exporte le ZIP privé depuis le panneau Mac ci-dessous et garde-le à la racine du dépôt. Exécute `python3 -B tools/deploy/pack_vps.py` sur une machine avec Docker Compose capable de construire des images linux/amd64. La première construction télécharge les images de base et les dépendances Python. Si les sources et le ZIP sont déjà sur le VPS, lance `docker compose build` puis `docker compose up -d --wait`. Pour une installation manuelle hors ligne, extrais uniquement l’archive tar sur le VPS et exécute `./start.sh` dans son dossier. Garde l’archive privée, hors de Git et des registres.

## Rechercher un plan

Sur 8795 ou 8796, ouvre **Lien de plan**, colle un lien officiel `OpenLayout`, un lien d’application ou un identifiant et clique sur **Rechercher**. Exemple : `TH19:HV:AAAAVwAAAAH9ssxtQwLJs4UGBw1hyx6N`. **Exporter en JSON** dans ce panneau conserve le plan source, sans les niveaux générés. Le lien identifie le plan mais ne contient pas les positions. Aucun compte ni serveur de jeu n’est utilisé.

La **Bibliothèque locale** est sélectionnée par défaut. **Exemples GitHub · NathanNT** ne récupère que les exemples publiés, par clé de fichier. Pour **Service HTTPS personnalisé**, indique un service de confiance que tu es autorisé à utiliser, sans paramètres dans l’adresse. **Charger** envoie `GET <service>?id=<identifiant encodé>` sans identifiants ni redirection. Le service doit autoriser l’origine du navigateur via CORS et renvoyer directement le plan ou les coordonnées en JSON (2 Mo, 12 s), ou une erreur 404. L’API locale reste hors ligne. Le cache privilégie les fichiers importés manuellement par rapport aux téléchargements.

Si le plan manque, **Ajouter le JSON correspondant** accepte un plan résolu, un JCL avec `source_resolution` ou un fichier de coordonnées (2 Mo maximum). Le cache du navigateur est propre à chaque port. Pour partager le plan entre les deux ports, place le fichier exporté sans le renommer dans `extracts/derived/layout-resolution-catalog/layouts/`. L’API locale `POST /api/layout-link` accepte `{"link":"…"}` et un objet `snapshot` facultatif. Elle renvoie `document` en cas de succès ou HTTP 404 avec `status: unresolved` si les positions manquent.

Format : `{"layoutId":"TH…","objects":[{"global_id":1000001,"x":20,"y":20}]}`. Utilise l’identifiant exact et la case supérieure gauche de chaque objet sur le terrain de 50×50 (cases constructibles de 3 à 46), avec un seul hôtel de ville. L’identifiant ne garantit pas l’origine du fichier.

**Brouillon à partir d’une capture (bêta, port 8795 uniquement).** Si le plan manque, clique sur **Ouvrir dans le jeu** ou ouvre le lien sur ton téléphone. Prends une capture nette de toute la zone constructible en vue isométrique dans l’éditeur. Sur la page d’accueil, choisis **Importer une capture · Bêta**. Clique sur les pointes haute, droite puis basse du losange constructible de 44×44 cases, sans la bordure. Vérifie la grille et le niveau de l’hôtel de ville, puis clique sur **Analyser**. Un seuil plus bas augmente le risque d’erreur. Si nécessaire, place l’hôtel de ville en cliquant au centre de sa base. Corrige le brouillon dans l’éditeur ou exporte son JSON.

La reconnaissance utilise les images locales de l’APK, sans envoyer ta capture ni lire de session de jeu. Les objets masqués, les pièges cachés, les niveaux similaires et les animations peuvent fausser le résultat. Le brouillon n’entre pas dans le cache des liens et ne fournit pas de coordonnées officielles. `node tools/village-viewer/check-photo-layout.cjs` teste une capture du visualiseur, pas la précision sur des captures du jeu.

## Déploiement sur Mac Apple Silicon

* Sur le Mac configuré, ouvre `一键部署.command`, puis **Transférer → Exporter le ZIP**. Garde `COCHelper-Runtime-19.32.18.zip` privé. Exporte les plans, les armées et les replays séparément.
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
  · <a href="../README.md">English</a>
  · <a href="README.zh-CN.md">简体中文</a>
</p>

Crée ta base dans l’[éditeur de villages](../tools/village-viewer/README.fr.md#créer-et-tester-un-village) de **Clash Playground**, teste-la en direct ou en mode planifié, puis regarde le [rejeu animé](../tools/village-viewer/README.fr.md#animations-de-combat) pour repérer les failles de tes défenses. Les trois modes utilisent le moteur natif du jeu avec le pont 19.32.4 à jour. La [Maison des ouvriers](../tools/village-viewer/README.fr.md#maison-des-ouvriers) et la [Capitale de clan](../tools/village-viewer/README.fr.md#capitale-de-clan) restent expérimentales.

## Lancer l’application

### Aperçu hors ligne

L’[aperçu](../tools/village-viewer/README.fr.md#ouvrir-laperçu) permet d’explorer les 15 plans du village principal, de l’HDV 7 à l’HDV 19. Python 3.11 ou plus récent suffit.

```sh
python3 tools/village-viewer/preview.py
```

### Éditeurs et combats

Suis le [guide du mode complet](../tools/village-viewer/README.fr.md#lancer-le-mode-complet) pour Linux ou Windows. Une fois la base de données du jeu prête, lance `python3 tools/village-viewer/serve.py` pour accéder aux éditeurs, à la Maison des ouvriers et à la Capitale de clan.

Pour simuler un combat, suis le [démarrage rapide du moteur](../tools/clash-replay/README.fr.md#premier-combat). Il compile le pont localement avec le NDK Android r30, prépare les données depuis l’APK compatible et vérifie un combat de référence. Lance ensuite l’interface avec le runtime préparé.

```sh
# Linux x86-64 ou WSL2 avec Docker et une archive système Android locale
bash tools/village-viewer/run_linux.sh --resident-runtime /chemin/vers/android-api34-x86_64.tar

# Exécuter le moteur dans une VM Android x86-64 hors ligne via ADB
bash tools/village-viewer/run_linux.sh --android-serial emulator-5554
```

Ouvre [Clash Playground](http://127.0.0.1:8788/?lang=fr). La galerie hors ligne comprend [15 villages principaux](../examples/villages/), 15 plans de la Maison des ouvriers et 30 plans de la capitale de clan répartis entre les neuf districts. Tu peux filtrer les plans par district et par niveau. Les deux dernières séries ont été reconstituées à partir d’images publiques. Le terrain, les pièges, les remparts et les niveaux des bâtiments sont estimés. La vidéo utilise des graphismes locaux facultatifs. Les ressources et les tables extraites du jeu restent sur ta machine.

## Simulation et rejeux

Pour le village principal, le worker charge le moteur natif une fois et avance chaque combat tick par tick. Les modes direct et planifié partagent la même simulation. Tu peux exporter un combat terminé pour retrouver son village et rejouer ses ordres. Les interfaces Python et C pilotent aussi des simulations par lots, l’avancement pas à pas et la collecte d’état pour la recherche de stratégies. [Guide du moteur résident](../tools/clash-replay/README.fr.md)

Le dépôt contient les sources du pont et l’exécutable du worker. Le mode complet utilise des copies locales de `libclash_sim.so` et de `libg.so`, les bibliothèques Android et les données de jeu correspondantes.

L’[exemple de rejeu](catalog-replay.md) part d’un layout du catalogue, lance le combat par API et produit un fichier à ouvrir dans le Playground. Les [benchmarks reproductibles](performance.md) indiquent le temps de démarrage, la latence à chaud, le débit et la mémoire des workers.

<details>
<summary>Projets internes et historique</summary>

| Projet | Rôle |
| --- | --- |
| Clash Layout DB | Notre catalogue compte environ 5 000 plans de villages, classés par HDV et par type de base. Les 15 villages du Playground en sont issus. |
| Clash Layout Resolver | Convertit un lien de partage en plan structuré. Il peut aussi exporter le village adverse tel que le jeu le charge pour une attaque multijoueur, avec les positions et les niveaux réels des bâtiments. |
| Scripts de stratégie | Nous développons des scripts d’attaque pour environ 80 compositions d’armée. Chaque stratégie choisit où déployer les troupes et quand lancer les sorts. Retrouve l’attaque HDV 17 du script RC Walk Root Riders en [vue isométrique](images/clash-playground-attack.gif) ou en [vue de haut](images/clash-playground-top-down.png). |
| Clash of Clans | Notre projet de recherche documente les mécaniques de combat, les formats de fichiers et les ressources du jeu. Les données de référence sont conservées par version du client. |
| Clash RL | Un modèle d’apprentissage par renforcement joue sur le moteur et utilise les résultats des combats pour apprendre à choisir ses actions. Sa publication est prévue. |

Le projet a commencé avec un simulateur C++ déterministe. Chaque nouvelle unité ou défense demandait de réimplémenter et de vérifier ses règles, et des écarts de timing pouvaient changer l’issue du combat. Le moteur C++, son visualiseur et sa capture sont disponibles dans la [branche archive](https://github.com/NathanNT/clash-battle-engine/tree/archive).

</details>

Le code original est sous [licence MIT](../LICENSE). Clash Playground, la vidéo et les captures sont du contenu de fans non officiel. [Politique de contenu de fans de Supercell](https://supercell.com/en/fan-content-policy/fr/)
