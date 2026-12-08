# Plan d’implémentation — refactorisation interne

> **Exécution :** utiliser `superpowers:executing-plans` avec arrêt après chaque
> étape, conformément à la demande de l’utilisateur.

**Objectif :** organiser le code sans modification observable.

**Architecture :** consolider l’état avant d’extraire file et résultats ;
traiter ensuite le validateur et les utilitaires séparément.

**Pile :** Python 3.12, PySide6, pytest.

**Spec :** `docs/archive/superpowers/specs/2026-12-07-refactorisation-interne.md`

## Contrôles communs

- Enregistrer les lignes de `separateur_de_stems/ui/main_window.py` avant/après.
- Exécuter `QT_QPA_PLATFORM=offscreen python -m pytest -q`, puis
  `QT_QPA_PLATFORM=offscreen python -m pytest -q -m slow tests/test_e2e.py`,
  puis `python scripts/build_translations.py --check` et les hooks pre-commit.
- Comparer les tests et ressources dans le diff ; aucun test supprimé ni
  affaibli. Commiter et s’arrêter avec un essai manuel proposé.

## Étape 0 — Référence

- [x] Tester sans modification versionnée, sur `master`, puis créer le jalon
  vide `6065d68` sur `refactor/organisation-interne`.

## Étape 1 — État d’exécution

- [x] Caractériser dans `tests/ui/test_main_window.py` les passages repos,
  travail, annulation et fin de thread, le passage au morceau suivant,
  l’annulation par le bouton pendant l’écriture et la fermeture différée.
  Réutiliser les workers pilotables pour séparer résultat et fin du thread.
- [x] Dans `separateur_de_stems/ui/main_window.py`, remplacer les drapeaux et
  références dispersées par `_RunState` et `_RunPhase`. Toute mise à jour
  passe par `_transition_run(...)`. Garder la distinction entre résultat
  terminal et fin du thread, y compris si une publication arrive après Annuler.
- [x] Adapter dans `tests/ui/test_single_instance.py` et
  `tests/ui/test_retranslate.py` les accès aux états internes, avec les mêmes
  assertions ; conserver le cas de rendu de l’ancien état d’export verrouillé.
- [x] Vérifier, commiter, s’arrêter.

## Étape 2 — Liste et file

- [x] Isoler le modèle de liste et le lot figé dans
  `separateur_de_stems/ui/batch_queue.py` et relier ses signaux à `MainWindow`.
  Préserver la résolution des chemins, l’acceptation des doublons et la sélection.
- [x] Tester hors fenêtre l’ordre du lot, les ajouts tardifs et le retrait ;
  conserver les tests de bout en bout de la fenêtre. Vérifier, commiter, s’arrêter.

## Étape 3 — Résultats

- [x] Extraire les lignes d’écoute et de résultat et la gestion du lecteur
  partagé dans `separateur_de_stems/ui/results_panel.py`.
- [x] Préserver les contextes de traduction Qt et la hiérarchie des widgets ;
  conserver les tests de langues, lecture et glisser-déposer.
  Vérifier, commiter, s’arrêter.

## Étape 4 — Validateur

- [x] Caractériser le premier diagnostic d’un manifeste à défauts multiples ;
  dans `separateur_de_stems/core/bundle_manifest.py`, extraire les vérifications
  de schéma, métadonnées, modèles et fichiers, dans l’ordre actuel.
- [x] Comparer les messages et chemins retournés. Vérifier, commiter, s’arrêter.

## Étape 5 — Ménage ciblé

- [x] Supprimer `_send_to_chopper` avec l’accord de l’utilisateur et remplacer
  ses vérifications directes par un contrôle d’absence d’action en FR/EN.
  Garder les chaînes du catalogue Qt.
- [x] Appeler directement `is_supported_audio` dans `main_window.py` et
  `drop_zone.py`. Déplacer les utilitaires partagés de `scripts/audit_stress.py`
  vers un module de production ou de scripts selon leur responsabilité.
- [x] Vérifier les contrats et laisser `PLAN.md` sans chantier. Vérifier,
  commiter, s’arrêter.
