# Décisions techniques

## D-001 — Python 3.12

Raison : version présente (3.12.3) et supportée par audio-separator 0.47.0
(>=3.10, hors 3.14.1), torch et PySide6.

## D-002 — Installation locale de audio-separator via diffq-fixed

Raison : les headers Python (`Python.h`) sont absents du système et `sudo`/`apt`
sont interdits. `diffq` (dépendance Linux) ne compile pas. `diffq-fixed` fournit
un wheel cp312 manylinux et satisfait l'import `diffq`. Installation :
`pip install diffq-fixed` puis `pip install audio-separator --no-deps` et les
dépendances manuelles (dont `audioread`, non déclarée).

## D-003 — Catalogue de modèles via get_simplified_model_list

Raison : l'API n'expose pas `list_models()`. `get_simplified_model_list(
filter_sort_by=stem)` renvoie un dictionnaire
`{filename: {Name, Type, Stems, SDR}}`, filtré et trié par SDR décroissant pour
la piste demandée.

## D-004 — Annulation par sous-processus tuable

Raison : audio-separator n'expose aucun point d'interruption ni callback de
progression. La progression sera par étape/modèle ; l'annulation tuera un
sous-processus exploité en phase UI.

## D-005 — Guitare et piano sans modèle spécialisé

Raison : le catalogue ne propose que `htdemucs_6s.yaml` pour ces pistes, sans
score SDR. Cette limite est signalée dans `QUESTIONS.md`.

## D-006 — Export sans fichier temporaire ni rename

Raison : `to_wav24` et `to_mp3_320` écrivent directement la destination. Avec
`ffmpeg -y`, une destination préexistante peut être tronquée avant un échec, et
elle n'est alors pas restaurée (le nettoyage ne supprime que les fichiers créés
par l'appel courant). Accepté en phase 1 car la CLI écrit toujours des chemins
uniques et neufs via `unique_path`. À revoir (temp + rename atomique) si un jour
l'écrasement de fichiers existants devient un cas d'usage.

## D-007 — Résolution des chemins de sortie par l'engine

Raison : `audio_separator` 0.47.0 renvoie, pour les modèles MDXC, des noms de
fichiers relatifs (sans le dossier de sortie) malgré une docstring annonçant
des chemins complets, alors que d'autres backends renvoient des chemins
absolus. `SeparationEngine._collect` résout désormais toute sortie relative
contre `output_dir` via `_resolve_output`, afin que le dict retourné contienne
toujours des chemins exploitables (nécessaire pour l'E2E et la future UI).

## D-008 — Chemins dev vs bundle via QStandardPaths

Raison : en développement, `models/` et `.cache/` restent relatifs au projet.
Dans un bundle PyInstaller, l'application est lancée depuis un dossier
potentiellement non inscriptible : les modèles sont lus sous `_MEIPASS/models`
et le cache va sous `AppDataLocation/StemSeparator`. Le dossier de sortie par défaut est
`MusicLocation` (repli `DocumentsLocation`, puis `Path.home()`). Le ffmpeg
embarqué est cherché sous `sys._MEIPASS/ffmpeg`. Les branches « frozen » ne sont
testables que par mocks sous Linux, à revérifier sur le bundle macOS.

## D-009 — Worker QThread pilote `SubprocessSeparator`

Raison : `audio-separator` n'expose aucun callback de progression ni point
d'interruption (cf. D-004). `SeparationWorker` (sous-classe `QThread`) pilote
donc un `SubprocessSeparator` : il lance le sous-processus, le sonde par
`poll(timeout)` en boucle, remonte la progression par une queue `spawn`, et
traduit l'état final en signaux Qt (`progress`, `finished`, `failed`,
`cancelled`). L'annulation passe par `request_cancel()`, qui positionne un
`threading.Event` et appelle `cancel()` sur le sous-processus, tuable à tout
moment. La logique de séparation reste dans le cœur : le worker ne fait que
transporter signaux et statut, et l'interface ne gèle jamais.

## D-010 — Tests UI headless via pytest-qt + `QT_QPA_PLATFORM=offscreen`

Raison : l'interface doit être testable sans écran, notamment en CI Linux.
`pytest-qt` fournit `qtbot` (ajout/enlèvement des widgets, `waitSignal`) et le
plateforme Qt `offscreen` évite tout serveur X. Les tests injectent une fausse
usine de worker et/ou mockent `SubprocessSeparator`, donc aucune inférence,
aucun sous-processus réel et aucun accès réseau ne se produisent. Les
`Settings` sont instanciés avec une paire organisation/application isolée
(`TestOrg`/`TestApp`) puis `clear()` pour ne jamais toucher la configuration
réelle de l'utilisateur. Le test de fumée ne lance jamais la boucle
d'événements partagée : `QApplication.exec` est remplacé par un stub, car
appeler `quit()` sur l'instance partagée corromprait les `waitSignal` des tests
suivants (pollution inter-tests observée puis corrigée).

## D-011 — Packaging PyInstaller et gates de publication

Raison : livrer une application autonome sans dépendance à un ffmpeg ou un
Python installés sur la machine cible, tout en gardant un bundle raisonnable.

- **`onedir`** (pas `onefile`) : démarrage plus rapide, chargement des
  bibliothèques Qt/torch sans extraction temporaire, et arborescence
  inspectable — `dist/StemSeparator/StemSeparator` sous Linux,
  `StemSeparator.app` sous macOS.
- **Modèles intégrés au bundle de publication** : le build est refusé tant que
  chaque modèle sélectionné, sa configuration et les métadonnées du manifeste
  ne sont pas complets. En développement seulement, `models/` ou un override
  utilisateur validé peut fournir les actifs locaux (cf. D-012).
- **ffmpeg embarqué** : la spécification intègre le binaire ffmpeg et
  `core.platform.ffmpeg_executable` le résout sous
  `sys._MEIPASS/ffmpeg/ffmpeg` en build figé, sinon retombe sur le `PATH`
  (cf. D-008). `core.platform.ensure_bundled_ffmpeg_on_path` place en outre le
  dossier ffmpeg en tête de `os.environ["PATH"]` et configure
  `pydub.AudioSegment.converter` vers le binaire, car `audio-separator` appelle
  `subprocess.check_output(["ffmpeg", "-version"])` et pydub résout ffmpeg via
  le `PATH`. Cette fonction est appelée au début du runtime hook PyInstaller
  (parent et enfants `spawn`) et, défensivement, dans `cli.main` et
  `ui.app.main` ; elle est idempotente et sans effet hors build figé. Aucune
  dépendance à un ffmpeg système pour l'utilisateur final, tant pour la
  séparation que pour l'export MP3.
- **Identifiant de bundle réel** : `io.github.numa91.stemseparator` (dépôt
  `numa91`), au lieu du placeholder `com.example.stemseparator`. Stable et
  unique, il sert d'identité au `.app` macOS et évitera les collisions avec
  d'autres applications lors d'une future signature/notarisation.
- **Inventaire direct strict dans la CI** : le workflow macOS installe les
  versions directes listées dans `requirements/macos-arm64.lock`. Ce fichier ne
  verrouille pas les dépendances transitives et ne garantit donc pas à lui seul
  une résolution identique.
- **Extension `.qm` committée et embarquée** : les catalogues compilés sont
  versionnés puis inclus dans le bundle (package-data
  `separateur_de_stems.ui` = `i18n/*.qm`, `i18n/*.ts`), et
  `scripts/build_translations.py --check` garantit leur fraîcheur en CI.
- **torch CPU/MPS dans la CI macOS** : sur `macos-14` arm64, les roues torch
  par défaut sont CPU/MPS ; aucun extra CUDA n'est installé (la pile CUDA,
  multi-gigaoctets, n'existe que sous Linux). Le bundle Linux local pèse
  environ 5,8 Go précisément parce qu'il embarque la variante CUDA.
- **Gate et futur artefact macOS** : le workflow ne peut produire
  `StemSeparator-macos.zip` via `ditto` qu'après les gates hors ligne. L'upload
  public d'un tag reste désactivé jusqu'à validation des licences et du lock
  transitif hashé. La taille est mesurée avant tout upload.
- **Application non signée** : pas de signature ni de notarisation Apple
  (pas de certificat). Le README FR/EN décrit la procédure de premier lancement
  (Réglages Système > Confidentialité et sécurité > « Ouvrir quand même »).
- **Actions GitHub épinglées par SHA** : toutes les `uses:` sont figées sur un
  SHA de commit (avec la version en commentaire), exigence semgrep et garantie
  de reproductibilité face aux étiquettes mouvantes.

## D-012 — Distribution hors ligne bloquée par manifeste strict

Raison : les poids et licences de la sélection ne sont pas tous disponibles ou
résolus. `models/manifest.json` inventorie donc chaque nom sélectionné et marque
explicitement les champs inconnus. Chaque fichier redistribué est un objet
`assets` avec chemin, taille et SHA-256 ; les références des modèles doivent
couvrir exactement cet inventaire, et chaque modèle Demucs doit référencer au
moins un poids `.th`. La spec PyInstaller refuse le build avant l'analyse tant
qu'un actif, une configuration, une taille, un SHA-256, une
source ou un statut de licence distribuable manque. En développement, le chemin
`models/` et les overrides utilisateur restent disponibles ; un exécutable figé
n'utilise `_MEIPASS/models` par défaut qu'après validation complète du manifeste.
Le contrôle lit les gros poids par blocs pour ne pas les charger en mémoire.

Le workflow macOS utilise l'inventaire direct
`requirements/macos-arm64.lock`, vérifie les outils multimédia arm64, puis
inspecte le bundle et encode un signal synthétique avec un `PATH` vide. Pour un
tag, `scripts.validate_release` exige en plus les licences redistribuables de
ffmpeg/ffprobe. Leur manifeste est lié aux fichiers réels par SHA-256, version,
architecture et politique de dépendances. Sur macOS, `otool -L` n'autorise que
les bibliothèques système et les références internes relocalisables ; une
plateforme d'inspection inconnue bloque. Le gate exige aussi un futur
`requirements/macos-arm64-transitive.lock` avec de vrais hashes, généré et
validé sur macOS arm64. Aucun hash ni lock transitif
n'est fabriqué depuis Linux ; l'upload tag reste bloqué jusque-là.

Le validateur du futur lock accepte uniquement une exigence `nom==version` par
ligne, suivie d'au moins un SHA-256 complet. Il refuse options, includes, URLs,
markers et doublons, exige les mêmes versions directes que l'inventaire, un
ensemble strictement supérieur, ainsi que les transitifs critiques observables
dans l'application : `torch`, `numpy`, `onnxruntime`, `librosa` et `pydub`.
Pour un tag, ce lock est l'unique source passée à pip avec `--require-hashes`.

## D-014 — Modèles par piste et taille du bundle

Le classement `audio-separator --list_models --list_format=json` (0.47.0)
sélectionne Mel-Band RoFormer pour la voix (SDR 12,5967 ; 913 107 844 octets
poids/config), BS-RoFormer Gabox pour l'instrumental (17,2147 ; 639 256 857 o),
htdemucs_ft pour la batterie (10,0244 ; 336 565 233 o), hdemucs_mmi pour la
basse (12,2277 ; 167 407 308 o), et htdemucs_6s pour guitare/piano (SDR non
fourni ; 54 996 348 o, poids partagé). L'ancien BS-RoFormer instrumental
(16,4511) est écarté. Les cinq modèles occupent 2 111 361 857 octets avec
leur index, soit 1,966 Gio non compressés avant Python/torch/Qt/ffmpeg.
Les licences des poids demeurent inconnues ; aucune redistribution publique
avant vérification des droits.

## D-015 — Binaires Homebrew GPL et relocation macOS

La formule officielle ffmpeg annonce `GPL-3.0-or-later` et dépend de x264/x265
(`GPL-2.0-or-later`). Le hash du bottle ne donne pas celui des exécutables :
`scripts.prepare_media` relève leurs versions, sources et SHA-256 sur le runner
macOS. `scripts.relocate_media` copie récursivement les bibliothèques Homebrew
dans le `.app`, remplace les liens par `@loader_path`, supprime les runpaths
Homebrew et inventorie source, version, licence et SHA-256 de chaque dylib.
Le contrôle post-build refuse les dépendances externes ; les tests Linux
simulent ces parcours. Le runner `macos-15` arm64 remplace `macos-14` déprécié.
Le manifeste versionné contient les valeurs officielles connues, mais ses
SHA-256 d'exécutables sont `null` avant un build : le hash d'un bottle Homebrew
n'est pas celui des binaires extraits. Le manifeste **embarqué dans l'artefact**
est complété sur le runner avec les hash et l'inventaire des dylib relocalisées.
La release publique reste bloquée tant que les obligations GPL et le lock
transitif arm64 ne sont pas résolus (Q-006). Le build personnel n'établit
pas une autorisation de diffusion publique.

## D-013 — Backend Qt XCB par défaut sous Linux

Sous KDE Wayland avec une carte NVIDIA, l'interface pouvait présenter des zones
mal redessinées (zébrures disparaissant au survol). Le problème disparaît avec
`QT_QPA_PLATFORM=xcb`. Le point d'entrée graphique définit donc `xcb` avant
la création de `QApplication`, uniquement sous Linux et uniquement lorsque
`QT_QPA_PLATFORM` n'est pas déjà définie. Une valeur explicite, notamment
`offscreen` pour les tests, reste prioritaire ; macOS et Windows ne sont pas
modifiés. Effet de bord intentionnel : le démarrage Linux utilise XCB/XWayland
par défaut plutôt que le backend Wayland natif.

## D-016 — Remise en état après audit du 2026-10-21

- Dépendances : audio-separator est fixé à la version auditée 0.47.0 ; ONNX Runtime
  et audioread sont déclarés explicitement. PyInstaller et pre-commit rejoignent
  l'extra dev. Installation locale via `uv pip --python .venv/bin/python`, cache
  sous `.cache/uv`, sans remplacer torch CUDA ni installer de paquet système.
  ONNX Runtime CPU satisfait l'import ; la sélection actuelle de modèles
  RoFormer/Demucs est accélérée par torch CUDA, indépendamment du provider ONNX.
- Fidélité audio : ffmpeg décode chaque entrée vers un WAV FLOAT privé, sans
  changer sa fréquence ni ses canaux. `use_soundfile=True` conserve ce subtype
  dans les sorties intermédiaires du modèle, avant WAV24/MP3. Cette conversion
  contourne la quantification int16 de la branche pydub de la version auditée,
  y compris pour les sources PCM16 ou compressées. Elle consomme un fichier
  intermédiaire supplémentaire par modèle, supprimé après utilisation.
- IPC : le résultat terminal passe par un pipe unidirectionnel, lu dans un
  thread dédié puis transmis par queue locale. La réception d'une trame partielle
  ne tient jamais le verrou d'annulation. Le parent ferme son extrémité d'écriture
  après spawn afin que l'arrêt de l'enfant déclenche EOF. La progression conserve
  sa queue distincte, avec de petits messages contrôlés par l'application.
- Arrêt POSIX : l'enfant crée sa session, puis attend un acquittement du parent
  avant de lancer tout outil externe. L'annulation termine le groupe complet.
  Un verrou court partagé protège renommage et événement de commit ; après ce
  point, le succès publié est prioritaire sur une demande d'annulation tardive.
- Bundle personnel : les droits de redistribution restent un gate de build et
  de publication. Le runtime admet les licences inconnues, mais valide toujours
  structure, fichiers et tailles dans l'UI, puis tous les SHA-256 dans le worker
  avant le chargement d'un modèle frozen. Les gros poids ne sont plus hashés
  synchroniquement par la boucle Qt. Un override d'environnement divergent du
  dossier sélectionné est refusé au lieu de contourner la validation.
- Validation Mach-O : les modules non atteints depuis les racines statiques sont
  aussi contrôlés. Chaque contexte d'exécutable est vérifié séparément : aucun
  plugin ne peut emprunter les runpaths d'un exécutable auxiliaire. Ce durcissement
  est testé par simulation Linux et demande une nouvelle validation native macOS.

Références : README officiel inclus dans les métadonnées audio-separator 0.47.0,
implémentation locale de son writer, documentation Python 3.12 `multiprocessing`
(Pipe, Connection, Event, Lock, avertissements sur les queues interrompues).

## D-017 — Deux archives sources guidées pour iMac

Demande utilisateur : fournir Apple M et Intel, avec des codes copier-coller et
des explications françaises pour une personne peu habituée au Terminal.

- L'archive contient le code courant (y compris correctifs non committés), un
  guide HTML/TXT, installateur, lanceur, dépannage et inventaire SHA-256. Une
  liste d'inclusion stricte exclut venv Linux, caches, configuration personnelle,
  historique Git, audio de test et poids. Les dépendances et modèles sont
  téléchargés chez le destinataire ; cette livraison source ne distribue pas
  leurs binaires et ne remplace pas le futur bundle hors ligne.
- PyTorch ne publie plus les roues macOS Intel récentes sur PyPI (dépréciation
  officielle pytorch/pytorch#114602). conda-forge fournit PyTorch 2.14.1 et
  torchvision correspondants pour les deux architectures. Micromamba 2.3.3,
  téléchargé avec un SHA-256 vérifié sur le vrai fichier, installe le runtime
  dans `.venv/` et ses caches sous `.cache/`, sans initialiser le shell global.
- Les paquets conda sont résolus pour `osx-arm64` ou `osx-64` avec macOS 14,
  puis figés par URL et checksum ; leurs SHA-256, versions et tailles sont
  consignés dans l'archive. Des dépendances pip spécifiques sont installées
  séparément avec hashes et `--no-deps` pour ne pas remplacer torch Intel.
  Les déclarations PyPI ont été confrontées aux deux inventaires de versions.
- Apple Silicon : conda-forge ne propose pas `diffq` natif dans le catalogue
  interrogé. `diffq==0.2.4` est compilé localement avec Cython 0.29.37 et les
  outils Apple préalablement installés par l'utilisateur. Dans le premier parcours,
  le guide expliquait la commande Apple ; D-018 remplace cette étape manuelle par
  la demande d'ouverture de l'assistant Apple, avec confirmation de l'utilisateur.
  SDK et compilateurs sont contrôlés avant les gros téléchargements.
- Intel : `diffq` 0.2.2 et les autres dépendances natives sont précompilés. La
  résolution essayée avec macOS 12 échoue sur une dépendance MoltenVK exigeant
  macOS 14 ; ces archives ciblent donc explicitement Sonoma 14 ou plus récent.
- Un verrou partagé exclut installation simultanée et réinstallation pendant
  l'usage. La réussite est invalidée avant mutation, puis publiée après un test
  synthétique réel sur le Mac. Le chemin est enregistré avant création de
  l'environnement pour détecter les déplacements, même après une interruption.
  Le déblocage ne retire qu'un verrou dont le processus enregistré n'existe plus.
- Cette vérification à destination initialise Qt et exécute le modèle le plus
  léger avec les deux codecs ; elle ne remplace pas une validation native
  préalable par le développeur. Aucun exécutable macOS n'est testé sur Linux.

Sources : documentation officielle micromamba (installation locale, préfixes et
spécifications explicites), métadonnées conda-forge et PyPI, README
audio-separator 0.47.0. Détails et état dans `LIVRAISON_MACOS.md`.

## D-018 — Installation par double-clic et lanceur sur le Bureau

Parcours validé par l'utilisateur : l'installation se lance par double-clic,
crée un `.app` local et un raccourci du Bureau, puis les utilisations suivantes
se passent sans Terminal. La fenêtre Terminal n'est utilisée automatiquement que
pour la progression de l'installation, et manuellement en dépannage avancé.

- Le créateur de lanceur s'exécute après le test synthétique et avant le marqueur
  final de réussite. `osacompile -o …app` produit l'applet natif sur le Mac cible ;
  aucune application factice compilée sous Linux n'est livrée.
- L'applet trouve le backend relativement à `path to me`. AppleScript passe les
  chemins via `quoted form of` et lance Bash avec `nohup`, tous les flux détachés.
  Le backend `--graphical` possède le verrou pendant toute la vie de l'interface,
  journalise sans doublon et présente les erreurs par Standard Additions.
- Plist et marqueur de propriété sont écrits avant la signature locale ad-hoc
  `codesign --sign -`. La vérification précède la publication. Cela n'établit pas
  une identité développeur ni une notarisation ; la première ouverture reste
  soumise aux autorisations usuelles de macOS.
- Le raccourci est un lien symbolique, créé dans le Bureau retourné par l'API
  AppleScript. Les collisions utilisent un suffixe ; un lien correct est réutilisé.
  Seuls les lanceurs appartenant au produit sont remplacés, avec l'ancien bundle
  conservé sous `.cache/`. Un échec de compilation ou signature conserve l'ancien.
- Les callbacks de sortie affichent les erreurs précoces et celles du calcul
  tout en préservant le code de sortie et en libérant le verrou. Un journal
  inaccessible déclenche une boîte de dialogue avec repli vers le guide.
- Sur Apple M, l'absence des outils déclenche seulement la demande Apple
  `xcode-select --install` : l'utilisateur confirme l'installation dans l'interface
  Apple, puis relance par double-clic. Le mode `--check` n'affiche pas de dialogue
  et ne déclenche pas cet assistant.

Références consultées : Mac Automation Scripting Guide Apple (dialogues,
`do shell script` et `quoted form of`), manuels macOS `osacompile` (`-o …app`)
et `codesign` (signature ad-hoc et vérification). La validation de la compilation,
de LaunchServices et des permissions réelles reste à effectuer sur Mac.
## Correction mémoire MPS — 2026-10-25

- Réutiliser le moteur et la détection Apple Silicon existants, sans second
  séparateur ni découpage/concaténation audio maison. Les paramètres MDXC doivent
  activer `override_model_segment_size`, sinon le YAML modèle prime sur 128/64.
- Une reprise à segments réduits puis une reprise CPU par modèle, uniquement
  après erreur mémoire MPS. Pas de reprise pour erreur CUDA, décodage ou export.
- La version épinglée `audio-separator==0.47.0` ne fournit pas `force_cpu` dans
  son constructeur : régler `torch_device`, `torch_device_mps` et le fournisseur
  ONNX sur l'instance, avant `load_model`. Ne pas modifier les fonctions torch
  globales ni les variables d'environnement d'allocation. Ce couplage de version
  est couvert par simulation et doit être revérifié en cas de mise à niveau.
- Libérer références et tracebacks avant GC puis `torch.mps.empty_cache`, sans
  désactiver la limite mémoire. Le traitement CPU peut rester limité par la RAM
  unifiée ; afficher une erreur exploitable si cette dernière tentative échoue.
- Références officielles consultées : README v0.47.0 audio-separator,
  https://github.com/nomadkaraoke/python-audio-separator/tree/v0.47.0 ; API et
  propagation des appareils confrontées au code installé de cette version.
- Les nouvelles archives utilisent les dépendances Mac précédemment résolues,
  sans réinstallation Linux ni changement global. Les simulations ne prouvent
  pas les performances/qualité natives MPS : essai réel requis chez le destinataire.
