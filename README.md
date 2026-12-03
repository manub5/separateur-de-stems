# Séparateur de pistes (Stem Separator)

Application de bureau PySide6 fondée sur
[`audio-separator`](https://github.com/nomadkaraoke/python-audio-separator) et
des modèles UVR éprouvés. Aucun modèle n'est entraîné et aucun algorithme de
séparation n'est réimplémenté dans ce projet.

- [Français](#français)
- [English](#english)

---

## Français

### Fonctionnement

L'application accepte WAV, FLAC, MP3, AIFF et M4A et produit, pour chaque piste
demandée, un WAV 24 bits et un MP3 320 kb/s. Les pistes proposées sont voix,
batterie, basse, guitare, piano et instrumental/reste. La sélection des modèles
est décrite dans `MODELS.md`.

Une exécution capture une configuration immuable. L'entrée, la sortie et les
réglages restent verrouillés jusqu'au signal natif `QThread.finished`.
L'annulation et la fermeture sont asynchrones : elles demandent l'arrêt sans
bloquer la boucle Qt, puis attendent la fin native du thread.

La séparation et les exports WAV/MP3 s'exécutent hors de l'interface. Chaque
lot utilise un espace de travail privé, convertit le WAV par blocs bornés,
permet d'annuler ffmpeg et vérifie que tous les résultats existent. Un lot
complet est publié atomiquement dans un nouveau dossier de morceau ; un dossier
de morceau existant n'est jamais remplacé. L'échec ou l'annulation ne nettoie
que l'espace privé de l'exécution.

Le décodage intermédiaire utilise un WAV flottant et l'écriture soundfile du
moteur : les estimations des modèles ne sont pas quantifiées à 16 bits avant
l'export final. Une annulation acceptée avant publication arrête le groupe de
processus du worker sous Linux, y compris ses encodeurs. Si la publication
atomique a déjà réussi, le résultat reste un succès et ses fichiers sont conservés.

### Prérequis et développement

- Python `>=3.12,<3.13`, plage déclarée dans `pyproject.toml`.
- ffmpeg et ffprobe accessibles pour l'usage en développement.
- ONNX Runtime est une dépendance explicite, même pour les modèles PyTorch.
  L'installation par défaut fournit sa variante CPU ; les modèles RoFormer et
  Demucs utilisent néanmoins CUDA si le torch installé le permet. L'outil pre-commit fait partie de l'extra `dev`.
- Un répertoire de modèles local est recommandé pour maîtriser les actifs
  utilisés.

Sur un nouveau checkout, `python -m scripts.fetch_models` récupère les modèles
sélectionnés dans `models/`, reprend les transferts interrompus et vérifie
tailles et SHA-256. Les cases des pistes sans actifs disponibles sont grisées
avec l'explication des fichiers manquants.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

separateur-de-stems --list-models
separateur-de-stems morceau.flac --stems vocals,drums --output-dir sortie
separateur-de-stems morceau.mp3 --no-mp3

separateur-de-stems-ui
separateur-de-stems-ui --file morceau.flac
separateur-de-stems-ui --file "Morceau d'été.wav" --file suite.flac
```

### Menu KDE et appel depuis un autre logiciel

Depuis le projet, avec le `.venv` installé :

```bash
python3 scripts/install_desktop.py install
python3 scripts/install_desktop.py uninstall
```

Le script affiche ses destinations. Il demande un accord distinct pour le
lanceur du menu et pour le lien `~/.local/bin/separateur-de-stems-ui`, qui
n'écrase aucune entrée existante. Le lanceur est généré dans
`${XDG_DATA_HOME:-~/.local/share}/applications`. S'il remplace un lanceur,
il en affiche le contenu et garde une copie dans le reçu privé sous
`${XDG_STATE_HOME:-~/.local/state}/separateur-de-stems/`. La désinstallation
restaure cette copie seulement si le lanceur installé est encore intact.
Avant de déplacer le projet, désinstaller puis réinstaller depuis son nouvel
emplacement avec un `.venv` fonctionnel.

Le contrat entrant `separateur-de-stems-ui --file <fichier>` ajoute le fichier
à la fenêtre de la session graphique, sans démarrer un lot au repos.
Le dossier de l'appelant sert de base à un chemin
audio relatif ; les modèles et le cache par défaut restent dans le projet.
Pour un appel par nom hors `.venv`, `~/.local/bin` doit figurer dans le `PATH`
de l'appelant.

Le dépôt, « Ouvrir » et `--file` répétable ajoutent des fichiers décochés.
Cochez les morceaux à traiter, puis cliquez sur « Séparer » ou utilisez
le menu contextuel. Le lot est fixé au démarrage et traité dans l’ordre
de la liste ; un échec n’interrompt pas les autres fichiers. « Annuler »
arrête le lot et laisse les morceaux non traités dans la liste, sans
supprimer les WAV ou MP3 déjà publiés. Sélectionnez
un morceau terminé dans la liste pour retrouver ses pistes. Le titre ou l’icône
lecture/pause permet d’écouter l’original ou une piste séparée, une à la fois.
La poignée à six points transmet l’original ou le WAV publié sans fichier
temporaire. Vous pouvez aussi importer les exports depuis le dossier de sortie.
Ce dossier est configurable dans les réglages, où la langue est aussi
modifiable (anglais par défaut pour une nouvelle configuration).

#### Vérifier Bitwig et le chopper sous KDE Wayland

1. Fermez le séparateur s’il est déjà ouvert. Dans une session KDE Wayland,
   démarrez-le avec `QT_QPA_PLATFORM=wayland separateur-de-stems-ui`.
2. Séparez un WAV synthétique nommé, par exemple, `Voix d’été.wav`. Si le lot
   contient plusieurs morceaux, sélectionnez le premier morceau terminé.
3. Glissez l’original, puis une piste séparée, par leur poignée à six points
   vers une piste audio de Bitwig et vers la zone d’import du chopper.
4. Vérifiez l’import et la conservation des fichiers source. Écoutez aussi
   l’original et le résultat depuis leur titre pour vérifier la sortie audio.

Si `diffq` ne compile pas faute de headers sous Linux, consulter D-002 dans
`DECISIONS.md` : le venv de développement utilise le wheel `diffq-fixed` et une
installation contrôlée des dépendances. Ne pas installer de paquet système.
Une variable `AUDIO_SEPARATOR_MODEL_DIR` différente du dossier sélectionné est
refusée explicitement afin d'éviter un chargement dans un emplacement inattendu.

Sous Linux, l’interface choisit Wayland en session Wayland et XCB autrement.
Le mode Wayland natif évite le pont XWayland lors du dépôt vers le chopper
Wayland. Vous pouvez choisir explicitement un autre backend avec
`QT_QPA_PLATFORM` ; une valeur déjà définie
est toujours conservée (par exemple `offscreen` pour les tests).

En développement, les modèles résident dans `models/` ou dans le répertoire
explicitement choisi dans les réglages. Si un actif manque,
`audio-separator` peut télécharger et mettre en cache des fichiers selon son
propre comportement. Le développement n'offre donc pas une garantie hors ligne.

### Traductions et tests

```bash
python scripts/build_translations.py
python scripts/build_translations.py --check
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

### Diffusion

Il n'y a pas de build empaqueté. Les licences des poids des modèles sont à
vérifier (`QUESTIONS.md`, Q-004) : ne pas redistribuer les modèles avant cela.
Les attributions vérifiées et les éléments en attente figurent dans
`THIRD_PARTY_NOTICES.md`.

---

## English

### Behavior

The application accepts WAV, FLAC, MP3, AIFF, and M4A and produces a 24-bit WAV
and a 320 kb/s MP3 for each requested stem. Available stems are vocals, drums,
bass, guitar, piano, and instrumental/other. Model selection is documented in
`MODELS.md`.

Each run captures immutable configuration. Input, output, and settings controls
remain locked until native `QThread.finished`. Cancellation and closing are
asynchronous: they request shutdown without blocking the Qt event loop and
wait for native thread completion.

Separation and WAV/MP3 exports run outside the GUI. Each batch uses a private
workspace, performs bounded-block WAV conversion, supports cancellable ffmpeg,
and verifies every result. A complete batch is published atomically to a new
song directory; an existing song directory is never replaced. Failure or
cancellation cleans only that run's private workspace.

Intermediate decoding uses floating-point WAV and the engine's soundfile writer,
preserving model estimates until final export instead of quantizing them to
16 bits. Cancellation accepted before publication stops the worker's process
group on Linux, including its encoders. Once atomic publication succeeds,
the outcome remains successful and the published files are retained.

### Requirements and development

- Python `>=3.12,<3.13`, as declared by `pyproject.toml`.
- ffmpeg and ffprobe available for development use.
- ONNX Runtime is an explicit dependency, including for PyTorch models. The
  default installation provides its CPU variant; RoFormer and Demucs still use
  CUDA when supported by the installed torch. pre-commit is included in the `dev` extra.
- A local model directory is recommended to control the assets being used.

On a fresh checkout, `python -m scripts.fetch_models` downloads the selected
models into `models/`, resumes interrupted transfers, and verifies sizes and
SHA-256 hashes. Stems with unavailable assets are disabled with a missing-file
explanation.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

separateur-de-stems --list-models
separateur-de-stems track.flac --stems vocals,drums --output-dir out
separateur-de-stems track.mp3 --no-mp3

separateur-de-stems-ui
separateur-de-stems-ui --file track.flac
separateur-de-stems-ui --file "Summer track.wav" --file next.flac
```

On Linux, the GUI defaults to native Wayland in Wayland sessions and XCB otherwise.
Set `QT_QPA_PLATFORM` explicitly to select another
backend; an existing value is always preserved (for example, `offscreen` for
tests).

In development, models live in `models/` or in the directory explicitly chosen
in settings. If an asset is missing, `audio-separator` may download and cache
files according to its own behavior. Development therefore has no offline
guarantee.

### KDE menu and calls from other applications

From the project directory, with the `.venv` installed:

```bash
python3 scripts/install_desktop.py install
python3 scripts/install_desktop.py uninstall
```

The script shows its destinations and asks separately about the menu launcher
and the `~/.local/bin/separateur-de-stems-ui` link. The link never replaces an
existing entry. The launcher is generated in
`${XDG_DATA_HOME:-~/.local/share}/applications`. Before replacing a launcher,
the script shows its contents and saves a copy in a private receipt under
`${XDG_STATE_HOME:-~/.local/state}/separateur-de-stems/`. Uninstall restores that
copy only if the installed launcher is still intact. Uninstall before moving
the project, then reinstall from the new location with a working `.venv`.

The inbound contract `separateur-de-stems-ui --file <file>` adds the file to the
graphical session's window without starting an idle queue. Relative audio paths are based on the caller's
directory; default models and cache stay in the project. To call by name
outside the virtual environment, put `~/.local/bin` on the caller's `PATH`.

Drop files, select them with **Open**, or repeat `--file` to add them to the
list, unchecked. Check the songs to process, then click **Separate** or
choose it from the context menu. The batch is fixed at startup and processed
in list order; a failed file does not stop the rest. **Cancel** stops the
batch while retaining unprocessed songs and published WAV and MP3 files. Select a completed
song in the list to see its stems. Use the title or play/pause icon to listen
to one original file or stem at a time. The six-dot handle transfers the
original or published WAV path without a temporary file. You can also import
exports manually from the output folder. Set that folder and the language
in Settings; English is the default for new profiles.

#### Verify Bitwig and chopper on KDE Wayland

1. Close the separator if it is running. In a KDE Wayland session, start it
   with `QT_QPA_PLATFORM=wayland separateur-de-stems-ui`.
2. Split a synthetic WAV with spaces and accents in its name, such as
   `Voix d’été.wav`. In a multi-file batch, select the first completed song.
3. Use the six-dot handles to drop the original and a stem onto an audio
   track in Bitwig and into chopper’s import area.
4. Check that both apps import the expected files and that the originals
   remain in place. Click the titles to check local audio playback as well.

If `diffq` cannot compile on Linux because development headers are unavailable,
see D-002 in `DECISIONS.md` for the local `diffq-fixed` wheel workaround. Do not
install system packages. A conflicting `AUDIO_SEPARATOR_MODEL_DIR` environment
override is rejected explicitly rather than silently loading another directory.

### Translations and tests

```bash
python scripts/build_translations.py
python scripts/build_translations.py --check
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

### Distribution

There is no packaged build. Model weight licences remain to be verified
(`QUESTIONS.md`, Q-004): do not redistribute the models before that. Verified
attributions and pending items are listed in `THIRD_PARTY_NOTICES.md`.
