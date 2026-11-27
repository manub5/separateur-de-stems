# Intégration KDE et chopper — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Installer le lanceur KDE, recevoir des WAV, traiter une file séquentielle et glisser les WAV publiés.

**Architecture:** L’installateur est un script indépendant de Qt. L’interface regroupe les entrées dans une file pilotée par le cycle de vie du worker, reçoit les appels via un canal Qt local et expose les WAV par morceau dans des lignes réutilisables.

**Tech Stack:** Python 3.12, bibliothèque standard Linux, PySide6, pytest et pytest-qt.

**Spec:** [Intégration KDE et chopper](../specs/2026-11-27-integration-kde-chopper-design.md).

## Global Constraints

- Branche `integration-kde-chopper` ; aucun merge, push ou changement d’une autre branche.
- Un commit local avec hooks par étape ; arrêt et compte rendu après chacun, puis validation avant de reprendre.
- Aucun accès au projet chopper ; aucune écriture hors projet par l’agent. `HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME`, `XDG_CONFIG_HOME`, `XDG_CACHE_HOME`, `XDG_RUNTIME_DIR` et `TMPDIR` isolés sous `.cache/` pour les tests concernés ; signaux synthétiques uniquement.
- Préserver `separateur-de-stems-ui --file <fichier>` et `chopper <fichier.wav>`. Pas de changement de thème, d’empaquetage, du moteur ou du pipeline de publication.
- Avant chaque commit : suite pytest hors écran, E2E synthétique avec le modèle léger, vérification des traductions si modifiées, diff et hooks.

## Review Focus

- Une entrée de menu changée après consentement ou remplacée après installation n’est jamais reprise sans accord distinct (étape 1).
- Une interruption entre le reçu et le remplacement ne perd ni l’ancien lanceur ni la possibilité de désinstaller (étape 1).
- Le vrai point d’entrée garde intégralement un chemin audio relatif avec accents et espaces, même depuis un autre dossier (étape 2).
- Un succès publié juste avant l’annulation reste terminé ; une fermeture ne démarre aucun worker suivant (étape 3).
- Une piste d’un morceau précédent reste glissable après le traitement du suivant ; le fichier source du glisser reste le WAV publié (étape 4).

## Étape 1 — Installation KDE, désinstallation et contrat de commande

**Fichiers :** `scripts/install_desktop.py`, `tests/test_install_desktop.py`, `separateur_de_stems/ui/paths.py`, `separateur_de_stems/ui/main_window.py`, `tests/ui/test_paths.py`, `AGENTS.md`, `DECISIONS.md`, `README.md`, `PROGRESS.md`, `PLAN.md` et les deux archives.

**Interfaces :** `python3 scripts/install_desktop.py {install,uninstall}`. `main(argv: list[str] | None = None) -> int`. `default_model_dir() -> str` et `default_cache_dir() -> str` renvoient des chemins absolus du projet ; un dossier de modèles configuré relatif est résolu depuis le même projet, sans changer le CWD du processus.

- [ ] Écrire les tests de l’installateur par sous-processus depuis un faux checkout : `test_refus_sans_ecriture`, `test_menu_et_lien_consentements_independants`, `test_lanceur_kde_et_chemins_complexes`. Vérifier affichage des destinations avant réponse, aucune création après deux refus, lecture correcte de `Exec` et `Path`, lien vers le `.venv` et `desktop-file-validate` si présent.
- [ ] Ajouter `test_sauvegarde_et_restauration` (fichier avec mode et lien symbolique, y compris lien cassé), `test_lien_existant_jamais_ecrase`, `test_repetition_et_desinstallation_partielle`, `test_entree_modifiee_ou_disparue_preservee`, `test_modification_apres_consentement` et `test_reprise_apres_interruption`. Comparer type, octets et permissions ou cible brute, et vérifier que refus et conflits ne consomment pas de sauvegarde.
- [ ] Lancer `pytest tests/test_install_desktop.py tests/ui/test_paths.py` hors écran : les nouveaux comportements doivent manquer avant implémentation. Écrire d’abord les nouvelles attentes de `test_paths.py` pour un appel depuis un autre dossier.
- [ ] Implémenter l’installateur. Déterminer les destinations avant de demander ; collecter les accords avant de créer le répertoire d’état ou le verrou. Protéger les opérations concurrentes par verrou local au reçu. Utiliser un reçu JSON versionné et une sauvegarde privée de l’entrée d’origine ; journaliser l’intention avant mutation et la réconcilier avec l’état constaté au prochain appel. Recontrôler les objets après le consentement. Préparer une restauration avant remplacement et publier le fichier ou le lien restauré atomiquement quand une sauvegarde existe. Pour le lien de commande, utiliser une création sans écrasement. Face à un reçu illisible ou un état incohérent, conserver les fichiers et signaler l’écart.
- [ ] Vérifier les règles d’échappement `Exec` et `Path` dans la spec Desktop Entry. Générer le lanceur à partir du chemin réel du checkout et de son `.venv`, sans shell. Laisser le lanceur local versionné indépendant. Stabiliser les ressources UI au projet en gardant les chemins d’entrée relatifs au dossier de l’appelant.
- [ ] Mettre à jour les règles de périmètre d’`AGENTS.md`, remplacer D-022 et les passages FR/EN du README ; distinguer la commande stable déjà disponible des fonctions des étapes suivantes. Mentionner install/uninstall, la sauvegarde, le `PATH` et la conduite en cas de déplacement du checkout. Garder Q-010 ouverte tant que le vrai lanceur n’a pas été traité.
- [ ] Relancer les tests ciblés et les vérifications communes, mettre à jour `PROGRESS.md` et `PLAN.md`, committer `Installer le lanceur KDE sur consentement` puis arrêter.

## Étape 2 — Vérifier les deux entrées WAV

**Fichiers :** `tests/ui/test_drop_zone.py`, `tests/ui/test_app_smoke.py` ; `drop_zone.py` ou `app.py` si un défaut est reproduit.

**Interfaces :** `DropZone.fileDropped(str)`, `MainWindow.current_file() -> str | None`, `separateur-de-stems-ui --file <fichier>`.

- [ ] Tester avec `QMimeData.setUrls([QUrl.fromLocalFile(...)])` et des événements Qt de drag-enter et drop : le WAV synthétique est accepté et sélectionné. Tester le point d’entrée réel hors écran depuis un autre CWD, avec un probe de test qui capture la sélection avant de quitter ; vérifier un chemin relatif contenant espaces et accents et l’absence de démarrage du worker.
- [ ] Exécuter les tests ciblés. S’ils réussissent, committer uniquement les tests et le suivi documentaire. Si un contrat échoue, isoler la cause, corriger au plus près et relancer.
- [ ] Exécuter les vérifications communes, actualiser le suivi, committer `Vérifier la réception d’un WAV par dépôt et commande` puis arrêter.

## Étape 3 — File séquentielle et instance unique

**Fichiers :** `drop_zone.py`, `main_window.py`, `app.py`, `separateur_de_stems/ui/single_instance.py`, catalogue FR et tests UI associés.

**Interfaces :** `MainWindow.add_files(paths: list[str]) -> tuple[list[str], list[str]]` renvoie les chemins ajoutés et rejetés ; `MainWindow.open_file(path: str) -> None` reste un adaptateur à un chemin. `--file` répétable ; le relais utilise des chemins absolus et répond après examen de l’ajout.

- [ ] Écrire puis lancer des tests hors écran pour le dépôt mixte, la sélection multiple, le retrait d’une entrée en attente, l’ajout pendant un lot et le `--file` répétable. Couvrir l’ordre, la traduction des états et l’accès aux WAV de chaque morceau terminé.
- [ ] Écrire puis lancer des tests à worker injecté : pas de second worker avant `finished`, échec suivi du fichier suivant, annulation qui vide les attentes, succès déjà publié conservé, fermeture sans relance. Montrer que les réglages d’un lot restent constants.
- [ ] Implémenter une seule voie d’ajout, le sélecteur multiple, les états et la transition entre workers. Conserver les résultats par morceau, les afficher en sélectionnant un morceau terminé, proposer au plus une ouverture du dossier en fin de lot et maintenir le bouton chopper sur chaque WAV affiché.
- [ ] Vérifier la documentation officielle `QLocalServer`, `QLocalSocket` et `QLockFile` avant implémentation. Tester deux démarrages simultanés, les appels avec plusieurs chemins ou sans chemin, le refus pendant fermeture et la reprise après crash dans un runtime XDG isolé.
- [ ] Implémenter le verrou et le serveur local réservés à l’utilisateur, avec nom stable par session graphique. Relayer une requête bornée et son accusé, sans renvoi automatique en cas de timeout. Réserver la récupération d’un socket périmé au détenteur du verrou.
- [ ] Relancer les tests, régénérer le catalogue, exécuter les vérifications communes, actualiser le suivi, committer `Traiter les fichiers en série dans une instance unique` puis arrêter.

## Étape 4 — Glisser les WAV publiés

**Fichiers :** `separateur_de_stems/ui/result_row.py`, `main_window.py`, catalogue FR, `tests/ui/test_result_row.py` et `README.md`.

**Interfaces :** `ResultRow(wav_path: Path, parent: QWidget | None = None)` contient la piste publiée, la poignée et le bouton ; le clic continue d’appeler le lancement chopper existant.

- [ ] Tester qu’après dépassement du seuil de glisser, la poignée transmet une seule URL locale égale au chemin du WAV publié, en copie, et ne crée aucun fichier temporaire. Couvrir accents et espaces, piste d’un morceau précédent, et bouton chopper toujours utilisable.
- [ ] Vérifier `QDrag`, `QMimeData` et `QUrl` dans la doc Qt officielle, puis implémenter la ligne réutilisable et la poignée. Aucun style ni forme d’onde à cette étape.
- [ ] Documenter l’essai manuel Bitwig et chopper sous KDE Wayland avec Qt en XCB conformément à la spec. Relancer les tests et les vérifications communes, archiver le chantier, committer `Glisser les pistes WAV publiées vers les autres applications` puis arrêter.
