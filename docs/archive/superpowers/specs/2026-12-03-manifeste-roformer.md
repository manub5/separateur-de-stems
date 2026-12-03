# Configurations RoFormer obligatoires (Q-009)

Le validateur du manifeste doit refuser un modèle RoFormer sélectionné dont la
configuration obligatoire a été retirée des déclarations et du disque. Le
message indique le nom du modèle et du YAML attendu.

Le catalogue local associe `vocals_mel_band_roformer.ckpt` à
`vocals_mel_band_roformer.yaml` et `bs_roformer_vocals_gabox.ckpt` à
`config_bs_roformer_vocals_gabox.yaml`. Les noms explicites évitent de supposer
une convention de nommage commune ou de demander au manifeste de se valider
lui-même.

Le schéma, la sélection des modèles, le fonctionnement de Demucs et les
vérifications existantes de présence, taille, empreinte et licence sont conservés.
Le correctif n’exige aucun téléchargement.
