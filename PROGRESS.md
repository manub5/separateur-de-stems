# État du projet

> Une page maximum. On REMPLACE ce qui est dépassé, on n'empile pas.
> Historique détaillé : `docs/archive/PROGRESS-journal.md`.

## Ce qui marche

- Séparation en 6 pistes (voix, instrumental, batterie, basse, guitare, piano),
  sortie WAV 24 bits + MP3 320 kb/s, en ligne de commande et via l'interface
  PySide6 (glisser-déposer, annulation, FR/EN).
- Envoi de chaque WAV séparé au chopper depuis l’interface, si la commande
  `chopper` est disponible dans le `PATH`.
- Linux : testé sur le Dell G15 (CUDA). Essai réel sur un FLAC : 6 pistes en ~6 min.
- Installation KDE et lien de commande facultatif par script utilisateur,
  avec reçu et restauration conditionnelle. Vérifiés dans un faux dossier
  personnel ; l’installation réelle reste à lancer par l’utilisateur.
- File de fichiers audio alimentée par dépôt, sélection multiple ou `--file`
  répétable. Une instance par session graphique traite le lot en série.
  Les WAV restent accessibles en sélectionnant chaque morceau terminé.
- Une poignée par piste permet de glisser l’URL du WAV publié ; le transfert
  Qt est testé hors écran, l’import externe reste à valider sous KDE Wayland.

## À faire

- Restes d'audit : i18n, configurations RoFormer du manifeste (Q-009).

## Bloqué (volontairement)

- Diffusion des modèles : licences des poids à vérifier (Q-004).

## Note

- Le support macOS et l'empaquetage ont été retirés le 30/10/2026 (D-021).
