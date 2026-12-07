# Refactorisation interne sans changement de comportement

## Contrat

Conserver exactement l’apparence, les textes et traductions, le comportement
des contrôles, le traitement des fichiers, les erreurs, les résultats et le
contrat entrant. Ne pas modifier le moteur, `core/process.py` ni le thème.
Conserver toutes les assertions existantes, en adaptant les accès internes
déplacés. Aucun push ; laisser les éditions locales de `AGENTS.md` et
`.pre-commit-config.yaml` hors du chantier.

## Approche

Faire des changements par responsabilité sur une branche dédiée. L’état
d’exécution reste piloté par `MainWindow` à l’étape 1 ; extraire en même
temps la file et le panneau rendrait les écarts difficiles à isoler.
Conserver les transitions visibles plutôt que créer de nouveaux signaux de
progression : l’écriture effective se déroule dans le worker et reste
annulable. La réception du résultat terminal ne libère pas le worker.

1. Rassembler phase, lot, worker, morceau actif et contexte dans l’état
   d’exécution. Centraliser ses mises à jour ; les contrôles en découlent.
2. Isoler la liste et la file, avec un test sans fenêtre ; garder l’interface
   et les traitements dans le même ordre.
3. Isoler la présentation et la préécoute des résultats ; préserver l’ordre
   des widgets, leurs propriétés, l’URL transmise et le lecteur partagé.
4. Découper la validation du manifeste en conservant l’ordre exact des
   vérifications, les erreurs, les paramètres publics et la valeur de retour.
5. Supprimer les enveloppes d’extension redondantes et sortir les utilitaires
   d’audit de `tests/`. Obtenir une décision avant de toucher à l’envoi direct
   au chopper ; tout changement visible nécessite un accord explicite.

Un commit local par étape après vérifications, puis compte rendu et attente
de validation. L’étape 0 est le jalon de référence sans modification de fichier.
