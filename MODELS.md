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

### Vérification des droits de redistribution

- **Kimberley Jensen** : le SHA-256 du poids voix correspond au fichier de la
  révision où la fiche du modèle indique MIT. Le YAML de la release
  `audio-separator` ne correspond pas par SHA-256 au [YAML du dépôt de
  l’autrice][kim-config] ; sa licence reste à établir.
- **Gabox** : le [miroir][gabox] contient le même poids et la même
  configuration YAML, vérifiés par SHA-256. Aucune licence publiée par Gabox
  pour ces fichiers n’a été retrouvée. L’étiquette MIT du miroir ne suffit
  pas à établir qu’il peut accorder ces droits.
- **Demucs** : les trois YAML correspondent octet pour octet aux fichiers
  de [la révision officielle archivée][demucs-configs], dont le
  [dépôt indique MIT][demucs-mit]. Les cartes officielles
  [`htdemucs_ft`][demucs-ft] et [`htdemucs_6s`][demucs-6s] confirment les
  identifiants des poids sans accorder de licence. L’auteur [distingue
  explicitement les poids du code][demucs] et évoque une licence non
  commerciale possible pour la variante six pistes, sans la confirmer.
- **Index UVR** : aucune licence pour `download_checks.json` n’a été
  retrouvée dans le [dépôt source de l’index][uvr-index].

La redistribution de l’ensemble des modèles reste bloquée (Q-004).

[kim]: https://huggingface.co/KimberleyJSN/melbandroformer/blob/ac9b0614ab3cd7f77219e18ba494dfd93956c348/MelBandRoformer.ckpt
[kim-config]: https://github.com/KimberleyJensen/Mel-Band-Roformer-Vocal-Model/blob/main/configs/config_vocals_mel_band_roformer.yaml
[gabox]: https://huggingface.co/Politrees/UVR_resources/blob/main/models/Roformer/BandSplit/bs_roformer_voc_gabox.ckpt
[demucs]: https://github.com/adefossez/demucs#license
[demucs-configs]: https://github.com/facebookresearch/demucs/tree/e976d93ecc3865e5757426930257e200846a520a/demucs/remote
[demucs-mit]: https://github.com/facebookresearch/demucs/blob/e976d93ecc3865e5757426930257e200846a520a/LICENSE
[demucs-ft]: https://huggingface.co/adefossez/HTDemucs-ft
[demucs-6s]: https://huggingface.co/adefossez/HTDemucs-6s
[uvr-index]: https://github.com/TRvlvr/application_data/blob/main/filelists/download_checks.json
