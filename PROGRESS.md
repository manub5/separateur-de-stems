# État du projet

> Une page maximum. On REMPLACE ce qui est dépassé, on n'empile pas.
> Historique détaillé : `docs/archive/PROGRESS-journal.md`.

## Ce qui marche

- Séparation en 6 pistes (voix, instrumental, batterie, basse, guitare, piano),
  sortie WAV 24 bits + MP3 320 kb/s, en ligne de commande et via l'interface
  PySide6 (glisser-déposer, annulation, FR/EN).
- Préécoute de l’original et des pistes séparées ; thème clair Material 3
  Expressive, sortie configurable dans les réglages et anglais par défaut.
  Le statut affiché suit immédiatement un changement de langue FR/EN.
- Linux : testé sur le Dell G15 (CUDA). Essai réel sur un FLAC : 6 pistes en ~6 min.
- Installation KDE et lien de commande facultatif par script utilisateur,
  avec reçu et restauration conditionnelle. Vérifiés dans un faux dossier
  personnel ; l’installation réelle reste à lancer par l’utilisateur.
- Liste alimentée par dépôt, sélection multiple ou `--file` répétable.
  Une instance par session graphique traite en série les morceaux cochés.
  Les WAV restent accessibles en sélectionnant chaque morceau terminé.
- Une poignée par piste permet de glisser l’URL de l’original ou du WAV publié.
  Sous Wayland natif, l’utilisateur a confirmé le dépôt de stems et de samples
  vers Bitwig et le chopper. L’envoi direct est suspendu.
- L’interface indique l’annulation pendant l’arrêt du worker et permet de
  relancer le morceau annulé sans le rouvrir. Sous Wayland, la fenêtre reste
  déplaçable et redimensionnable pendant l’extraction. L’utilisateur a aussi
  confirmé le bon rafraîchissement de l’interface sur NVIDIA.

- Le validateur de modèles exige la configuration YAML de chaque RoFormer
  sélectionné et contrôle l’intégrité des fichiers déclarés.

## Bloqué (volontairement)

- Diffusion des modèles : licences des poids à vérifier (Q-004).

## Note

- Le support macOS et l'empaquetage ont été retirés le 30/10/2026 (D-021).
