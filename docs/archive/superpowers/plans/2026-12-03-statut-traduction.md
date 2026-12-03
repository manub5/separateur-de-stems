# Retraduction du statut — plan d’implémentation

> **Exécution :** utiliser `superpowers:executing-plans` et valider chaque étape.

**Objectif :** retraduire le statut de la fenêtre lors d’un changement de langue.

**Architecture :** garder le rendu du dernier statut dans `MainWindow` et le
réévaluer au même point que les autres textes. Garder les chaînes littérales
dans les appels à `tr()` pour l’extraction Qt.

**Pile :** Python, PySide6, pytest-qt.

**Spec :** `docs/archive/superpowers/specs/2026-12-03-statut-traduction.md`

## Contraintes et vérifications

- Tests hors écran : aller-retour FR/EN, réussite, annulation et erreur
  avec ou sans détail. Le statut initial reste vide.
- Les données de résultat et la progression ne sont pas remises à zéro.
- Les chaînes libres du worker et les détails d’erreur sont conservés.

## Étape unique

1. Dans `tests/ui/test_retranslate.py`, vérifier les textes précis et l’état de
   la progression avant et après `apply_language("fr")` puis `"en"`. Vérifier
   que les nouveaux tests échouent sur le comportement actuel.
2. Dans `separateur_de_stems/ui/main_window.py`, ajouter
   `_set_status(self, render: Callable[[], str]) -> str` ; mémoriser le rendu,
   mettre à jour le label et renvoyer le texte pour les appels qui le journalisent.
   Lors de `retranslate_ui()`, réévaluer le rendu sans réécrire le journal.
3. Vérifier le catalogue Qt et lancer toute la suite hors écran, test synthétique
   de bout en bout inclus. Actualiser le suivi et créer le commit local.
