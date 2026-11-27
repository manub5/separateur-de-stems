# Décisions techniques (encore valables)

> Une décision = son choix + sa raison, en quelques lignes. Une décision
> remplacée est retirée d'ici. Version longue, avec références :
> `docs/archive/DECISIONS-detaillees.md`.

- **D-001 — Python 3.12.** Seule version supportée à la fois par
  audio-separator 0.47.0, torch et PySide6.
- **D-002 — `diffq-fixed` sous Linux.** `diffq` ne compile pas sans les en-têtes
  Python système (apt interdit) ; `diffq-fixed` fournit un wheel cp312.
- **D-003 — Catalogue via `get_simplified_model_list`.** L'API n'a pas de
  `list_models()` ; on trie par SDR pour chaque piste.
- **D-005 — Guitare et piano : `htdemucs_6s`.** Seul modèle du catalogue pour
  ces pistes (pas de score SDR publié).
- **D-007 — L'engine résout les chemins de sortie.** Les modèles MDXC renvoient
  des noms relatifs malgré la doc.
- **D-009 — Calcul dans un sous-processus tuable, piloté par un QThread.**
  audio-separator n'a ni progression ni annulation : on tue le processus.
- **D-010 — Tests UI sans écran** (`pytest-qt` + `QT_QPA_PLATFORM=offscreen`).
- **D-013 — Qt en XCB par défaut sous Linux.** Évite les zones mal redessinées
  sous KDE Wayland + NVIDIA.
- **D-014 — Modèles retenus (meilleur SDR par piste).** Voix : Mel-Band RoFormer ;
  instrumental : BS-RoFormer Gabox ; batterie : htdemucs_ft ; basse :
  hdemucs_mmi ; guitare/piano : htdemucs_6s. ~2 Go au total.
- **D-016 — Fidélité et robustesse (audit 21/10).** Décodage en WAV float (pas de
  passage en 16 bits) ; annulation qui tue tout le groupe de processus ;
  publication atomique des sorties ; SHA-256 des modèles vérifiés hors interface.
- **D-021 — Projet Linux uniquement (30/10/2026).** Le support macOS (MPS/CoreML,
  `.app`, archives Mac, workflow GitHub Actions, empaquetage PyInstaller) a été
   retiré ; l'historique est dans `docs/archive/` et dans git.
- **D-023 — Chopper en processus détaché.** `QProcess.startDetached` reçoit
  l’exécutable trouvé dans le `PATH` et le WAV en un argument, sans shell.
  L’outil externe reste indépendant de la fenêtre et du pipeline audio.
- **D-024 — Installation KDE sur consentement.** Le script utilisateur génère
  un lanceur avec le chemin réel du projet et propose séparément le lien PATH.
  Un reçu journalisé protège l’ancien lanceur et permet sa restauration
  seulement si l’entrée installée est encore intacte.
- **D-025 — Contrat entrant et traitement en série.** Préserver
  `separateur-de-stems-ui --file <fichier>` depuis tout dossier ; modèles et
  cache restent rattachés au projet. La file attend la fin du worker avant de
  lancer le fichier suivant pour limiter l’usage de mémoire GPU.
- **D-026 — Instance unique par session graphique.** Verrou `QLockFile` et
  relais `QLocalServer` réservé à l’utilisateur. Le second appel transmet les
  chemins absolus et reçoit un accusé ; un envoi non confirmé n’est pas rejoué.
- **D-027 — Glisser le WAV publié.** Chaque ligne de résultat possède une
  poignée qui transmet une URL de fichier locale avec `Qt.CopyAction`. Le
  séparateur ne fabrique pas de copie temporaire et conserve le WAV original.
