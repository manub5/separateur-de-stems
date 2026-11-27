# Écoute et interface Expressive — Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans or superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Écouter et glisser les pistes, régler la sortie et appliquer le thème sombre validé.

**Architecture:** Les lignes audio partagent les commandes et le lecteur de la fenêtre. Le dialogue réutilise la préférence de sortie actuelle. Une feuille QSS locale applique les rôles visuels sans toucher au traitement.

**Tech Stack:** Python 3.12, PySide6 Widgets et Qt Multimedia, pytest-qt.

**Spec:** [Écoute et interface Expressive](../specs/2026-11-27-ecoute-et-interface-expressive-design.md).

## Global Constraints

- Conserver l’export WAV 24 bits et MP3 320 kb/s, le traitement séquentiel et le contrat `separateur-de-stems-ui --file <fichier>`.
- Garder l’envoi direct au chopper dans le code sans déclencheur actif ; aucun bouton ou menu dédié. Aucun transcodage ou fichier temporaire pour le glisser.
- Tests synthétiques dans le projet, interface hors écran, catalogue à jour et hooks actifs avant commit local. Aucun merge, push ni changement des autres branches.

## Review Focus

- Original sélectionné pendant un lot : la poignée garde l’URL de l’original affiché et n’affecte pas le traitement.
- Résultat d’un morceau précédent et fichier disparu : l’URL reste exacte, aucun dépôt invalide ni lecture bloquée.
- Pause et changement de source : aucun chevauchement et état lecture/pause cohérent.
- Annulation des réglages et langue déjà choisie : aucune préférence écrasée.
- Icônes seules : traduction des descriptions et focus clavier préservés, y compris après changement de langue.

## Tâche 1 — Poignée commune et écoute

**Fichiers :** `separateur_de_stems/ui/result_row.py`, `main_window.py` et, si nécessaire, `audio_preview.py` dans le même dossier ; tests `tests/ui/test_result_row.py` et `tests/ui/test_main_window.py`.

**Interfaces :** ligne audio avec chemin absolu, poignée et signal de demande de lecture ; lecteur partagé avec bascule lecture/pause à partir d’un chemin. Réutiliser `ResultRow` pour l’original et les résultats.

- [ ] Tester l’URL unique en copie de l’original non WAV et d’un WAV de résultat antérieur, les noms complexes, le fichier disparu et l’absence d’envoi direct visible. Vérifier les descriptions FR/EN.
- [ ] Tester le titre et l’icône avec un lecteur injecté : nouvelle source, pause, reprise, remplacement et retour à l’état arrêté à la fin ou sur erreur.
- [ ] Exécuter les tests ciblés et constater les comportements manquants.
- [ ] Vérifier les API Qt officielles, ajouter les poignées à six points et les commandes de préécoute, débrancher l’envoi direct en conservant son implémentation, relancer les tests.

## Tâche 2 — Dossier de sortie et anglais

**Fichiers :** `separateur_de_stems/ui/settings.py`, `settings_dialog.py`, `main_window.py` et tests UI correspondants.

- [ ] Tester qu’un profil neuf utilise `en`, qu’un choix explicite reste respecté, et que Valider/Annuler met à jour ou préserve le dossier sans modifier les paramètres d’un lot actif.
- [ ] Constater les échecs ciblés ; réutiliser `Settings.output_dir` et la mécanique existante de choix et de validation. Appliquer le dossier validé dans la fenêtre et relancer les tests.

## Tâche 3 — Thème et vérification

**Fichiers :** `separateur_de_stems/ui/theme.qss`, `app.py`, widgets concernés, `pyproject.toml` si nécessaire pour les ressources, catalogue FR et documentation du projet.

- [ ] Vérifier l’application du QSS au lancement, la lisibilité du focus et des états désactivés, les accents par type de piste et les contrôles dans une fenêtre réduite.
- [ ] Appliquer les couleurs et la hiérarchie de la spec. Garder les ressources sous `separateur_de_stems/ui/` et vérifier leur disponibilité au point d’entrée normal.
- [ ] Actualiser et vérifier le catalogue Qt, documenter l’envoi direct suspendu et les essais graphiques. Exécuter la suite hors écran, l’E2E synthétique et les hooks. Créer le commit local et rendre compte des essais non réalisés.
