# Plan

## Correction mémoire MPS (2026-10-25)

- [x] Étape 1 — tests simulés puis correction dans le moteur existant : Apple
  Silicon uniquement, MDXC 128 puis 64 trames (override activé), MDX 128 puis
  64, Demucs 4 puis 2 secondes, batch 1 ; libérer les références avant le
  cache MPS ; troisième tentative CPU explicite avant chargement du modèle.
- [x] Étape 2 — messages Qt FR/EN de reprise et d'erreur détaillée, documentation
  du parcours d'installation Python Mac et vérification des archives sources.
- [x] Avant chaque commit local : suite Linux/offscreen, E2E synthétique réel,
  hooks ; aucun push. Couvrir OOM au chargement/inférence, erreurs non mémoire,
  annulation entre tentatives et échec CPU. Aucune désactivation du garde-fou MPS.

Architecture : conserver `platform.is_apple_silicon`, `_lazy_separator_factory`
et `SeparationEngine` ; pas de moteur ni découpage audio supplémentaire.
Les paramètres sont documentés dans le README officiel audio-separator v0.47.0
(consulté le 2026-10-25). Le forçage CPU n'a pas de paramètre constructeur public :
configurer les appareils de l'instance avant `load_model`, conformément aux
attributs transmis à l'architecture dans cette version épinglée, avec test dédié.
Les segments plus courts peuvent modifier légèrement le rendu ; le CPU ralentit
le traitement. Les sorties restent privées jusqu'à publication par le pipeline.

- [x] Créer les fichiers de suivi, la structure du projet, l'environnement virtuel et installer les dépendances avec le contournement `diffq-fixed` documenté.
- [x] Créer le squelette `core` et les tests unitaires de nommage et d'export.
- [x] Implémenter `models.py`, récupérer les modèles, les classer par SDR et mettre à jour `MODELS.md`.
- [x] Implémenter `engine.py`, une CLI minimale et un test de bout en bout synthétique.
- [x] Gérer le choix des pistes et des modèles multiples, ainsi que les sorties WAV 24 bits et MP3.
- [x] Créer l'interface PySide6 avec worker `QThread`, sous-processus annulable et glisser-déposer.
- [x] Ajouter les traductions français/anglais et la persistance des préférences.
- [x] Tester l'empaquetage Linux avec PyInstaller et préparer le workflow macOS différé.
- [x] Task 1 — rendre le cycle d'exécution UI immuable, non bloquant et sûr.
- [x] Task 2 — isoler le pipeline, déplacer les exports hors GUI et confiner le nettoyage.
- [x] Task 3 — imposer les actifs hors ligne et les gates de publication reproductible.
- [x] Task 4 — aligner documentation, licences inconnues et état de publication bloqué.
- [x] Task 5 — exécuter le gate qualité complet ; la validation macOS arm64 et le build distribuable restent conditionnés aux actifs et licences manquants.
- [x] Revue finale — migrer le manifeste modèles vers un inventaire hashé exhaustif et refuser les poids Demucs non inventoriés.
- [x] Revue finale — faire échouer explicitement la résolution des modèles d'un bundle frozen incomplet.
- [x] Revue finale — lier le manifeste ffmpeg/ffprobe aux binaires réels (hash, version, architecture et dépendances injectables).
- [x] Revue finale — placer les gates avant archivage, valider aussi les binaires du bundle et vérifier le checksum de l'archive.
- [x] Revue finale — aligner les documents sur le seul état versionné, exécuter tous les contrôles puis produire un commit unique.
- [x] Sélectionner les meilleurs modèles SDR pour les six pistes et inventorier tous leurs actifs.
- [x] Ajouter le téléchargement vérifié et reprenable dans `models/`.
- [x] Griser dans l'interface les pistes dont les modèles manquent et tester chaque piste.
- [x] Intégrer le téléchargement au workflow macOS personnel et mesurer l'artefact.
- [x] Préparer ffmpeg/ffprobe Homebrew GPL sur le runner et enregistrer version,
  source et SHA-256 réels pour l'artefact personnel.
- [x] Copier/relocaliser les dylib Homebrew et les inclure dans le manifeste du
  `.app` ; garder la release publique bloquée (Q-006).
- [x] Valider le build personnel macOS arm64, ses smokes hors `PATH`, la fermeture
  Mach-O et l'archive de 1 930 531 335 octets ; l'inférence MPS/CoreML réelle
  reste à tester sur un Mac cible (Q-007).
- [x] Audit du 2026-10-21 : relire code et documents, exécuter la suite et les
  sondes de résistance, consigner les résultats et limites dans `AUDIT.md`.
- [ ] Corriger et revalider les anomalies priorisées dans `AUDIT.md`.
  - [x] Rétablir ONNX Runtime, PyInstaller et les contrôles dans `.venv` ; rendre
    les dépendances déclarées cohérentes avec l'installation documentée.
  - [x] Ajouter des régressions puis corriger A-01 à A-07 : résolution du bundle
    personnel, fidélité audio, processus descendants, queue, mapping et Mach-O.
  - [x] Traiter les erreurs de lancement UI, la frontière de publication et
    les répétitions de validation lourde ; garder les limites macOS explicites.
  - [x] Exécuter suite complète, stress et E2E synthétique, puis un essai manuel
    sur le FLAC fourni ; consigner les résultats sans modifier le fichier source.

## Archives sources pour utilisateurs iMac

- [x] Résoudre les dépendances natives Apple Silicon et Intel avec micromamba,
  documenter le prérequis de compilation diffq sur Apple Silicon, et consigner
  les versions et empreintes réelles.
- [x] Préparer installation/lancement locaux et guides français pas à pas avec
  contrôles d'architecture, version macOS, reprise et messages d'erreur.
- [x] Générer deux ZIP du code actuel par liste d'inclusion stricte, avec manifeste
  des fichiers ; les modèles sont téléchargés et vérifiés sur le Mac destinataire.
- [x] Vérifier les deux archives, les commandes par simulation, les régressions
  et les limites natives ; livrer chemins, tailles et SHA-256.

## Simplification à double-clic validée

- [x] Ajouter des régressions pour le lanceur graphique, les erreurs et les raccourcis.
- [x] Créer le `.app` natif lors de l'installation, le raccourci du Bureau et les
  dialogues français ; préserver les données et la reprise en cas d'échec.
- [x] Réduire le guide principal aux trois étapes de double-clic.
- [x] Exécuter les contrôles finaux et régénérer les deux ZIP.
