# Configurations RoFormer — plan d’implémentation

> **Exécution :** utiliser `superpowers:executing-plans`.

**Objectif :** imposer les deux configurations RoFormer dans le manifeste.

**Architecture :** déclarer la correspondance modèle → YAML dans `core/models.py`.
Le validateur contrôle la référence de chaque modèle ; ses contrôles existants
garantissent ensuite la présence des métadonnées et du fichier.

**Pile :** Python 3.12, pytest.

**Spec :** `docs/archive/superpowers/specs/2026-12-03-manifeste-roformer.md`

## Contraintes et points de revue

- Conserver le schéma version 2 et les contrôles Demucs, licence et intégrité.
- Refuser l’omission complète pour les deux modèles, même sans calcul de hash.
- Refuser la permutation des configurations entre les deux modèles.
- Accepter le manifeste livré et vérifier les fichiers déjà présents localement.

## Tâche unique

- [x] Ajouter à `tests/core/test_model_manifest.py` les cas d’omission et de
  permutation, sur des fichiers synthétiques. Le diagnostic doit contenir le
  nom du modèle et le YAML attendu. Exécuter les tests et constater l’échec.
- [x] Déclarer `ROFORMER_CONFIG_BY_MODEL: dict[str, str]` dans `core/models.py`
  et l’utiliser dans `validate_model_bundle()` après le contrôle du fichier
  principal de chaque modèle.
- [x] Vérifier le manifeste local et exécuter la suite complète hors écran
  avec le test synthétique de bout en bout.
- [x] Actualiser le suivi et créer le commit local.
