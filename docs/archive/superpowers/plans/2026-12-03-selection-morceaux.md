# Sélection des morceaux — Implementation Plan

**Spec :** [sélection des morceaux](../specs/2026-12-03-selection-morceaux.md).

- [ ] Reproduire par pytest le lancement implicite sans case et vérifier
  les réponses du dialogue de sortie.
- [ ] Relier les deux actions de l’interface aux morceaux cochés et figer
  leur ordre dans le lot. Garder les lignes non traitées lors de l’annulation.
- [ ] Vérifier notamment ajout pendant un lot, consultation d’un autre morceau,
  clic droit et relance après annulation. Actualiser traductions et suivi.
- [ ] Exécuter suite hors écran, test synthétique de bout en bout et hooks ;
  créer un commit local.
