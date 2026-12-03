# Modèles retenus (audio-separator 0.47.0)

| Piste | Modèle | SDR | Taille (poids + configuration) | Licence des poids |
|---|---|---:|---:|---|
| Voix | `vocals_mel_band_roformer.ckpt` | 12,5967 | 913 107 844 o | MIT, poids identiques à ceux de [Kimberley Jensen][kim] |
| Instrumental | `bs_roformer_vocals_gabox.ckpt` | 17,2147 | 639 256 857 o | Non établie ; [miroir identifié][gabox] |
| Batterie | `htdemucs_ft.yaml` | 10,0244 | 336 565 233 o (4 poids) | Non établie ; [voir les précisions de Demucs][demucs] |
| Basse | `hdemucs_mmi.yaml` | 12,2277 | 167 407 308 o | Non établie ; [voir les précisions de Demucs][demucs] |
| Guitare | `htdemucs_6s.yaml` | non fourni | 54 996 348 o | Non établie ; [licence non commerciale évoquée par l’auteur][demucs] |
| Piano | `htdemucs_6s.yaml` | non fourni | partagé avec guitare | Identique à la guitare |

Le manifeste `models/manifest.json` donne pour chaque actif (poids `.ckpt` et
`.th`, configurations `.yaml`, index `download_checks.json`) l'URL source,
la taille et le SHA-256 relevés sur le fichier téléchargé. Les six poids
Demucs sont inventoriés. Le total des actifs uniques est 2 111 361 857 octets
(1,966 Gio), avant l'environnement Python, Qt et ffmpeg. Les fichiers de poids
ne sont pas versionnés ; exécuter `python -m scripts.fetch_models` sur un nouveau
checkout.

Le SHA-256 du poids voix correspond à celui du fichier publié par Kimberley
Jensen dans la révision où la fiche du modèle indique MIT. Ce constat porte
sur le `.ckpt` ; il ne valide pas à lui seul les droits sur le YAML associé.
Le miroir de Gabox contient le même poids que celui du manifeste, mais son
étiquette MIT ne suffit pas à établir les droits accordés par l’auteur du poids.
Le README maintenu par l’auteur de Demucs confirme que la licence MIT du code
ne règle pas celle des poids et n’affirme pas que la variante six pistes est
effectivement sous licence non commerciale.

La redistribution de l’ensemble des modèles reste bloquée (Q-004).

[kim]: https://huggingface.co/KimberleyJSN/melbandroformer/blob/ac9b0614ab3cd7f77219e18ba494dfd93956c348/MelBandRoformer.ckpt
[gabox]: https://huggingface.co/Politrees/UVR_resources/blob/main/models/Roformer/BandSplit/bs_roformer_voc_gabox.ckpt
[demucs]: https://github.com/adefossez/demucs#license
