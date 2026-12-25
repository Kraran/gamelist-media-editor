# Utilisation

Version documentée : **1.8.0**

## Démarrage

1. Lance l’exe (ou `Lancer.bat` / `python app.py`)
2. Une fenêtre application s’ouvre si possible, sinon le navigateur
3. **Gamelist…** si aucun XML n’est chargé (navigateur de fichiers, ou un clic sur l’un des 10 derniers fichiers ouverts)

Tu peux changer de système à tout moment sans redémarrer.

**ES-DE** : ouvre `ES-DE/gamelists/<système>/gamelist.xml`, ou le dossier `ES-DE` pour la vue d’ensemble. Les médias sont lus et écrits dans `downloaded_media` par nom de ROM : voir [ES-DE](ES-DE).

## Vue multi-systèmes

Dans **Gamelist…**, va dans ton dossier `roms` (RetroBat `roms`, Batocera `/userdata/roms`, Recalbox `/recalbox/share/roms`, ou le dossier au-dessus) puis clique **Vue multi-systèmes…**. Les 6 derniers dossiers roms ouverts sont listés sous les récents.

- Une ligne par dossier de système (un `gamelist.xml` ou des ROMs ; `bios/`, `saves/`… sont ignorés), avec son nom complet (*Super Nintendo* pour `snes`)
- Colonnes : jeux, **ROM absentes** (entrées dont le fichier n’existe plus), **hors gamelist** (fichiers ROM non listés), part des jeux avec **image, miniature, marquee, wheel, vidéo** présents sur le disque (survole la case : présents / liens cassés / manquants), jeux **sans description, genre ou date**
- Totaux de la collection en haut ; clic sur un en-tête pour trier (deux sens)
- Clic sur un système : il s’ouvre dans l’éditeur (les modifications non enregistrées sont demandées avant). La flèche ▾ à côté du nom du système passe à un autre système ou revient à la vue d’ensemble
- Un dossier sans gamelist propose **Créer un gamelist…** ; un `gamelist.xml` illisible est signalé
- L’analyse tourne en arrière-plan (barre de progression, **Arrêter**) et reste en mémoire tant que le gamelist et les dossiers de médias ne changent pas ; **Actualiser** relit tout
- Colonne **Médias inutilisés** : fichiers des dossiers de médias qu’aucun jeu n’utilise (les fichiers à relier ne comptent pas) ; le bouton à côté du nom d’un système l’ouvre directement dans le **Contrôle de santé**
- Colonne **Médias** : taille des fichiers de médias du système (survole la case : nombre d’images de plus de 1 Mo) et total de la collection ; le bouton à côté du nom d’un système l’ouvre directement dans le **Nettoyage de l’espace disque**
- Lecture seule : l’analyse n’écrit rien

### Actions sur plusieurs systèmes

Coche des systèmes dans la vue d’ensemble (la case de l’en-tête coche tout), puis **Actions sur les systèmes cochés…**. Coche les actions voulues ; elles s’enchaînent **un système à la fois**, dans cet ordre :

1. **Vérifier les ROMs** : ajouter les ROMs absentes du gamelist ; retirer les entrées sans ROM (décoché par défaut, jamais si plus de la moitié manque) et, en option, leurs médias inutilisés
2. **Vérifier les médias** : retirer les liens vers des fichiers absents ; en option, supprimer les médias inutilisés (jamais si plus de la moitié semble inutilisée : dossier partagé ?)
3. **Images unies** : les champs à vérifier, et en option la suppression des fichiers
4. **Supprimer des champs** : les mêmes balises que *Modifier en masse › Supprimer des champs*
5. **Scraper** avec la source du système (ScreenScraper, ou Arcade Database / Steam) : *Compléter* (seulement les jeux auxquels il manque un champ coché, pour économiser le quota) ou *Remplacer* (tous les jeux)

- Chaque action passe par l’outil d’un seul système : mêmes contrôles et **sauvegarde datée** avant chaque modification (*Sauvegardes › Historique*)
- ScreenScraper : jamais plus de requêtes à la fois que le `maxthreads` de ton compte, ses requêtes par minute sont respectées et le quota du jour est vérifié avant chaque système. Quota atteint, bannissement ou source bloquée : **toute la série s’arrête** et dit pourquoi ; les systèmes restants sont *non traités* (le lot du système arrêté se reprend depuis l’éditeur)
- Un système dont un lot de scraping n’est pas fini est ignoré plutôt que remplacé
- Barre de progression (système, action, jeux), **Arrêter** termine l’étape en cours, puis un **rapport** par système et par action ; **Retour à la vue d’ensemble** relit les compteurs
- Supprimer des fichiers (toujours vers la Corbeille) demande sa propre case **et** une confirmation en rouge qui les liste. Les ROMs ne sont jamais supprimées
- Un système en erreur (gamelist illisible…) n’arrête pas les autres ; à la fin, le gamelist ouvert avant est rouvert

## Interface

| Zone | Rôle |
|------|------|
| Barre du haut | Logo / À propos, système, nombre de jeux, **Gamelist…**, **Recharger**, **Actions** (⋯), **Réglages**, **Quitter** |
| Liste (gauche) | Recherche, filtre par média manquant (avec le nombre de jeux), jeux avec **miniature** et **compteur de médias requis** (`3/4`, vert si complet ; survole-le pour voir ce qui manque) |
| Centre | Nom du jeu, **Scraper**, **Suivant incomplet**, menu ⋯ du jeu, médias présents, médias manquants |
| Droite | Description, métadonnées, favori / caché / jeu enfant |
| Bas | Barre d’enregistrement (quand quelque chose a changé), barre d’état et raccourcis |

En dessous de 1100 px de large, les métadonnées passent sous les médias.

## Médias

Les médias présents s’affichent **dans leur forme** (boîte verticale, logo large…) avec leur taille en pixels ou la durée de la vidéo. Clic sur une image → **agrandissement**.

| Média | Balise XML | Dossier |
|------|------------|---------|
| Image | `<image>` | `images/` |
| Vidéo | `<video>` | `videos/` |
| Marquee | `<marquee>` | `images/` |
| Manuel | `<manual>` | `manuals/` |
| Boxback | `<boxback>` | `images/` |
| Support | `<cartridge>` | `images/` |
| Boxart | `<boxart>` | `images/` |
| Fanart | `<fanart>` | `images/` |
| Mix | `<mix>` | `images/` |
| Maps | `<map>` | `images/` |
| Miniature | `<thumbnail>` | `images/` |
| Bezel | `<bezel>` | `images/` |
| Wheel | `<wheel>` | `images/` |
| Titleshot | `<titleshot>` | `images/` |
| Musique | `<music>` | `music/` |

- **Ajouter** : glisse un fichier (ou une image d’une page web) sur un média manquant, ou clique dessus pour choisir un fichier
- **Remplacer** : glisse sur le média, ou bouton *Remplacer le fichier*
  L’ancien fichier, s’il avait un autre nom, va à la **Corbeille**. Un fichier qu’un autre jeu utilise (ou une autre balise du même jeu) n’est jamais effacé ni écrasé : le nouveau prend un autre nom (`…-image-2.png`).
- **Retirer** : la corbeille retire la balise du XML (le fichier reste sur le disque)

Limite : 50 Mo par fichier.

### Éditeur d’images

Le bouton **Éditer l’image** d’une vignette d’image (pas les vidéos, manuels ni musiques) ouvre l’original et le résultat, sur un damier :

- **Recadrage** : trace un rectangle sur l’original et déplace-le ; libre ou en 1:1, 4:3, 3:4, 16:9, 9:16, 2:1, 3:1 ou aux proportions d’origine
- **Pivoter** de 90° et **miroir** horizontal / vertical
- **Fond transparent** : *Depuis les bords* (la couleur des coins qui touche les bords, l’intérieur d’un logo reste opaque) ou *Cette couleur partout*, avec une tolérance
- **Rognage automatique** des bords transparents ou d’une seule couleur
- **Taille maximale** (proportions gardées) et **format** PNG / JPG / WebP avec la qualité

L’aperçu suit chaque réglage et n’écrit rien. **Enregistrer** remplace le fichier (une copie de l’original est gardée ; un nouveau format prend la nouvelle extension et le chemin du gamelist suit) ou crée un nouveau fichier `…-edit`. Un fichier qu’une autre balise utilise n’est jamais écrasé. **Annuler** dans la notification remet l’original (20 dernières modifications).

## Métadonnées

- Nom, description, genre (liste + sous-genre)
- **Note en étoiles** (demi-étoiles ; clic, flèches, Début / Fin, Suppr)
- **Date de sortie** avec un sélecteur de date (stockée `AAAAMMJJT000000` ; une valeur non reconnue est gardée telle quelle)
- Développeur, éditeur, famille, joueurs : **suggestions** tirées du gamelist
- **Langue** et **région** en listes nommées dans la langue de l’interface (une valeur comme `en,fr` est conservée)
- **Système arcade** (`<arcadesystemname>`, ex. CPS1, Neo-Geo)
- **Favori**, **Caché**, **Jeu enfant**

Les champs modifiés sont marqués et la **barre d’enregistrement** les liste : **Enregistrer** (`Ctrl+S`) écrit tout en une fois, **Annuler les modifications** revient à l’état du disque.  
Changer de jeu, recharger, scraper ou quitter avec des modifications en cours demande *Enregistrer / Ne pas enregistrer / Annuler*.

## Suivant incomplet

Le bouton **Suivant incomplet** (ou `N`) passe au prochain jeu de la liste auquel il manque au moins un **média requis**. Si un filtre est actif (ex. « sans boxart »), il passe au prochain jeu qui correspond au filtre. Il reprend en haut de la liste et prévient quand il n’en reste plus.

## Médias requis

Chaque système a sa liste de **médias requis** : ceux qu’un jeu doit avoir pour être complet. Par défaut : image, vidéo, marquee et boxart (sans boxart pour les systèmes arcade). Change-la dans **Réglages › Médias requis**, ou avec **Médias requis…** au-dessus des médias manquants d’un jeu.

Elle sert au compteur de la liste (`3/4`), au filtre **Média requis manquant** et à **Suivant incomplet**. Dans la fiche, les médias requis manquants viennent en premier, les autres sous **Facultatifs**.

## Menu ⋯ du jeu

- **Copier le chemin de la ROM** (chemin complet)
- **Supprimer ce jeu…** : la fenêtre liste exactement ce qui part :
  - les **fichiers du jeu** : la ROM, ses pistes ou disques (`.cue`, `.gdi`, `.m3u`), le dossier du même nom à côté (MAME : `kinst/` de `kinst.zip`), son fichier Pad2Key `.keys` ;
  - ses **médias** ;
  - son entrée dans `gamelist.xml`.

  Ce qu’un autre jeu utilise encore (boxart partagé, ROM listée deux fois) est **gardé** et listé à part. Tout va à la **Corbeille** (décoche l’option pour supprimer définitivement) ; sauvegarde `.bak` optionnelle. Si la ROM ne peut pas être supprimée (fichier verrouillé, lecteur réseau sans Corbeille), rien n’est modifié.

## Actions (⋯ dans la barre du haut)

Pour tout le gamelist :

- **Contrôle de santé** : un bilan du gamelist en un écran, voir [Contrôle de santé](#contrôle-de-santé)
- **Nettoyage de l’espace disque** : taille des médias, images trop lourdes à alléger, médias inutilisés, voir [Nettoyage de l’espace disque](#nettoyage-de-lespace-disque)
- **Créer les .m3u** (aussi le bouton disque de la barre de sélection, pour les jeux cochés) : une playlist par jeu multi-disques, voir [Créer les .m3u](#créer-les-m3u)
- **Scraper par lot** : les jeux cochés dans la liste, sinon tous ceux affichés ; voir [Scrapers](Scrapers#scraper-par-lot)
- **Modifier en masse** (aussi le crayon de la barre de sélection) : sur les jeux cochés, affichés ou tous, avec un **aperçu** avant → après obligatoire, une sauvegarde datée avant d’appliquer et **Annuler** dans la notification :
  - *Champ* : une valeur pour genre, développeur, éditeur, date, note, joueurs, langue, région, famille, système arcade, favori / caché / enfant
  - *Supprimer des champs* : retire entièrement les balises cochées (`<region>`, `<genre>`, `<desc>`, `<sortname>`, `<playcount>`, `<cheevosId>`…, même vides). Chaque balise affiche le nombre de jeux qui l’ont ; une confirmation rappelle les champs et le nombre de jeux. `<name>`, `<path>` et les médias ne sont pas proposés (les médias ont leur onglet). Pour retirer toutes les régions : coche *Région* sur « Toute la gamelist »
  - *Rechercher / remplacer* dans le nom, la description ou un champ texte (texte simple ou expression régulière)
  - *Noms* : d’après le nom du fichier ROM, ou d’après un DAT / une liste MAME (`pacman.zip` → `Pac-Man (Midway)`), avec ou sans les mentions `(Europe)`, `[!]`…
  - *Images* : rogner, réduire ou convertir un média de tous ces jeux (copie des originaux, **Annuler**)
  - *Images unies* : repère les images d’une seule couleur ou entièrement transparentes (fausses images, téléchargements vides) parmi les types de médias cochés, avec un aperçu (miniature, couleur, fichier), et retire leurs balises. Une petite variation due à la compression JPEG est tolérée. La case *Supprimer aussi les fichiers du disque* (décochée par défaut) les envoie à la **Corbeille** après confirmation, mais seulement les fichiers du dossier du gamelist qu’aucune autre balise n’utilise (les autres sont gardés et listés) ; les ROMs ne sont jamais supprimées. **Annuler** restaure le gamelist, pas les fichiers : récupère-les dans la Corbeille
  - *Médias* : retirer des balises (les fichiers restent) ; *Retirer* : sortir des jeux du gamelist (leurs médias à la Corbeille en option) ; **les ROMs ne sont jamais supprimées**
- **Outil DAT** : charge un DAT No-Intro, Redump, FBNeo ou MAME que tu as et compare tes ROMs par nom ou, si tu le demandes, par CRC32 / SHA1 : OK, mal nommé, mauvais dump, incomplet, inconnu, manquant ; filtres et export CSV. Les ROMs ne sont jamais renommées, déplacées ni supprimées
- **Statistiques** : jeux scrapés, complets, médias présents / cassés / manquants par type (avec *Afficher*), genres
- **Exporter la liste (CSV)** : les jeux affichés, dans l’ordre de la liste
- **Sauvegardes** : les 30 dernières copies datées du gamelist, restaurables
- **Sauvegarder (.bak)** : copie `gamelist.xml.bak` à côté du fichier
- **Vérifier les ROMs** : compare le gamelist aux fichiers du dossier et liste
  - les **ROMs absentes du gamelist** (à ajouter : nom du fichier, prêtes à scraper avec `S` puis `N`),
  - les **entrées sans ROM** (le fichier de `<path>` n’existe plus : à retirer, avec leurs médias si tu le coches),
  - les **jeux en double** (même ROM listée plusieurs fois : fusion dans l’entrée la plus complète).

  Coche ce que tu veux changer puis **Mettre à jour le gamelist** (sauvegarde `.bak` avant, cochée par défaut). **Exporter le rapport** l’enregistre en texte. Si plus de la moitié des jeux n’ont pas leur ROM (mauvais dossier, disque débranché), rien n’est coché.
  Pour l’arcade (MAME, FBNeo, Naomi…), les disques `.chd` et le dossier d’un romset (`kinst\` à côté de `kinst.zip`) ne sont jamais proposés comme jeux.
- **Vérifier les médias** : compare les dossiers `images`, `videos`, `manuals` aux médias utilisés par les jeux et liste
  - les **médias inutilisés** (miniature, taille à libérer),
  - les **liens vers des médias absents** (balise qui pointe vers un fichier disparu).

  **Nettoyer** met les fichiers cochés à la **Corbeille** (récupérables ; décoche l’option pour les supprimer définitivement) et retire les balises cassées cochées (sauvegarde `.bak` avant). Un fichier utilisé par n’importe quelle balise d’un jeu n’est jamais proposé. Si plus de la moitié des médias semblent inutilisés (dossier partagé avec un autre gamelist ?), rien n’est coché.
- **Remplir les systèmes arcade** depuis un dump MAME `mame.xml` (`mame.exe -listxml`) ; les jeux qui ont déjà une valeur sont laissés tels quels

## Contrôle de santé

*Actions › Contrôle de santé* (ou le bouton d’un système dans la vue multi-systèmes) analyse le gamelist ouvert en arrière-plan (barre de progression, **Arrêter**) et regroupe ce que *Vérifier les ROMs* et *Vérifier les médias* trouvent, plus les infos manquantes :

- **Médias à relier** : le fichier existe à l’emplacement habituel (`images/<rom>-image.png`, `-thumb`, `-marquee`, `videos/<rom>-video.mp4`, `manuals/<rom>-manual.pdf`, ou `downloaded_images/<rom>-boxart.png`… de RetroBat) mais la balise est vide ou cassée. **Relier** écrit la balise ; un fichier déjà utilisé par une autre balise n’est jamais proposé
- **Médias manquants** : jeux sans fichier pour les types de médias choisis (bouton *Médias contrôlés* ; par défaut les médias requis du système). **Scraper** ouvre le scraping par lot sur ces jeux, **Modifier en masse** le *Modifier en masse*, **Cocher dans la liste** les coche dans la liste
- **Chemins cassés** : balises vers un fichier absent (**Retirer les balises**, aucun fichier touché), **entrées sans ROM** (**Retirer du gamelist**, ou *Ouvrir* le jeu) et médias **hors du dossier** (chemin absolu, `..`, autre lecteur : à vérifier)
- **Médias inutilisés** : fichiers des dossiers de médias qu’aucune balise n’utilise. Par défaut ils vont en **quarantaine** : déplacés dans `.gme-trash` (dans le dossier du gamelist, ou de `downloaded_media` pour ES-DE), avec leurs sous-dossiers. Le bouton **Quarantaine** du bas liste les lots : **Restaurer** remet chaque fichier à sa place (un fichier revenu entre-temps n’est pas écrasé), **Vider** les supprime définitivement. La confirmation propose clairement, à côté de la quarantaine, la **suppression définitive** (avertissement en rouge, nombre et taille des fichiers) et la **Corbeille**
- **Infos incomplètes** : jeux sans description, date, genre, développeur, éditeur, joueurs ou note (bouton *Infos contrôlées*), à scraper ou modifier en masse

Des cartes en haut comptent chaque catégorie et filtrent la liste ; la recherche filtre par nom ou chemin. Chaque correction demande une confirmation qui liste ce qui change, fait une **sauvegarde datée**, s’enregistre de façon sûre et s’annule avec ↶ (*Annuler / Rétablir*) ; Batocera recharge ses gamelists comme pour un enregistrement normal. Si le gamelist a changé depuis l’analyse, GME demande d’analyser à nouveau. **Exporter le rapport** l’enregistre en texte.

**Ouvrir** un jeu depuis le rapport ferme le contrôle, mais le rapport reste en mémoire (pour ce gamelist) : un bouton **Retour au contrôle de santé** apparaît en bas de l’éditeur, et *Actions › Contrôle de santé* réaffiche le même rapport, avec l’heure de l’analyse, les filtres et la position dans la liste. Rien n’est relancé. Si tu as enregistré cette fiche (ou si le gamelist a changé), GME actualise seulement ce jeu et indique que le rapport *a peut-être changé* ; le bouton **Analyser à nouveau** reste là, et une correction refuse toujours un gamelist modifié depuis l’analyse. Changer de système ou de gamelist oublie le rapport.

ES-DE : les médias sont trouvés par le nom de la ROM, il n’y a donc ni lien à relier ni balise cassée ; les médias manquants, inutilisés et les infos sont contrôlés.

## Nettoyage de l’espace disque

*Actions › Nettoyage de l’espace disque* (ou le bouton d’un système dans la vue multi-systèmes) montre où part la place et allège les images trop lourdes, par exemple des PNG de 4 Mo utilisés comme miniatures. L’analyse tourne en arrière-plan (barre de progression, **Arrêter**) et ne modifie rien.

- **Bilan** : taille totale des médias, espace par type (image, miniature, marquee, wheel, vidéo…), médias inutilisés, originaux gardés en quarantaine et **gain possible**. Les vidéos, manuels et musiques sont comptés mais jamais recompressés
- **Images trop lourdes** : une image est proposée si elle dépasse la taille visée pour son type **ou** pèse plus que le seuil, **et** si l’allègement gagne vraiment quelque chose. La taille « après » est calculée pour de vrai pendant l’analyse (pas une estimation approximative) ; chaque ligne montre dimensions et poids avant → après, et le total de la sélection est mis à jour quand tu coches ou décoches
- **Aperçu** : *Aperçu* affiche, pour un fichier, l’image avant et après côte à côte, sans toucher au fichier
- **Réglages** (dépliant, enregistrés pour toute l’application dans `disk_cleanup.json`) :
  - réduire les images plus grandes que la taille visée, jamais agrandies, avec le même rapport largeur / hauteur. Tailles par défaut : image et écran titre 1280 × 1280, miniature, boxart et verso 800 × 800, cartouche 512 × 512, marquee et wheel 1024 × 512, mix 1024 × 1024, fanart, plan et bezel 1920 × 1080 ; un fichier partagé par plusieurs types garde la plus grande de ses tailles
  - examiner aussi les images de plus de 1024 Ko ; gains de moins de 10 % ignorés (et jamais moins de 10 Ko)
  - PNG : **sans perte** (par défaut) ou **256 couleurs** (plus petit, perte légère, bien adapté aux aplats et aux captures de consoles anciennes) ; qualité JPEG et WebP : 85
  - option **Convertir en JPEG les photos PNG opaques** (désactivée) : seulement si l’image est vraiment opaque, riche en couleurs, et que le JPEG fait au plus 60 % du meilleur PNG. Les images transparentes ne deviennent **jamais** des JPEG, ni les types faits pour la transparence (marquee, wheel, bezel, cartouche, boxart)
- **Alléger** : la confirmation donne le gain estimé, le nombre de fichiers recompressés avec perte et de fichiers qui changent d’extension. Les **originaux sont gardés dans la quarantaine** (`.gme-trash`, comme le contrôle de santé) : le fichier est remplacé de façon atomique et l’espace n’est libéré que lorsque le lot est vidé. Le travail tourne en arrière-plan avec barre de progression ; **Arrêter** laisse ce qui est fait, fait, et un résumé indique ce qui reste
- **Changement d’extension** : si un PNG devient un JPEG, la balise du gamelist suit (une seule sauvegarde datée, une seule étape d’annulation avec ↶). Avec ES-DE, les médias sont trouvés par le nom : aucune écriture dans le gamelist. Un nom d’arrivée déjà pris, un fichier modifié depuis l’analyse, une animation, une image illisible ou dont le format ne correspond pas à l’extension sont laissés tels quels et comptés dans le résumé
- **Remettre les originaux** (dans le résumé ou la **Quarantaine** du bas) remet chaque fichier, et la balise du gamelist avec lui ; **Supprimer les originaux** libère la place définitivement
- **Médias inutilisés** : même règle et mêmes choix que le contrôle de santé (quarantaine par défaut, Corbeille ou suppression définitive, avec confirmation)
- **Plus gros fichiers** : les 20 fichiers les plus lourds, utilisés ou non
- Réseau : sur un partage réseau (Batocera, RetroPie…), les fichiers sont remplacés de façon atomique sur le partage et Batocera ne recharge ses gamelists qu'une fois ; la sauvegarde reste en local

Limites : un PNG de photo bruitée gagne peu sans perte (choisis *256 couleurs* ou la conversion en JPEG) ; les WebP sont recompressés avec perte ; seuls les fichiers du dossier de médias du système sont modifiés ; les vidéos ne sont que comptées.

## Créer les .m3u

*Actions › Créer les .m3u* regroupe les jeux en plusieurs disques du système ; avec des jeux cochés, le bouton disque de la barre de sélection ne traite que ces jeux. RetroBat (comme Batocera) demande, pour un jeu multi-disques, un fichier texte `.m3u` qui liste les disques : il n’affiche alors que le `.m3u`, et l’émulateur passe au disque suivant.

- **Détection** : les fichiers ROM du dossier (comme *Vérifier les ROMs* : dossiers de médias, pistes des `.cue` / `.gdi` et disques CHD des romsets arcade ignorés) dont le nom porte un numéro de disque — `(Disc 1)`, `[Disc 01]`, `(Disk 2 of 3)`, `(Disk 1 of 2)(Side B)`, `(Disc A)`, `(Disc II)`, `(Disc One)`, `(CD2)` ou ` - Disc 1` à la fin du nom — et qui ont, sans ce numéro, le même nom, le même dossier et la même extension. Le mot « Disc » dans un titre sans numéro ne compte pas
- **Nom** : celui des disques sans la mention du disque, les autres mentions gardées : `Final Fantasy VII (USA) (Disc 1).chd` → `Final Fantasy VII (USA).m3u`
- **Contenu**, comme dans la documentation RetroBat et Batocera : le fichier est écrit **à côté des disques** (aussi dans le sous-dossier d’un jeu), une ligne par disque dans l’ordre, **le nom du fichier seul** (sans `./` ni dossier : sinon les disques ne sont plus masqués), le `.cue` ou le `.gdi` et jamais les pistes `.bin`, en UTF-8 sans BOM avec des fins de ligne LF
- **Sélection** : les autres disques du même jeu présents dans le dossier sont ajoutés (marqués *non coché*), car un `.m3u` incomplet bloquerait le jeu au changement de disque
- **Gamelist** : une entrée pour le `.m3u` (nom sans « Disc 1 ») qui reprend les infos et médias de l’entrée de disque la plus complète (Disc 1 à égalité) ; une entrée `.m3u` existante est seulement complétée, rien n’est remplacé. Les entrées des disques reçoivent `<hidden>true</hidden>` (option *Masquer les disques dans le gamelist*, cochée par défaut) : elles restent, avec leurs médias, et réapparaissent en décochant « caché »
- **Aperçu** : chaque jeu montre son `.m3u`, ses disques dans l’ordre, les disques absents du gamelist, l’entrée ajoutée ou complétée et les entrées masquées ; tu coches ceux à créer. La confirmation liste chaque fichier avec ses lignes. Une sauvegarde datée, une seule étape d’annulation (↶ remet le gamelist ; les `.m3u` restent sur le disque), rechargement Batocera ; si le gamelist a changé depuis l’analyse, elle est refaite
- **Non écrits, expliqués** dans *À vérifier* : un seul disque trouvé, un disque manquant (Disc 1 et Disc 3), deux fichiers pour le même disque, des disques en plusieurs formats sans jeu complet dans un seul (`.chd` et `.cue`), des disques dans des dossiers différents, un autre `.m3u` qui liste déjà une partie des disques. Si un seul format a tous les disques, il est choisi et les autres fichiers sont signalés
- **Fichier existant** : un `.m3u` identique est « déjà en place » (seul le gamelist est complété si besoin) ; avec un autre contenu, il n’est remplacé qu’en cochant *Remplacer ce fichier*
- Les ROMs ne sont jamais déplacées, renommées ni supprimées

Limites : les disques rangés chacun dans son propre dossier ne sont pas regroupés (RetroBat ne pourrait pas les masquer) ; avec ES-DE, les médias sont des fichiers nommés d’après la ROM, l’entrée `.m3u` reprend les infos mais pas les médias.

## Réglages (roue dentée)

| Onglet | Contenu |
|---|---|
| Général | Thème (sombre, clair ou comme le système) et langue de l’interface, appliqués immédiatement ; **Mises à jour** : vérification au démarrage (une fois par jour au plus) et *Vérifier maintenant* |
| ScreenScraper | Compte membre, région préférée, **threads** (Auto ou moins), **cache** des réponses, test de connexion ; chaque réglage est enregistré dès qu’il change |
| Médias ScreenScraper | Pour chaque média : activé ou non, type ScreenScraper et région essayée en premier |
| Sources de scrape | Les sources forcées par système depuis le menu ▾ du bouton Scraper, avec retour à l’automatique |
| Sources de secours | LaunchBox, TheGamesDB, IGDB : activation, ordre de la chaîne, clés, téléchargement de la base LaunchBox, champs par source, « continuer au quota ScreenScraper » (voir [Scrapers](Scrapers#sources-de-secours-launchbox-thegamesdb-igdb)) ; gardé dans `sources_config.json` |
| Médias requis | Les médias qu’un jeu du système ouvert doit avoir, et les autres systèmes personnalisés |
| Raccourcis clavier | La liste ci-dessous |

Ces réglages (et la langue) sont gardés dans `ui_settings.json`, à côté de l’exe.

## Annuler / Rétablir

Les boutons **↶ Annuler** et **↷ Rétablir** en haut à droite reviennent en arrière ou en avant d’une étape ; leur infobulle dit laquelle (*Annuler : Enregistrement : Sonic*). Le bouton **Historique** à côté liste les étapes de la session (les plus récentes en haut, les étapes annulées barrées) : un clic sur l’une d’elles y revient directement, *Avant ces modifications* annule tout.

- Une étape = une action : un enregistrement, une modification en masse sur 2 000 jeux, une vérification des ROMs, un scrap, **un scrap par lot entier**, une retouche d’image, une restauration de sauvegarde.
- 30 étapes par gamelist ouvert, en mémoire pour la session (les **sauvegardes datées** restent la protection durable).
- Une nouvelle modification après une annulation efface ce qui pouvait être rétabli.
- Si le gamelist.xml a été modifié **en dehors de GME** entre-temps (autre outil, EmulationStation), l’annulation est refusée et l’historique remis à zéro, pour ne pas écraser ce changement.
- Seul le **gamelist.xml** revient en arrière : les fichiers mis à la Corbeille se récupèrent depuis la Corbeille, les médias téléchargés restent sur le disque (l’étape l’indique avant d’annuler). Exception : une **retouche d’image** remet l’image d’origine (cette étape ne peut ensuite pas être rétablie).
- Impossible pendant un scrap par lot ou des actions sur plusieurs systèmes.
- Le bouton *Annuler* des notifications (modifier en masse, images unies, éditeur d’image) annule l’étape correspondante.

## Analyses longues

Les images unies, la vérification des ROMs et celle des médias tournent en arrière-plan. Si l’analyse dure, une **barre de progression** apparaît avec *X / Y*, l’élément en cours et **Arrêter** (sur un petit gamelist, le résultat arrive avant). Une analyse ne fait que lire : l’arrêter ne modifie rien. *Appliquer* réutilise l’analyse vérifiée tant que rien n’a changé ; sinon GME analyse à nouveau et te laisse vérifier le résultat.

## Mises à jour

**Actions › Vérifier les mises à jour** (ou la vérification au démarrage) : si une version plus récente existe, une fenêtre montre sa version, sa date et ses nouveautés, avec **Mettre à jour maintenant**, **Plus tard** et **Ignorer cette version** (la vérification au démarrage ne la propose plus ; une vérification à la main la montre encore). La mise à jour télécharge et vérifie la nouvelle version (barre de progression, *Arrêter* : rien n’est gardé), puis GME redémarre tout seul ; la page se recharge quand la nouvelle version répond. Elle attend la fin d’un scrape par lot ou d’actions sur plusieurs systèmes. Depuis les sources Python, la fenêtre donne le lien de la release. Détails : [Installation](Installation#mises-à-jour-automatiques).

## Raccourcis

| Touche | Action |
|--------|--------|
| `J` / `↓` | Jeu suivant |
| `K` / `↑` | Jeu précédent |
| Page préc. / Page suiv. | 10 jeux plus haut / plus bas |
| Début / Fin | Premier / dernier jeu de la liste |
| `N` | Jeu incomplet suivant |
| `S` | Scraper le jeu |
| `X` | Cocher / décocher le jeu ouvert pour le scrape par lot (`Maj`+clic : tous jusqu’à ce jeu, `Échap` : tout décocher) |
| Entrée | Appliquer le scrape (fenêtre de comparaison) |
| `Ctrl+S` | Enregistrer |
| `Ctrl+Z` | Annuler la dernière modification du gamelist (dans un champ de saisie : annule la frappe, comme d’habitude) |
| `Ctrl+Y` ou `Ctrl+Maj+Z` | Rétablir |
| `Ctrl+F` ou `/` | Rechercher |
| Échap | Fermer une fenêtre ou un menu |
| `?` | Liste des raccourcis |

Les lettres ne font rien pendant la saisie dans un champ.

## Quitter

**Quitter** arrête le serveur. Fermer la fenêtre application l’arrête aussi.

**Gamelist Media Editor** · v1.8.0
