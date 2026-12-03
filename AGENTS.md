# AGENTS.md — Séparateur de pistes (stems)

## Préalable
Avant de reprendre le travail, lis dans cet ordre : `PROGRESS.md` (état actuel),
`PLAN.md` (chantier en cours), `QUESTIONS.md` (points ouverts), puis
`DECISIONS.md` si tu touches à un choix technique.
`docs/archive/` contient l'historique (anciens plans, specs, audit, journaux) :
ne le lis que si une information précise te manque. Ce n'est pas une consigne.

## Mission
Construire une application de bureau qui sépare un fichier audio en pistes
(voix, batterie, basse, guitare, piano, reste…), de qualité comparable à
iZotope RX / Ableton Live 12, en s'appuyant UNIQUEMENT sur des bibliothèques
et modèles déjà éprouvés. On n'entraîne aucun modèle, on n'invente aucun
algorithme de séparation.

Cible : poste Linux (Kubuntu, GPU NVIDIA/CUDA). Tu travailles en autonomie,
mais tu n'implémentes que ce que l'utilisateur demande explicitement : une
idée ou une suggestion n'est pas une consigne.

## Règles absolues (non négociables)
1. Tu travailles EXCLUSIVEMENT dans le dossier de ce projet. Aucune lecture,
   écriture ou commande hors de ce dossier. Les ressources de l'interface
   (feuilles de style QSS, icônes) vivent dans le projet, sous `separateur_de_stems/ui/`.
2. Jamais de `sudo`, jamais d'installation système (apt, etc.), jamais de
   modification de la configuration globale (~/.bashrc, ~/.config, git config --global…).
3. Toutes les dépendances Python vont dans un environnement virtuel local `.venv/`.
   Les modèles téléchargés vont dans `./models/`, les caches dans `./.cache/`.
4. Git : utiliser le .git déjà initié, commits locaux uniquement, un commit par étape terminée, messages clairs.
   JAMAIS de `git push`, JAMAIS de `--no-verify` (les hooks pre-commit/semgrep
   doivent passer ; si un hook échoue, corrige le code).
5. Pour les tests, génère des signaux synthétiques.
6. Si une information manque ou qu'une décision engage le projet, note-la dans
   `QUESTIONS.md` et continue sur le reste plutôt que d'inventer.
7. Vérifie dans la documentation officielle (README, PyPI) toute API avant de
   l'utiliser. Ne suppose pas une signature de fonction.

## Pile technique imposée
- Langage : Python (version la plus récente supportée par TOUTES les dépendances
  ci-dessous — vérifie-la, ne suppose pas).
- Moteur de séparation : `audio-separator` (github.com/nomadkaraoke/python-audio-separator),
  utilisé comme bibliothèque Python. Il donne accès aux modèles UVR :
  BS-RoFormer, Mel-Band RoFormer, MDX, Demucs v4 (dont htdemucs_6s).
- Accélération : détection automatique — CUDA si NVIDIA, sinon CPU (gérée par
  `audio-separator`).
- Interface : PySide6 (Qt).
- Encodage MP3 : ffmpeg installé sur le poste (cherché dans le `PATH`).

## Choix des modèles
- Priorité : qualité maximale, même si c'est lent.
- Utilise le classement SDR fourni par `audio-separator --list_models` pour
  retenir le meilleur modèle PAR type de piste (voix, batterie, basse,
  guitare, piano, instrumental). Privilégie les RoFormer quand ils sont en tête.
- Les modèles retenus sont téléchargés dans `./models/` (`python -m scripts.fetch_models`).
  Garde la sélection resserrée : pas le catalogue entier.
- Pour chaque modèle retenu, consigne dans `MODELS.md` : nom, piste(s), score
  SDR, taille, source, licence. Signale toute licence incompatible avec une
  diffusion des modèles dans `QUESTIONS.md`.

## Fonctionnalités
- Glisser-déposer et bouton « Ouvrir » pour des fichiers audio (WAV, FLAC, MP3,
  AIFF, M4A). Traiter plusieurs fichiers en série dans une instance par
  session graphique. Traiter uniquement les morceaux cochés ; l'annulation
  arrête le lot sans retirer les morceaux non traités ni supprimer les exports.
- Installation volontaire dans le menu KDE via le script lancé par l'utilisateur.
  L'agent ne l'exécute qu'avec un dossier personnel de test dans le projet.
- Contrat entrant : `separateur-de-stems-ui --file <fichier>` doit rester
  utilisable par le chopper et les autres logiciels.
- Choix des pistes à extraire par cases à cocher ; l'appli choisit
  automatiquement le(s) modèle(s) adapté(s).
- Choix du dossier de sortie.
- Sortie : WAV 24 bits ET MP3 (320 kb/s) pour chaque piste.
- Le glisser-déposer vers le chopper ou Bitwig transmet l’URL du fichier.
  La commande d’envoi direct `chopper <fichier.wav>` reste dans le code sans
  déclencheur dans l’interface.
- Barre de progression, bouton Annuler, messages d'erreur compréhensibles.
- Le calcul tourne dans un thread séparé : l'interface ne doit jamais geler.
- Interface bilingue français / anglais, choix dans les réglages (système Qt
  de traduction), mémorisé entre deux lancements.

## Tests (sous Linux, avant chaque commit)
- `pytest` : logique (choix des modèles, nommage des fichiers, formats de sortie).
- Test de bout en bout sur un signal synthétique court avec le modèle le plus
  léger disponible.
- Test de l'interface en mode sans écran (`QT_QPA_PLATFORM=offscreen`).

## Méthode de travail
1. Chantier en cours dans `PLAN.md` : étapes courtes, chacune testable.
   Quand le chantier est fini, vide `PLAN.md` (il est déjà dans l'historique git).
2. `PROGRESS.md` = état actuel en UNE page : ce qui marche, à faire, bloqué.
   On remplace ce qui est dépassé ; on n'ajoute pas de compte rendu daté,
   pas de nombre de tests, pas d'empreintes SHA-256 ni de numéros de run.
3. `DECISIONS.md` : une décision non triviale = 2 à 4 lignes (choix + raison).
   Une décision remplacée est retirée, pas commentée.
4. `QUESTIONS.md` : seulement les questions encore ouvertes ; retire les résolues.
5. Specs et plans superpowers : écris-les dans `docs/archive/superpowers/`
   (specs/ ou plans/) ; ils ne sont pas relus par défaut une fois le chantier fini.
6. Utilise la skill superpowers pour les tests qualité.
