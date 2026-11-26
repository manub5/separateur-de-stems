# Progression

## Fait

- Parcours double-clic validé : `INSTALLER.command` ouvre sa progression tout seul,
  vérifie le runtime puis crée, signe localement et vérifie un applet avec son
  raccourci sur le Bureau. Le lanceur démarre sans console ; les erreurs utilisent
  des dialogues français et les journaux. Les raccourcis étrangers sont préservés,
  les noms en collision numérotés et l'ancien lanceur conservé lors d'une mise à jour.
  Guide principal ramené à trois étapes ; commandes réservées au dépannage avancé.
- Validation de cette édition : 524 tests réussis, 1 ignoré (bundle Linux absent),
  dont 36 scénarios archives/installateurs/lanceurs ; hooks Semgrep/gitleaks et
  syntaxe Bash passés. Les ZIP régénérés contiennent 54 fichiers et leurs CRC,
  SHA-256 et profils de dépendances complets ont été revérifiés. Les outils
  natifs sont simulés : compilation AppleScript, signature réelle, LaunchServices
  et permissions macOS restent à valider sur Mac (Q-010, D-018).

- Première édition des archives sources iMac : Apple M et Intel générées dans
  `dist/macos-sources/`, avec guides HTML/TXT français, installateur, lanceur,
  dépannage et inventaires SHA-256. Chaque ZIP contient 50 fichiers et le code
  courant, sans caches, venv Linux, poids ou audio du poste de développement.
  Profils natifs résolus : 238 paquets conda Apple M et 223 Intel, plus les
  dépendances pip figées. Les fichiers de spécification complets sont interprétés
  avec les bons SHA-256 par micromamba 2.3.3 en simulation.
- Vérification livraison : 508 tests réussis, 1 ignoré (bundle Linux absent),
  dont 20 scénarios dédiés aux archives/installateurs ; syntaxe Bash, hooks
  Semgrep/gitleaks, CRC et empreintes de tous les fichiers vérifiés. La revue a
  permis de couvrir SDK incomplet, Rosetta, verrous, reprise après échec,
  déplacements et chemins avec espaces/accents. Les installations natives restent
  à faire sur Mac (Q-010) ; ce sont des archives sources, pas des `.app` validées.
  Détails et mode de transmission : `LIVRAISON_MACOS.md`.

- Remise en état après audit du 2026-10-21 : ONNX Runtime/audioread et outils dev
  installés dans `.venv`, dépendances explicites ; correctifs A-01 à A-09,
  A-11/A-12 et régressions supplémentaires de revue détaillés dans `AUDIT.md`.
  Validation récente : 488 tests réussis, 1 ignoré (binaire Linux absent),
  17 sondes de stress réussies et E2E synthétique avec le modèle le plus léger.
  Le test réel vérifie aussi l'absence de quantification intermédiaire 16 bits.
  Hooks pre-commit/Semgrep/gitleaks, traductions et cohérence des dépendances
  vérifiés ; la seule alerte pytest restante concerne `audioop` dans pydub.
- Essai manuel du FLAC fourni : cinq modèles exécutés sur torch CUDA,
  six pistes en WAV24 et MP3 320 kb/s (12 fichiers), durées/fréquences/canaux
  vérifiés et source inchangée par SHA-256 ; 375,505 s de calcul et export.
  Sorties dans `.cache/audit/flac-results/`, métadonnées dans
  `.cache/audit/flac-results.json`. Aucun score d'écoute n'est revendiqué.

- Spec validé et commité.
- Venv local opérationnel : Python 3.12, torch 2.14.0+cu130, CUDA RTX 3060.
- Phase 1 (CLI) : séparation en ligne de commande, choix des modèles, export
  WAV 24 bits et MP3 320 kb/s, annulation par sous-processus.
- Phase 2 / Plan A (UI) terminé : fenêtre principale (`MainWindow`), worker
  QThread pilote de `SubprocessSeparator`, glisser-déposer (`DropZone`),
  réglages persistés (`QSettings`), dialogue de préférences et test de fumée
  de l'application.
- Phase 2 / Plan B (i18n) terminé : catalogues FR compilés (`.ts`/`.qm`),
  libellés `tr()` extraits, changement de langue à chaud via
  `LanguageChange`/`retranslate_ui` (fenêtre, dialogue de réglages, zone de
  dépôt), langue chargée au démarrage, garde de fraîcheur du catalogue
  (`build(check=True)`). Suite de tests complète (267 tests) verte en offscreen.
- Phase 2 / Plan C, état antérieur, supersédé par le durcissement : un prototype
  PyInstaller Linux et un workflow macOS avaient été préparés avec modèles hors
  bundle. Cet état ne validait aucun artefact distribuable ni son exécution sur
  macOS arm64.
- Durcissement Tasks 1 à 3 terminé : état d'exécution UI immuable, annulation
  et fermeture asynchrones, pipeline/export hors GUI avec publication atomique,
  espace privé et nettoyage confiné, puis gates stricts d'empaquetage hors
  ligne et manifeste de modèles.
- Task 4 terminée : README bilingue, notices, questions et état de publication
  alignés sur les comportements durcis et les blockers vérifiés.
- Task 5 terminée : 427 tests rapides et le gate lent exécutés, traductions à
  jour, hooks pre-commit/semgrep/gitleaks passés et revue finale approuvée. Le
  build et son smoke restent bloqués avant artefact par les gates stricts.
- Revue finale terminée : inventaire hashé exhaustif des actifs, résolution
  frozen fail-closed et validation des vrais ffmpeg/ffprobe avant artefact
  (hash, version, architecture et dépendances macOS).

- Instruction « Modèles » (2026-09-24) : sélection SDR par piste terminée
  (voix, instrumental, batterie, basse, guitare/piano), téléchargeur vérifié
  et reprenable (`scripts/fetch_models.py`), désactivation des pistes dont un
  actif manque dans l'UI, et intégration du build macOS terminée : le workflow
  télécharge et vérifie les modèles avant PyInstaller
  (`Fetch and verify selected models`), puis mesure et plafonne la taille de
  l'archive (`scripts/check_artifact_size.py`, plafond conservateur 2 Gio)
  avant tout upload. `validate_build_inputs` accepte désormais une licence
  modèle « À vérifier » pour un build personnel (`require_distributable`
  paramétrable) ; le gate de release taggée reste strict et exige en plus
  `validate_model_bundle(..., require_distributable=True)`.
- Q-006, préparation implémentée : provenance des exécutables Homebrew relevée
  sur macOS, dylib copiées/relocalisées dans le bundle et inventoriées avec
  taille, SHA-256 et licence réelle. Le parcours Mach-O est testé sous Linux
  par simulation et validé sur le runner macOS ; le statut GPL maintient le
  gate public fermé.
- Build personnel macOS arm64 validé par le run GitHub Actions `36242245499` :
  471 tests, PyInstaller, relocation Homebrew, smoke du `.app` et de ffmpeg avec
  `PATH` vide, fermeture Mach-O, checksum et upload ont réussi. L'archive
  `StemSeparator-macos.zip` fait 1 930 531 335 octets (1,798 Gio), sous le
  plafond de 2 Gio, avec SHA-256
  `78228f59bd9b05e469ddcb6e7862d39cb6fbe323aed5dc9f9f50ea3dc3c68fcf`.

## À faire

- Exécuter les deux installateurs sources sur des iMac macOS 14+, dont la
  compilation diffq Apple M et l'interface native, puis faire relire le guide par
  un utilisateur débutant (Q-010).

- Restes de l'audit (`AUDIT.md`, Q-009) : build Linux A-10, i18n, configurations
  RoFormer du manifeste et gate public sur le manifeste final. Les corrections
  runtime et le validateur Mach-O nécessitent un nouveau build macOS personnel.

- Tester une séparation réelle avec MPS/CoreML et l'ouverture graphique du
  `.app` non signé sur un Mac Apple Silicon macOS arm64 distinct du runner.

## Bloqué

- Release publique bloquée intentionnellement : licences des poids à vérifier,
  obligations GPL des binaires/dylib Homebrew non traitées et lock transitif
  macOS arm64 hashé absent. L'inférence MPS/CoreML et l'expérience de premier
  lancement du `.app` non signé restent à valider sur un Mac cible.
## Correction mémoire MPS (2026-10-25)

- Étape 1 : tests RED (9 échecs attendus), puis 49 tests moteur/MPS GREEN.
- Validation Linux : 534 tests réussis, 2 désélectionnés ; E2E synthétique réel
  avec htdemucs_6s : 1 réussi. Avertissement existant pydub/audioop (Python 3.13).
- Nettoyage contrôlé par références faibles : aucun ancien moteur retenu avant
  vidage du cache. Les erreurs CUDA/non mémoire ne provoquent aucune reprise.
- Étape 1 commitée : `2dd2d19`, uniquement les ajouts MPS (les changements
  préexistants du moteur sont conservés non stagés).
- Étape 2 : explications Qt FR/EN, statut d'erreur détaillé et journal conservant
  les reprises ; 4 tests UI RED puis GREEN. Suite complète avant revue : 538 réussis,
  2 désélectionnés ; E2E synthétique réel : 1 réussi. Aucun essai MPS réel ici.
- ZIP sources Apple M et Intel régénérés via le parcours Python existant,
  validation CRC et inventaire SHA-256 à la génération. Pas de changement des
  dépendances Mac ni des scripts d'installation précédents.
- Hooks complets exécutés avec l'environnement virtuel/cache locaux (sans
  contournement) ; semgrep auto exige son réglage de métriques par défaut.
- Revue indépendante : aucun blocage identifié. Ajouter les tests de cycle
  traceback/modèle avec GC réel, OOM constructeur et annulation avant CPU :
  16 tests MPS réussis. Amélioration mineure différée : conserver dans les logs
  techniques le texte des premières OOM (les étapes de reprise sont déjà visibles).
- Effets de bord : CPU plus lent, léger changement de rendu possible avec les
  segments courts ; reprises limitées, exports toujours transactionnels. Aucun
  nouveau risque sécurité identifié ; limite mémoire PyTorch jamais désactivée.
- Gate final après revue : **543 tests réussis**, 2 désélectionnés, et **1 E2E
  synthétique réel réussi** ; avertissement pydub/audioop existant uniquement.
  Sources Python et traductions de chaque ZIP comparées aux fichiers courants.
- Archive Apple M : 124 967 octets ; SHA-256
  `4a2210ccec6415d2528b183782fabf0ffa798d1a118e5de698164ffe0b194284`.
- Archive Intel : 121 261 octets ; SHA-256
  `46d77b1819e5fb7470386d793bcb57cd0200daa11c63d3459a8e8efeaca4888e`.
